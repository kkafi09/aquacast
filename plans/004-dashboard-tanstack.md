# 004 — Dashboard (TanStack)

**Status:** Pending Review
**Bergantung pada:** 003 (kontrak OpenAPI)

## Konteks & Tujuan
Dashboard analitik perikanan berbasis TanStack, mengikuti standar UI kplan.

Non-goals: SSR, autentikasi, penyuntingan data.

## Spesifikasi Teknis

- Vite + React + TypeScript, runtime dan package manager Bun.
- **TanStack Router** (file-based, search params sebagai state filter), **TanStack Query** (fetch dan cache), **TanStack Table** (tabel ranking).
- Tipe API di-generate dari `openapi.json` (mis. `openapi-typescript`) agar kontrak tidak ditulis ulang manual.
- Tailwind + shadcn/ui, font Plus Jakarta Sans. Tanpa kontrol native: `Select`, `DatePicker`, `AlertDialog`, `Table`, `Progress` dari shadcn.
- Grafik: komponen chart shadcn (Recharts). Peta panas: MapLibre GL dengan layer grid.
- App shell: sidebar collapsible (`w-16` / `w-64`), konten dengan sudut kiri atas membulat, topbar dengan toggle.

### Halaman

| Route | Isi |
| :--- | :--- |
| `/` | Dashboard: hero header + period pills (rentang tahun), banner status pipeline, strip 6 KPI, split 8:4 (tren bulanan vs distribusi geartype), kartu akses modul |
| `/tren` | tren bulanan dan tahunan, filter flag dan geartype |
| `/negara` | tabel ranking flag (TanStack Table) dengan sort dan paginasi |
| `/peta` | peta panas grid 1°, filter tahun dan geartype |
| `/pipeline` | status run terakhir, laporan kualitas data per tahun (profil dan anomali), dan banner bila ada versi baru dataset |

Filter disimpan di URL search params sehingga tautan bisa dibagikan.

### Deploy
- Multi-stage Docker (Bun build → `nginx:alpine`), `try_files` untuk SPA, proxy `/api/` ke backend lewat `BACKEND_HOST` dan `BACKEND_PORT`.

## Checklist
- [ ] Scaffold frontend, Tailwind, shadcn, font
- [ ] AppShell dan routing
- [ ] Generator tipe dari OpenAPI
- [ ] Halaman dashboard dengan 6 KPI
- [ ] Halaman tren, negara, peta, pipeline
- [ ] Loading, empty, dan error state di tiap halaman
- [ ] `nginx.conf.template`, Dockerfile, healthcheck
- [ ] Uji komponen (Vitest) dan satu uji e2e alur filter

## Verifikasi & Acceptance
- `bun run typecheck`, lint, dan test lulus.
- Mengubah filter memperbarui URL dan data; refresh mempertahankan state.
- Tidak ada `<select>`, `<input type="date">`, atau `confirm()` native (dicek dengan grep di CI).
- Tampilan dicek di lebar mobile dan desktop.

## Risiko & Pertanyaan Terbuka
- Peta panas butuh tile dasar; gunakan style publik gratis atau tanpa basemap bila ada batasan.
- Keputusan TanStack Start (SSR) ditunda; SPA cukup untuk dashboard read-only.
