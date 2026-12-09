# 006 — Airflow DAGs

**Status:** Pending Review
**Bergantung pada:** 001 (ingest), 002 (fungsi silver dan gold)

## Konteks & Tujuan
Menentukan berapa DAG yang dibuat, tanggung jawab masing-masing, dan cara memicu serta mengujinya. Logika data tetap di `backend/app/pipeline` (plan 001 dan 002); DAG hanya mengatur urutan, paralelisme, retry, dan parameter.

Non-goals: logika transformasi, endpoint API (plan 003), deploy (plan 005).

## Keputusan: dua DAG sekarang, satu opsional nanti

| DAG | Tujuan | Pemicu | Status |
| :--- | :--- | :--- | :--- |
| `gfw_ingest_silver` | unduh, verifikasi, ekstrak, dan ubah ke silver per tahun | manual (UI atau REST API) | wajib |
| `gfw_gold` | bangun tabel gold, quality gate, bersihkan cache API | otomatis setelah silver selesai (asset) atau manual | wajib |
| `gfw_release_check` | cek apakah record Zenodo punya versi baru | terjadwal mingguan | opsional, ditunda |

Alasan memisah, bukan satu DAG besar:
- Gold bisa dibangun ulang (misalnya setelah mengubah SQL agregasi) tanpa mengunduh atau memproses silver lagi.
- Beban berbeda: ingest/silver berat di jaringan dan memori per tahun, gold ringan dan sekali jalan. Pool dan retry bisa diatur sendiri-sendiri.
- Kegagalan terlihat jelas di tahap mana, dan run ulang tidak menyentuh tahap lain.
- Biaya pemisahan kecil: dua file DAG dan satu asset.

Alternatif satu DAG (`gfw_fleet_monthly`) tetap valid dan lebih sederhana bila ingin menghindari asset; bedanya hanya gold tidak bisa dijalankan terpisah dari ingest.

## Spesifikasi Teknis

### DAG 1 — `gfw_ingest_silver`
- `schedule=None`, `max_active_runs=1`.
- Params: `years` (default 2012–2024), `force` (bool, default false), `keep_raw` (bool, default false).

```text
resolve_years ─► [task group per tahun, dipetakan]        ─► publish_silver
                  ingest ─► silver ─► cleanup_raw
```

| Task | Fungsi | Pool | Retry |
| :--- | :--- | :--- | :--- |
| `resolve_years` | validasi parameter, ambil metadata record Zenodo (md5, ukuran) | - | 2 |
| `ingest` | unduh, verifikasi md5 dan `testzip`, ekstrak ke `data/raw/YYYY/`, tulis manifest | `zenodo_download` (2 slot) | 3, backoff eksponensial |
| `silver` | CSV → Parquet per `year/month`, validasi, pisahkan baris ditolak | `duckdb_heavy` (2 slot) | 1 |
| `cleanup_raw` | hapus CSV mentah bila `keep_raw=false` | - | 1 |
| `publish_silver` | tulis ringkasan run dan keluarkan event asset `silver_parquet` | - | 1 |

- Per tahun mandiri lewat mapped task group: 2013 lanjut ke silver tanpa menunggu 2024 selesai diunduh; satu tahun gagal tidak menghentikan tahun lain.
- `publish_silver` memakai `trigger_rule=all_done` dan hanya mengeluarkan event asset bila **minimal satu tahun sukses**; ringkasan memuat tahun yang sukses dan gagal. Event dikeluarkan sekali di sini, bukan per tahun, agar gold tidak terpicu 13 kali.
- Idempoten: tahun dengan md5 yang sama di manifest dan silver lengkap dilewati kecuali `force=true`.

### DAG 2 — `gfw_gold`
- `schedule` berdasarkan asset `silver_parquet` (Airflow 3), plus bisa dipicu manual.

```text
build_gold ─► quality_gate ─► notify_backend
```

| Task | Fungsi |
| :--- | :--- |
| `build_gold` | tabel `effort_monthly`, `effort_grid`, `effort_flag_yearly` dari seluruh silver yang ada; tulis ke direktori sementara lalu ganti nama atomik agar API tidak membaca file setengah jadi |
| `quality_gate` | rekonsiliasi total `fishing_hours` gold vs silver; semua tahun di silver ada di gold; tidak ada tahun yang diminta tetapi hilang bila run berasal dari ingest penuh. Gagal berarti DAG merah dan **swap atomik tidak dilakukan** |
| `notify_backend` | `POST /internal/cache/clear` (token admin) hanya setelah gate lulus |

### DAG 3 (opsional, ditunda) — `gfw_release_check`
Mingguan, membandingkan versi record di manifest dengan metadata Zenodo, dan hanya memberi notifikasi (tidak otomatis mengunduh).

### Umum
- Task memanggil fungsi Python dari paket `app.pipeline` (terpasang di image Airflow) lewat `@task`; CLI `python -m app.pipeline` tetap ada untuk uji manual.
- Pool dibuat saat bootstrap image (`airflow pool set`), nilai slot dari env agar bisa disesuaikan dengan server.
- Pemicu dari FastAPI: `POST /api/pipeline/runs` memicu `gfw_ingest_silver` dengan `conf` `{years, force, keep_raw}`; status dibaca dari Airflow REST API v2 (token JWT).
- Log task disimpan di volume; ringkasan kualitas per tahun ditulis ke `data/silver/_quality/` dan ditampilkan di halaman `/pipeline` dashboard.
- Notifikasi kegagalan: callback `on_failure` menulis ke log dan, opsional, webhook (Discord/Slack) lewat env; tidak wajib.

## Checklist
- [ ] Image Airflow 3 dengan paket `app.pipeline` terpasang dan pool dibuat saat bootstrap
- [ ] DAG `gfw_ingest_silver` dengan mapped task group, parameter, pool, retry
- [ ] Asset `silver_parquet` dan event di `publish_silver`
- [ ] DAG `gfw_gold` terpicu asset, swap atomik, quality gate, notify backend
- [ ] Callback kegagalan
- [ ] Tes `DagBag` (tanpa import error, struktur task, retry, pool) di CI
- [ ] Uji end-to-end satu tahun kecil (2012), lalu 2012–2014, lalu semua tahun

## Verifikasi & Acceptance
- `airflow dags list-import-errors` bersih dan tes `DagBag` lulus.
- Run 2012 berhasil end-to-end; gold terpicu otomatis oleh asset tepat sekali.
- Mematikan satu tahun secara sengaja (zip rusak) membuat tahun itu merah, tahun lain hijau, dan gold tetap dibangun dari tahun yang sukses dengan ringkasan yang menyebut tahun gagal.
- `quality_gate` yang gagal tidak mengganti gold lama dan tidak membersihkan cache.
- Run ulang tanpa `force` tidak mengunduh ulang.
- Hasil run nyata dicatat di plan ini setelah dijalankan.

## Risiko & Pertanyaan Terbuka
- Mapped task group dan asset-based scheduling di Airflow 3 belum dicoba di instalasi nyata; perilakunya diverifikasi di versi yang dipin, dan bila bermasalah fallback ke satu DAG dengan `TriggerDagRunOperator`.
- Gold dari tahun parsial bisa menyesatkan; dashboard menampilkan rentang tahun yang tersedia dari `/api/meta` dan banner bila data tidak lengkap.
- Dua pool dan batas slot (2) adalah tebakan awal; disesuaikan setelah mengukur memori pada tahun terbesar (2023–2024).
