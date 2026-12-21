# 008 · Refactor UI AquaCast

**Implemented** · 21 Desember 2026 · Bergantung pada 003 dan 004. Menggunakan hasil 002, 006 dan 007. Lihat [kajian proyek akhir](009-kesiapan-proyek-akhir.md).

## Tujuan dan diagnosis

Manajemen harus bisa menjawab dalam 30 detik apa yang berubah, wilayah atau kelompok mana yang perlu diperiksa, dan seberapa mutakhir serta dapat dipercaya datanya. Operator mengelola impor tanpa meninggalkan aplikasi. Rincian metode tetap tersedia untuk analis dan presentasi kampus.

## Ringkasan manajemen

- Jadikan Ringkasan sebagai halaman awal. Urutan layar pertama adalah periode dan tanggal publikasi, satu kalimat temuan utama, KPI beserta perubahan terhadap periode setara, tren dan peringkat kontribusi. Di bawahnya tampilkan peta area prioritas serta daftar hal yang perlu ditinjau dengan tautan langsung ke bukti. Bedakan waktu publikasi dari bulan observasi terakhir.
- Prioritaskan total estimasi jam penangkapan, jam aktivitas, rasio keduanya, jumlah bendera teridentifikasi, bendera dominan dan alat tangkap dominan. Hitung perubahan total dalam persen, rasio dalam poin persentase dan perubahan peringkat untuk kategori. Jangan tampilkan perubahan bila pembanding tidak lengkap atau penyebut nol. Kenaikan jam tidak otomatis berarti kinerja membaik.
- Sediakan pilihan Tahun terbaru, Tahun sebelumnya, Semua dan periode khusus. Untuk rentang penuh tanpa pembanding, tampilkan tren dan cakupan. Jelaskan cakupan AIS, label data parsial dan prediksi yang belum diperbarui di dekat angka terkait. Pisahkan model terbaik per sel dari estimasi total dan tampilkan baseline yang sesuai.
- Kelompokkan menu utama menjadi Ringkasan, Tren, Peta, Negara dan Prediksi. Letakkan Model dan Kualitas data di bagian rincian. Tampilkan tindakan Tambah tahun, antrean dan Coba lagi hanya untuk operator melalui [010](010-impor-otomatis.md). Saat impor berjalan, pembaca melihat status ringkas, misalnya “Data 2017 sedang diperiksa · Laporan masih mencakup 2012–2016”. Hindari modal yang menghalangi analisis.
- Target uji manual dengan pengguna manajemen adalah menemukan perubahan terbesar, membuka buktinya dan menyebut periode data aktif tanpa bantuan. Pada layar presentasi 1366 × 768 pastikan temuan, periode, KPI utama dan awal grafik terlihat tanpa menggulir.

Tinjauan tujuh tangkapan layar 1280 × 800 setelah data dimuat menemukan empat prioritas. Header gradasi mengambil ruang grafik dan label KPI terpotong. Peringatan rentang data mendominasi setiap halaman. Tabel Model dan Negara menuntut pembaca membandingkan banyak angka. Halaman Pipeline mencetak `[object Object]` dan mencampur cakupan run terakhir dengan tahun yang tersedia. Bagian di bawah lipatan dan interaksi seluler masih perlu diaudit.

## Arah visual dan navigasi

- Gunakan gaya atlas laut dengan kanvas terang #F5F8FA, teks dan navigasi biru tua #092635, data aktual teal #007681, prediksi jingga tua #B45309 bergaris putus-putus. Gunakan simbol dan teks untuk status. Peta intensitas memakai skala berurutan, galat memakai dua warna berpusat di nol. Sediakan token tema gelap yang diuji kontrasnya.
- Pertahankan Plus Jakarta Sans, angka tabular, judul 28–32 px, isi 14–16 px, label minimal 12 px. Gunakan jarak kelipatan 4 px, panel radius 12 px dan garis tipis. Hilangkan gradasi besar dan kartu bersarang. Beri ruang paling luas untuk grafik atau peta utama.
- Sidebar 256/64 px dengan preferensi tersimpan, tooltip dan panel geser pada layar kecil. Kelompokkan Ringkasan, Tren, Peta, Negara dalam Eksplorasi. Kelompok Prediksi memuat Prediksi dan Model. Pipeline masuk Kualitas data. Pertahankan semua URL. Kanvas utama bersudut kiri atas membulat, topbar ringkas dengan toggle, lokasi dan periode tersedia.
- Gunakan satu baris status berisi cakupan, versi dan waktu publikasi. Bedakan “Data tersedia 2012–2016” dari “Run terakhir memeriksa 2 tahun”. Tampilkan peringatan lengkap saat ada kegagalan atau saat pengguna membuka detail. Penanda provisional hanya muncul bila 2024 relevan.
- Tulis “Estimasi jam penangkapan dari AIS” dengan penjelasan singkat tentang cakupan kapal. Tampilkan sitasi GFW, DOI dan lisensi di area yang dapat diakses di ponsel. Hindari klaim hasil tangkapan, stok ikan atau pelanggaran.

## Rancangan tujuh halaman

| Rute dan data dari /api | Fokus layar pertama | Detail dan interaksi |
| --- | --- | --- |
| / · meta, overview, trends/monthly, gears/distribution | Judul ringkas dan pilihan periode di kanan, status, enam KPI dalam grid 6/3/2. Tren 8 kolom dan distribusi alat tangkap 4 kolom. | Label boleh dua baris. Tampilkan satu temuan terhitung, misalnya bulan puncak dengan satuan. Klik ke Tren dengan periode sama. Sembunyikan pilihan periode yang identik. |
| /tren · trends/monthly, yearly, seasonality, anomalies | Grafik bulanan lebar dengan penanda anomali, judul sesuai filter, legenda dan keterangan ambang. | Perbandingan tahunan dan pola musiman di bawah. Tandai panel global saat filter bendera atau alat tangkap tidak berlaku. Jangan tumpangkan anomali global pada seri terfilter. |
| /peta · map/grid | Peta memenuhi sisa layar dengan legenda selalu terlihat, tahun, alat tangkap, resolusi aktual dan jumlah sel. | Panel detail saat sel dipilih, tombol kembali ke tampilan dunia, kontrol lanjutan untuk batas sel. Bedakan nol, tanpa data dan peta dasar gagal. Sertakan ringkasan teks. |
| /negara · flags/ranking | Batang horizontal peringkat teratas dengan nilai dan persentase. | Tabel terurut dan berpaginasi, header tetap. Jelaskan negara bendera kapal dan kelompok UNKNOWN. Gunakan penyebut total filter, jangan hitung dari satu halaman. |
| /prediksi · predictions/series, map, forecast | Aktual versus prediksi dengan batas validasi dan uji. Sertakan selisih total bertanda dan periode perhitungan. | Pisahkan evaluasi historis dan ramalan t+1. Tampilkan galat hanya bila aktual tersedia. Peta khusus model terpilih dan subset sel publikasi. Beri label terpisah saat pengguna mengganti model seri. |
| /model · predictions/models, importance | Tampilkan MAE uji model terpilih dan baseline terbaik beserta selisih. Urutkan grafik batang dari MAE terkecil. | Pisahkan kriteria pemilihan di validasi dari peringkat uji. Tabel n, RMSE, R², metrik log opsional, rincian kelompok sel dan fitur. Pertahankan nilai negatif. Letakkan metode dan batasan panjang di panel yang bisa dibuka. |
| /pipeline · pipeline/report, meta | Cakupan data aktif, run pengolahan, versi ML dan hasil rekonsiliasi terpisah. | Uraikan checks menjadi tabel nama, nilai silver, nilai gold, selisih dan status. Untuk years tampilkan dua daftar tahun. Rincian penolakan per tahun dan tautan Airflow. Hindari status sukses bila bukti belum tersedia. |

## Kontrak dan urutan kerja

- [ ] Audit rute di frontend/src/routes, tipe di frontend/src/api/schema.d.ts dan respons nyata. Catat filter yang didukung per panel. Pertahankan React, TanStack Router/Query/Table, shadcn/ui, Recharts dan MapLibre. Tidak ada perubahan schema, akses database, login atau deployment di 008.
- [ ] Bangun token, AppShell, PageHeader, CoverageBar, FilterBar, MetricStrip, ChartPanel dan komponen status bersama. Gunakan kontrol shadcn/ui. Simpan filter valid di URL, sertakan dalam query key, reset halaman tabel saat filter berubah. Batalkan permintaan peta usang.
- [ ] Kerjakan Dashboard dan Pipeline lebih dulu untuk memvalidasi hierarki dan keterbacaan data. Buat contoh desktop dan seluler sebelum menerapkan pola ke lima halaman lain.
- [ ] Lanjutkan Tren, Negara dan Peta. Pakai satu komponen peta untuk Prediksi. Sinkronkan ukuran setelah sidebar bergerak, tunggu sumber dan layer siap. Pertahankan atribusi peta.
- [ ] Selesaikan Model dan Prediksi. Hitung bias dari jumlah prediksi dibagi jumlah aktual dikurangi satu, hanya untuk pasangan bulan dan populasi yang sama. Bila aktual total nol tampilkan “Tidak terdefinisi”. Jangan menjumlahkan grup all dengan low/mid/high. Jika informasi belum ada di API, tampilkan keterbatasan dan catat kebutuhan di 009.
- [ ] Bedakan memuat, kosong, gagal, data parsial dan data lama. Pertahankan ukuran panel saat loading, tombol coba lagi per panel dan fokus keyboard yang terlihat. Format angka id-ID, unit tetap terlihat, tooltip menyediakan angka lengkap.

## Kriteria penerimaan

- [ ] Di frontend jalankan Bun lint, typecheck dan build melalui skrip package.json. Verifikasi manual semua rute pada lebar 390, 768, 1280 dan 1440 px. Tidak ada scroll horizontal halaman, label penting terpotong atau kontrol saling menutupi. Tabel lebar boleh bergulir dalam panel.
- [ ] Uji Tab, Escape, reset, tautan langsung, kembali/maju, kontras teks normal minimal 4,5:1 dan tampilan tanpa hover. Periksa angka terhadap API setelah pergantian filter cepat, periode kosong dan API gagal.
- [ ] Pada data tr2 pastikan halaman Model membedakan MAE validasi dan uji. Peta Prediksi menjelaskan batas 20.000 sel dan seri mencakup 864.648 sel. Angka berasal dari respons atau metadata yang terverifikasi, tidak ditanam di UI.
- [ ] Ambil screenshot penuh ketujuh rute desktop dan ponsel setelah data, font, grafik, peta dasar dan sel terlihat. Periksa langsung kedua peta dan bagian bawah halaman. Simpan perbandingan sebelum dan sesudah.

Risiko utama adalah ketidaksamaan cakupan antar-panel dan peta yang bergantung pada jaringan. Bila metadata terbatas, kurangi klaim pada panel. Sediakan gambar cadangan berlabel untuk presentasi jika tile eksternal gagal.

## Catatan implementasi & verifikasi (21 Desember 2026)

- Token visual Ocean Atlas (`#F5F8FA`, `#092635`, `#007681`, `#B45309` + mode gelap) diterapkan di `frontend/src/index.css`.
- Navigasi dikelompokkan (`Eksplorasi`, `Prediksi`, `Kualitas data`) di `nav.ts`/`sidebar.tsx`; `AppShell` memakai satu baris `CoverageBar` dengan `aria-live="polite"` menggantikan `PartialBanner`. Komponen usang `partial-banner.tsx` dan `kpi-card.tsx` dihapus dan diganti `coverage-bar.tsx` serta `metric-strip.tsx`.
- Ketujuh rute (`/`, `/tren`, `/peta`, `/negara`, `/prediksi`, `/model`, `/pipeline`) direfactor mengikuti rancangan, termasuk pemisahan evaluasi historis vs ramalan `t+1`, pembedaan `n_active_cells` vs `published_cell_count` dari `/api/meta`, peta klik-sematkan detail + tombol kembali ke dunia + deteksi gagal tile basemap, perbaikan `[object Object]` pada `/pipeline` menjadi tabel rekonsiliasi terstruktur, serta tabel statistik deskriptif tahunan & profil durasi/RSS.
- Verifikasi: `bun run lint`, `bun run typecheck`, `bun run build` lulus tanpa error; cek grep mengonfirmasi tidak ada `<select>`, `type="date"`, atau `confirm(` di `frontend/src`; ketujuh rute SPA melalui nginx mengembalikan HTTP `200`; `/api/meta` menampilkan `n_active_cells: 864648`, `max_publish_cells: 20000`, `published_cell_count: 20000` dari DB nyata.
- Belum dijalankan: audit visual screenshot penuh lintas lebar layar (390, 768, 1280, 1440 px) di browser nyata.
