# 002 — Processing Pipeline (Silver / Gold)

**Status:** Implemented (subset 2012–2016 diuji)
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
Hasil analitik disimpan di **PostgreSQL online** (server terkelola di luar mesin lokal), database `mancing`. Metadata Airflow tidak ikut ke sana: ia memakai PostgreSQL kecil di kontainer lokal, karena scheduler sering membaca dan menulis dan akan lambat serta rapuh bila lewat internet. Pipeline, API, dan frontend semua tersambung ke database online lewat `DATABASE_URL` (TLS, `sslmode=require`).

| Schema | Isi |
| :--- | :--- |
| `gold` | `effort_monthly`, `effort_grid`, `effort_flag_yearly`, `seasonality_monthly`, `anomaly_monthly` |
| `ml` | `model_runs`, `model_metrics`, `feature_importance`, `predictions_series`, `predictions_cell` (plan 007) |
| `ops` | `data_version`, `profile`, `quality_report`, `run_summary` |

- Kredensial hanya lewat env (`.env`, gitignored); tiga peran terpisah: pemilik/migrasi (DDL), `pipeline_writer` (menulis), `dashboard_ro` (hanya `SELECT`, dipakai API). IP mesin lokal dan host API perlu masuk allowlist penyedia.
- DDL (tabel, indeks, peran) disimpan sebagai berkas SQL di `pipeline/sql/` dan dijalankan saat bootstrap; peran `pipeline_writer` (menulis) dan `dashboard_ro` (hanya `SELECT`).
- **Pemuatan:** tabel gold kecil ditulis Spark lewat JDBC ke schema staging `gold_next` (JAR driver PostgreSQL ada di image Airflow); tabel besar (prediksi) dimuat dengan `COPY` dari pandas/psycopg karena jauh lebih cepat daripada JDBC. Karena koneksi lewat internet, unggahan dilakukan per batch dengan retry; pemuatan yang gagal hanya membuang schema staging dan tidak menyentuh `gold`/`ml` yang aktif. Indeks dibuat setelah pemuatan, lalu `ANALYZE`.
- **Swap atomik:** dalam satu transaksi `ALTER SCHEMA gold RENAME TO gold_old; ALTER SCHEMA gold_next RENAME TO gold; DROP SCHEMA gold_old CASCADE` dan satu baris baru di `ops.data_version`. Dashboard tidak pernah melihat tabel setengah jadi.
- API memakai `ops.data_version` sebagai kunci cache.
- Indeks utama: `gold.effort_grid (year, geartype)` dan `(cell_lat, cell_lon)`, `ml.predictions_cell (month, lat, lon)`.
- `effort_cell_month` tidak masuk PostgreSQL karena ukurannya (puluhan juta baris pada data penuh, belum diukur) tidak sepadan dengan RAM server dan kuota penyimpanan database online; yang masuk hanya agregat dan prediksi.

### Konfigurasi Spark (server RAM ~6 GB)
- Mode `local[N]` (`SPARK_LOCAL_CORES`, default 2), satu `SparkSession` per task Airflow, dibuat oleh `shared/spark.py` dengan konfigurasi dari env.
- `spark.driver.memory` default 2g; `spark.sql.shuffle.partitions` 16–32 (bawaan 200 terlalu banyak untuk data ini); Adaptive Query Execution aktif; `spark.local.dir` di volume `data/_spark_tmp` agar shuffle tidak memenuhi `/tmp`.
- Silver, `effort_cell_month`, dan tabel fitur ditulis sebagai Parquet zstd dipartisi `year/month`. Hasil serving ditulis ke PostgreSQL (lihat bagian berikutnya), jadi API tidak membaca Parquet dan tidak butuh Spark atau akses ke volume.
- Pool Airflow `heavy` bernilai 1 slot (dipakai bersama pelatihan ML): dua session Spark, atau Spark bersamaan dengan pelatihan, pada RAM ini berisiko OOM.

### Orkestrasi (Airflow)
- Logika tetap di `pipeline/`; DAG hanya memanggil tahap lewat fungsi atau CLI `python -m pipeline <stage> --year YYYY`, jadi bisa dijalankan tanpa Airflow.
- Struktur DAG (dua DAG: `gfw_pipeline` dan `gfw_train`), pool, retry, dan pemicu didefinisikan di [plan 006](006-airflow-dags.md). Plan ini hanya menyediakan fungsi `silver` dan `gold` yang idempoten per tahun.
- Hanya Airflow yang memakai volume `data/` (raw, silver, fitur, artefak model); API cukup terhubung ke PostgreSQL.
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
- PostgreSQL metadata Airflow (lokal) menambah beban RAM; `shared_buffers` dan `work_mem` dibatasi (mis. 128 MB dan 8 MB) dan diukur. Database hasil ada di server online, jadi tidak memakai RAM lokal. Executor Airflow: `LocalExecutor`, cukup untuk satu mesin.
- Bandwidth dan latensi ke PostgreSQL online, kuota penyimpanan, dan batas koneksi penyedia belum diketahui. Throughput JDBC dari Spark ke PostgreSQL terbatas; `numPartitions` kecil dan `batchsize` besar, dan bila lambat untuk tabel besar beralih ke `COPY`.
- Airflow **3.x** (keputusan pengguna). Patch version dipin saat implementasi dan dicatat di plan ini. Konsekuensi: REST API v2 dengan autentikasi token JWT (bukan basic auth seperti 2.x), UI lewat `api-server`, DAG ditulis dengan `airflow.sdk`, dan task tidak boleh mengakses metadata DB langsung.

## Catatan implementasi
- Hasil run 2012–2016 (`SPARK_DRIVER_MEMORY` 1–2g, 2 core): silver 2012 = 2.167.311 baris, 2015 = 5.551.724, 2016 = 7.550.756; tidak ada baris ditolak; silver + rejected = raw. Waktu silver sekitar 1 menit (2012) sampai 2–3 menit (2016) per tahun.
- Tabel gold di PostgreSQL (2012–2016): `effort_monthly` 26.930 baris, `effort_grid` 327.371, `effort_flag_yearly` 765, `seasonality_monthly` 60, `anomaly_monthly` 60. Rekonsiliasi `fishing_hours` silver = gold lulus untuk semua tabel dan tahun.
- `quality_gate` membandingkan jumlah `fishing_hours` dan `hours` serta daftar tahun; swap atomik mencatat baris di `ops.data_version`.
- Skor anomali memakai z-score terhadap rata-rata bulan yang sama lintas tahun; dengan 5 tahun dan tren cakupan AIS yang naik, hasilnya hanya indikatif.
- Hierarki geartype: `seiners` (purse/tuna/other purse, other seines) dan `fixed_gear` (set gillnets, set longlines, pots and traps) dipetakan di `shared/schema.py`; selebihnya induknya dirinya sendiri.
- Belum diukur: memori untuk 2023–2024 dan throughput ke PostgreSQL online.
