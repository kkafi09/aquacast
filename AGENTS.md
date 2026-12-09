# Konvensi proyek

- Plan ada di `plans/`; kode mengikuti plan. Perubahan cakupan: ubah plan dulu.
- Python dengan `uv` dan `ruff`; frontend dengan Bun. Komentar sedikit, huruf kecil, hanya untuk alasan atau batasan.
- Test otomatis hanya anti-kebocoran ML (`pipeline/tests`); selebihnya verifikasi manual.
- Logika data ada di `pipeline/`; DAG di `airflow/dags` hanya mengatur urutan.
- Hasil analitik di PostgreSQL schema `gold`, `ml`, `ops`; skema ada di `pipeline/sql/`. API hanya membaca (`dashboard_ro`).
- `.env` tidak boleh di-commit; contoh ada di `.env.example`.
- Commit: author `kafi`, tanpa atribusi AI.
