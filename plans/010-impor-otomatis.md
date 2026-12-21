# 010 · Impor tahunan, progres Airflow dan pembaruan dashboard

**Implemented (lokal, terverifikasi unit/integrasi tanpa E2E Airflow 2017 penuh)** · 21 Desember 2026 · Mengembangkan 001, 002, 003, 004, 006 dan 007. Gunakan desain [008](008-refactor-ui-aquacast.md) dan syarat integritas [009 P0](009-kesiapan-proyek-akhir.md).

## Pengalaman yang dituju

Operator memilih **Kelola data → Tambah tahun** dari halaman Pipeline. Ia mengunggah ZIP GFW atau memilih arsip lokal yang tersedia. Setelah unggahan diterima, semua tahap berikutnya berjalan otomatis. Menutup tab setelah penerimaan tidak membatalkan pekerjaan. Manajemen tetap bisa memakai laporan selama pemrosesan dan melihat hasil baru tanpa memuat ulang halaman atau membuka Airflow.

Contoh awal menggunakan data aktif 2012–2016 dan arsip fleet-monthly-csvs-10-v3-2017.zip sekitar 82 MiB. Arsip lokal berisi 12 entri dan lulus pemeriksaan CRC. Validasi sumber dan pemrosesan 2017 belum dilakukan.

| Tahap | Contoh tampilan | Bukti progres |
| --- | --- | --- |
| Transfer | Mengunggah data 2017 · 54 dari 82 MiB | Byte dari browser. Lewati untuk arsip lokal. |
| Antrean | Berkas diterima · Menunggu giliran | ID impor, waktu masuk dan status pemicu Airflow |
| Pemeriksaan | Memeriksa arsip dan kelengkapan bulan | Checksum, header, tahun dan bulan unik yang lulus |
| Pengolahan | Membersihkan data 2017 | Status task silver, lama berjalan, percobaan saat retry |
| Profil | Memeriksa kualitas data | Baris diterima dan ditolak setelah tersedia |
| Agregasi | Menggabungkan 2017 dengan data 2012–2016 | Status build_gold dan periode kandidat |
| Verifikasi | Mencocokkan total jam dan cakupan tahun | Hasil pemeriksaan per tabel dan kelengkapan |
| Publikasi | Data 2012–2017 tersedia · Lihat ringkasan | Versi gold sudah aktif dan terbaca dari API |
| Prediksi | Memperbarui prediksi · Data aktual sudah tersedia | Status terpisah untuk fitur, pelatihan, evaluasi dan publikasi ML |

Gunakan persentase hanya untuk byte terukur. Untuk Spark tampilkan nama tahap, tahap selesai dari total, waktu berjalan dan pembaruan terakhir. Hindari waktu selesai rekaan. Tracker ringkas tetap terlihat saat berpindah halaman, panel detail menampilkan riwayat langkah, pesan kesalahan yang dapat ditindaklanjuti dan opsi coba lagi. Tampilkan status dengan teks dan ikon serta umumkan perubahan tahap lewat aria-live. Setelah tab dimuat ulang, baca kembali pekerjaan aktif dari server. Jika koneksi terputus tampilkan “Status terakhir diketahui” dan waktu, lalu sambungkan kembali.

## Peran dan batas sistem

- Manajemen membaca dashboard dan status publikasi. Operator terautentikasi dapat mengunggah, memilih arsip lokal, memeriksa riwayat dan mencoba lagi. Batasi tindakan pada server. Tautan Airflow dan detail teknis khusus operator.
- FastAPI analitik tetap baca-saja sebagai dashboard_ro. Tambahkan layanan penerima impor kecil di Docker lokal di bawah pipeline/, diakses melalui jalur nginx /imports/. Layanan ini menulis berkas ke inbox terpisah, memiliki hak terbatas atas antrean impor dan memicu DAG yang diizinkan melalui API Airflow internal. Kredensial Airflow tetap di server. Pisahkan tabel internal dari ops karena ops saat ini memberi akses baca default kepada dashboard_ro. Publikasikan hanya status aman lewat ops.
- Gunakan sesi operator lokal dengan cookie HttpOnly, proteksi CSRF dan batas percobaan. Konfigurasi rahasia di .env. Impor dinonaktifkan jika autentikasi operator belum dikonfigurasi. Dashboard pembaca tetap tersedia. Tahap ini mengasumsikan browser dapat menjangkau layanan lokal. Akses publik dan penempatan layanan jarak jauh di luar cakupan.
- Untuk versi pertama dukung ZIP tahunan resmi GFW v3 dari katalog 2012–2024. Tahun baru di luar katalog, CSV per bulan, koreksi tahun aktif dan format lain perlu kebijakan sumber tersendiri. Tidak ada pemantauan otomatis rilis Zenodo.

## Kontrak dan keandalan

1. **Penerimaan.** GET /imports/catalog menawarkan ID arsip yang dikenal, tahun, ukuran dan status. POST /imports/jobs menerima satu berkas multipart atau ID arsip, mengembalikan 202 dan job_id setelah tersimpan. Kirim kunci idempotensi. Nginx mengatur batas ukuran dan timeout khusus jalur ini. Alirkan ke berkas sementara, batasi ukuran, hitung SHA-256, lalu rename atomik. Jangan menerima path klien. Transfer yang putus sebelum diterima tidak memicu DAG. Bersihkan berkas sementara kedaluwarsa.
2. **Antrean.** Simpan job dan riwayat perubahan di PostgreSQL lokal melalui DDL pipeline/sql/. Catat ID, tahun, hash, operator, tahap, attempt, waktu, run_id, versi asal dan keluaran, serta kode kesalahan. Gunakan antrean persisten dan dispatcher ringan dengan klaim atomik, retry terbatas dan ID run deterministik per percobaan. Pulihkan antrean setelah restart dengan mencocokkan run Airflow. Berkas identik yang sedang diproses mengembalikan job lama. Tahun aktif identik menjadi “Sudah tersedia”. Tolak berkas berbeda untuk tahun aktif dengan 409. POST /imports/jobs/{id}/retry khusus kegagalan yang dapat diulang.
3. **Ingest.** Pertahankan dua DAG. Tambah sumber upload dan referensi job ke gfw_pipeline, tanpa mengirim berkas lewat XCom. Pakai katalog terverifikasi yang tersimpan untuk demo offline atau ambil metadata resmi bila diperlukan. Validasi checksum resmi, batas ukuran hasil ekstraksi, nama aman, 12 CSV unik, header, tanggal, tahun dan isi setiap bulan. Jangan diam-diam mengganti unggahan gagal dengan unduhan Zenodo. Semua logika data di pipeline/. Jika ada tahun yang terlewat, tampilkan tahun yang perlu dilengkapi dahulu.
4. **Publikasi.** Olah silver hanya untuk tahun baru di ruang kerja per job. Susun ulang gold dari daftar eksplisit partisi aktif ditambah kandidat. Jangan membaca semua year=* tanpa manifest. Wajibkan keberhasilan tahap sebelumnya, cakupan lengkap dan rekonsiliasi sebelum swap. Laporan kegagalan tetap berjalan dan tidak boleh menutupi status gagal. Aktifkan manifest, versi gold dan status publikasi dalam transaksi yang sama. Lindungi jalur manual dan otomatis dari penulisan bersamaan, termasuk saat ML membaca snapshot. Gunakan satu antrean publikasi dan pool heavy satu slot. Kegagalan sebelum swap mempertahankan versi lama. Setelah swap, pemulihan membaca versi yang sudah terbit tanpa swap kedua.
5. **Status.** GET /api/pipeline/status mengembalikan job_id, year, stage, state, completed_steps, total_steps, started_at, updated_at, attempt, message, gold_version, ml_version dan ml_source_gold_version. GET /imports/jobs/{id} untuk rincian operator. Gunakan event bertimestamp dari pipeline dan rekonsiliasi dengan status task Airflow untuk queued, running, retrying, failed dan succeeded. Status tidak mengikuti cache versi analitik. Catat kegagalan saat pemicu belum berhasil dan sediakan pemulihan bila Airflow mati.
6. **Pembaruan otomatis.** Satu pemantau TanStack Query di AppShell membaca status setiap 3 detik ketika aktif dan 15 detik ketika idle pada tab terlihat. Segarkan saat fokus kembali. Saat versi gold berganti, batalkan respons lama, muat ulang metadata dan kueri terkait dengan kunci versi baru. Sinkronkan cache FastAPI dengan versi yang dipublikasikan. Tampilkan data lama berlabel sampai panel baru konsisten. Filter Semua dan Tahun terbaru mengikuti 2017. Pilihan eksplisit 2016 tetap, dengan tombol “Lihat 2017”. Jika pembacaan gagal setelah publikasi, tampilkan “Data telah terbit, tampilan belum diperbarui” dan ulangi pembacaan.
7. **ML otomatis terpisah.** Setelah gold terbit, picu gfw_train sekali untuk versi itu. Catat ID gold asal dan pastikan masih cocok saat publikasi. Untuk contoh 2017 gunakan konfigurasi demo bergulir dengan akhir latih 2015, validasi 2016, uji 2017 dan ramalan Januari 2018 setelah semua bulan tersedia. Simpan hasil tr2 sebagai pembanding terpisah. Untuk eksperimen final pertahankan split tetap 009 dan pisahkan 2024 provisional. Jika data belum cukup, beri alasan penundaan. Jika ML gagal, data aktual tetap aktif, tandai prediksi lama dengan periodenya dan izinkan retry ML saja. Jangan tampilkan prediksi lama sebagai hasil versi baru.

## Tahapan implementasi dan verifikasi manual

- [ ] Selesaikan gate 009 P0, manifest, penguncian dan status versi. Verifikasi data lama aman saat satu bulan hilang, ZIP rusak atau gate gagal.
- [ ] Implementasikan akun operator, inbox, katalog, dispatcher dan pemicu. Periksa unggah ganda, tahun konflik, akses tanpa izin, transfer putus, antrean dua job serta restart saat Airflow belum tersedia.
- [ ] Sambungkan UI 008 dan endpoint status. Buka dua tab sebagai operator dan manajemen. Unggah 2017, pindah halaman, muat ulang tab operator setelah 202 dan verifikasi progres berlanjut tanpa klik tambahan.
- [ ] Pastikan dashboard lama tetap dapat digunakan selama proses. Setelah publikasi, target tab aktif mendeteksi versi baru dalam 20 detik pada jaringan lokal sehat. Periksa KPI, tren, peta, negara, tahun dan laporan kualitas terhadap PostgreSQL. Uji filter tetap dan otomatis. Pastikan tidak ada penjumlahan ganda.
- [ ] Verifikasi jalur ML berhasil, tertunda dan gagal terpisah. Ulangi impor identik tanpa duplikasi run atau versi. Catat waktu tiap tahap, hasil, versi dan screenshot demo. Jalankan lint, typecheck, build dan tes anti-kebocoran sesuai konvensi proyek.

## Catatan implementasi & verifikasi (21 Desember 2026)

- **Database & RBAC:** schema internal `imports` (`jobs`, `job_events`, `operator_sessions`) dibuat lewat `pipeline/sql/imports.sql`, dan status publik aman lewat `ops.pipeline_status`. Peran `import_worker` dikonfigurasi di `db.py` (`db-init`). Verifikasi PostgreSQL nyata: `dashboard_ro` ditolak akses ke `imports.jobs` (`InsufficientPrivilege`) dan ditolak menulis ke `gold` (`ReadOnlySqlTransaction`); `import_worker` ditolak menulis ke `gold` dan `ml` (`InsufficientPrivilege`), dapat membaca `imports.jobs` dan `ops.pipeline_status`.
- **Layanan importer:** `pipeline/src/pipeline/importer/` (`config.py`, `auth.py`, `catalog.py`, `storage.py`, `airflow_client.py`, `dispatcher.py`, `app.py`) dengan `pipeline/Dockerfile.importer` ringan (tanpa Spark/JDK/ML), service `importer` di `docker-compose.yml` (`profiles: ["imports"]`, `0.5 CPU`, `192m RAM`), proxy `/imports/` dinamis di `frontend/nginx.conf.template`, serta fallback `_active_gold` untuk gold lama tanpa kolom `manifest`.
- **API & UI:** endpoint `/api/pipeline/status` tanpa cache (menyelaraskan `VersionedCache`), `usePipelineStatusMonitor` di `AppShell` (polling 3 dtk aktif / 15 dtk idle saat tab terlihat), serta panel operator `ImportManager` di `/pipeline` (login shadcn `Dialog`, unggah ZIP dengan progres byte XHR, katalog lokal 2012–2024, riwayat job & event, coba lagi/ulangi ML).
- **Verifikasi runtime:**
  - Mode nonaktif (tanpa `OPERATOR_*`): `/imports/health` → `{"status":"disabled"}`, `/imports/auth/me` → `{"enabled":false,"authenticated":false}`, `/imports/catalog` → `503 imports_disabled`.
  - Mode aktif (TestClient terhadap PostgreSQL lokal): `unauth_catalog_401`, `login_rate_limit_429`, `login_httponly_cookie_and_csrf`, `catalog_2012_2016_active_2017_available`, `missing_csrf_403`, `already_available_2016`, `enqueue_2017_202`, `dedup_2017_200`, `missing_prior_year_409`, `logout_200` seluruhnya lulus; data uji dan inbox sementara dibersihkan kembali.
  - Seluruh stack lokal dihentikan (`docker compose --profile imports stop`) setelah verifikasi agar RAM bebas.
- **Belum dijalankan:** alur E2E impor 2017 nyata melalui Airflow `gfw_pipeline` → publikasi → `gfw_train` (memerlukan giliran RAM host untuk Airflow + Spark) dan uji manual dua tab browser sekaligus.
