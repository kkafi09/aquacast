# 004 — Dashboard Streamlit (AquaCast)

**Status:** Pending Review
**Bergantung pada:** 003 (kontrak API); halaman prediksi dan model juga bergantung pada 007

## Konteks & Tujuan
Antarmuka interaktif AquaCast (Tujuan 4 proposal): peta fishing effort, tren temporal, filter lokasi dan periode, prediksi effort bulan berikutnya, dan perbandingan aktual vs prediksi. Memakai **Streamlit**, sesuai proposal Kelompok 7.

Non-goals: autentikasi, penyuntingan data, aplikasi mobile.

Catatan: standar UI kplan untuk React (shadcn/ui, app shell kustom, larangan kontrol native) tidak berlaku untuk Streamlit dan tidak dipakai di plan ini.

## Spesifikasi Teknis

- Direktori `dashboard/` (menggantikan `frontend/`), Python, dikelola `uv`, lint `ruff`.
- Streamlit multipage (`st.navigation`), data diambil dari **FastAPI** lewat `httpx` ke `API_URL` (jaringan internal). Streamlit tidak membaca Parquet langsung, sehingga aturan bisnis dan batas ukuran respons tetap di plan 003.
- Cache: `st.cache_data` dengan TTL pendek; tombol "muat ulang" menghapus cache. Setelah pipeline selesai, backend membersihkan cache-nya sendiri (plan 003).
- Grafik: Plotly. Peta panas: pydeck (`HexagonLayer`/`GridLayer`) atau Plotly density map, dipilih saat implementasi berdasarkan performa pada jumlah sel yang dikembalikan API.
- Tema lewat `.streamlit/config.toml`; font Plus Jakarta Sans bila didukung versi Streamlit yang dipin (diverifikasi saat implementasi, jika tidak, font bawaan).
- Filter global di sidebar: rentang tahun, flag, geartype. Pilihan disimpan di `st.query_params` agar tautan bisa dibagikan.

### Halaman

| Halaman | Isi |
| :--- | :--- |
| **Ringkasan** | strip 6 KPI (`st.metric`: total fishing hours, total hours, jumlah flag aktif, flag teratas, geartype teratas, rasio fishing), banner status pipeline dan versi dataset, tren bulanan, distribusi geartype |
| **Tren** | tren bulanan dan tahunan, pola musiman, penanda anomali antar periode (RQ1) |
| **Peta** | peta panas fishing effort, filter tahun dan geartype, batas bounding box (RQ1) |
| **Negara** | tabel ranking flag dengan sort dan paginasi |
| **Prediksi** | prediksi effort bulan berikutnya (RQ2): grafik aktual vs prediksi per model, peta sel 0,1° (aktual / prediksi / galat), forecast Jan 2025 berlabel provisional |
| **Model** | perbandingan model (RQ3): tabel MAE/RMSE/R² bersama baseline, rincian per tahun dan kelompok sel, importansi fitur, konfigurasi split |
| **Pipeline** | status run terakhir, laporan kualitas data per tahun (profil dan anomali), banner bila ada versi baru dataset |

- Footer dan halaman Model selalu menampilkan batasan: yang ditampilkan adalah apparent fishing effort hasil estimasi model dari sinyal AIS (bukan hasil tangkapan), alat bantu analisis (bukan pendeteksi illegal fishing atau pengukur stok ikan), kapal tanpa AIS tidak tercakup, data 2024 provisional, dan lisensi CC BY-NC 4.0 beserta sitasi dataset.
- Setiap halaman punya state loading (`st.spinner`), kosong, dan galat (pesan ringkas bila API tidak tersedia).

### Deploy
- Image `python:3.12-slim`, `streamlit run`, port 8501, user non-root, `HEALTHCHECK` ke `/_stcore/health`.
- Di belakang Traefik Coolify; WebSocket Streamlit harus diteruskan (diverifikasi saat deploy).
- Env: `API_URL` (alias internal backend).

## Checklist
- [ ] Scaffold `dashboard/` (`uv`, Streamlit, Plotly, pydeck, httpx), tema, `.streamlit/config.toml`
- [ ] Klien API tipis dengan penanganan galat dan cache
- [ ] Halaman Ringkasan dengan 6 KPI
- [ ] Halaman Tren, Peta, Negara, Pipeline
- [ ] Halaman Prediksi dan Model (setelah plan 007 dan endpoint `predictions/*`)
- [ ] Footer batasan dan sitasi dataset
- [ ] Dockerfile dan healthcheck
- [ ] Uji klien API dan fungsi pemformat (pytest); uji halaman dengan `streamlit.testing.v1.AppTest`

## Verifikasi & Acceptance
- `ruff check` dan `pytest` lulus; `AppTest` memuat tiap halaman tanpa exception pada API palsu.
- Mengubah filter memperbarui data dan `st.query_params`; membuka tautan yang sama memulihkan filter.
- Peta dengan jumlah sel terbesar yang diizinkan API dirender dalam waktu yang dapat diterima (diukur dan dicatat di plan ini).
- Batasan dan sitasi tampil di semua halaman.
- Tampilan dicek di lebar desktop dan layar sempit.

## Risiko & Pertanyaan Terbuka
- Streamlit menjalankan ulang skrip pada setiap interaksi; cache dan batas ukuran respons API wajib agar tetap responsif.
- Peta dengan banyak titik berat di sisi browser; API membatasi jumlah sel per bounding box dan menurunkan resolusi bila terlalu besar.
- Dukungan font kustom dan WebSocket di belakang Traefik tergantung versi; diverifikasi saat implementasi.
- Streamlit bersifat satu proses dengan sesi per pengguna; cukup untuk demo dan tugas, bukan untuk beban publik besar.
