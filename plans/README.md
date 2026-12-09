# Plans: Mancing (AquaCast, GFW Fleet Monthly)

Status keseluruhan: **Pending Approval, mode hemat**. Belum ada kode aplikasi.

Dataset: Global Fishing Watch "Global AIS-based Apparent Fishing Effort Dataset" v3.0, `fleet-monthly-10-v3` (sel 0,1°), 13 zip (2012–2024), ~1,1 GB terkompresi. Sumber: [Zenodo 14982712](https://zenodo.org/records/14982712). Lisensi CC BY-NC 4.0; sitasi wajib: Global Fishing Watch. 2025. Global AIS-based Apparent Fishing Effort Dataset, Version 3.0. https://doi.org/10.5281/zenodo.14982712. Data 2024 berstatus provisional.
Skema: `date, year, month, cell_ll_lat, cell_ll_lon, flag, geartype, hours, fishing_hours, mmsi_present`.

## Mode hemat

Server pengembangan hanya ~6 GB RAM (±3 GB tersedia), jadi cakupan dipangkas:

| Pemangkasan | Dampak |
| :--- | :--- |
| Pengembangan memakai 2012–2016 (≈ 210 MB zip); run penuh 2012–2024 hanya di akhir | iterasi cepat dan aman memori |
| Testing minimal: hanya satu tes anti-kebocoran ML (pytest) dan `ruff`; selebihnya pemeriksaan manual dan gate saat pipeline berjalan | tanpa tes DAG, tes UI, atau e2e |
| 2 DAG (`gfw_pipeline`, `gfw_train`), tanpa asset dan tanpa jadwal berkala | lebih sedikit fitur Airflow 3 yang belum dicoba |
| Tanpa FastAPI; dashboard terhubung langsung ke PostgreSQL | satu kontainer dan satu lapisan lebih sedikit |
| Coolify dan CI/CD ditunda; demo lewat `docker-compose` lokal | tidak butuh server |
| Model: baseline, Linear Regression, XGBoost; Random Forest ditunda | lebih ringan di memori dan waktu |

## Stack

| Layer | Pilihan | Catatan |
| :--- | :--- | :--- |
| Processing | **PySpark** (mode lokal) + Parquet | sesuai proposal; silver dan tabel fitur tetap Parquet |
| Database hasil | **PostgreSQL** (schema `gold`, `ml`, `ops`) | gold, metrik, prediksi, dan laporan; satu instance juga melayani metadata Airflow |
| Orkestrasi | **Airflow 3.x** | DAG memanggil paket `pipeline`; metadata di PostgreSQL |
| Machine learning | scikit-learn (Linear Regression), XGBoost | dilatih dan dievaluasi di DAG `gfw_train`; hasil dimuat ke schema `ml` |
| Dashboard | **Streamlit** (AquaCast), Plotly, pydeck, SQLAlchemy | sesuai proposal; membaca PostgreSQL dengan peran baca-saja |
| Menjalankan | Docker, `docker-compose` lokal | branch `dev` / `main` |

## Index plan

| No | Plan | Status | Bergantung pada |
| :--- | :--- | :--- | :--- |
| 001 | [Foundation & ingest](001-foundation-and-ingest.md) | Pending Review | - |
| 002 | [Processing pipeline (silver/gold, PySpark)](002-processing-pipeline.md) | Pending Review | 001 |
| 006 | [Airflow DAGs (2 DAG: pipeline, train)](006-airflow-dags.md) | Pending Review | 001, 002 |
| 007 | [ML: prediksi fishing effort bulan berikutnya](007-ml-forecasting.md) | Pending Review | 002, 006 |
| 004 | [Dashboard Streamlit (AquaCast)](004-dashboard-streamlit.md) | Pending Review | 002 (Prediksi dan Model: 007) |
| 003 | [Analytics API (FastAPI)](003-analytics-api.md) | **Dibatalkan** | - |
| 005 | [CI/CD & Coolify](005-cicd-coolify.md) | **Ditunda** | - |

## Urutan implementasi

001 → 002 → 006 → 007 → 004. Nomor 003 dan 005 dipertahankan agar penomoran tidak berubah.

## Pemetaan ke proposal "Aquacast" (Kelompok 7)

| Proposal | Plan |
| :--- | :--- |
| RQ1 / Tujuan 1: pola temporal dan spasial | 002 (tabel seasonality, anomaly, grid), 004 (Tren, Peta) |
| RQ2 / Tujuan 2: prediksi effort bulan berikutnya | 007, 006 (`gfw_train`), 004 (Prediksi) |
| RQ3 / Tujuan 3: perbandingan algoritma (MAE, RMSE, R²; split kronologis) | 007, 004 (Model) |
| Tujuan 4: aplikasi interaktif | 004 |
| Data: GFW v3, fleet-monthly-10, 2012–2024, 2024 provisional | 001 |

## Kesesuaian dengan proposal

| Proposal | Implementasi | Catatan |
| :--- | :--- | :--- |
| Pandas dulu, PySpark jika perlu | **PySpark** langsung, mode lokal | fitur ML tetap memakai pandas pada sampel |
| Antarmuka Streamlit | **Streamlit** | sesuai |
| API FastAPI (opsional) | **tidak dipakai** | keputusan pengguna |
| Model: Linear Regression, Random Forest, XGBoost | Linear Regression dan XGBoost (+ baseline) | Random Forest ditunda; dapat ditambah lewat param `models` |
| Tidak ada | Airflow 3 | rekayasa tambahan di luar proposal |

## Keputusan

1. Orkestrasi memakai Airflow 3.x; pemrosesan PySpark mode lokal; dashboard Streamlit, mengikuti proposal Kelompok 7.
2. Cakupan global saja, tanpa filter region.
3. Data diunduh dari Zenodo record 14982712 (fleet monthly) oleh task `ingest` di Airflow. Publik, tanpa kredensial; md5 resmi dipakai untuk verifikasi. Salinan lokal sudah ada di `data/_download/`.
4. **Mode hemat** (lihat di atas): FastAPI dibuang, Coolify dan CI/CD ditunda, testing minimal, 2 DAG, 2012–2016 untuk pengembangan.
5. Dashboard tanpa login, read-only.
6. **Hasil untuk dashboard disimpan di PostgreSQL** dan Streamlit terhubung langsung ke sana. Silver, tabel fitur, dan artefak model tetap berkas (Parquet dan joblib).

## Pertanyaan terbuka

- Patch version Airflow 3.x dan library lain dipin saat implementasi.
- Pembagian tahun train/validation/test dan perlakuan 2024 (plan 007) disepakati kelompok.
- Memori Spark pada 2023–2024 belum diukur; run penuh baru dilakukan di akhir.
- Ukuran tabel hasil di PostgreSQL (khususnya `ml.predictions_cell`) dan throughput JDBC belum diukur.
