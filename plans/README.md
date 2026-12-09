# Plans: Mancing (GFW Fleet Monthly Analytics)

Status keseluruhan: **Pending Approval**. Belum ada kode yang dibuat.

Dataset: Global Fishing Watch "Global AIS-based Apparent Fishing Effort Dataset" v3.0, `fleet-monthly-10-v3` (sel 0,1°), 13 zip (2012–2024), ~1,1 GB terkompresi. Sumber: [Zenodo 14982712](https://zenodo.org/records/14982712). Lisensi CC BY-NC 4.0; sitasi wajib: Global Fishing Watch. 2025. Global AIS-based Apparent Fishing Effort Dataset, Version 3.0. https://doi.org/10.5281/zenodo.14982712. Data 2024 berstatus provisional.
Skema: `date, year, month, cell_ll_lat, cell_ll_lon, flag, geartype, hours, fishing_hours, mmsi_present`.

## Stack (override dari default kplan)

| Layer | Pilihan | Catatan |
| :--- | :--- | :--- |
| Processing & API | **FastAPI** (Python) | menggantikan Bun + Elysia |
| Analytics engine | DuckDB + Parquet | data read-heavy, tidak butuh database server untuk data analitik |
| Machine learning | scikit-learn (Linear Regression, Random Forest), XGBoost | dilatih dan dievaluasi di DAG Airflow; prediksi disimpan sebagai Parquet dan dibaca API |
| Orkestrasi | **Airflow 3.x** | DAG memanggil modul `app.pipeline`; metadata Airflow memakai Postgres |
| Dashboard | **TanStack** (Router + Query + Table) | Vite SPA, bukan SSR |
| UI | Tailwind + shadcn/ui + Plus Jakarta Sans | sesuai standar kplan |
| Infra | Docker, GitHub Actions, Coolify | FE dan BE sebagai service terpisah, branch `dev` / `main` |

## Index plan

| No | Plan | Status | Bergantung pada |
| :--- | :--- | :--- | :--- |
| 001 | [Foundation & ingest](001-foundation-and-ingest.md) | Pending Review | - |
| 002 | [Processing pipeline (silver/gold)](002-processing-pipeline.md) | Pending Review | 001 |
| 006 | [Airflow DAGs (4 DAG: ingest_silver, gold, train, release_check)](006-airflow-dags.md) | Pending Review | 001, 002 |
| 007 | [ML: prediksi fishing effort bulan berikutnya](007-ml-forecasting.md) | Pending Review | 002, 006 |
| 003 | [Analytics API (FastAPI layered)](003-analytics-api.md) | Pending Review | 002 (pemicu DAG: 006, prediksi: 007) |
| 004 | [Dashboard TanStack](004-dashboard-tanstack.md) | Pending Review | 003 |
| 005 | [CI/CD & Coolify](005-cicd-coolify.md) | Pending Review | 003, 004 |

## Urutan implementasi

001 → 002 → 006 → 007 → 003 → (004 paralel dengan 005 setelah kontrak API 003 stabil). Nomor 006 ditambahkan belakangan dan tidak diubah agar penomoran plan lain tetap.

## Pemetaan ke proposal "Aquacast" (Kelompok 7)

| Proposal | Plan |
| :--- | :--- |
| RQ1 / Tujuan 1: pola temporal dan spasial | 002 (tabel seasonality, anomaly, grid), 003 dan 004 (`/tren`, `/peta`) |
| RQ2 / Tujuan 2: prediksi effort bulan berikutnya | 007, 006 (DAG `gfw_train`), 003 dan 004 (`/prediksi`) |
| RQ3 / Tujuan 3: perbandingan algoritma (LR, RF, XGBoost; MAE, RMSE, R²; split kronologis) | 007, 004 (`/model`) |
| Tujuan 4: aplikasi interaktif | 003, 004, 005 |
| Data: GFW v3, fleet-monthly-10, 2012–2024, 2024 provisional | 001 |

## Perbedaan dari proposal (keputusan pengguna)

| Proposal | Implementasi | Catatan |
| :--- | :--- | :--- |
| Pandas dulu, PySpark jika perlu | **DuckDB** + Parquet | pola raw → silver → gold dan partisi sama dengan Spark, sehingga mesin bisa diganti bila diminta |
| Antarmuka Streamlit, FastAPI opsional | **TanStack** (SPA) + FastAPI | slide presentasi perlu disesuaikan |
| Tidak ada | Airflow 3, Coolify, CI/CD | rekayasa tambahan di luar proposal |

## Keputusan

1. Orkestrasi memakai Airflow 3.x. Spark/Hadoop tidak dipakai.
2. Cakupan global saja, tanpa filter region.
3. Data diunduh dari Zenodo record 14982712 (fleet monthly 2012–2024) oleh task `ingest` di Airflow, di server. Publik, tanpa kredensial; md5 resmi dipakai untuk verifikasi.
4. Deploy memakai Coolify (plan 005 berlaku penuh).
5. Dashboard tanpa login, read-only publik. Endpoint pemicu pipeline dan cache (`/api/pipeline/*`, `/internal/*`) tetap dilindungi token admin dan UI Airflow tidak dibuka publik.

## Pertanyaan terbuka

- Patch version Airflow 3.x dan versi library lain dipin saat implementasi.
- Spesifikasi server Coolify (RAM, disk) belum diketahui: Airflow butuh ~2 GB atau lebih dan disk ≥ 15 GB.
