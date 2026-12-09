# 002 — Processing Pipeline (Silver / Gold)

**Status:** Pending Review
**Bergantung pada:** 001

## Konteks & Tujuan
Mengubah data raw menjadi Parquet terpartisi (silver) dan tabel agregat siap query (gold) menggunakan **PySpark** (mode lokal), dijalankan dari paket `pipeline` oleh DAG Airflow (plan 006). Hasil untuk dashboard (gold, prediksi, laporan) disimpan di **PostgreSQL**; data besar antara (silver, tabel fitur) tetap Parquet.

Non-goals: endpoint analitik (plan 003), model ML.

## Spesifikasi Teknis

### Silver
- Baca CSV raw dengan `spark.read.csv` memakai **skema eksplisit** dari `fleet-monthly-v3.schema.json` (bukan `inferSchema`, yang membaca data dua kali dan bisa salah tipe).
- Tulis ke `data/silver/year=YYYY/month=MM/*.parquet` (zstd) dengan `partitionBy("year", "month")`; `partitionOverwriteMode=dynamic` agar hanya partisi tahun yang diproses yang diganti.
- Validasi per tahun, hasil ditulis ke `data/silver/_quality/YYYY.json`:
  - null pada kolom kunci (`date`, `cell_ll_lat`, `cell_ll_lon`, `flag`, `geartype`)
  - nilai negatif pada `hours`, `fishing_hours`, `mmsi_present`
  - `fishing_hours <= hours`
  - lat dalam [-90, 90], lon dalam [-180, 180]
  - baris duplikat pada kunci grain
- Baris yang gagal aturan keras dipisah ke `data/silver/_rejected/`, tidak dibuang diam-diam.

### Gold
Tabel gold dibuat dengan Spark. Lima tabel pertama ditulis ke **PostgreSQL** (schema `gold`); `effort_cell_month` (besar, hanya dibaca Spark dan pelatihan ML) tetap **Parquet** di `data/gold/effort_cell_month/`:

| Tabel | Grain | Ukuran |
| :--- | :--- | :--- |
| `effort_monthly` | bulan × flag × geartype | total `hours`, `fishing_hours`, `mmsi_present`, rasio fishing |
| `effort_grid` | tahun × sel 1° × geartype | untuk peta panas |
| `effort_flag_yearly` | tahun × flag | tren per negara |
| `effort_cell_month` | sel 0,1° × bulan (dijumlahkan lintas flag dan geartype) | tabel dasar fitur ML (plan 007): `fishing_hours`, `hours`, jumlah flag aktif, porsi `geartype_parent` dominan, `mmsi_present` maks |
| `seasonality_monthly` | bulan-dalam-tahun × tahun | profil musiman global untuk RQ1 |
| `anomaly_monthly` | bulan | z-score `fishing_hours` terhadap baseline musiman (menandai anomali antar periode, mis. 2020) |

- Cakupan global saja; tidak ada filter atau tabel per region.
- `effort_cell_month` tetap di resolusi 0,1° (tidak dibulatkan ke 1°) karena itu unit observasi proposal; ukurannya jauh lebih kecil dari silver karena flag dan geartype sudah dijumlahkan, tetapi tetap besar, jadi dibaca dan ditulis per tahun.
- Data sumber beresolusi 0,1°; agregasi sel 1° memakai `floor(cell_ll_lat)`, `floor(cell_ll_lon)` (10×10 sel sumber per sel 1°).
- **`mmsi_present` tidak boleh dijumlahkan** lintas sel, bulan, atau flag: itu jumlah kapal per sel, jadi satu kapal terhitung berkali-kali. Di gold simpan sebagai `max` atau tandai "kapal-sel", dan jangan dipakai sebagai total kapal unik (data kapal unik tidak ada di dataset fleet monthly).
- Nilai `flag` termasuk `UNKNOWN` dan `UNKNOWN-<ISO3>`; pertahankan apa adanya di silver dan sediakan kolom `flag_group` di gold agar dashboard bisa menggabungkan atau memisahkannya.
- `geartype` bersifat hierarkis (mis. `seiners` ⊃ `purse_seines` ⊃ `tuna_purse_seines`); tiap baris sudah satu kelas, jadi penjumlahan aman, tetapi gold menyertakan kolom `geartype_parent` untuk pengelompokan.

### Penyimpanan hasil (PostgreSQL)
Satu instance PostgreSQL melayani dua database: `airflow` (metadata Airflow) dan `mancing` (hasil analitik).

| Schema | Isi |
| :--- | :--- |
| `gold` | `effort_monthly`, `effort_grid`, `effort_flag_yearly`, `seasonality_monthly`, `anomaly_monthly` |
| `ml` | `model_runs`, `model_metrics`, `feature_importance`, `predictions_series`, `predictions_cell` (plan 007) |
| `ops` | `data_version`, `profile`, `quality_report`, `run_summary` |

- DDL (tabel, indeks, peran) disimpan sebagai berkas SQL di `pipeline/sql/` dan dijalankan saat bootstrap; peran `pipeline_writer` (menulis) dan `dashboard_ro` (hanya `SELECT`).
- **Pemuatan:** tabel gold kecil ditulis Spark lewat JDBC ke schema staging `gold_next` (JAR driver PostgreSQL ada di image Airflow); tabel besar (prediksi) dimuat dengan `COPY` dari pandas/psycopg karena jauh lebih cepat daripada JDBC. Indeks dibuat setelah pemuatan, lalu `ANALYZE`.
- **Swap atomik:** dalam satu transaksi `ALTER SCHEMA gold RENAME TO gold_old; ALTER SCHEMA gold_next RENAME TO gold; DROP SCHEMA gold_old CASCADE` dan satu baris baru di `ops.data_version`. Dashboard tidak pernah melihat tabel setengah jadi.
- Dashboard memakai `ops.data_version` sebagai kunci cache.
- Indeks utama: `gold.effort_grid (year, geartype)` dan `(cell_lat, cell_lon)`, `ml.predictions_cell (month, lat, lon)`.
- `effort_cell_month` tidak masuk PostgreSQL karena ukurannya (puluhan juta baris pada data penuh, belum diukur) tidak sepadan dengan RAM server; yang masuk hanya agregat dan prediksi.

### Konfigurasi Spark (server RAM ~6 GB)
- Mode `local[N]` (`SPARK_LOCAL_CORES`, default 2), satu `SparkSession` per task Airflow, dibuat oleh `shared/spark.py` dengan konfigurasi dari env.
- `spark.driver.memory` default 2g; `spark.sql.shuffle.partitions` 16–32 (bawaan 200 terlalu banyak untuk data ini); Adaptive Query Execution aktif; `spark.local.dir` di volume `data/_spark_tmp` agar shuffle tidak memenuhi `/tmp`.
- Silver, `effort_cell_month`, dan tabel fitur ditulis sebagai Parquet zstd dipartisi `year/month`. Hasil serving ditulis ke PostgreSQL (lihat bagian berikutnya), jadi dashboard tidak membaca Parquet dan tidak butuh Spark atau akses ke volume.
- Pool Airflow `heavy` bernilai 1 slot (dipakai bersama pelatihan ML): dua session Spark, atau Spark bersamaan dengan pelatihan, pada RAM ini berisiko OOM.

### Orkestrasi (Airflow)
- Logika tetap di `pipeline/`; DAG hanya memanggil tahap lewat fungsi atau CLI `python -m pipeline <stage> --year YYYY`, jadi bisa dijalankan tanpa Airflow.
- Struktur DAG (dua DAG: `gfw_pipeline` dan `gfw_train`), pool, retry, dan pemicu didefinisikan di [plan 006](006-airflow-dags.md). Plan ini hanya menyediakan fungsi `silver` dan `gold` yang idempoten per tahun.
- Hanya Airflow yang memakai volume `data/` (raw, silver, fitur, artefak model); dashboard cukup terhubung ke PostgreSQL.
- Pipeline dipicu dari UI atau CLI Airflow (`airflow dags trigger gfw_pipeline --conf '{"years": [2012, 2013]}'`); tidak ada API perantara.

## Checklist
- [ ] `pipeline/silver.py` dan validator
- [ ] `pipeline/gold.py` dengan SQL per tabel
- [ ] Laporan kualitas per tahun
- [ ] CLI per tahap
- [ ] Gold dimuat ke schema staging `gold_next` di PostgreSQL lalu di-swap atomik (dipakai plan 006)
- [ ] Jalankan manual pada 2012, lalu 2012–2016, dan periksa hasil validasi dan rekonsiliasi (tanpa unit test)

## Verifikasi & Acceptance
- Silver untuk 2012 berhasil; jumlah baris silver + rejected = jumlah baris raw.
- Total `fishing_hours` di gold sama dengan total di silver (pemeriksaan rekonsiliasi di `quality_gate`).
- Run ulang menghasilkan output identik.
- Run semua tahun selesai dalam batas memori yang dikonfigurasi (angka waktu dicatat di sini setelah dijalankan).

## Risiko & Pertanyaan Terbuka
- Skema antar tahun mungkin berbeda; bila ya, tambahkan lapisan normalisasi nama kolom.
- Spark mode lokal pada server dengan RAM ~6 GB (±3 GB tersedia saat Airflow jalan) ketat; mitigasi: pemrosesan per tahun, `SPARK_DRIVER_MEMORY`, `spark.sql.shuffle.partitions` kecil, pengembangan pada 2012–2016, tanpa `collect()` ke driver. Batas aman diukur pada 2023–2024 dan dicatat di plan ini.
- JVM dan Spark menambah overhead startup per task; untuk data sekecil ini mode lokal sudah cukup, cluster Spark tidak diperlukan.
- PostgreSQL menambah beban RAM; `shared_buffers` dan `work_mem` dibatasi (mis. 256 MB dan 16 MB) dan diukur. Executor Airflow: `LocalExecutor`, cukup untuk satu mesin.
- Throughput JDBC dari Spark ke PostgreSQL terbatas; `numPartitions` kecil dan `batchsize` besar, dan bila lambat untuk tabel besar beralih ke `COPY`.
- Airflow **3.x** (keputusan pengguna). Patch version dipin saat implementasi dan dicatat di plan ini. Konsekuensi: REST API v2 dengan autentikasi token JWT (bukan basic auth seperti 2.x), UI lewat `api-server`, DAG ditulis dengan `airflow.sdk`, dan task tidak boleh mengakses metadata DB langsung.
