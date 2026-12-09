# 003 — Analytics API (FastAPI, Layered)

**Status:** Implemented (diuji pada data 2012–2016)
**Bergantung pada:** 002 (schema `gold`, `ops`); endpoint prediksi bergantung pada 007 (schema `ml`)

## Konteks & Tujuan
REST API read-only di atas **PostgreSQL** untuk dashboard TanStack (plan 004). API tidak membaca Parquet dan tidak memuat Spark atau library ML; semua hasil sudah dihitung di muka oleh DAG (plan 006) dan disimpan di schema `gold`, `ml`, dan `ops`.

Non-goals: autentikasi pengguna, penulisan data, pemicu pipeline dari API (DAG dipicu lewat UI atau CLI Airflow).

## Arsitektur Berlapis (adaptasi Python)

| Layer kplan | Implementasi FastAPI |
| :--- | :--- |
| Presentation | `*_router.py`: parsing query, validasi Pydantic, status code. Tanpa SQL. |
| Service | `*_service.py`: aturan bisnis, validasi rentang tahun, batas sel peta, pemilihan tabel. Tanpa objek HTTP. |
| Repository | `*_repository.py`: SQL parametris (SQLAlchemy Core + psycopg) ke PostgreSQL. |
| Domain & shared | `schemas.py` (Pydantic), `errors.py` (`NotFoundError`, `ValidationError`), `shared/db.py` (engine, pool kecil) |

```text
backend/app/modules/
├── overview/      # KPI ringkasan
├── trends/        # deret waktu, musiman, anomali
├── flags/         # ranking dan perbandingan negara
├── gears/         # distribusi geartype
├── map/           # sel grid untuk peta panas
├── predictions/   # model, seri, peta, forecast, importansi
├── pipeline/      # laporan kualitas dan ringkasan run (ops.*)
└── meta/          # daftar flag, geartype, rentang tahun
```

Koneksi ke **PostgreSQL online** memakai peran `dashboard_ro` (hanya `SELECT`) lewat `DATABASE_URL` (TLS, dari env; tidak pernah di-commit). Pool kecil dengan `pool_pre_ping` dan timeout karena koneksi lewat internet dan batas koneksi penyedia.

## Endpoint (v1)

| Method | Path | Fungsi |
| :--- | :--- | :--- |
| GET | `/health` | liveness (termasuk ping database) |
| GET | `/api/meta` | opsi filter dan rentang data |
| GET | `/api/overview` | 6 KPI: total fishing hours, total hours, jumlah flag aktif, flag teratas, geartype teratas, rasio fishing (tanpa "kapal aktif" karena kapal unik tidak bisa dihitung dari dataset ini) |
| GET | `/api/trends/monthly` | deret waktu bulanan |
| GET | `/api/trends/yearly` | agregat tahunan |
| GET | `/api/trends/seasonality` | profil musiman bulan-dalam-tahun |
| GET | `/api/trends/anomalies` | bulan dengan z-score tinggi terhadap baseline musiman |
| GET | `/api/flags/ranking` | top N negara |
| GET | `/api/gears/distribution` | porsi per geartype |
| GET | `/api/map/grid` | sel 1° (tahun, geartype, flag opsional) |
| GET | `/api/predictions/models` | daftar model, metrik MAE/RMSE/R² (per tahun, per kelompok sel), baseline, model terpilih, konfigurasi split |
| GET | `/api/predictions/series` | aktual vs prediksi agregat per bulan (semua model; 2024 berlabel provisional) |
| GET | `/api/predictions/map` | sel 0,1° pada bulan tertentu: aktual, prediksi, galat (dengan `bbox` dan batas jumlah sel) |
| GET | `/api/predictions/forecast` | prediksi bulan berikutnya (Jan 2025) per sel, berlabel provisional |
| GET | `/api/predictions/importance` | importansi fitur |
| GET | `/api/pipeline/report` | laporan kualitas data dan ringkasan run terakhir dari `ops.quality_report` dan `ops.run_summary` |

Filter bersama: `year_from`, `year_to`, `flag`, `geartype`. Endpoint `predictions/*` menerima `model`, `month`, dan `bbox`.

- Kontrak dibekukan lewat OpenAPI; frontend men-generate tipe dari `/openapi.json`.
- Agregasi didorong ke SQL dengan indeks dan `LIMIT`; endpoint peta membatasi jumlah sel dan menurunkan resolusi bila bounding box terlalu besar.
- Cache respons in-memory per `ops.data_version`: tiap request (atau TTL pendek) membaca baris terbaru `ops.data_version`, dan cache dibuang bila berubah. Tidak ada endpoint pembersih cache atau token admin.
- Error seragam: `{ "error": { "code", "message" } }`.

## Checklist
- [x] Scaffold `backend/` (`uv`, FastAPI, SQLAlchemy, psycopg, pydantic-settings, `ruff`)
- [x] `shared/db.py` engine read-only dan pembaca `ops.data_version`
- [x] Modul `meta`, `overview`, `trends`, `flags`, `gears`, `map`, `pipeline`
- [x] Modul `predictions` (setelah plan 007)
- [x] Handler error dan CORS (origin dari env)
- [x] Ekspor `openapi.json`
- [x] Dockerfile dan service di `docker-compose.yml` (service sudah ada; Dockerfile di `backend/Dockerfile`)

## Verifikasi & Acceptance (manual)
- Semua endpoint 200 pada gold hasil data nyata (2012–2016), dan respons kosong yang jelas bila tabel belum terisi.
- Parameter tidak valid menghasilkan 422 dengan format error seragam.
- `/api/map/grid` untuk satu tahun diukur dan dicatat; target awal < 500 ms (asumsi).
- Tidak ada SQL di layer router; `ruff check` lulus.
- Menjalankan ulang DAG menaikkan `ops.data_version` dan respons berubah tanpa restart API.

## Risiko & Pertanyaan Terbuka
- Ukuran respons peta bisa besar; perlu batas sel dan bounding box dari klien.
- Latensi mencakup round-trip ke database online; query harus sedikit dan teragregasi. API dan frontend untuk sekarang berjalan lokal (compose) dan menyambung ke database online; lokasi hosting API ditentukan kemudian (plan 005).
- Latensi bergantung pada indeks dan ukuran tabel di PostgreSQL yang belum diukur.
- Skema PostgreSQL menjadi kontrak bersama pipeline dan API; perubahan skema harus mengubah DDL di `pipeline/sql/` dan repository.

## Catatan Implementasi
- `/api/map/grid` tidak menerima `flag`: `gold.effort_grid` tidak punya kolom flag.
- Parameter `bbox` berformat `min_lon,min_lat,max_lon,max_lat`; bila jumlah sel melebihi `max_cells` (default 5000, maks 20000) sel digabung ke blok lebih kasar di SQL dan `resolution_deg` naik.
- Label provisional: `split` extra/forecast atau tahun >= 2024 (`modules/predictions/constants.py`).
- Data dev sintetis: `backend/scripts/seed_dev.py`; kontrak: `backend/openapi.json` (`scripts/export_openapi.py`).
