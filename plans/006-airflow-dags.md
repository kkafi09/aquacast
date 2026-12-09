# 006 — Airflow DAGs

**Status:** Implemented (subset 2012–2016 diuji)
**Bergantung pada:** 001 (ingest), 002 (fungsi silver dan gold)

## Konteks & Tujuan
Menentukan DAG, tugas, paralelisme, retry, dan cara memicunya. Logika data tetap di paket `pipeline/` (plan 001, 002, 007); DAG hanya mengatur urutan dan resource.

Mode hemat: **dua DAG**, tanpa asset, tanpa penjadwalan berkala, tanpa API pemicu. Non-goals: logika transformasi, UI (plan 004), deploy (plan 005, ditunda).

## Keputusan: dua DAG

| DAG | Tujuan | Pemicu |
| :--- | :--- | :--- |
| `gfw_pipeline` | unduh, silver, profil, gold, quality gate, laporan | manual (UI atau CLI) |
| `gfw_train` | fitur, pelatihan, evaluasi model, publikasi prediksi (plan 007) | manual, setelah `gfw_pipeline` selesai |

Alasan tidak memakai asset atau DAG tambahan: lebih sedikit fitur Airflow 3 yang belum dicoba, lebih sedikit kontainer dan beban, dan data ini statis sehingga tidak perlu dijadwalkan. `gfw_release_check` (cek versi baru Zenodo) dibatalkan.

## Spesifikasi Teknis

### DAG 1 — `gfw_pipeline`
- `schedule=None`, `max_active_runs=1`.
- Params: `years` (default **2012–2016** untuk pengembangan; run penuh di akhir memakai 2012–2024), `force` (default false), `keep_raw` (default false), `start_at` (`ingest` atau `gold`; `gold` melewati unduh dan silver agar gold bisa dibangun ulang saja).

```text
resolve_years ─► [per tahun: ingest ─► silver ─► profile ─► cleanup_raw] ─► build_gold ─► quality_gate ─► swap_gold ─► quality_report
```

| Task | Fungsi | Pool | Retry |
| :--- | :--- | :--- | :--- |
| `resolve_years` | validasi parameter, ambil metadata record Zenodo (md5, ukuran) | - | 2 |
| `ingest` | unduh, verifikasi md5 dan `testzip`, ekstrak ke `data/raw/YYYY/`, tulis manifest | `zenodo_download` (2) | 3, backoff eksponensial |
| `silver` | CSV → Parquet per `year/month`, validasi, pisahkan baris ditolak | `heavy` (1) | 1 |
| `profile` | profil per tahun: baris per bulan, null per kolom, min/maks/rata-rata jam, jumlah flag dan geartype unik. Tulis ke tabel `ops.profile` (upsert per tahun) | `heavy` | 1 |
| `cleanup_raw` | hapus CSV mentah bila `keep_raw=false` | - | 1 |
| `build_gold` | tabel `effort_monthly`, `effort_grid`, `effort_flag_yearly`, `effort_cell_month`, `seasonality_monthly`, `anomaly_monthly` dari seluruh silver. Lima tabel agregat ditulis ke schema staging `gold_next` di PostgreSQL (JDBC), `effort_cell_month` ke Parquet | `heavy` | 1 |
| `quality_gate` | rekonsiliasi total `fishing_hours` silver (Spark) vs `gold_next` (PostgreSQL); semua tahun silver ada di `gold_next`. Gagal berarti DAG merah dan gold lama tetap dipakai | - | 0 |
| `swap_gold` | dalam satu transaksi: `gold_next` menjadi `gold` (rename schema) dan satu baris baru di `ops.data_version` (id run dan waktu) | - | 1 |
| `quality_report` | gabungkan profil, hasil validasi, dan rekonsiliasi menjadi `ops.quality_report` dan `ops.run_summary` (tahun sukses dan gagal, versi record sumber), plus `quality.md` untuk dibaca manusia | - | 1 |

- Per tahun mandiri lewat mapped task group: unduh berjalan 2 paralel; `silver` dan `profile` berurutan karena pool `heavy` hanya 1 slot. Satu tahun gagal tidak menghentikan tahun lain; `build_gold` memakai `trigger_rule=all_done` dan hanya jalan bila minimal satu tahun sukses, lalu `quality_report` mencatat tahun yang gagal.
- Idempoten: tahun dengan md5 yang sama di manifest dan silver lengkap dilewati kecuali `force=true`.

### DAG 2 — `gfw_train`
- `schedule=None`, `max_active_runs=1`. Params: `models` (default `lr`, `xgb`), `train_end`, `val_end`, `test_end`, `sample_rows`, `seed`.

```text
build_features ─► train (dipetakan per model) ─► evaluate ─► select_best ─► publish_predictions
```

| Task | Fungsi | Pool |
| :--- | :--- | :--- |
| `build_features` | Spark SQL/DataFrame dari `effort_cell_month` (window function): lag, rata-rata bergerak, fitur waktu dan lokasi | `heavy` |
| `train` | latih satu model per instance (LR, XGBoost) pada sampel train, tuning dengan time-series CV, simpan artefak | `heavy` |
| `evaluate` | MAE, RMSE, R² untuk semua model dan tiga baseline pada validation dan test; per tahun dan kelompok sel; importansi fitur | `heavy` |
| `select_best` | pilih model dari metrik validation, tulis `config.json` | - |
| `publish_predictions` | muat metrik, importansi, dan prediksi ke schema `ml_next` (`COPY`), lalu tukar atomik menjadi `ml` dan tambahkan baris di `ops.data_version`; berkas model tetap di `data/models/<run_id>/` | `heavy` |

- Kegagalan satu model tidak membatalkan model lain; `select_best` memilih dari yang berhasil dan `evaluate` mencatat model yang gagal.
- Detail metodologi, fitur, dan batas memori ada di [plan 007](007-ml-forecasting.md).

### Umum
- Task memanggil fungsi dari paket `pipeline` (terpasang di image Airflow) lewat `@task`; CLI `python -m pipeline` tetap ada untuk uji manual.
- Pool dibuat saat bootstrap image (`airflow pool set`): `zenodo_download` (2) dan `heavy` (1). Pool `heavy` dipakai Spark dan pelatihan ML sekaligus sehingga keduanya tidak pernah berjalan bersamaan (RAM server ~6 GB). Nilai slot dari env.
- Pemicu: UI Airflow atau `airflow dags trigger gfw_pipeline --conf '{"years": [2012, 2013]}'`. Tidak ada API perantara.
- API tahu data baru dari `ops.data_version` (versi gold dan model terbaru), membuang cache-nya sendiri, bukan lewat notifikasi.
- Log task di volume; ringkasan kualitas dibaca API dari tabel `ops.*`.
- Callback kegagalan cukup menulis ke log.

## Checklist
- [ ] Image Airflow 3 dengan JDK 17, PySpark, JAR driver PostgreSQL, dan paket `pipeline`; pool dibuat saat bootstrap
- [ ] DAG `gfw_pipeline` dengan mapped task group, parameter, pool, retry, `start_at`
- [ ] Task `profile` (ke `ops.profile`), `quality_gate`, `swap_gold` (rename schema + `ops.data_version`), `quality_report`
- [ ] DAG `gfw_train` (lihat plan 007), artefak dan penunjuk `current` atomik
- [ ] Jalankan bertahap: satu tahun kecil (2012), lalu 2012–2016, lalu semua tahun di akhir

## Verifikasi & Acceptance (manual)
- DAG muncul di UI tanpa import error.
- Run 2012–2016 berhasil end-to-end; run ulang tanpa `force` tidak mengunduh ulang.
- Mematikan satu tahun secara sengaja (zip rusak) membuat tahun itu merah, tahun lain hijau, dan gold tetap dibangun dari tahun yang sukses; `ops.run_summary` menyebut tahun gagal.
- `quality_gate` yang gagal tidak mengganti schema `gold` lama dan tidak menambah baris di `ops.data_version`.
- `ops.quality_report` terisi dan memuat semua tahun yang sukses.
- Hasil run nyata dicatat di plan ini setelah dijalankan.

## Risiko & Pertanyaan Terbuka
- Mapped task group di Airflow 3 belum dicoba di instalasi nyata; bila bermasalah, fallback ke satu task per tahun dalam loop biasa.
- Hasil analitik di PostgreSQL online; metadata Airflow di PostgreSQL lokal (kontainer) yang RAM-nya dibatasi. Penulisan Spark → PostgreSQL online lewat JDBC butuh JAR driver di image Airflow dan throughput lewat internet diukur; `COPY` dipakai untuk tabel besar. Task pemuatan perlu retry dan idempoten (schema staging dibuang dan dibuat ulang); bila koneksi putus, schema `gold` lama tetap dipakai.
- Gold dari tahun parsial (mode 2012–2016) bisa menyesatkan; dashboard menampilkan banner rentang tahun yang tersedia.
- Pool `heavy` 1 slot membuat silver berurutan, jadi run penuh 13 tahun memakan waktu lebih lama; diukur dan dicatat setelah dijalankan.
- Library ML (scikit-learn, XGBoost) menambah ukuran image Airflow; versi dipin saat implementasi.

## Catatan implementasi
- DAG `gfw_pipeline` dan `gfw_train` ada di `airflow/dags/`. Keduanya tanpa import error; pool `heavy` (1) dan `zenodo_download` (2) dibuat oleh `airflow/entrypoint.sh`.
- `gfw_pipeline` dijalankan dengan `years=[2012,2013]` (mapped task group, semua tahap sukses, `ops.run_summary` terisi). Run ulang dilewati karena md5 sama.
- `gfw_train` dijalankan end-to-end (fitur, dua model, evaluasi, pilih model, publish) dengan pembagian 2014/2015/2016 dan `sample_rows=2.000.000`.
- Spark di dalam kontainer Airflow dengan `SPARK_DRIVER_MEMORY=2g` di-kill (OOM) saat `build_features`; dengan 1200m berhasil. Batas kontainer Airflow 3 GB.
- `run_id` Airflow disanitasi (karakter selain `A-Za-z0-9_.-` diganti `_`) sebelum dipakai sebagai nama direktori. `start_at=gold` mengosongkan pemetaan per tahun dan `quality_report` berjalan lenient.
- Belum diuji: mematikan satu tahun secara sengaja (zip rusak), run penuh 2012–2024.
