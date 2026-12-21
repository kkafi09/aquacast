# 005 — CI/CD & Coolify

**Status** · Deploy manual disetujui 20 Desember 2026. CI/CD tetap ditunda.

## Cakupan aktif

- Project Kuliah ITS, environment production di voyager-console.kafi.gg. FastAPI di https://api-aquacast.kafi.gg dan TanStack di https://aquacast.kafi.gg.
- Gunakan kontainer terpisah dan HTTPS. Database aquacast di PostgreSQL Voyager System, diakses API lewat jaringan internal Coolify. Salin hasil gold, ml dan ops dari Docker lokal tanpa metadata Airflow, akun lokal atau data mentah. FastAPI menggunakan peran baca-saja aquacast_dashboard_ro.
- Airflow dan PySpark tetap lokal. Impor otomatis plan 010 belum termasuk. Periksa health, periode, ringkasan, prediksi dan akses frontend ke API setelah deploy.

## Pengemasan manual

Repositori GitHub privat `kkafi09/aquacast` menjadi sumber build frontend produksi (`dev`), sedangkan backend masih memakai `docker/coolify_dockerfile.py backend` untuk menghasilkan Dockerfile mandiri dari `HEAD` tanpa `.env` dan tanpa mengunggah image ke registry publik. `aquacast-frontend` dibangun langsung oleh Coolify melalui SSH deploy key baca-saja menggunakan `frontend/Dockerfile.prod` dan `frontend/nginx.prod.conf`. Periksa tipe frontend secara lokal sebelum build. Nginx produksi meneruskan `/api` dan `/health` ke `api-aquacast.kafi.gg` lewat HTTPS dengan pemeriksaan sertifikat dan resolusi DNS saat permintaan masuk, serta menonaktifkan `/imports/` (`return 404;`). Ini memungkinkan frontend menyala saat backend sedang diganti. Konfigurasi Docker Compose lokal tetap terpisah.

## Hasil deploy manual 20 Desember 2026

- Sumber aplikasi dari commit c924be1. Coolify melaporkan aquacast-frontend dan aquacast-backend sehat. Kedua domain lulus verifikasi HTTPS. Pengujian HTTP mencakup tujuh rute, aset JS/CSS, worker MapLibre, health, API peta dan prediksi.
- Respons overview, meta, models dan pipeline/report cocok dengan lokal. Dataset 2012–2016, model tr2. Database produksi berisi 327.371 baris effort_grid dan 260.000 predictions_cell. Pemeriksaan hak tulis akun dashboard menemukan nol tabel yang dapat diubah di gold, ml dan ops.
- Untuk pembaruan kode, dari root jalankan python3 docker/coolify_dockerfile.py backend atau frontend. Gunakan keluaran sebagai Dockerfile aplikasi terkait di Coolify. Generator hanya mengambil berkas aplikasi yang sudah di-commit. Jalankan bun run typecheck di frontend terlebih dahulu. Salinan data dan pembaruan aplikasi dikelola terpisah.
- Catatan pasca-implementasi 008 & 010 (21 Desember 2026): `production_proxy()` di `docker/coolify_dockerfile.py` menonaktifkan jalur `/imports/` (`return 404;`) agar deploy produksi tetap baca-saja dan hanya memiliki satu `resolver`. Namun ukuran inline `coolify_dockerfile.py frontend` setelah penambahan UI 008 + 010 diperkirakan ~148 KB base64 (terbesar `bun.lock` 39,6 KB LZMA), melewati batas inline 129 KB; `aquacast-frontend` dialihkan ke build Git langsung dari `kkafi09/aquacast` (branch `dev`) lewat SSH deploy key baca-saja menggunakan `frontend/Dockerfile.prod` dan `frontend/nginx.prod.conf`. `backend` tetap di bawah batas inline.

## Hasil deploy 21 Desember 2026

- Sumber aplikasi dari commit `51f12bd` (kode aplikasi `085d21a`, ditambah `frontend/Dockerfile.prod` dan `frontend/nginx.prod.conf`).
- `aquacast-backend` (UUID `ohvhxmpq8fsaxgg9zymwcx44`, `https://api-aquacast.kafi.gg`): tetap memakai Dockerfile inline dari `docker/coolify_dockerfile.py backend` (82.135 byte mentah, 109.516 byte base64). Deployment `tac1voxgalzotf0gekfgk8vg` selesai dan berstatus `running:healthy`.
- `aquacast-frontend` (UUID `1ldxxp8lqs50xm9tdghh0m4m`, `https://aquacast.kafi.gg`): dialihkan secara blue/green dari aplikasi inline lama (`cbwa2p3r7yhnpdo8z7hrgssm`, sudah dihentikan dan dihapus) ke build Git langsung dari `git@github.com:kkafi09/aquacast.git` branch `dev` (`base_directory: /frontend`, `dockerfile_location: /Dockerfile.prod`) memakai deploy key GitHub baca-saja (`aquacast-github-ro`, UUID `psbnoy5moyadotlmy8wziorj`). Build awal `4zjob5s6mef9arf1azl1nf8c` dan cutover `o8twanpvqsxysfumlnuuxfcy` selesai dan berstatus `running:healthy`.
- Verifikasi HTTPS `https://api-aquacast.kafi.gg`: `/health` (`200`, `{"status":"ok","database":"up"}`), `/api/meta` (`200`, `data_version: 5`, `gold_version: 4`, `ml_version: 5`, `available_years: 2012–2016`), `/api/overview?year=2016` (`200`), `/api/pipeline/report` (`200`), `/api/pipeline/status` (`200`, `state: idle`, `gold_run_id: t1`, `ml_run_id: tr2`), `/api/predictions/models` (`200`), `/api/predictions/importance` (`200`, 14 fitur unik metode `gain`). Query kompatibilitas `ops_schema_caps()` berjalan tanpa migrasi DB produksi.
- Verifikasi HTTPS `https://aquacast.kafi.gg`: tujuh rute SPA (`/`, `/tren`, `/peta`, `/negara`, `/prediksi`, `/model`, `/pipeline`) HTTP `200`, aset `/assets/index-DRMCMiLN.css` dan `/assets/index-gQ5zupdd.js` HTTP `200`, worker `/maplibre/maplibre-gl-worker.mjs` dan `/maplibre/maplibre-gl-shared.mjs` HTTP `200` (`text/javascript`), proxy `/health`, `/api/meta`, `/api/pipeline/status`, `/api/predictions/importance` HTTP `200`, serta `/imports/health` dan `/imports/auth/me` HTTP `404`.

## Usulan CI/CD lanjutan yang ditunda

**Bergantung pada:** 003, 004

## Konteks & Tujuan
Pipeline GitHub Actions dua branch dan deploy ke Coolify dengan FE dan BE sebagai service terpisah.

Non-goals: provisioning server, monitoring lanjutan.

## Spesifikasi Teknis

| Branch | Environment | Tag image | Webhook |
| :--- | :--- | :--- | :--- |
| `dev` | development | `:dev`, `:dev-${sha}` | `COOLIFY_DEV_BE_WEBHOOK_URL`, `COOLIFY_DEV_FE_WEBHOOK_URL` |
| `main` | production | `:latest`, `:prod-${sha}` | `COOLIFY_PROD_BE_WEBHOOK_URL`, `COOLIFY_PROD_FE_WEBHOOK_URL` |

Workflow `.github/workflows/deploy.yml`:
1. **test**: backend (`uv sync --frozen`, `ruff check`, `pytest`) dan dashboard (`uv sync --frozen`, `ruff check`, `pytest`), paralel.
2. **build-and-push**: Buildx dengan cache `gha`, image `<user>/mancing-backend` dan `<user>/mancing-dashboard`.
3. **deploy**: panggil webhook backend dulu, lalu dashboard, dengan pengecekan HTTP code.
4. **smoke test**: polling healthcheck FE dan `/health` BE.
- `concurrency` dengan `cancel-in-progress`.

Backend Dockerfile: `python:3.12-slim`, `uv`, user non-root, `HEALTHCHECK` ke `/health`, `uvicorn` entrypoint.

Coolify (via API):
- Project `mancing`, environment `development` dan `production`.
- Dua aplikasi docker-image per environment (backend, dashboard Streamlit), domain HTTPS, alias jaringan internal untuk backend.
- **Volume persisten** untuk `data/` (raw, silver, gold, models) dipasang ke backend **dan** Airflow.
- Airflow 3 sebagai service terpisah: `api-server`, `scheduler`, `dag-processor` (komponen terpisah di Airflow 3), dan `triggerer` bila dipakai, plus database Postgres untuk metadata (internal, tanpa port publik). Image Airflow dibangun dari `airflow/Dockerfile` dan memuat DAG, paket `app.pipeline`, JDK 17, dan PySpark (image paling besar, versi dipin); build dan webhook ikut di workflow.
- UI Airflow tidak diekspos publik tanpa autentikasi; akses lewat domain dengan login atau hanya jaringan internal.
- Env backend: `DATA_DIR`, `ADMIN_TOKEN`, `CORS_ORIGINS`, `AIRFLOW_URL`, `AIRFLOW_USER`, `AIRFLOW_PASSWORD` (dipakai untuk menukar JWT). Env dashboard: `API_URL` (alias internal backend); WebSocket Streamlit harus diteruskan Traefik.
- Secret diset dengan `gh secret set`, tidak pernah ditulis ke repo atau log.

## Checklist
- [ ] Dockerfile backend dan dashboard dengan healthcheck
- [ ] `deploy.yml`
- [ ] Set secret repo (Docker Hub, webhook, token Coolify)
- [ ] Provisioning Coolify dev, lalu prod
- [ ] Konfigurasi volume data dan healthcheck Coolify
- [ ] Dockerfile Airflow, service Airflow dan Postgres metadata di Coolify
- [ ] Pastikan server punya ≥ 15 GB disk kosong dan akses keluar ke `zenodo.org`
- [ ] Trigger DAG sekali (task `ingest` mengunduh 13 zip dari Zenodo) dan pastikan semua task hijau

## Verifikasi & Acceptance
- Push ke `dev` men-deploy hanya environment development; merge ke `main` men-deploy production.
- Smoke test lulus pada kedua service.
- Redeploy tidak menghapus data di volume.
- Hasil run CI dan deploy yang nyata dicatat di plan ini; tidak ada klaim sebelum dijalankan.

## Risiko & Pertanyaan Terbuka
- Butuh server Coolify, akun Docker Hub, dan repo GitHub; ketersediaannya belum dikonfirmasi.
- Bila proyek hanya perlu demo lokal, plan ini bisa ditunda dan diganti `docker-compose.yml` dari plan 001.
- Airflow memakan memori cukup besar (kira-kira 2 GB atau lebih untuk webserver + scheduler), ditambah pelatihan model (plan 007) yang berjalan di server yang sama; kapasitas RAM server Coolify perlu dicek (server pengembangan saat ini hanya ~6 GB).
