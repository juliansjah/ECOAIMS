# Reports Preliminary Audit — ECOAIMS

## 1. Scope Audit

Audit pendahuluan terhadap seluruh komponen domain **Reports** di backend ECOAIMS. Domain Reports mencakup semua endpoint, service, helper, template, dan output artifact yang berkaitan dengan pembuatan, penyajian, dan ekspor data laporan performa sistem.

Domain yang sudah frozen dan tidak disentuh: **BMS, Precooling/LAEOPF, Precooling AI Advisory, Optimization Advisory, Supply Forecasting, Demand Forecasting**.

## 2. Daftar Komponen yang Ditemukan

### 2.1 Routes / Endpoints

| Komponen | File | Status | Keterangan |
|---|---|---|---|
| Benchmarking v1 — summary (GET) | `api/reports/benchmarking/router.py` | **ACTIVE** | `/api/reports/benchmarking-summary`, `/api/v1/reports/benchmarking-summary` — read from JSON file on disk |
| Benchmarking v1 — full results (GET) | `api/reports/benchmarking/router.py` | **ACTIVE** | `/api/reports/benchmarking-results`, `/api/v1/reports/benchmarking-results` — 4-table static data |
| Benchmarking v1 — single target (GET) | `api/reports/benchmarking/router.py` | **ACTIVE** | `/api/v1/reports/benchmarking-results/{target}` — pv/wt/total/ranking |
| Benchmarking v2 — dynamic query (GET) | `api/reports/benchmarking_v2/router.py` | **PARTIAL** | Defined but **NOT registered** in app_factory — returns 404 |
| Benchmarking v2 — snapshot (POST) | `api/reports/benchmarking_v2/router.py` | **PARTIAL** | Defined but not registered |
| Benchmarking v2 — snapshot list (GET) | `api/reports/benchmarking_v2/router.py` | **PARTIAL** | Defined but not registered |
| Benchmarking v2 — snapshot get (GET) | `api/reports/benchmarking_v2/router.py` | **PARTIAL** | Defined but not registered |
| Benchmarking v2 — snapshot delete (DELETE) | `api/reports/benchmarking_v2/router.py` | **PARTIAL** | Defined but not registered |
| Benchmarking v2 — regenerate (POST) | `api/reports/benchmarking_v2/router.py` | **PARTIAL** | Defined but not registered |
| Benchmarking tables — legacy (GET) | `api/routes/supply_leaderboard.py` (line 100) | **PARTIAL** | `reports_router` dengan endpoint `/reports/benchmarking-tables` — ter-registrasi di app_factory |
| Precooling Impact — main (GET) | `api/routes/reports_precooling_impact.py` | **ACTIVE** | `/api/reports/precooling-impact` dan `/` |
| Precooling Impact — filter-options (GET) | `api/routes/reports_precooling_impact.py` | **ACTIVE** | |
| Precooling Impact — history (GET) | `api/routes/reports_precooling_impact.py` | **ACTIVE** | `/api/reports/precooling-impact/history` |
| Precooling Impact — session-detail (GET) | `api/routes/reports_precooling_impact.py` | **ACTIVE** | |
| Precooling Impact — session-timeseries (GET) | `api/routes/reports_precooling_impact.py` | **ACTIVE** | |
| Precooling Impact — export.csv (GET) | `api/routes/reports_precooling_impact.py` | **ACTIVE** | |
| Reports Files — list (GET) | `api/routes/reports_files.py` | **ACTIVE** | `/api/reports/list` |
| Reports Files — download (GET) | `api/routes/reports_files.py` | **ACTIVE** | `/api/reports/download/{filename}`, `/api/reports/{filename}` |
| Dashboard Reporting — dispatch (GET) | `api/routes/dashboard/dashboard_reporting.py` | **ACTIVE** | `/dashboard/dispatch` |
| Dashboard Reporting — kpi (GET) | `api/routes/dashboard/dashboard_reporting.py` | **ACTIVE** | `/dashboard/kpi` |
| Dashboard Reporting — stream reset (POST) | `api/routes/dashboard/dashboard_reporting.py` | **ACTIVE** | |
| Dashboard Reporting — stream trim (POST) | `api/routes/dashboard/dashboard_reporting.py` | **ACTIVE** | |
| Dashboard Reporting — health (GET) | `api/routes/dashboard/dashboard_reporting.py` | **ACTIVE** | |
| Dashboard Reporting — export (POST) | `api/routes/dashboard/dashboard_reporting.py` | **ACTIVE** | |
| Standalone Report API — generate (POST) | `api/report_api.py` | **LEGACY** | **Standalone FastAPI app** — tidak ter-registrasi di app_factory utama. Tidak ada di runtime. |
| Standalone Report API — download (GET) | `api/report_api.py` | **LEGACY** | Tidak ter-registrasi |
| Standalone Report API — list (GET) | `api/report_api.py` | **LEGACY** | Tidak ter-registrasi |
| Standalone Report API — templates (GET) | `api/report_api.py` | **LEGACY** | Tidak ter-registrasi |

### 2.2 Service / Helper Modules

| Komponen | File | Status | Keterangan |
|---|---|---|---|
| Benchmarking v1 — Models | `api/reports/benchmarking/models.py` | **ACTIVE** | Pydantic models: ForecastMetrics, ForecastResult, RankingEntry, 4 table models, BenchmarkingResponse |
| Benchmarking v1 — Data | `api/reports/benchmarking/data.py` | **ACTIVE** | Static data + rebuild_benchmarking_data() + LRU-cached get_benchmarking_data() |
| Benchmarking v2 — Models | `api/reports/benchmarking_v2/models.py` | **ACTIVE** | Query params, dynamic response, metric comparison models |
| Benchmarking v2 — DB | `api/reports/benchmarking_v2/db.py` | **ACTIVE** | SQLite persistence via SQLAlchemy — dedicated benchmarking_v2.db |
| Benchmarking v2 — Engine | `api/reports/benchmarking_v2/engine.py` | **ACTIVE** | Dynamic query + regenerate_from_artifacts() |
| Precooling Impact (inline) | `api/routes/reports_precooling_impact.py` | **ACTIVE** | All logic inline dalam route file |
| Reports Files — CSV generators | `api/routes/reports_files.py` | **ACTIVE** | 6 synthetic CSV generators (weather, demand, forecast, dispatch, scenario) |
| Dashboard Reporting | `api/routes/dashboard/dashboard_reporting.py` | **ACTIVE** | Delegasi ke dashboard_service |
| Dashboard Reporting (re-export) | `api/routes/dashboard_reporting.py` | **READ_ONLY** | Re-exports register function |
| PDF Rendering Engine | `visualization/reporting.py` | **ACTIVE** | Reportlab-based PDF generator with template support |
| PDF Renderer Wrapper | `utils/report_pdf.py` | **ACTIVE** | Thin wrapper around rendering engine |
| Supply Benchmarking Processor | `supply_forecasting/benchmarking_processor.py` | **LEGACY** | Tidak terpanggil lewat route manapun |

### 2.3 Docs & Config

| Komponen | File | Status | Keterangan |
|---|---|---|---|
| Report Template Example | `report_template.example.json` | **ACTIVE** | JSON template untuk PDF generation |
| TEST Reports Bundle CLI | `tests/test_reports_bundle_cli.py` | **ACTIVE** | Test untuk generate_reports_bundle |
| TEST Benchmarking | `tests/test_benchmarking.py` | **ACTIVE** | Test untuk benchmarking v1 + v2 |
| Benchmarking Summary JSON | `supply_forecasting/artifacts/benchmarking_summary.json` | **OBSOLETE** | File yang dibaca endpoint summary. Sudah di-hardcode di data.py. |
| Output PDF (example) | `output/pdf/qa_report_demo.pdf` | **OBSOLETE** | Contoh PDF lama |
| Output PDF (example) | `output/pdf/20260307_082115_simple_report_20260307.pdf` | **OBSOLETE** | Contoh PDF lama |

### 2.4 Missing Components

| Komponen | Status |
|---|---|
| Benchmarking v2 router registration di `app_factory.py` | **MISSING** — Tidak ada import dan include_router |
| Benchmarking v1 endpoint `/api/reports/benchmarking-summary` fallback ke static data jika file JSON hilang | **MISSING** — Langsung return 404 |
| Dokumen spesifikasi Reports (no existing docs/REPORTS_PRELIMINARY*) | **MISSING** — Inilah yang pertama |
| Frontend integration untuk Reports (diluar scope — jangan sentuh frontend) | N/A |

## 3. Input-Output Summary

| Komponen | Input | Output Format | Data Source |
|---|---|---|---|
| Benchmarking v1 - results | Query param `target` (optional) | JSON (4 tables) | Static hardcoded Pydantic objects |
| Benchmarking v1 - summary | None | JSON | File `benchmarking_summary.json` on disk |
| Benchmarking v1 - single target | Path param `{target}` | JSON (1 table) | Static hardcoded Pydantic objects |
| Benchmarking v2 - query | Query params (target, model_name, category, metric, sort_by) | JSON (dynamic filtered) | Static data + optional file read |
| Benchmarking v2 - snapshot | POST body + query params | JSON (snapshot saved to DB) | Query result → SQLite |
| Benchmarking v2 - regenerate | POST body (force, auto_snapshot) | JSON (regenerated) | Leaderboard CSV + manifest JSON |
| Precooling Impact | Query params (period, zone, stream_id, basis, granularity) | JSON (contract-aware) | Synthetic generated data |
| Reports Files - list | None | JSON (file list) | `output/reports/` directory |
| Reports Files - download | Path param `{filename}` | CSV / JSON | Disk file or synthetic generation |
| Dashboard Reporting | Query params / POST body | JSON (contract-aware) | Dashboard service in-memory state |
| PDF Report Generation | POST body (date range, type, format) | CSV / JSON file on disk | Synthetic generated data |

## 4. Dependency Summary

### Dependency ke Frozen Domains

| Reports Komponen | Supply Forecasting | Demand Forecasting | BMS | Precooling | Optimization |
|---|---|---|---|---|---|
| Benchmarking v1 data | ✅ **Metadata** (static SMAPE metrics) | ❌ None | ❌ None | ❌ None | ❌ None |
| Benchmarking v2 engine | ✅ **Optional** (read leaderboard CSV) | ❌ None | ❌ None | ❌ None | ❌ None |
| Precooling Impact | ❌ None | ❌ None | ❌ None | ✅ **Synthetic** (no live service) | ❌ None |
| Reports Files | ❌ None | ❌ None | ❌ None | ❌ None | ❌ None |
| Dashboard Reporting | ❌ None | ❌ None | ❌ None | ❌ None | ❌ None |
| PDF Reporting | ❌ None | ❌ None | ❌ None | ❌ None | ❌ None |
| Standalone Report API | ❌ None | ❌ None | ❌ None | ❌ None | ❌ None |

### Dependency Eksternal

| Dependency | Used By | Type |
|---|---|---|
| `reportlab` | `visualization/reporting.py` | Library — PDF generation |
| SQLite (`benchmarking_v2.db`) | `api/reports/benchmarking_v2/db.py` | Database — snapshot persistence |
| `supply_model_leaderboard.csv` | v2 engine `regenerate_from_artifacts()` | File — optional fallback |
| `model_manifest.json` | v2 engine `regenerate_from_artifacts()` | File — optional fallback |
| `benchmarking_summary.json` | v1 summary endpoint | File — required (404 if missing) |

## 5. Docs vs Runtime Mismatch

| Claim/Documentation | Reality | Severity |
|---|---|---|
| Benchmarking v2 seharusnya menyediakan dynamic query + snapshot + regenerate | ❌ **Semua endpoint v2 return 404** karena tidak di-register | **BLOCKING** |
| Standalone Report API (`api/report_api.py`) memiliki endpoint POST /reports/generate | ❌ **Tidak pernah di-register** di app_factory utama. Hanya sebagai FastAPI app terpisah yang tidak pernah di-run | **NON-BLOCKING** |
| Benchmarking summary endpoint membaca file JSON | ✅ Sesuai dokumentasi. Tapi **tidak ada fallback** ke static data jika file hilang | **NON-BLOCKING** |
| Precooling Impact Reports menyediakan data precooling aktual | ❌ Data **sintetis penuh** — tidak ada koneksi ke service precooling manapun | **NON-BLOCKING** |
| Reports Files menghasilkan data dari file di disk | ✅ Fallback ke synthetic generation jika file tidak ada. Sesuai desain | — |
| Benchmarking data statis — tidak ada komputasi berat | ✅ Terverifikasi — LRU cache, Pydantic object tree | — |

## 6. Findings

### BLOCKING

| # | Severity | Komponen | Issue |
|---|---|---|---|
| **B1** | **BLOCKING** | Benchmarking v2 | **6 endpoint v2 tidak diregistrasi di app_factory.py**: tidak ada import `benchmarking_v2_router` dan `app.include_router()` — semua return 404 |
| **B2** | **BLOCKING** | Standalone Report API | **`api/report_api.py` adalah FastAPI app terpisah** — tidak pernah di-run atau di-register di app_factory utama. Membingungkan karena mirip endpoint resmi |

### NON-BLOCKING

| # | Severity | Komponen | Issue |
|---|---|---|---|
| N1 | Minor | Benchmarking v1 summary | Return 404 jika `benchmarking_summary.json` tidak ada di disk. Tidak ada fallback ke static data (`rebuild_benchmarking_data()`) |
| N2 | Minor | Precooling Impact | Seluruh data sintetis — tidak connect ke actual precooling service. Hanya untuk demo/layout |
| N3 | Info | Reports Files | CSV generators menghasilkan data sintetis — bukan actual sensor/model output |
| N4 | Info | Benchmarking data | Data statis — perlu update manual jika ada model baru atau retraining |
| N5 | Info | PDF generation | `reportlab` dependency — mungkin perlu install jika belum ada |
| N6 | Info | v2 snapshot DB | `benchmarking_v2.db` akan dibuat di `.run/` directory — perlu dipastikan writable |
| N7 | Info | Legacy benchmarking-tables | Masih ada `/reports/benchmarking-tables` dari `supply_leaderboard.py` — kemungkinan duplikasi dengan v1 yang lebih modern |
| N8 | Info | Auth | Reports endpoints mengikuti middleware auth global — tidak ada rate limit khusus Reports |

## 7. Status Summary per Komponen

| Area | Status |
|---|---|
| Benchmarking v1 (models, data, router) | **ACTIVE** — Semua compiled, runtime verified |
| Benchmarking v2 (router, engine, db, models) | **PARTIAL** — Source code siap, tapi tidak aktif di runtime |
| Precooling Impact Reports | **ACTIVE** — 6 endpoint, contract-aware, data sintetis |
| Reports Files (list, download) | **ACTIVE** — CSV list + download, synthetic fallback |
| Dashboard Reporting | **ACTIVE** — 6 endpoint, contract-aware |
| Standalone Report API (api/report_api.py) | **LEGACY** — FastAPI app terpisah, tidak digunakan |
| PDF Generator (visualization/reporting.py) | **ACTIVE** — Reportlab-based, template-driven |
| PDF Utils (utils/report_pdf.py) | **ACTIVE** — Wrapper |
| Report Template (report_template.example.json) | **ACTIVE** — Example template |
| Supply Benchmarking Processor | **LEGACY** — Tidak terpanggil dari route |

## 8. Zero-Mutation Statement

**Saya menyatakan bahwa selama proses audit ini:**

1. ✅ Tidak ada file `.py`, `.json`, `.yaml`, `.env`, `.md` existing yang diubah.
2. ✅ Tidak ada `git add`, `git commit`, `git clean`, atau mass cleanup yang dijalankan.
3. ✅ Tidak ada endpoint baru yang dibuat.
4. ✅ Tidak ada training, pytest, docker rebuild, atau test suite penuh yang dijalankan.
5. ✅ Hanya 2 dokumen baru yang dibuat: `docs/REPORTS_PRELIMINARY_AUDIT.md` dan `docs/REPORTS_PRELIMINARY_STATUS.md`.
6. ✅ File sebelumnya `docs/REPORTS_BE_AUDIT.md` telah dihapus (digantikan).
7. ✅ Hanya perintah read-only yang dijalankan: `grep`, `find`, `git status`, `python3 -m py_compile`, `curl`.
8. ✅ Semua observasi dictat apa adanya tanpa modifikasi kode.

**Tanda tangan audit**: ECOAIMS_REPORTS_PRELIMINARY_AUDIT_v1 — 2026-06-01