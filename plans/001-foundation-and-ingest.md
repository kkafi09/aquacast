# 001 — Foundation & Ingest

**Status:** Implemented (subset 2012–2016 diuji)

## Konteks & Tujuan
Menyiapkan monorepo, tooling Python, dan tahap ingest yang mengekstrak 13 zip menjadi data raw yang bisa diproses.

Non-goals: transformasi data, UI.

**Mode hemat:** pengembangan memakai 2012–2016 (≈ 210 MB zip) dan baru di akhir dijalankan penuh 2012–2024; tanpa FastAPI; tanpa Coolify; testing minimal.

## Spesifikasi Teknis

Struktur repo:

```text
mancing/
├── pipeline/                 # paket Python: ingest, silver, gold, fitur, model
│   ├── src/pipeline/
│   │   ├── zenodo.py         # metadata record, unduh resumable, verifikasi md5
│   │   ├── ingest.py  silver.py  gold.py  features.py  train.py
│   │   └── shared/           # config, spark session, schema
│   ├── sql/                  # DDL PostgreSQL: schema gold, ml, ops, peran
│   ├── tests/                # hanya tes anti-kebocoran ML (plan 007)
│   └── pyproject.toml        # uv, ruff
├── airflow/
│   ├── dags/                 # DAG tipis, logika tetap di pipeline/
│   └── Dockerfile            # Airflow 3 + JDK 17 + PySpark + paket pipeline
├── backend/                  # FastAPI, lihat plan 003
├── frontend/                 # TanStack, lihat plan 004
├── docker-compose.yml        # lokal: postgres-airflow (metadata), airflow, backend, frontend; DB hasil di PostgreSQL online
├── data/                     # gitignored; raw/ silver/ gold/effort_cell_month/ models/ (hasil serving ada di PostgreSQL)
├── plans/
└── AGENTS.md
```

- Package manager: `uv`. Lint dan format: `ruff`. Test: `pytest` hanya untuk satu tes anti-kebocoran ML (plan 007); selebihnya diverifikasi dengan pemeriksaan saat pipeline berjalan.
- Config via `pydantic-settings` (`DATA_DIR`, `DATABASE_URL`, `SPARK_DRIVER_MEMORY`, `SPARK_LOCAL_CORES`, `SPARK_SHUFFLE_PARTITIONS`).
- Sumber: **Zenodo record 14982712**, "Global AIS-based Apparent Fishing Effort Dataset" v3.0.0 (Global Fishing Watch, 2025-03-11). Publik, tanpa autentikasi. Lisensi **CC BY-NC 4.0** (non-komersial, wajib sitasi; lihat README plan).
- Hanya dataset **fleet monthly**, 2012–2024. Record memuat 48 file; yang dipakai hanya 15:
  - 13 zip `fleet-monthly-csvs-10-v3-YYYY.zip` (total ~1,1 GB), resolusi sel 0,1°
  - `fleet-monthly-v3.schema.json` dan `README-fleet-v3.txt` (+ `README-known-issues-v3.txt` sebagai referensi)
  - Tidak dipakai: `fleet-daily-*`, `mmsi-daily-*`, `fishing-vessels-v3.csv`
- Daftar file dan checksum diambil dari `GET https://zenodo.org/api/records/14982712` (env `ZENODO_RECORD_ID`), bukan di-hardcode, sehingga md5 resmi selalu tersedia.
- Ingest per tahun, empat langkah:
  1. **Unduh** `.../api/records/{id}/files/{nama}/content` ke `data/_download/{nama}.part` secara streaming dan resumable (header `Range`), rename setelah selesai. Retry dengan backoff untuk 429/5xx (Zenodo membatasi laju untuk klien anonim).
  2. **Verifikasi** ukuran dan md5 terhadap metadata Zenodo, lalu `zipfile.testzip`. Tidak cocok berarti task gagal dan unduhan dibuang.
  3. **Ekstrak** 12 CSV bulanan ke `data/raw/YYYY/`, catat manifest (`data/raw/manifest.json`: nama file, md5, ukuran, jumlah CSV, versi record), hapus zip.
  4. **Skema**: `fleet-monthly-v3.schema.json` diunduh sekali dan dibandingkan dengan header CSV; selisih membuat task gagal.
- Idempoten: tahun yang md5-nya sudah ada di manifest dilewati tanpa unduh ulang.
- Pengunduhan dilakukan di server oleh Airflow, tidak perlu unduh manual atau menyentuh laptop/Drive.

### Hasil pemeriksaan awal (sudah dijalankan)
Zip 2012 diunduh dan diperiksa:
- md5 lokal `1e2a628e…` sama dengan md5 di Zenodo; `testzip` bersih.
- Isi: 12 CSV, satu per bulan, nama `fleet-monthly-csvs-10-v3-2012-MM-01.csv` (7,8–14,9 MB; total ~130 MB, rasio kompresi ~6,8×).
- Header: `date,year,month,cell_ll_lat,cell_ll_lon,flag,geartype,hours,fishing_hours,mmsi_present`, sama dengan skema JSON. Delimiter koma.
- Ukuran 13 zip di Zenodo identik byte per byte dengan zip di folder Drive `FP BIG DATA` (dicek per ukuran file), jadi datanya sama.
- Perkiraan total setelah ekstrak: ~7–8 GB (ekstrapolasi dari rasio 2012, belum diukur).
- Skema acuan disimpan di `pipeline/src/pipeline/shared/schema.py`, diturunkan dari `fleet-monthly-v3.schema.json`.

## Checklist
- [ ] Inisialisasi git, branch `dev` dan `main`
- [ ] Scaffold `pipeline/` dengan `uv init`, PySpark, pydantic-settings (PySpark dan JDK hanya di image Airflow; image backend dan frontend tidak memuat Spark)
- [ ] Konfigurasi ruff (pytest hanya untuk tes di plan 007)
- [ ] `docker-compose.yml` lokal: PostgreSQL lokal khusus metadata Airflow, Airflow, backend, frontend; volume `data/` hanya untuk Airflow. Database hasil (`mancing`) berada di PostgreSQL online dan diakses lewat `DATABASE_URL` di `.env` (gitignored, `sslmode=require`); sediakan `.env.example`
- [ ] `pipeline/sql/`: DDL schema `gold`, `ml`, `ops`, peran `pipeline_writer` dan `dashboard_ro`, dijalankan saat bootstrap
- [ ] `pipeline/zenodo.py`: baca metadata record, unduh resumable dengan retry, verifikasi md5
- [ ] Implement `pipeline/ingest.py` (unduh, verifikasi, ekstrak, cek skema) dan CLI `python -m pipeline ingest [--year YYYY]`
- [ ] Tulis manifest; cek idempotensi dengan menjalankan ingest dua kali (manual)
- [x] Periksa isi satu zip nyata (2012): format, header, delimiter (hasil di atas)
- [ ] Periksa 2024 (zip terbesar) saat implementasi: skema dan jumlah CSV tetap 12
- [ ] `AGENTS.md` mencatat konvensi proyek

## Verifikasi & Acceptance
- Menjalankan ingest dua kali tidak mengunduh dan tidak mengekstrak ulang.
- Unduhan yang terputus bisa dilanjutkan; zip korup atau md5 tidak cocok ditolak dan tidak masuk manifest (dicek manual dengan file sengaja dipotong).
- Kegagalan satu tahun tidak menggagalkan tahun lain.
- Manifest memuat tahun yang diminta (pengembangan 2012–2016, akhir 2012–2024), masing-masing 12 CSV.
- Header semua CSV cocok dengan skema JSON; selisih dicatat di plan ini.
- `ruff check` lulus.

## Risiko & Pertanyaan Terbuka
- Baru 2012 yang diperiksa; skema tahun lain diasumsikan sama dan akan divalidasi otomatis oleh ingest.
- Ruang disk: ~1,1 GB zip ditambah ~7–8 GB hasil ekstrak (perkiraan); proses per tahun dan hapus zip setelah ekstrak agar puncak disk rendah.
- Zenodo membatasi laju untuk klien anonim dan unduhan besar bisa terputus; mitigasi dengan resume, retry, dan konkurensi unduhan dibatasi (pool Airflow).
- Data 2024 berstatus **provisional** menurut GFW (klasifikasi bisa berubah di rilis berikutnya); tampilkan catatan ini di dashboard.
- Lisensi CC BY-NC 4.0: hanya penggunaan non-komersial dan wajib sitasi (Global Fishing Watch. 2025. Global AIS-based Apparent Fishing Effort Dataset, Version 3.0. https://doi.org/10.5281/zenodo.14982712). Cantumkan di dashboard dan README.
- PySpark butuh JDK (17) di image Airflow dan memulai JVM di setiap task (beberapa detik); versi `pyspark` dan JDK dipin saat implementasi.
- Versi record bisa berubah bila GFW merilis versi baru; ingest memakai record ID yang dipin dan mencatat versinya di manifest.

## Catatan implementasi
- Dijalankan dan diuji untuk 2012–2016: ingest dua kali (kedua kali dilewati), unduhan memakai salinan `data/_download` bila md5 cocok. `KEEP_ZIP=true` mempertahankan zip setelah ekstrak.
- Image Airflow memakai **JDK 21** (image dasar Debian 13 tidak menyediakan JDK 17; Spark 4.0 mendukung 21), **Airflow 3.4.0**, **PySpark 4.0.5**. Versi library lain dipin lewat `pipeline/pyproject.toml`.
- Compose lokal sementara memakai satu PostgreSQL (database `airflow` dan `mancing`, port host 5433 karena 5432 terpakai). Pemindahan hasil ke PostgreSQL online cukup mengganti `DATABASE_ADMIN_URL`, `DATABASE_URL`, dan `API_DATABASE_URL` di `.env`, lalu menjalankan `docker compose run --rm pipeline db-init`.
- UID di image disamakan dengan pemilik `data/` (`AIRFLOW_UID`) dan ditambahkan entri passwd, karena Spark (Hadoop) gagal login tanpa nama pengguna.
- Airflow berjalan sebagai satu kontainer `airflow standalone` (api-server, scheduler, dag-processor, triggerer sekaligus), bukan kontainer terpisah, untuk menghemat RAM.
- Belum diuji: 2024 (zip terbesar, 837 MB CSV), unduhan terputus dan zip korup (hanya jalur kode).
