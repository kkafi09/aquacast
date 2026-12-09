# 003 — Analytics API (FastAPI)

**Status:** Dibatalkan (mode hemat)

## Alasan
FastAPI dibuang atas keputusan pengguna. Proposal Aquacast juga menyebut API hanya opsional. Dashboard Streamlit membaca Parquet gold, laporan, dan prediksi langsung dengan `pyarrow` (lihat [plan 004](004-dashboard-streamlit.md)).

## Dampak
- Satu kontainer, arsitektur berlapis backend, klien REST Airflow, token admin, endpoint `/internal/*`, dan cache server ikut hilang.
- Pipeline dipicu dari UI atau CLI Airflow, bukan dari API.
- Invalidasi cache dashboard memakai penanda versi data (`gold/_VERSION` dan `models/current/config.json`), bukan endpoint pembersih cache.
- Batas ukuran data untuk peta dan prediksi dipindahkan ke lapisan data di dashboard.

## Bila diaktifkan kembali
Aturan bisnis dan pembacaan data yang kini ada di `dashboard/src/dashboard/data/` dapat dipindahkan ke layanan FastAPI berlapis (router → service → repository) tanpa mengubah format Parquet. Draf endpoint lama ada di riwayat git (`git log -- plans/003-analytics-api.md`).
