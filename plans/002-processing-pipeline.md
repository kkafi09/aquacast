# 002 — Processing Pipeline (Silver / Gold)

**Status:** Pending Review
**Bergantung pada:** 001

## Konteks & Tujuan
Mengubah data raw menjadi Parquet terpartisi (silver) dan tabel agregat siap query (gold) menggunakan **PySpark** (mode lokal), dijalankan dari modul `app.pipeline` dan bisa dipicu lewat FastAPI.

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
Tabel dibuat sebagai Parquet di `data/gold/`:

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

### Konfigurasi Spark (server RAM ~6 GB)
- Mode `local[N]` (`SPARK_LOCAL_CORES`, default 2), satu `SparkSession` per task Airflow, dibuat oleh `shared/spark.py` dengan konfigurasi dari env.
- `spark.driver.memory` default 2g; `spark.sql.shuffle.partitions` 16–32 (bawaan 200 terlalu banyak untuk data ini); Adaptive Query Execution aktif; `spark.local.dir` di volume `data/_spark_tmp` agar shuffle tidak memenuhi `/tmp`.
- Seluruh tabel gold, fitur, dan prediksi ditulis sebagai Parquet zstd dipartisi `year/month` agar API membaca dengan filter partisi lewat `pyarrow`, tanpa Spark di sisi serving.
- Pool Airflow `spark_heavy` bernilai 1 slot: dua session Spark pada RAM ini berisiko OOM.

### Orkestrasi (Airflow)
- Logika tetap di `backend/app/pipeline`; DAG hanya memanggil tahap lewat CLI `python -m app.pipeline <stage> --year YYYY`, jadi bisa diuji tanpa Airflow.
- Struktur DAG (dua DAG: `gfw_ingest_silver` dan `gfw_gold`), pool, retry, dan pemicu didefinisikan di [plan 006](006-airflow-dags.md). Plan ini hanya menyediakan fungsi `silver` dan `gold` yang idempoten per tahun.
- Airflow dan backend memakai volume `data/` yang sama; kedua kontainer perlu UID yang sama agar izin file cocok.
- FastAPI tidak menjalankan pipeline sendiri. `POST /api/pipeline/runs` meneruskan ke Airflow 3 REST API v2, `GET /api/pipeline/runs/{id}` membaca status dari Airflow. Dilindungi token admin dari env.

## Checklist
- [ ] `pipeline/silver.py` dan validator
- [ ] `pipeline/gold.py` dengan SQL per tabel
- [ ] Laporan kualitas per tahun
- [ ] CLI per tahap
- [ ] Gold ditulis ke direktori sementara lalu di-swap atomik (dipakai plan 006)
- [ ] Endpoint pemicu dan status yang meneruskan ke Airflow 3 REST API v2 (tukar JWT lewat endpoint auth Airflow, cache sampai kedaluwarsa); dilindungi token admin. DAG sendiri dikerjakan di plan 006
- [ ] Unit test pada fixture kecil (CSV sintetis) dan satu uji pada data nyata 2012

## Verifikasi & Acceptance
- Silver untuk 2012 berhasil; jumlah baris silver + rejected = jumlah baris raw.
- Total `fishing_hours` di gold sama dengan total di silver (uji rekonsiliasi).
- Run ulang menghasilkan output identik.
- Run semua tahun selesai dalam batas memori yang dikonfigurasi (angka waktu dicatat di sini setelah dijalankan).

## Risiko & Pertanyaan Terbuka
- Skema antar tahun mungkin berbeda; bila ya, tambahkan lapisan normalisasi nama kolom.
- Spark mode lokal pada server dengan RAM ~6 GB (±3 GB tersedia saat Airflow jalan) ketat; mitigasi: pemrosesan per tahun, `SPARK_DRIVER_MEMORY`, `spark.sql.shuffle.partitions` kecil, tanpa `collect()` ke driver. Batas aman diukur pada 2023–2024 dan dicatat di plan ini.
- JVM dan Spark menambah overhead startup per task; untuk data sekecil ini mode lokal sudah cukup, cluster Spark tidak diperlukan.
- Airflow butuh Postgres untuk metadata dan beberapa kontainer (webserver/API, scheduler); ini menambah beban resource server. Executor yang dipakai: `LocalExecutor`, cukup untuk satu mesin.
- Airflow **3.x** (keputusan pengguna). Patch version dipin saat implementasi dan dicatat di plan ini. Konsekuensi: REST API v2 dengan autentikasi token JWT (bukan basic auth seperti 2.x), UI lewat `api-server`, DAG ditulis dengan `airflow.sdk`, dan task tidak boleh mengakses metadata DB langsung.
