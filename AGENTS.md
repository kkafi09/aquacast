# Konvensi proyek

- Plan ada di `plans/`; kode mengikuti plan. Perubahan cakupan: ubah plan dulu.
- Python dengan `uv` dan `ruff`; frontend dengan Bun. Komentar sedikit, huruf kecil, hanya untuk alasan atau batasan.
- Test otomatis hanya anti-kebocoran ML (`pipeline/tests`); selebihnya verifikasi manual.
- Logika data ada di `pipeline/`; DAG di `airflow/dags` hanya mengatur urutan.
- Hasil analitik di PostgreSQL schema `gold`, `ml`, `ops`; skema ada di `pipeline/sql/`. API hanya membaca (`dashboard_ro`).
- `.env` tidak boleh di-commit; contoh ada di `.env.example`.
- Commit: author `kafi`, tanpa atribusi AI.

# Batas resource pengembangan lokal

- Host hanya **6 CPU / 6 GB RAM** dan berbagi giliran dengan **`ktodo`** (thread lain).
- **Mode ringan (UI/API):** nyalakan hanya `postgres`, `backend`, `frontend` (atau `postgres` saja + dev server lokal); jangan menyalakan `airflow` kalau tidak sedang menjalankan DAG. Total batas kontainer ≤ 1,5 CPU / ~704 MB RAM.
- **Mode berat (Airflow, PySpark, ML, Docker build):** wajib gantian dengan `ktodo`; cek `free -h` dan `docker ps` sebelum menjalankan. Jangan jalankan Spark, pelatihan ML, build frontend/backend, atau `docker compose build` secara paralel bersamaan; bangun hanya satu service yang berubah (`docker compose build <service>`).
- Pertahankan batas kontainer & thread di `docker-compose.yml` dan `.env` (`cpus` & `mem_limit` pada semua service, `SPARK_LOCAL_CORES=2`, `SPARK_DRIVER_MEMORY=1g`–`1200m`, `ML_THREADS=2`, pool `heavy=1`); jangan naikkan tanpa mengecek sisa RAM/CPU host.
- Kontainer lokal tidak memakai `restart: unless-stopped`. Hentikan `airflow` (`docker compose stop airflow`) begitu run DAG selesai, dan hentikan seluruh stack lokal (`docker compose stop`) saat selesai sesi atau sebelum berganti ke `ktodo`.
