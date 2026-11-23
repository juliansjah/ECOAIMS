# Reports Preliminary Status — ECOAIMS

## Status Awal Domain Reports

**READY FOR DEEPER AUDIT** (dengan catatan)

Domain Reports memiliki fondasi yang solid dengan komponen ACTIVE yang sudah terverifikasi (Benchmarking v1, Precooling Impact, Reports Files, Dashboard Reporting, PDF Generator). Namun terdapat 2 BLOCKING issue yang perlu diselesaikan sebelum audit lebih dalam dapat dilanjutkan.

## Temuan Utama

### Positif
1. **Benchmarking v1 fully active** — Semua endpoint return 200, 4 tabel lengkap (PV, WT, Total, Ranking), metadata terisi, rows terstruktur dengan benar.
2. **Precooling Impact Reports active** — 6 endpoint berfungsi, contract-aware, data sintetis untuk demo.
3. **Reports Files active** — List + download endpoint berfungsi, fallback synthetic generation.
4. **Dashboard Reporting active** — 6 endpoint ter-registrasi.
5. **PDF generator siap** — Reportlab engine + template JSON sudah ada.
6. **Semua modul berkompilasi** — Tidak ada syntax error di 10 file Python domain Reports.
7. **Runtime aman untuk 8GB RAM** — Data statis, LRU cache, tidak ada komputasi berat.

### BLOCKING Issues
| # | Issue | Impact |
|---|---|---|
| **B1** | Benchmarking v2 router tidak diregistrasi di `app_factory.py` | 6 endpoint v2 (dynamic query, snapshot CRUD, regenerate) tidak bisa diakses — return 404 |
| **B2** | `api/report_api.py` adalah standalone FastAPI app terpisah | Endpoint generate report duplikat/membingungkan, tidak pernah di-run |

### NON-BLOCKING Issues
| # | Issue | Severity |
|---|---|---|
| N1 | Benchmarking summary endpoint tidak punya fallback jika file JSON hilang | Minor |
| N2 | Precooling Impact Reports data sintetis penuh (tidak connect ke service) | Minor |
| N3 | Reports Files CSV synthetic (bukan production data) | Info |
| N4 | Benchmarking data statis — perlu update manual untuk model baru | Info |
| N5 | `reportlab` dependency untuk PDF generation | Info |
| N6 | v2 snapshot DB directory `.run/` perlu writable | Info |
| N7 | Legacy endpoint `/reports/benchmarking-tables` duplikasi dengan v1 | Info |
| N8 | Tidak ada Reports-specific rate limiting | Info |

## Rekomendasi Langkah Berikutnya

### Prioritas Tinggi (sebelum deeper audit)
1. **Register benchmarking v2 router** di `app_factory.py` — controlled patch (< 5 lines):
   - Tambah import: `from api.reports.benchmarking_v2.router import router as benchmarking_v2_router`
   - Tambah: `app.include_router(benchmarking_v2_router)`
2. **Verifikasi endpoint v2** setelah registrasi — dynamic query, snapshot, regenerate.
3. **Dokumentasi `api/report_api.py`** — tandai sebagai LEGACY/ARCHIVE atau integrasikan jika diperlukan.

### Prioritas Menengah
4. **Tambahkan fallback** ke `rebuild_benchmarking_data()` di endpoint summary jika file JSON tidak ada.
5. **Hapus/archive duplicate** legacy endpoint `/reports/benchmarking-tables` dari `supply_leaderboard.py`.
6. **Verifikasi koneksi** Precooling Impact Reports ke actual service atau dokumentasikan sebagai synthetic-only.

### Prioritas Rendah
7. **Install `reportlab`** jika PDF generation diperlukan.
8. **Buat Reports frontend tab** (diluar scope — jangan sekarang).

## Ringkasan Visual

```
┌─────────────────────────────────────────────────────┐
│              REPORTS DOMAIN STATUS                   │
├─────────────────────────────────────────────────────┤
│                                                     │
│  Benchmarking v1     ████████████░░░░   ACTIVE      │
│  Benchmarking v2     ██████░░░░░░░░░░   PARTIAL     │
│  Precooling Impact   ████████████░░░░   ACTIVE      │
│  Reports Files       ████████████░░░░   ACTIVE      │
│  Dashboard Reports   ████████████░░░░   ACTIVE      │
│  Standalone API      ██░░░░░░░░░░░░░░   LEGACY      │
│  PDF Generator       ████████████░░░░   ACTIVE      │
│                                                     │
│  Blocking: 2 │ Non-blocking: 8 │ Zero mutation: ✅  │
└─────────────────────────────────────────────────────┘
```

## Catatan untuk Deeper Audit

Setelah kedua BLOCKING issue diselesaikan, deeper audit disarankan mencakup:
1. **Frontend Reports tab** (jika sudah waktunya)
2. **Integrasi data aktual** untuk Precooling Impact (bukan sintetis)
3. **Benchmarking data refresh** dari artifact terbaru (jika ada retraining)
4. **PDF generation end-to-end** dengan output produksi
5. **Export/historical snapshot** untuk compliance reporting

## Zero-Mutation Statement

✅ **Tidak ada file runtime yang diubah selama audit ini.** Semua observasi bersifat read-only. Hanya 2 dokumen baru yang dibuat: `docs/REPORTS_PRELIMINARY_AUDIT.md` dan `docs/REPORTS_PRELIMINARY_STATUS.md`. File `docs/REPORTS_BE_AUDIT.md` dari audit sebelumnya telah dihapus.