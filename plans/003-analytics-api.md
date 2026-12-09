# 003 — Analytics API (FastAPI, Layered)

**Status:** Pending Review
**Bergantung pada:** 002

## Konteks & Tujuan
Menyajikan tabel gold lewat REST API read-only untuk dashboard, dengan arsitektur berlapis kplan versi Python.

Non-goals: autentikasi pengguna, penulisan data.

## Arsitektur Berlapis (adaptasi Python)

| Layer kplan | Implementasi FastAPI |
| :--- | :--- |
| Presentation | `*_router.py`: parsing query, validasi Pydantic, status code. Tanpa akses Parquet. |
| Service | `*_service.py`: aturan bisnis, validasi rentang tahun, pemilihan tabel. Tanpa objek HTTP. |
| Repository | `*_repository.py`: membaca Parquet gold dengan `pyarrow.dataset` (filter partisi dan pemilihan kolom), tanpa Spark di backend. |
| Domain & shared | `schemas.py` (Pydantic), `errors.py` (`NotFoundError`, `ValidationError`), `shared/parquet.py` |

```text
backend/app/modules/
├── overview/      # KPI ringkasan
├── trends/        # deret waktu bulanan dan tahunan
├── flags/         # ranking dan perbandingan negara
├── gears/         # distribusi geartype
├── map/           # sel grid untuk peta panas
└── meta/          # daftar flag, geartype, rentang tahun
```

## Endpoint (v1)

| Method | Path | Fungsi |
| :--- | :--- | :--- |
| GET | `/health` | liveness |
| GET | `/api/meta` | opsi filter dan rentang data |
| GET | `/api/overview` | 6 KPI: total fishing hours, total hours, jumlah flag aktif, flag teratas, geartype teratas, rasio fishing (tanpa "kapal aktif" karena kapal unik tidak bisa dihitung dari dataset ini) |
| GET | `/api/trends/monthly` | deret waktu |
| GET | `/api/trends/yearly` | agregat tahunan |
| GET | `/api/flags/ranking` | top N negara |
| GET | `/api/gears/distribution` | porsi per geartype |
| GET | `/api/map/grid` | sel 1° (tahun, geartype, flag opsional) |
| GET | `/api/trends/seasonality` | profil musiman bulan-dalam-tahun |
| GET | `/api/trends/anomalies` | bulan dengan z-score tinggi terhadap baseline musiman |
| GET | `/api/predictions/models` | daftar model, metrik MAE/RMSE/R² (per tahun, per kelompok sel), baseline, model terpilih, konfigurasi split |
| GET | `/api/predictions/series` | aktual vs prediksi agregat per bulan (semua model, 2023 dan 2024 berlabel provisional) |
| GET | `/api/predictions/map` | sel 0,1° pada bulan tertentu: aktual, prediksi, galat (dengan batas bounding box dan jumlah sel) |
| GET | `/api/predictions/forecast` | prediksi bulan berikutnya (Jan 2025) per sel, berlabel provisional |
| GET | `/api/predictions/importance` | importansi fitur |

Filter bersama: `year_from`, `year_to`, `flag`, `geartype`. Endpoint `predictions/*` menerima `model`, `month`, dan `bbox` (batas peta) serta membaca `data/models/current/predictions.parquet`; backend tidak memuat library ML.

- Kontrak dibekukan lewat OpenAPI (`/openapi.json`); dashboard Streamlit (plan 004) memanggilnya lewat klien `httpx`.
- Cache respons in-memory (TTL) karena data berubah hanya saat pipeline jalan; cache dibersihkan lewat endpoint internal `POST /internal/cache/clear` (token admin) yang dipanggil task terakhir DAG Airflow.
- Router `pipeline` hanya klien tipis ke Airflow REST API (lihat plan 006); client-nya berada di layer repository. Ia juga menyajikan `GET /api/pipeline/report` yang membaca `data/_reports/quality.json` dan `release.json` (read-only, terbuka) untuk halaman `/pipeline`.
- Error seragam: `{ "error": { "code", "message" } }`.

## Checklist
- [ ] `shared/parquet.py`: pembaca dataset pyarrow read-only dengan batas jumlah baris
- [ ] Modul `meta`, `overview`, `trends`, `flags`, `gears`, `map`
- [ ] Handler error dan CORS (origin dari env)
- [ ] Uji unit service (repository di-mock) dan uji integrasi (Parquet fixture)
- [ ] Ekspor `openapi.json` ke artefak build

## Verifikasi & Acceptance
- Semua endpoint 200 pada fixture dan pada gold hasil data nyata.
- Parameter tidak valid menghasilkan 422 dengan format error seragam.
- `/api/map/grid` untuk satu tahun merespons dalam target < 500 ms (diukur dan dicatat).
- Tidak ada impor `pyarrow` di layer router, dan backend tidak mengimpor `pyspark` sama sekali.

## Risiko & Pertanyaan Terbuka
- Ukuran respons peta bisa besar; perlu batas sel atau bounding box dari klien.
- Target latensi baru asumsi; angka final bergantung pada ukuran gold.
