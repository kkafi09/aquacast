# 004 — Dashboard Streamlit (AquaCast)

**Status:** Pending Review
**Bergantung pada:** 002 (gold); halaman Prediksi dan Model bergantung pada 007

## Konteks & Tujuan
Antarmuka interaktif AquaCast (Tujuan 4 proposal): peta fishing effort, tren temporal, filter lokasi dan periode, prediksi effort bulan berikutnya, dan perbandingan aktual vs prediksi. Memakai **Streamlit** yang terhubung langsung ke **PostgreSQL** (tanpa FastAPI).

Non-goals: autentikasi, penyuntingan data, deploy publik (ditunda, plan 005).

## Spesifikasi Teknis

- Direktori `dashboard/`, Python, `uv`, lint `ruff`. Dependensi: streamlit, sqlalchemy, psycopg, pandas, plotly, pydeck. **Tanpa** Spark, pyarrow, scikit-learn, atau XGBoost.
- Dua lapisan sederhana:
  - `dashboard/src/dashboard/data/`: fungsi kueri SQL parametris ke schema `gold`, `ml`, dan `ops` (agregasi didorong ke database, batas `LIMIT`, filter bounding box). Tidak ada kode Streamlit di sini.
  - `dashboard/src/dashboard/pages/`: halaman Streamlit yang memanggil fungsi di atas.
- Koneksi memakai peran `dashboard_ro` (hanya `SELECT`) lewat `DATABASE_URL` (`st.connection` atau engine SQLAlchemy dengan pool kecil). Dashboard tidak memerlukan volume `data/`.
- Cache: `st.cache_data` dengan kunci menyertakan baris terbaru `ops.data_version` (kueri murah); ketika DAG menukar schema, cache otomatis tidak terpakai.
- Grafik Plotly. Peta panas pydeck (`GridLayer`/`HexagonLayer`) atau Plotly density map, dipilih saat implementasi berdasarkan performa.
- Tema lewat `.streamlit/config.toml`; font Plus Jakarta Sans bila didukung versi yang dipin.
- Filter global di sidebar: rentang tahun, flag, geartype; disimpan di `st.query_params` agar tautan bisa dibagikan.

### Halaman

| Halaman | Isi |
| :--- | :--- |
| **Ringkasan** | strip 6 KPI (`st.metric`: total fishing hours, total hours, jumlah flag aktif, flag teratas, geartype teratas, rasio fishing), tren bulanan, distribusi geartype, ranking negara (tabel dengan sort) |
| **Tren** | tren bulanan dan tahunan, pola musiman, penanda anomali antar periode (RQ1) |
| **Peta** | peta panas fishing effort, filter tahun dan geartype, batas bounding box (RQ1) |
| **Prediksi** | prediksi effort bulan berikutnya (RQ2): aktual vs prediksi per model, peta sel 0,1° (aktual / prediksi / galat), forecast bulan berikutnya berlabel provisional |
| **Model** | perbandingan model (RQ3): tabel MAE/RMSE/R² bersama baseline, rincian per tahun dan kelompok sel, importansi fitur, konfigurasi split |
| **Pipeline** | laporan kualitas data per tahun (profil dan anomali) dan ringkasan run terakhir dari tabel `ops.*`, tautan ke UI Airflow |

- Footer dan halaman Model selalu menampilkan batasan: yang ditampilkan adalah apparent fishing effort hasil estimasi model dari sinyal AIS (bukan hasil tangkapan), alat bantu analisis (bukan pendeteksi illegal fishing atau pengukur stok ikan), kapal tanpa AIS tidak tercakup, data 2024 provisional, serta lisensi CC BY-NC 4.0 dan sitasi dataset.
- Setiap halaman menangani keadaan loading (`st.spinner`), data kosong (mis. pipeline atau model belum dijalankan, dengan petunjuk perintahnya), dan galat baca.
- Gold dari tahun parsial (mode pengembangan 2012–2016) menampilkan rentang tahun yang tersedia di banner.

### Menjalankan
- `docker-compose` lokal (plan 001): image `python:3.12-slim`, `streamlit run`, port 8501, user non-root, `HEALTHCHECK` ke `/_stcore/health`.

## Checklist
- [ ] Scaffold `dashboard/` (`uv`, Streamlit, SQLAlchemy, psycopg, Plotly, pydeck), tema, `.streamlit/config.toml`
- [ ] Lapisan `data/`: kueri SQL gold, ml, dan ops dengan batas baris dan kunci cache `ops.data_version`
- [ ] Halaman Ringkasan, Tren, Peta, Pipeline
- [ ] Halaman Prediksi dan Model (setelah plan 007)
- [ ] Footer batasan dan sitasi dataset
- [ ] Dockerfile dan service di `docker-compose.yml`

## Verifikasi & Acceptance (manual)
- Setiap halaman dibuka dan tidak menampilkan exception, termasuk saat `data/gold` atau `models` belum ada (pesan petunjuk).
- Mengubah filter memperbarui data dan `st.query_params`; membuka tautan yang sama memulihkan filter.
- Menjalankan ulang DAG `gfw_pipeline` menambah baris di `ops.data_version` dan dashboard menampilkan data baru tanpa restart.
- Peta pada jumlah sel terbesar yang diizinkan dirender dalam waktu yang dapat diterima (diukur dan dicatat di plan ini).
- Batasan dan sitasi tampil di semua halaman.
- `ruff check` lulus.

## Risiko & Pertanyaan Terbuka
- Streamlit menjalankan ulang skrip pada setiap interaksi; kueri harus memakai indeks, `LIMIT`, dan cache.
- Peta dengan banyak titik berat di browser; lapisan data membatasi sel per bounding box dan menurunkan resolusi bila terlalu besar.
- Tanpa API, dashboard terikat pada skema tabel PostgreSQL; perubahan skema harus diikuti di lapisan `data/` dan DDL di `pipeline/sql/`.
- Dukungan font kustom bergantung versi Streamlit; diverifikasi saat implementasi.
- Satu proses dengan sesi per pengguna; cukup untuk demo dan tugas.
