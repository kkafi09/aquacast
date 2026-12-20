# Aquacast

Dashboard analitik untuk mengeksplorasi *apparent fishing effort* Global Fishing Watch (GFW), melihat pola temporal dan spasial, serta menampilkan prediksi aktivitas penangkapan ikan.

> *Apparent fishing effort* adalah estimasi durasi aktivitas penangkapan berdasarkan sinyal dan pola pergerakan kapal AIS. Nilai ini bukan jumlah hasil tangkapan, dan dapat tidak mencakup kapal yang tidak memakai AIS atau memiliki sinyal terputus.

Dashboard: [aquacast.kafi.gg](https://aquacast.kafi.gg/)

## Fitur

- Tren aktivitas per bulan dan tahun.
- Peta persebaran *fishing effort* menurut grid geografis.
- Prediksi *fishing hours* dan ringkasan evaluasi model.
- Filter menurut rentang tahun, negara bendera, dan jenis alat tangkap.
- Informasi pipeline dan kualitas data.

## Arsitektur

```text
Global Fishing Watch / Zenodo
             │
             ▼
      Pipeline (Python)
   ingest → silver → gold → ML
             │
             ▼
 PostgreSQL (gold, ml, ops)
             │
             ▼
     FastAPI read-only
             │
             ▼
   React + TanStack dashboard
```

- `pipeline/`: ingest, pemrosesan data, agregasi, rekayasa fitur, pelatihan, evaluasi, dan publikasi hasil.
- `airflow/`: DAG untuk menjalankan pipeline data dan pelatihan model.
- `backend/`: FastAPI untuk membaca hasil analitik dari PostgreSQL.
- `frontend/`: dashboard React dengan Vite dan TanStack Router.
- `docker/`: inisialisasi database.
- `plans/`: rencana dan catatan desain proyek.

## Menjalankan secara lokal

### Prasyarat

- Docker dan Docker Compose.
- Git.

Pipeline Python menggunakan `uv`; frontend dikembangkan dengan Bun. Docker Compose membangun service yang diperlukan.

### Menyalakan aplikasi

1. Clone repository dan masuk ke foldernya.
2. Salin `.env.example` menjadi `.env`.
3. Ganti nilai password dan secret contoh di `.env` sebelum menjalankan aplikasi.
4. Jalankan seluruh service:

   ```bash
   docker compose up --build -d
   ```

5. Buka dashboard di `http://localhost:3000`.

Endpoint backend tersedia di `http://localhost:8000`; dokumentasi interaktif FastAPI ada di `http://localhost:8000/docs`. Airflow tersedia di `http://localhost:8080`.

Port lokal dapat disesuaikan melalui variabel `FRONTEND_PORT`, `BACKEND_PORT`, `AIRFLOW_PORT`, dan `POSTGRES_PORT` di `.env`.

### Menjalankan pipeline lewat Airflow

Setelah service hidup, buka Airflow dan jalankan DAG secara manual:

- `gfw_pipeline` untuk mengambil dan memproses data GFW, membangun tabel analitik, lalu menjalankan pemeriksaan kualitas. DAG menerima daftar tahun, dengan rentang yang didukung 2012–2024.
- `gfw_train` untuk membangun fitur, melatih model, mengevaluasi hasil, memilih model terbaik, dan menerbitkan prediksi. Model yang tersedia dalam konfigurasi DAG adalah `lr` dan `xgb`.

Kedua DAG tidak memiliki jadwal otomatis bawaan. Pengaturan tahun, model, dan parameter split dilakukan melalui konfigurasi saat menjalankan DAG.

Perintah pipeline juga dapat dijalankan sebagai container satu kali, misalnya:

```bash
docker compose run --rm pipeline --help
```

Lihat `pipeline/src/pipeline/cli.py` untuk daftar tahap dan argumen yang tersedia.

## Pengembangan

### Backend

```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

Pastikan `DATABASE_URL` mengarah ke PostgreSQL lokal dan akun yang dipakai memiliki akses baca ke schema analitik.

### Frontend

```bash
cd frontend
bun install
bun run dev
```

Frontend memakai proxy API Vite. Sesuaikan `VITE_PROXY_TARGET` jika backend berjalan pada alamat selain nilai contoh di `frontend/.env.example`.

Perintah pemeriksaan frontend yang tersedia: `bun run lint`, `bun run typecheck`, dan `bun run build`.

## Data dan interpretasi

Data merepresentasikan estimasi *fishing hours* berbasis AIS dan model GFW. Cakupan AIS tidak lengkap; data terbaru dapat bersifat provisional. Hasil analisis dan prediksi sebaiknya ditafsirkan sebagai estimasi aktivitas, bukan pengukuran langsung jumlah ikan yang ditangkap.

Jangan commit file `.env`, credential, atau data mentah. Contoh konfigurasi ada di `.env.example`.

## Referensi

- [Global Fishing Watch – Public Fishing Effort dataset](https://globalfishingwatch.org/data-download/datasets/public-fishing-effort)
- Kroodsma, D. A., et al. (2018). “Tracking the global footprint of fisheries.” *Science*, 359(6378), 904–908. [doi:10.1126/science.aao5646](https://doi.org/10.1126/science.aao5646)
- [Dokumentasi FastAPI](https://fastapi.tiangolo.com/)
- [Dokumentasi TanStack Router](https://tanstack.com/router/latest)
