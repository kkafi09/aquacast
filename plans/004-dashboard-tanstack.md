# 004 — Dashboard (TanStack, AquaCast)

**Status:** Implemented (diuji pada data 2012–2016)
**Bergantung pada:** 003 (kontrak OpenAPI); halaman Prediksi dan Model bergantung pada 007

## Konteks & Tujuan
Antarmuka interaktif AquaCast (Tujuan 4 proposal): peta fishing effort, tren temporal, filter lokasi dan periode, prediksi effort bulan berikutnya, dan perbandingan aktual vs prediksi. Dibangun dengan **TanStack** dan memanggil FastAPI (plan 003) yang membaca PostgreSQL.

Non-goals: SSR, autentikasi, penyuntingan data, deploy publik (ditunda, plan 005).

## Spesifikasi Teknis

- Direktori `frontend/`: Vite + React + TypeScript, runtime dan package manager Bun.
- **TanStack Router** (file-based, search params sebagai state filter), **TanStack Query** (fetch dan cache; `staleTime` pendek, refetch saat jendela kembali fokus agar data baru dari pipeline terlihat), **TanStack Table** (tabel ranking).
- Tipe API di-generate dari `openapi.json` (mis. `openapi-typescript`) agar kontrak tidak ditulis ulang manual.
- Tailwind + shadcn/ui, font Plus Jakarta Sans. Tanpa kontrol native: `Select`, `DatePicker`, `AlertDialog`, `Table`, `Progress` dari shadcn.
- Grafik: komponen chart shadcn (Recharts). Peta panas: MapLibre GL dengan layer grid; jumlah sel dibatasi lewat bounding box dari viewport.
- App shell: sidebar collapsible (`w-16` / `w-64`), konten dengan sudut kiri atas membulat, topbar dengan toggle.

### Halaman

| Route | Isi |
| :--- | :--- |
| `/` | Dashboard: hero header + period pills (rentang tahun), banner status pipeline, strip 6 KPI, split 8:4 (tren bulanan vs distribusi geartype), kartu akses modul |
| `/tren` | tren bulanan dan tahunan, pola musiman, dan penanda anomali antar periode (RQ1), filter flag dan geartype |
| `/prediksi` | prediksi effort bulan berikutnya (RQ2): grafik aktual vs prediksi per model, peta sel 0,1° (aktual / prediksi / galat) dengan bounding box, forecast bulan berikutnya berlabel provisional |
| `/model` | perbandingan model (RQ3): tabel MAE/RMSE/R² dengan baseline, rincian per tahun dan kelompok sel, importansi fitur, konfigurasi split |
| `/negara` | tabel ranking flag (TanStack Table) dengan sort dan paginasi |
| `/peta` | peta panas grid 1°, filter tahun dan geartype |
| `/pipeline` | laporan kualitas data per tahun (profil dan anomali) dan ringkasan run terakhir dari `/api/pipeline/report`, tautan ke UI Airflow |

Filter disimpan di URL search params sehingga tautan bisa dibagikan.

Nama aplikasi: **AquaCast** (Aquatic Activity Forecasting). Footer dan halaman `/model` selalu menampilkan batasan: yang ditampilkan adalah apparent fishing effort hasil estimasi model dari sinyal AIS (bukan hasil tangkapan), alat bantu analisis (bukan pendeteksi illegal fishing atau pengukur stok ikan), kapal tanpa AIS tidak tercakup, data 2024 provisional, serta lisensi CC BY-NC 4.0 dan sitasi dataset.

Gold dari tahun parsial (mode pengembangan 2012–2016) menampilkan rentang tahun yang tersedia di banner.

### Menjalankan
- Pengembangan: `bun run dev` dengan proxy `/api` ke backend. Frontend tidak menyentuh database; hanya memanggil API. Lokal: `docker-compose` (multi-stage Bun build → `nginx:alpine`, `try_files` untuk SPA, proxy `/api/` lewat `BACKEND_HOST` dan `BACKEND_PORT`).

## Checklist
- [x] Scaffold `frontend/`, Tailwind, shadcn, font
- [x] AppShell dan routing
- [x] Generator tipe dari OpenAPI
- [x] Halaman dashboard dengan 6 KPI
- [x] Halaman tren, negara, peta, pipeline
- [x] Halaman prediksi dan model (setelah plan 007)
- [x] Loading, empty, dan error state di tiap halaman; footer batasan dan sitasi
- [x] `nginx.conf.template`, Dockerfile, service di `docker-compose.yml`

## Verifikasi & Acceptance (manual)
- `bun run typecheck` dan lint lulus.
- Mengubah filter memperbarui URL dan data; refresh mempertahankan state.
- Tidak ada `<select>`, `<input type="date">`, atau `confirm()` native (dicek dengan grep).
- Setiap halaman dibuka tanpa error, termasuk saat pipeline atau model belum dijalankan (pesan petunjuk).
- Tampilan dicek di lebar mobile dan desktop; peta pada jumlah sel terbesar yang diizinkan diukur dan dicatat.

## Risiko & Pertanyaan Terbuka
- Peta panas butuh tile dasar; gunakan style publik gratis atau tanpa basemap bila ada batasan.
- Keputusan TanStack Start (SSR) ditunda; SPA cukup untuk dashboard read-only.
- Proposal dan slide menyebut Streamlit; penggantian ke TanStack perlu disampaikan ke kelompok.
