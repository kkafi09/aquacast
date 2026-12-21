# 009 · Kajian dan rencana penguatan proyek akhir AquaCast

**Implemented (P0 & P1 pada subset 2012–2016)** · 21 Desember 2026 · Tindak lanjut diterapkan pada 001, 002, 006, dan 007. Digunakan bersama [008](008-refactor-ui-aquacast.md) dan [010](010-impor-otomatis.md).

## Keputusan

Pertahankan dua DAG Airflow manual, PySpark lokal, Parquet, PostgreSQL lokal, FastAPI dan TanStack. AquaCast layak untuk proyek akhir Analisis Big Data dengan fokus pada bagaimana pola aktivitas berubah dan seberapa baik aktivitas bulan berikutnya dapat diprediksi. Nilai akademiknya terletak pada bukti kualitas, skala, interpretasi dan evaluasi yang dapat diulang. Hindari tambahan Kafka, cluster, layanan cloud dan model baru sebelum bukti inti lengkap. Data sumber berupa arsip bulanan dan demo bisa membaca hasil yang sudah dipublikasikan.

## Kesesuaian dengan materi

Sumber penilaian awal adalah RPS ITS Analisis Big Data SD234505, berkas 5_Analisis-Big-Data_27-Mei-2024.pdf. Halaman 1–2 memuat CPL, halaman 3 memuat BK, halaman 4–5 merinci statistik deskriptif minggu pertama. CPMK dan banyak minggu lain masih berupa isian contoh. Dokumen tidak menetapkan bobot proyek, teknologi wajib, jumlah sumber atau batas minimum data. Prioritas berikut merupakan rekomendasi tim proyek. Cocokkan kembali dengan instruksi khusus dosen bila tersedia.

| Acuan | Bukti saat ini | Yang perlu dibawa saat penilaian |
| --- | --- | --- |
| CPL-5, BK-5 · statistika | Agregasi jam, musiman dan anomali | Sajikan mean, median, modus bila bermakna, simpangan baku, varians, rentang dan kuartil. Bandingkan distribusi sel-bulan termasuk nol dan khusus positif. Jelaskan pengaruh ekor panjang terhadap mean dan RMSE. |
| CPL-6, BK-6 · pengumpulan dan manajemen | Arsip tahunan GFW terstruktur, manifest, checksum, validasi, integrasi lintas tahun | Tampilkan asal data, unit, kunci, kamus kolom, aturan duplikat dan satu contoh rekonsiliasi. Data tidak terstruktur belum dicakup. Bila dosen meminta kedua jenis, usulkan ekstraksi catatan metodologi GFW per versi untuk memberi konteks perubahan cakupan. |
| CPL-7, BK-7 · pengolahan skala besar | PySpark lokal, Parquet terpartisi, agregasi, window dan orkestrasi batch | Ukur baris, ukuran, durasi dan RAM pada 1 dan 5 tahun menggunakan sumber daya sama. Jelaskan shuffle, partisi dan batas satu mesin. |
| CPL-8, BK-8 · penyajian | Tujuh halaman, peta, tren, distribusi dan prediksi | Sampaikan satu temuan, satu batasan dan satu implikasi untuk setiap RQ. Sertakan sumber, satuan dan populasi. |
| CPL-9, BK-9 · statistical machine learning | Tiga baseline, regresi linear, XGBoost, split waktu, tes fitur terhadap perubahan masa depan | Tunjukkan MAE, RMSE, R², bias agregat dan galat per kelompok. Jelaskan pemilihan pada validasi serta keterbatasan generalisasi. |

## Bukti yang diperiksa

- Lima berkas data/silver/_quality untuk 2012–2016 mencatat **23.217.020 baris silver**. Rekonsiliasi t1 meluluskan sekitar 127,46 juta jam pada agregat bulanan, grid dan bendera. Silver memuat seluruh partisi yang tersedia. Run t1 memeriksa 2012–2013. Laporan run dan cakupan publikasi menjawab pertanyaan berbeda.
- Gold mencatat 7,72 juta jam pada 2012 dan 38,65 juta pada 2016. Kenaikan sinyal AIS yang teramati tidak membuktikan kenaikan aktivitas riil dengan proporsi sama. Periksa perubahan cakupan AIS dan jumlah sel aktif. Ukuran ini tidak mengukur hasil tangkapan.
- Hasil PostgreSQL lokal run tr2 menggunakan riwayat 2012–2014 untuk pelatihan dengan 12 bulan awal sebagai riwayat fitur, validasi 2015 dan uji 2016. Ada 864.648 sel aktif pada masa latih × 12 bulan uji = 10.375.776 observasi. Tabel peta hanya memublikasikan 20.000 sel prioritas berdasarkan rata-rata latih. Ramalan Januari 2017 belum memiliki aktual pada subset ini.

| Model | MAE validasi | MAE uji (jam/sel-bulan) | RMSE uji | R² uji | Bias total uji |
| --- | ---: | ---: | ---: | ---: | ---: |
| XGBoost | 2,371 | 2,776 | 39,535 | 0,356 | −52,05% |
| Naif musiman | 2,950 | 3,364 | 42,283 | 0,263 | −15,56% |
| Naif bulan lalu | 2,975 | 3,445 | 44,427 | 0,187 | −0,70% |
| Rata-rata 3 bulan | 3,151 | 3,655 | 44,126 | 0,198 | −3,23% |
| Regresi linear | 2,805 | 4,965 | 686,302 | −193,080 | −0,94% |

XGBoost menurunkan MAE uji sekitar 17,5% dibanding naif musiman. Namun prediksi totalnya hanya 16,93 juta dari 35,30 juta jam aktual pada sel evaluasi. Naif bulan lalu lebih dekat untuk total tahunan. Galat positif dan negatif bisa saling menghapus. Untuk MAE total bulanan, naif musiman paling akurat (459.880 jam), diikuti naif bulan lalu (602.303), rata-rata tiga bulan (816.140), XGBoost (1.531.190) dan regresi linear (2.518.700). Total aktual evaluasi lebih kecil dari seluruh gold 2016 karena populasi dibatasi sel aktif masa latih. Jangan memakai model ini untuk proyeksi total global tanpa validasi tambahan.

Kueri reproduksi pada database hasil lokal untuk tr2, selama versi ini masih aktif di schema ml:

```sql
SELECT model, split, n, mae, rmse, r2
FROM ml.model_metrics
WHERE run_id = 'tr2' AND scope = 'overall'
ORDER BY split, mae;

SELECT model, sum(actual) AS aktual, sum(predicted) AS prediksi,
       100 * (sum(predicted) / nullif(sum(actual), 0) - 1) AS bias_persen,
       avg(abs(predicted - actual)) AS mae_total_bulanan
FROM ml.predictions_series
WHERE run_id = 'tr2' AND split = 'test' AND cell_group = 'all'
GROUP BY model;
```

## Urutan tindak lanjut

### P0 · Integritas hasil sebelum demo

- [ ] Di airflow/dags/gfw_pipeline.py dan pipeline/src/pipeline/gold.py bedakan tahun diminta, berhasil, digunakan kembali dan diterbitkan. Saat ini build_gold memakai all_done dan membaca semua partisi silver. Gate membandingkan silver dengan gold, sehingga tahun yang hilang di keduanya bisa lolos. Usulkan mode final yang menolak publikasi jika tahun wajib atau bulan sumber tidak lengkap. Simpan manifest partisi beserta checksum dan versi gold asal model.
- [ ] Pastikan kegagalan gate tetap menandai DAG gagal meski laporan terakhir berhasil. Uji manual dengan salinan data terisolasi, satu arsip rusak dan satu bulan hilang. Versi aktif harus tetap sama. Ulangi input sehat dan periksa jumlah baris serta total tidak berlipat. Cek juga daftar model yang benar-benar berhasil sebelum evaluasi.
- [ ] Di features.py periksa asumsi mengisi sel-bulan kosong dengan nol. Pisahkan bulan sumber hilang dari tidak adanya aktivitas tercatat. Laporkan kontribusi sel baru di luar populasi latih. Tes anti-kebocoran saat ini menguji fitur, belum seluruh proses seleksi dan publikasi.

### P1 · Bukti analitik dan kinerja

- [ ] Buat ringkasan statistik per tahun dan distribusi log, porsi nol, p95/p99, contoh anomali serta peta bulan puncak bila agregat bulanan spasial tersedia. Jika hanya ada grid tahunan, gunakan peta tahun terkait dan nyatakan resolusinya. Hitung statistik dalam pipeline, sajikan tabel di laporan. Perubahan API lanjutan perlu kontrak terpisah.
- [ ] Periksa residu per bulan dan kelompok sel. Uji hipotesis dampak log1p dan transformasi balik, nilai ekstrem regresi linear serta dominasi sel kecil. Bandingkan kandidat pada validasi saja. select_best memilih di antara model ML, jadi laporkan secara terpisah bila baseline menang. Jangan menyesuaikan model menggunakan hasil uji 2016 dan mengklaim uji itu masih independen.
- [ ] Profil durasi baca, prediksi, agregasi dan importance. Di train.py, _importance memuat seluruh test ke pandas sebelum mengambil maksimum 100.000 baris. Usulkan sampel bertahap dengan seed tetap untuk importance sambil mempertahankan evaluasi semua baris. Ukur RAM puncak dan waktu per tahap, termasuk satu tahun padat sebelum run penuh.
- [ ] Jika sumber daya cukup, bekukan konfigurasi, gunakan riwayat 2012–2020, validasi 2021–2022, uji 2023 dan laporkan 2024 provisional terpisah. Jika hanya subset selesai, nyatakan periode aktual di judul dan kesimpulan. Simpan konfigurasi, versi data, metrik dan gambar sebelum publikasi berikutnya.

### P2 · Presentasi

- [ ] Demo 7 menit. Satu menit untuk masalah dan AIS, dua menit untuk DAG Airflow dan bukti rekonsiliasi, satu menit untuk pola temporal dan spasial, dua menit untuk model dan bias, satu menit untuk rekomendasi serta keterbatasan. Pakai run sukses tersimpan. Siapkan screenshot jika jaringan peta gagal.
- [ ] Selaraskan slide dengan implementasi TanStack + FastAPI, PySpark lokal, PostgreSQL Docker dan dua model ML. Jelaskan alasan memilih Airflow melalui pemetaan task per tahun, retry unduhan dan pool heavy satu slot yang membatasi beban. Pemicu manual cocok dengan arsip statis. Untuk eksekusi sekali saja CLI cukup, dan biaya scheduler perlu diakui.

**Selesai bila** setiap RQ memiliki angka yang bisa direproduksi, publikasi gagal tidak merusak data aktif, cakupan jelas, benchmark tercatat dan demo berjalan tanpa pelatihan ulang. Verifikasi manual mengikuti konvensi proyek. Plan 005 tetap ditunda.

## Catatan implementasi & verifikasi (21 Desember 2026)

- **P0 integritas:**
  - `pipeline/sql/ops.sql` dimigrasi idempoten (`ops.data_version` + `source_gold_version`/`source_gold_run_id`/`manifest`, `ops.run_summary` + `years_requested`/`years_reused`/`years_published`/`strict_mode`/`gate_ok`/`gate_error`/`published`/`manifest`/`timings`, `ops.pipeline_status`, `ops.yearly_stats`).
  - `pipeline/src/pipeline/manifest.py`, `silver.py`, `gold.py`, dan `ingest.py` menerapkan manifest partisi eksplisit (tanpa glob `year=*` bebas), ruang kerja terisolasi, `effort_cell_month` staging, `publish_lock()` (flock + `pg_advisory_lock`), swap idempoten, validasi kelengkapan 12 bulan & rekonsiliasi 5 tabel gold di `validate_gate_results`.
  - `airflow/dags/gfw_pipeline.py` dan `gfw_train.py` memakai `strict_mode=True` dan memastikan `quality_report` tetap mencatat kegagalan sebelum melempar `RuntimeError` agar DAG tetap merah tanpa mengubah data aktif.
  - `features.py` melaporkan `missing_source_months` dan `out_of_train_cells_summary`, serta membaca snapshot di bawah shared `publish_lock`.
  - Verifikasi 4 tes di `pipeline/tests/test_leakage.py` (dijalankan di dalam kontainer `pipeline` ber-PySpark/Java dengan shim minimal karena `pytest` tidak dibundel di image): seluruh 4 tes lulus (`test_features_ignore_future_data`, `test_active_cells_and_groups_ignore_future_data`, `test_select_best_uses_validation_only`, `test_quality_gate_rejects_missing_month_or_mismatch`).
  - Uji negatif P0 terisolasi: ZIP korup (`BadZipFile`) dan ZIP berisi 1 CSV ditolak; `ops.data_version` gold aktif tetap `#4` (`t1`).
- **P1 analitik & optimasi:**
  - `pipeline/src/pipeline/shared/profiling.py` (`track_stage`) mencatat durasi dan puncak RSS per tahap; `train.py` mengganti `_importance` menjadi reservoir sampling streaming (maks 100.000 baris), menambah diagnostik residu/bias per model × split × kelompok sel (`residuals.json` + `config.json`), serta mencatat perbandingan baseline terbaik secara terpisah di `choose_best_model`.
  - `pipeline/src/pipeline/stats.py` menghitung statistik deskriptif per tahun (`t1`, 2012–2016) dan menyimpannya ke `ops.yearly_stats` serta `data/_runs/t1/descriptive_stats.{json,md}`:

| Tahun | Sel aktif | Porsi nol | Mean | Median | Std | p95 | p99 | Bulan puncak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 2012 | 372.342 | 83,99% | 10,80 | 3,29 | 45,49 | 34,66 | 114,42 | 11 |
| 2013 | 517.027 | 81,51% | 19,02 | 3,64 | 98,23 | 62,11 | 263,95 | 9 |
| 2014 | 584.832 | 81,38% | 21,18 | 3,71 | 116,76 | 70,33 | 301,69 | 9 |
| 2015 | 724.271 | 80,91% | 19,04 | 3,49 | 104,16 | 60,10 | 265,78 | 5 |
| 2016 | 913.198 | 79,50% | 17,20 | 3,15 | 104,98 | 50,80 | 228,13 | 9 |

- **Belum dijalankan:** pelatihan ulang ML dengan kode baru (`residuals.json` dan `out_of_train_cells_summary` baru akan terisi pada run `gfw_train` berikutnya), run penuh 2012–2024, dan penyusunan slide/gladi demo P2.
