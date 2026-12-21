# Plans: Mancing (AquaCast, GFW Fleet Monthly)

Status keseluruhan: **Diimplementasi dan diuji pada subset 2012–2016** (mode hemat). Produksi memakai salinan data di database aquacast pada PostgreSQL Voyager System. Run penuh 2012–2024 belum dikerjakan.

Dataset: Global Fishing Watch "Global AIS-based Apparent Fishing Effort Dataset" v3.0, `fleet-monthly-10-v3` (sel 0,1°), 13 zip (2012–2024), ~1,1 GB terkompresi. Sumber: [Zenodo 14982712](https://zenodo.org/records/14982712). Lisensi CC BY-NC 4.0; sitasi wajib: Global Fishing Watch. 2025. Global AIS-based Apparent Fishing Effort Dataset, Version 3.0. https://doi.org/10.5281/zenodo.14982712. Data 2024 berstatus provisional.
Skema: `date, year, month, cell_ll_lat, cell_ll_lon, flag, geartype, hours, fishing_hours, mmsi_present`.

## Mode hemat

Host pengembangan hanya **6 CPU dan 6 GB RAM** (±2,6 GB tersedia saat layanan host lain jalan) dan dipakai **bergantian dengan proyek lain (`ktodo` di thread lain)**, jadi cakupan dan pemakaian resource dibatasi:

| Pemangkasan | Dampak |
| :--- | :--- |
| Pengembangan memakai 2012–2016 (≈ 210 MB zip); run penuh 2012–2024 hanya di akhir | iterasi cepat dan aman memori |
| Testing minimal: hanya satu tes anti-kebocoran ML (pytest) dan `ruff`; selebihnya pemeriksaan manual dan gate saat pipeline berjalan | tanpa tes DAG, tes UI, atau e2e |
| 2 DAG (`gfw_pipeline`, `gfw_train`), tanpa asset dan tanpa jadwal berkala | lebih sedikit fitur Airflow 3 yang belum dicoba |
| Deploy Coolify manual untuk web dan API, CI/CD ditunda | pipeline tetap lokal |
| Model: baseline, Linear Regression, XGBoost; Random Forest ditunda | lebih ringan di memori dan waktu |

### Batas resource lokal (berbagi host dengan `ktodo`)

Dua mode kerja lokal:
- **Mode ringan (UI/API, default):** nyalakan hanya `postgres`, `backend`, `frontend` (`docker compose up -d postgres backend frontend`), tanpa `airflow`. Total batas kontainer **1,5 CPU / 704 MB RAM**, aman berjalan paralel dengan kerja ringan di `ktodo`.
- **Mode berat (Airflow, PySpark, ML, build image):** **harus bergantian dengan `ktodo`** (jangan bersamaan dengan build/test/workload berat lain). Cek `free -h` dan `docker ps` dulu sebelum menyalakan atau memicu tugas berat, dan hentikan `airflow` (atau seluruh stack dengan `docker compose stop`) saat selesai atau sebelum berpindah ke `ktodo`.

| Komponen | CPU | RAM | Batas tambahan |
| :--- | :--- | :--- | :--- |
| `postgres` | `0.75` | `384m` | `shared_buffers=128MB`, `work_mem=8MB`, `max_connections=60` |
| `backend` | `0.5` | `256m` | tanpa `restart: unless-stopped` |
| `frontend` | `0.25` | `64m` | tanpa `restart: unless-stopped` |
| `airflow` | `2.0` | `2560m` | `PARALLELISM=2`, `MAX_ACTIVE_TASKS_PER_DAG=2`, `PARSING_PROCESSES=1`, pool `heavy=1`, tanpa `restart: unless-stopped` |
| `pipeline` (CLI) | `2.0` | `2g` | dijalankan lewat `docker compose run --rm pipeline` |
| Spark | 2 core | `1g`–`1200m` | `SPARK_LOCAL_CORES=2`, `SPARK_DRIVER_MEMORY=1g`–`1200m`, `SPARK_SHUFFLE_PARTITIONS=16` |
| ML (`train.py`) | 2 thread | ikut batas kontainer | `ML_THREADS=2` (XGBoost, OpenMP, BLAS, MKL, NumExpr, PyArrow) |

## Stack

| Layer | Pilihan | Catatan |
| :--- | :--- | :--- |
| Processing | **PySpark** (mode lokal) + Parquet | sesuai proposal; silver dan tabel fitur tetap Parquet |
| Database hasil | **PostgreSQL** (schema `gold`, `ml`, `ops`) | **lokal di Docker dan salinan produksi di Voyager System**; gold, metrik, prediksi, dan laporan. Diakses pipeline (tulis) dan API (baca-saja) lewat `DATABASE_URL` |
| Orkestrasi | **Airflow 3.x** | DAG memanggil paket `pipeline`; metadata di PostgreSQL kontainer lokal |
| Machine learning | scikit-learn (Linear Regression), XGBoost | dilatih dan dievaluasi di DAG `gfw_train`; hasil dimuat ke schema `ml` |
| API | **FastAPI** berlapis (SQLAlchemy, psycopg) | read-only dengan `dashboard_ro` lokal dan `aquacast_dashboard_ro` di produksi; tanpa Spark dan library ML |
| Dashboard | **TanStack** (Vite, React, Router, Query, Table), Tailwind + shadcn/ui | AquaCast; SPA yang memanggil FastAPI |
| Menjalankan | Docker, `docker-compose` lokal (Airflow, API, frontend, metadata Airflow); hasil di PostgreSQL lokal | branch `dev` / `main` |

## Index plan

| No | Plan | Status | Bergantung pada |
| :--- | :--- | :--- | :--- |
| 001 | [Foundation & ingest](001-foundation-and-ingest.md) | Implemented | - |
| 002 | [Processing pipeline (silver/gold, PySpark)](002-processing-pipeline.md) | Implemented | 001 |
| 006 | [Airflow DAGs (2 DAG: pipeline, train)](006-airflow-dags.md) | Implemented | 001, 002 |
| 007 | [ML: prediksi fishing effort bulan berikutnya](007-ml-forecasting.md) | Implemented | 002, 006 |
| 003 | [Analytics API (FastAPI)](003-analytics-api.md) | Implemented | 002 (prediksi: 007) |
| 004 | [Dashboard TanStack (AquaCast)](004-dashboard-tanstack.md) | Implemented | 003 (Prediksi dan Model: 007) |
| 005 | [CI/CD & Coolify](005-cicd-coolify.md) | Deploy manual aktif, CI/CD ditunda | 003, 004 |

## Rencana lanjutan (008–010)

| Plan | Status | Bergantung pada | Target |
| --- | --- | --- | --- |
| [008 · Refactor UI AquaCast](008-refactor-ui-aquacast.md) | Implemented (build + HTTP 7 rute lulus; audit screenshot browser belum dijalankan) | 003, 004 | Ringkasan manajemen dan tujuh halaman responsif |
| [009 · Kesiapan proyek akhir](009-kesiapan-proyek-akhir.md) | Implemented P0 & P1 (subset 2012–2016; P2 presentasi & run penuh 2012–2024 belum dijalankan) | 001, 002, 006, 007 | Bukti RPS, validitas publikasi, evaluasi dan demo |
| [010 · Impor otomatis](010-impor-otomatis.md) | Implemented (RBAC, auth/CSRF, antrean, UI terverifikasi; E2E Airflow 2017 belum dijalankan) | 008, 009 P0, 001–004, 006–007 | Unggah ZIP, progres Airflow dan pembaruan dashboard otomatis |

## Urutan implementasi

001 → 002 → 006 → 007 → 003 → 004. Deploy manual 005 mengikuti 003 dan 004. Kerangka 003 dan halaman non-prediksi 004 dapat mulai setelah 002; endpoint dan halaman prediksi menyusul setelah 007.

## Pemetaan ke proposal "Aquacast" (Kelompok 7)

| Proposal | Plan |
| :--- | :--- |
| RQ1 / Tujuan 1: pola temporal dan spasial | 002 (tabel seasonality, anomaly, grid), 003, 004 (Tren, Peta) |
| RQ2 / Tujuan 2: prediksi effort bulan berikutnya | 007, 006 (`gfw_train`), 003, 004 (Prediksi) |
| RQ3 / Tujuan 3: perbandingan algoritma (MAE, RMSE, R²; split kronologis) | 007, 004 (Model) |
| Tujuan 4: aplikasi interaktif | 003, 004 |
| Data: GFW v3, fleet-monthly-10, 2012–2024, 2024 provisional | 001 |

## Kesesuaian dengan proposal

| Proposal | Implementasi | Catatan |
| :--- | :--- | :--- |
| Pandas dulu, PySpark jika perlu | **PySpark** langsung, mode lokal | fitur ML tetap memakai pandas pada sampel |
| Antarmuka Streamlit | **TanStack** (React) | berbeda; keputusan pengguna, perlu disampaikan ke kelompok |
| API FastAPI (opsional) | **FastAPI** | sesuai |
| Model: Linear Regression, Random Forest, XGBoost | Linear Regression dan XGBoost (+ baseline) | Random Forest ditunda; dapat ditambah lewat param `models` |
| Tidak ada | Airflow 3 | rekayasa tambahan di luar proposal |

## Keputusan

1. Orkestrasi memakai Airflow 3.x; pemrosesan PySpark mode lokal; API FastAPI dan dashboard TanStack (berbeda dari proposal yang menyebut Streamlit).
2. Cakupan global saja, tanpa filter region.
3. Data diunduh dari Zenodo record 14982712 (fleet monthly) oleh task `ingest` di Airflow. Publik, tanpa kredensial; md5 resmi dipakai untuk verifikasi. Salinan lokal sudah ada di `data/_download/`.
4. **Mode hemat** (lihat di atas): deploy manual Coolify, CI/CD ditunda, testing minimal, 2 DAG, 2012–2016 untuk pengembangan.
5. Dashboard pembaca tanpa login, read-only. Plan 010 mengusulkan akses operator terpisah untuk impor. Pipeline (Airflow, PySpark) berjalan lokal.
6. Pipeline menulis ke PostgreSQL lokal. FastAPI produksi membaca salinan gold, ml dan ops dari database aquacast di Voyager System. Silver, fitur dan artefak model tetap lokal.

## Pertanyaan terbuka

- Patch version Airflow 3.x dan library lain dipin saat implementasi.
- Pembagian tahun train/validation/test dan perlakuan 2024 (plan 007) disepakati kelompok.
- Memori Spark pada 2023–2024 belum diukur; run penuh baru dilakukan di akhir.
- Sinkronisasi otomatis dari pipeline lokal ke database produksi belum diaktifkan.
- Ukuran tabel hasil di PostgreSQL (khususnya `ml.predictions_cell`) dan throughput JDBC belum diukur.

## Status implementasi
| Plan | Status |
| :--- | :--- |
| 001, 002, 006, 007 | diimplementasi, diuji end-to-end lewat Airflow pada 2012–2016 |
| 003 (FastAPI), 004 (TanStack) | diimplementasi, diuji terhadap data nyata 2012–2016 di PostgreSQL lokal |
| 005 | deploy manual, CI/CD ditunda |
| 008, 009 (P0–P1), 010 | diimplementasi, diuji pada subset 2012–2016 lokal (lihat catatan masing-masing plan) |

Menjalankan: salin `.env.example` ke `.env`. Untuk **mode ringan** (UI/API), jalankan `docker compose up -d postgres backend frontend` (dashboard di http://localhost:3000). Untuk **mode berat** (memicu DAG, bergantian dengan `ktodo`), cek `free -h` dan `docker ps` dulu, jalankan `docker compose run --rm pipeline db-init` bila DB baru, lalu nyalakan `docker compose up -d airflow` dan picu DAG dari UI Airflow (http://localhost:8080). Setelah selesai atau saat berganti ke `ktodo`, hentikan dengan `docker compose stop airflow` atau `docker compose stop`.
