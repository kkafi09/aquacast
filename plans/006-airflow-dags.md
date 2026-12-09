# 006 — Airflow DAGs

**Status:** Pending Review
**Bergantung pada:** 001 (ingest), 002 (fungsi silver dan gold)

## Konteks & Tujuan
Menentukan berapa DAG yang dibuat, tanggung jawab masing-masing, dan cara memicu serta mengujinya. Logika data tetap di `backend/app/pipeline` (plan 001 dan 002); DAG hanya mengatur urutan, paralelisme, retry, dan parameter.

Non-goals: logika transformasi, endpoint API (plan 003), deploy (plan 005).

## Keputusan: empat DAG

| DAG | Tujuan | Pemicu | Status |
| :--- | :--- | :--- | :--- |
| `gfw_ingest_silver` | unduh, verifikasi, ekstrak, dan ubah ke silver per tahun | manual (UI atau REST API) | wajib |
| `gfw_gold` | bangun tabel gold, quality gate, bersihkan cache API | otomatis setelah silver selesai (asset) atau manual | wajib |
| `gfw_train` | fitur, pelatihan, evaluasi model, dan publikasi prediksi (plan 007) | otomatis setelah gold selesai (asset) atau manual | wajib |
| `gfw_release_check` | cek apakah record Zenodo punya versi baru | terjadwal mingguan | ringan, dikerjakan terakhir |

Alasan memisah, bukan satu DAG besar:
- Gold bisa dibangun ulang (misalnya setelah mengubah SQL agregasi) tanpa mengunduh atau memproses silver lagi.
- Beban berbeda: ingest/silver berat di jaringan dan memori per tahun, gold ringan dan sekali jalan. Pool dan retry bisa diatur sendiri-sendiri.
- Kegagalan terlihat jelas di tahap mana, dan run ulang tidak menyentuh tahap lain.
- Biaya pemisahan kecil: dua file DAG dan satu asset.

Alternatif satu DAG tetap valid dan lebih sederhana bila ingin menghindari asset; bedanya hanya gold tidak bisa dijalankan terpisah dari ingest.

## Spesifikasi Teknis

### DAG 1 — `gfw_ingest_silver`
- `schedule=None`, `max_active_runs=1`.
- Params: `years` (default 2012–2024), `force` (bool, default false), `keep_raw` (bool, default false).

```text
resolve_years ─► [task group per tahun, dipetakan]        ─► publish_silver
                  ingest ─► silver ─► profile ─► cleanup_raw
```

| Task | Fungsi | Pool | Retry |
| :--- | :--- | :--- | :--- |
| `resolve_years` | validasi parameter, ambil metadata record Zenodo (md5, ukuran) | - | 2 |
| `ingest` | unduh, verifikasi md5 dan `testzip`, ekstrak ke `data/raw/YYYY/`, tulis manifest | `zenodo_download` (2 slot) | 3, backoff eksponensial |
| `silver` | CSV → Parquet per `year/month`, validasi, pisahkan baris ditolak | `spark_heavy` (1 slot) | 1 |
| `profile` | profil data per tahun: jumlah baris per bulan, null per kolom, min/maks/rata-rata `hours` dan `fishing_hours`, jumlah `flag` dan `geartype` unik, total jam. Tulis ke `data/_reports/profile/YYYY.json` | `spark_heavy` | 1 |
| `cleanup_raw` | hapus CSV mentah bila `keep_raw=false` | - | 1 |
| `publish_silver` | tulis ringkasan run dan keluarkan event asset `silver_parquet` | - | 1 |

- Per tahun mandiri lewat mapped task group: 2013 lanjut ke silver tanpa menunggu 2024 selesai diunduh; satu tahun gagal tidak menghentikan tahun lain.
- `publish_silver` memakai `trigger_rule=all_done` dan hanya mengeluarkan event asset bila **minimal satu tahun sukses**; ringkasan memuat tahun yang sukses dan gagal. Event dikeluarkan sekali di sini, bukan per tahun, agar gold tidak terpicu 13 kali.
- Idempoten: tahun dengan md5 yang sama di manifest dan silver lengkap dilewati kecuali `force=true`.

### DAG 2 — `gfw_gold`
- `schedule` berdasarkan asset `silver_parquet` (Airflow 3), plus bisa dipicu manual.

```text
build_gold ─► quality_gate ─► swap_gold ─► quality_report ─► notify_backend
```

| Task | Fungsi |
| :--- | :--- |
| `build_gold` | tabel `effort_monthly`, `effort_grid`, `effort_flag_yearly` dari seluruh silver yang ada; tulis ke direktori sementara lalu ganti nama atomik agar API tidak membaca file setengah jadi |
| `quality_gate` | rekonsiliasi total `fishing_hours` gold vs silver; semua tahun di silver ada di gold; tidak ada tahun yang diminta tetapi hilang bila run berasal dari ingest penuh. Gagal berarti DAG merah dan **swap atomik tidak dilakukan** |
| `swap_gold` | tukar atomik direktori sementara menjadi `gold/`, hanya bila gate lulus; mengeluarkan event asset `gold_ready` |
| `quality_report` | gabungkan profil semua tahun, hasil validasi silver, dan hasil rekonsiliasi gate menjadi `data/_reports/quality.json` (dan `quality.md` untuk dibaca manusia): ringkasan per tahun, anomali (tahun dengan baris ditolak tinggi atau lonjakan nilai), versi record sumber, waktu run. Dibaca API dan ditampilkan di halaman `/pipeline` |
| `notify_backend` | `POST /internal/cache/clear` (token admin) hanya setelah gate lulus |

### DAG 3 — `gfw_train`
- Terpicu asset `gold_ready` yang dikeluarkan `gfw_gold` setelah `swap_gold` dan `quality_gate` lulus; juga dapat dipicu manual dengan param `models` (default `lr`, `rf`, `xgb`), `train_end`, `val_end`, `test_end`, `sample_rows`, `seed`.

```text
build_features ─► train (dipetakan per model) ─► evaluate ─► select_best ─► publish_predictions ─► notify_backend
```

| Task | Fungsi | Pool |
| :--- | :--- | :--- |
| `build_features` | Spark SQL/DataFrame dari `effort_cell_month` (window function): lag, rata-rata bergerak, fitur waktu dan lokasi; uji kebocoran ringan | `spark_heavy` |
| `train` | latih satu model per instance (LR, RF, XGBoost) pada sampel train, tuning dengan time-series CV, simpan artefak | `ml_heavy` (1 slot) |
| `evaluate` | MAE, RMSE, R² untuk semua model dan tiga baseline pada validation dan test; per tahun dan kelompok sel; importansi fitur | `ml_heavy` |
| `select_best` | pilih model dari metrik validation, tulis `config.json` | - |
| `publish_predictions` | tulis `predictions.parquet` (test, 2024, dan bulan ke depan) ke direktori run, lalu ganti penunjuk `data/models/current` secara atomik | `ml_heavy` |
| `notify_backend` | `POST /internal/cache/clear` | - |

- `max_active_runs=1`. Kegagalan satu model tidak membatalkan model lain; `select_best` memilih dari yang berhasil dan `evaluate` mencatat model yang gagal.
- Detail metodologi, fitur, dan batas memori ada di [plan 007](007-ml-forecasting.md).

### DAG 4 — `gfw_release_check`
- Mingguan (`@weekly`), satu task: bandingkan versi dan daftar file record Zenodo (`ZENODO_RECORD_ID`) dengan manifest.
- Hasilnya hanya notifikasi dan penanda `new_release_available` di `data/_reports/release.json` (ditampilkan sebagai banner di halaman `/pipeline`). Tidak mengunduh atau memproses otomatis, karena versi baru bisa mengubah skema atau klasifikasi.
- Mengecek Zenodo versi terbaru memakai concept DOI record (`10.5281/zenodo.14982711`), bukan record ID yang dipin, karena record ID tetap menunjuk versi lama.

### Umum
- Task memanggil fungsi Python dari paket `app.pipeline` (terpasang di image Airflow) lewat `@task`; CLI `python -m app.pipeline` tetap ada untuk uji manual.
- Pool dibuat saat bootstrap image (`airflow pool set`): `zenodo_download` (2), `spark_heavy` (1), `ml_heavy` (1); nilai slot dari env agar bisa disesuaikan dengan server (RAM server ~6 GB, jadi `spark_heavy` dan `ml_heavy` tidak boleh berjalan bersamaan secara berlebihan).
- Pemicu dari FastAPI: `POST /api/pipeline/runs` memicu `gfw_ingest_silver` dengan `conf` `{years, force, keep_raw}`; status dibaca dari Airflow REST API v2 (token JWT).
- Log task disimpan di volume; ringkasan kualitas per tahun ditulis ke `data/silver/_quality/` dan ditampilkan di halaman `/pipeline` dashboard.
- Notifikasi kegagalan: callback `on_failure` menulis ke log dan, opsional, webhook (Discord/Slack) lewat env; tidak wajib.

## Checklist
- [ ] Image Airflow 3 dengan paket `app.pipeline` terpasang dan pool dibuat saat bootstrap
- [ ] DAG `gfw_ingest_silver` dengan mapped task group, parameter, pool, retry
- [ ] Asset `silver_parquet` dan event di `publish_silver`
- [ ] Task `profile` per tahun dan `quality_report` (JSON + Markdown)
- [ ] DAG `gfw_gold` terpicu asset, swap atomik, quality gate, notify backend
- [ ] DAG `gfw_train` terpicu asset `gold_ready` (lihat plan 007), pool `ml_heavy`, artefak dan penunjuk `current` atomik
- [ ] DAG `gfw_release_check` mingguan dengan banner di dashboard
- [ ] Callback kegagalan
- [ ] Tes `DagBag` (tanpa import error, struktur task, retry, pool) di CI
- [ ] Uji end-to-end satu tahun kecil (2012), lalu 2012–2014, lalu semua tahun

## Verifikasi & Acceptance
- `airflow dags list-import-errors` bersih dan tes `DagBag` lulus.
- Run 2012 berhasil end-to-end; gold terpicu otomatis oleh asset tepat sekali.
- Mematikan satu tahun secara sengaja (zip rusak) membuat tahun itu merah, tahun lain hijau, dan gold tetap dibangun dari tahun yang sukses dengan ringkasan yang menyebut tahun gagal.
- `quality_gate` yang gagal tidak mengganti gold lama dan tidak membersihkan cache.
- Run ulang tanpa `force` tidak mengunduh ulang.
- `data/_reports/quality.json` terbentuk dan memuat semua tahun yang sukses, termasuk anomali yang dideteksi pada data uji yang sengaja dirusak.
- `gfw_release_check` pada record yang sama melaporkan "tidak ada versi baru".
- Hasil run nyata dicatat di plan ini setelah dijalankan.

## Risiko & Pertanyaan Terbuka
- Mapped task group dan asset-based scheduling di Airflow 3 belum dicoba di instalasi nyata; perilakunya diverifikasi di versi yang dipin, dan bila bermasalah fallback ke satu DAG dengan `TriggerDagRunOperator`.
- Gold dari tahun parsial bisa menyesatkan; dashboard menampilkan rentang tahun yang tersedia dari `/api/meta` dan banner bila data tidak lengkap.
- Tiga pool dan batas slot (2, 1, 1) adalah tebakan awal; disesuaikan setelah mengukur memori pada tahun terbesar (2023–2024) dan pada pelatihan model.
- `gfw_train` bergantung pada library ML (scikit-learn, XGBoost) di image Airflow; ukuran image bertambah dan versi dipin saat implementasi.
