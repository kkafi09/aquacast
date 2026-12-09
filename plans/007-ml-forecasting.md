# 007 — Machine Learning: Prediksi Fishing Effort Bulan Berikutnya

**Status:** Implemented (subset 2012–2016 diuji)
**Bergantung pada:** 002 (tabel `effort_cell_month`), 006 (DAG `gfw_train`)

## Konteks & Tujuan
Menjawab RQ2 dan RQ3 proposal "Aquacast" (Kelompok 7): seberapa baik algoritma ML memprediksi **fishing hours bulan berikutnya per grid 0,1°** dari histori, dan algoritma mana yang terbaik untuk data time series. Hasilnya dilayani ke dashboard sebagai prediksi dan perbandingan aktual vs prediksi (Tujuan 4).

Non-goals: pendeteksi illegal fishing, estimasi stok atau hasil tangkapan ikan (yang dimodelkan adalah *apparent fishing effort*), prediksi per kapal.

## Spesifikasi Teknis

### Unit observasi dan target
- Satu baris = **sel 0,1° × bulan**, dijumlahkan lintas flag dan geartype (tabel `effort_cell_month` dari plan 002).
- Target: `fishing_hours` sel yang sama pada **bulan t+1**.
- Dataset hanya memuat baris sel yang ada aktivitas. Bulan yang hilang bagi sel aktif diisi **0** untuk perhitungan lag. "Sel aktif" didefinisikan hanya dari **periode train** (sel yang pernah punya aktivitas sampai `train_end`), agar tidak bocor dari masa depan. Sel yang baru aktif setelah itu tidak diprediksi dan dilaporkan sebagai cakupan.
- Target bersifat berekor panjang dan banyak nol; model dilatih pada `log1p(target)`, metrik dilaporkan pada skala asli dan skala log.

### Fitur (dibuat dengan Spark SQL/DataFrame dan window function, tanpa kebocoran)
| Kelompok | Fitur |
| :--- | :--- |
| Histori effort | `fishing_hours` bulan t, t−1, t−2; rata-rata bergerak 3 dan 12 bulan; nilai bulan yang sama tahun lalu |
| Waktu | bulan (sin/cos), indeks tren tahun |
| Lokasi | `cell_ll_lat`, `cell_ll_lon` |
| Komposisi | jumlah flag aktif, porsi geartype dominan (`geartype_parent`), `mmsi_present` maksimum sel |

Seluruh fitur pada baris bulan t hanya memakai data sampai bulan t.

### Pembagian data (usulan awal, disepakati kelompok sebelum implementasi)
Split kronologis tanpa pengacakan (Hyndman & Athanasopoulos, 2021):

| Bagian | Rentang target | Alasan |
| :--- | :--- | :--- |
| Train | 2012–2020 | histori terpanjang; 2012–2013 cakupan AIS satelit masih rendah, dicatat sebagai keterbatasan |
| Validation | 2021–2022 | pemilihan hyperparameter dan model |
| Test | 2023 | evaluasi akhir, disentuh sekali |
| Di luar evaluasi | 2024 | provisional menurut GFW; tidak dipakai untuk latih atau menilai, hanya ditampilkan sebagai pembanding berlabel |

Validasi hyperparameter memakai expanding-window time-series CV (Bergmeir & Benítez, 2012), bukan k-fold acak. Parameter DAG `train_end`, `val_end`, `test_end` membuat pembagian bisa diubah tanpa mengubah kode.

### Model
- **Baseline (wajib):** naif (`bulan t` sebagai prediksi t+1), musiman naif (nilai bulan yang sama tahun lalu), dan rata-rata bergerak 3 bulan. ML hanya bermakna bila mengalahkan baseline.
- **Linear Regression** (scikit-learn) dan **XGBoost** (metode `hist`; Chen & Guestrin, 2016). **Random Forest ditunda (mode hemat)**: paling berat di memori dan waktu; dapat ditambahkan nanti lewat param `models` tanpa mengubah kode lain.
- Evaluasi: **MAE, RMSE, R²** pada skala asli dan log, diurai per tahun dan per kelompok sel (effort rendah, sedang, tinggi) agar kekuatan dan kelemahan terlihat. Model terbaik dipilih dari validation; test dilaporkan sekali.
- Importansi fitur dari model pohon dan permutation importance pada sampel test.

### Batas memori (server hanya ~6 GB RAM)
- Tabel fitur ditulis sebagai Parquet dan dibaca bertahap; dtype `float32`.
- Latih pada **sampel** train yang diambil merata per bulan (target awal ≤ 5 juta baris, disesuaikan setelah mengukur); prediksi pada seluruh test dilakukan per potongan.
- Pool Airflow `heavy` (1 slot) dipakai bersama Spark, jadi pelatihan tidak berjalan bersamaan dengan pemrosesan Spark; `n_jobs` dibatasi.

### Artefak dan penyajian
```text
data/models/<run_id>/
├── model_<nama>.*        # artefak model (joblib / json XGBoost), hanya dipakai pipeline
├── metrics.json          # salinan metrik untuk audit
└── config.json           # pembagian data, parameter, versi library, versi record sumber
```
Hasil untuk dashboard disimpan di PostgreSQL (schema `ml`, dimuat ke `ml_next` lalu ditukar atomik, lihat plan 002 dan 006):

| Tabel | Isi |
| :--- | :--- |
| `ml.model_runs` | run, konfigurasi split, model terpilih, `is_current`, versi record sumber |
| `ml.model_metrics` | MAE, RMSE, R² per model (dan tiga baseline), per tahun, per kelompok sel; skala asli dan log |
| `ml.feature_importance` | importansi fitur per model |
| `ml.predictions_series` | aktual vs prediksi **semua model dan baseline**, diagregasi per bulan (dan per kelompok sel) |
| `ml.predictions_cell` | aktual vs prediksi per sel 0,1° × bulan untuk **model terpilih saja**: test 2023, 2024 (provisional), dan bulan ke depan (Jan 2025) |

- Prediksi **dihitung di muka** oleh DAG; API hanya menjalankan `SELECT`. Image backend dan frontend tidak memuat scikit-learn, XGBoost, atau Spark.
- `predictions_cell` hanya untuk model terpilih dan sel aktif agar ukurannya terkendali (jumlah baris dihitung dulu: sel aktif × sekitar 25 bulan; bila terlalu besar untuk RAM server, dibatasi ke sel dengan effort di atas ambang atau ke bounding box).
- Prediksi "bulan berikutnya" untuk Januari 2025 memakai model terpilih dan data sampai Desember 2024 (provisional); diberi label jelas di dashboard.

### Orkestrasi
DAG 2 `gfw_train` didefinisikan di [plan 006](006-airflow-dags.md): `build_features → train (per model) → evaluate → select_best → publish_predictions`. Dipicu manual setelah `gfw_pipeline` selesai.

## Checklist
- [ ] Tabel `effort_cell_month` dan SQL fitur di `pipeline.features` (plan 002 menyediakan tabel dasar)
- [ ] **Satu-satunya tes otomatis proyek (pytest):** anti-kebocoran, yaitu tidak ada fitur yang memakai data setelah bulan t (fixture kecil)
- [ ] Baseline (naif, musiman naif, rata-rata bergerak)
- [ ] Pelatihan LR dan XGBoost dengan sampel dan time-series CV
- [ ] Evaluasi MAE/RMSE/R² dengan pengurai per tahun dan kelompok sel
- [ ] Importansi fitur
- [ ] Penulisan artefak model dan pemuatan hasil ke schema `ml` (metrik, importansi, prediksi) lalu swap atomik
- [ ] Jalankan end-to-end pada subset kecil (2012–2016) sebelum data penuh; periksa metrik manual
- [ ] Ukur memori dan waktu pada data penuh, catat di plan ini

## Verifikasi & Acceptance
- Tes anti-kebocoran lulus: mengubah data setelah bulan t tidak mengubah fitur baris t.
- Setiap model dilaporkan bersama ketiga baseline pada set test yang sama.
- Pembagian train/validation/test tidak tumpang tindih dan berurutan waktu (dicek oleh `evaluate` saat run dan dicatat di `config.json`).
- `metrics.json` memuat MAE, RMSE, R² untuk semua model dan semua tahun test.
- Run ulang dengan konfigurasi dan seed yang sama menghasilkan metrik yang sama.
- Dashboard dapat menampilkan aktual vs prediksi untuk 2023 dan label provisional untuk 2024.
- Hasil angka yang dikutip di laporan berasal dari `metrics.json` run nyata; tidak ada angka yang ditulis tanpa dijalankan.

## Risiko & Pertanyaan Terbuka
- **Pembagian tahun** di atas usulan; perlu disepakati kelompok (khususnya apakah 2024 dipakai sebagai test tambahan).
- **Non-stasioneritas:** cakupan AIS naik dari 2012 ke 2024 dan 2020 (COVID) adalah anomali; metrik per tahun dan catatan keterbatasan wajib ada. Kenaikan effort bisa sebagian berasal dari cakupan AIS, bukan aktivitas nyata.
- **Pengisian bulan kosong:** mengisi 0 untuk sel aktif × seluruh bulan bisa menghasilkan ratusan juta baris; dilakukan di Spark per tahun target dan hanya untuk sel aktif periode train, ukurannya diukur sebelum pelatihan.
- **Zero-inflation:** sebagian besar sel-bulan bernilai nol atau kecil; R² bisa tampak tinggi hanya karena sel besar. Karena itu metrik diurai per kelompok sel dan baseline dilaporkan.
- **Sampel train** bisa menurunkan performa dibanding data penuh; ukuran sampel dicatat dan diuji sensitivitasnya.
- **XGBoost** perlu dipasang di image Airflow (dan memerlukan `libgomp`); versi dipin saat implementasi.
- Hipotesis metodologis di proposal ("histori memprediksi bulan berikutnya") **belum dikonfirmasi**; hasil bisa saja menunjukkan baseline naif sulit dikalahkan, dan itu adalah temuan yang sah.

## Catatan implementasi
- Uji dev memakai pembagian target train ≤ 2014, validation 2015, test 2016 (`gfw_train` params), 864.648 sel aktif, sampel train 2 juta baris, 20.000 sel dipublikasikan (`ml.predictions_cell` 260.000 baris: test 240.000 + forecast 20.000).
- Hasil validation (MAE skala asli / R²): XGBoost 2,385 / 0,338, naif 2,975 / 0,196, musiman naif 2,950 / 0,318, rata-rata bergerak 3,151 / 0,252; Linear Regression 3,048 / −8,35. Pada test 2016: XGBoost MAE 2,805 / R² 0,329 vs musiman naif 3,364 / 0,263. Linear Regression pada skala asli meledak (R² −743 pada test) karena `expm1` dari prediksi log yang berekstrapolasi tren; pada skala log ia kompetitif (MAE log 0,299). Angka ini dari run dev kecil, bukan hasil akhir.
- Model dipilih dari **MAE validation pada skala asli** (konsisten dengan metrik proposal), tercatat di `config.json`.
- Tes anti-kebocoran `pipeline/tests/test_leakage.py` lulus (mengubah data bulan ≥ t+1 tidak mengubah fitur baris ≤ t); dijalankan di kontainer karena butuh Java.
- `evaluate` lambat: 856 detik untuk 864 ribu sel × 36 bulan dengan loop pandas per batch; akan jauh lebih lama pada 2012–2024 dan perlu dioptimalkan atau disampel sebelum run penuh.
- Belum dijalankan: data penuh 2012–2024 dan pembagian akhir 2012–2020 / 2021–2022 / 2023 (nilai default DAG), serta Random Forest (ditunda).
