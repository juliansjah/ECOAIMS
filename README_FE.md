# ECOAIMS Frontend (FE) - Ringkas dari Repo Backend

Dokumen ini merangkum cara menjalankan dan mengoperasikan Frontend (Dash) ketika Anda sedang berada di repo backend.

Dokumen FE yang lebih lengkap ada di repo FE: `ECOAIMS_Adv_FE v-4/ecoaims_frontend/README.md`.

## Quickstart FE (Dashboard) - arahkan ke BE kanonik
Prasyarat: backend (FastAPI) berjalan di http://127.0.0.1:8008.

Jalankan FE dari repo FE:

```bash
ECOAIMS_API_BASE_URL=http://127.0.0.1:8008 \
ECOAIMS_DASH_HOST=127.0.0.1 \
ECOAIMS_DASH_PORT=8050 \
./ecoaims_frontend_env/bin/python -m ecoaims_frontend.app
```

Buka:
- UI: http://127.0.0.1:8050/
- Runtime: http://127.0.0.1:8050/__runtime

## Doctor Stack (disarankan setelah restart/perubahan BE)
Tujuan: memastikan FE menunjuk backend yang benar, registry kontrak segar, dan runtime FE sehat.

Jalankan dari repo FE:

```bash
BACKEND=http://127.0.0.1:8008 make -C "<PATH_KE_REPO_FE>" doctor-stack
```

## Catatan UX Scope (Precooling)
- Tab Precooling / LAEOPF: scope operasi (monitor/simulate/apply).
- Settings -> Precooling: scope konfigurasi (load/validate/save/apply/reset).
Tidak ada auto-lock antar-tab (by design).

Sinkronisasi scope bersifat eksplisit di Settings -> Precooling:
- indikator scope operasi
- tombol Salin scope dari Precooling dan Gunakan scope ini di Precooling
- guard-rails: tombol use disabled bila scope belum valid + tooltip alasan + feedback text

## Guard-rails Apply Recommendation (Precooling / LAEOPF)
Tombol Apply Recommendation disabled bila belum memilih 1 candidate pada tabel Candidate Ranking, dan menampilkan tooltip alasan.

## Kontrak runtime & mismatch
FE membaca kontrak runtime dari BE melalui /api/contracts/index dan /api/contracts/{manifest_id}.
Jika UI Home menampilkan mismatch, cek base_url di runtime FE dan jalankan doctor-stack.
