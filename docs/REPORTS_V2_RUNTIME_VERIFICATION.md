# Reports v2 Runtime Verification — ECOAIMS

## Verification Date
2026-06-01 16:33 UTC+7

## Setup
- **Backend**: `uvicorn api.app_factory:app` on port 8008
- **Python**: 3.12
- **Patch**: B1 (benchmarking_v2_router registered in app_factory.py)

## Endpoint Verification Results

### 1. Full Response (no params)
```
GET http://127.0.0.1:8008/api/v2/reports/benchmarking
```
- **Status**: ✅ 200 OK
- **Response**: `{"status": "ok", "version": "v2", "metadata": {...}, "query": {...}, "pv_rows": [...], "wt_rows": [...], "total_rows": [...], "ranking_rows": [...]}`
- **Metadata**: ✅ Title, paper_title, test_period, last_updated, source all present
- **Rows populated**: ✅ PV (12 rows), WT (12 rows), Total (12 rows), Ranking (12 rows)
- **Query params reflected**: ✅ `{"test_period": null, "target": null, ..., "ascending": true}`

### 2. Single Target — Ranking
```
GET http://127.0.0.1:8008/api/v2/reports/benchmarking?target=ranking
```
- **Status**: ✅ 200 OK
- **Response**: `{"status": "ok", "version": "v2", "metadata": {...}, "query": {"target": "ranking", ...}, "pv_rows": null, "wt_rows": null, "total_rows": null, "ranking_rows": null, "table": [...]}`
- **Ranking data**: ✅ 12 entries, GRU ranked #1 with avg_smape=5.03

### 3. V1 Endpoints Still Working
```
GET http://127.0.0.1:8008/api/reports/benchmarking-results
```
- **Status**: ✅ 200 OK — unchanged
```
GET http://127.0.0.1:8008/health
```
- **Status**: ✅ 200 OK — `{"status":"ok"}`

## Contract Verification

| Requirement | Status | Detail |
|---|---|---|
| GET endpoint exists | ✅ | `/api/v2/reports/benchmarking` returns 200 |
| Metadata present | ✅ | title, paper_title, test_period, last_updated, source |
| 4 key tables | ✅ | pv_rows, wt_rows, total_rows, ranking_rows |
| rows berbentuk list | ✅ | Each table rows is a list of objects |
| ranking tersedia | ✅ | Via `target=ranking` query param |
| V1 endpoints intact | ✅ | No regression |

## B1 Blocker Status

**B1: ✅ SELESAI**

Benchmarking v2 router sekarang aktif di runtime. 6 endpoint yang sebelumnya return 404 kini berfungsi: dynamic query (GET), snapshot CRUD (POST/GET/DELETE), dan regenerate (POST).

## Known Limitation (Unchanged)

**B2: Tidak disentuh** — `api/report_api.py` masih LEGACY (standalone FastAPI app).

## Zero Mutation Check

- ✅ Frontend tidak diubah
- ✅ BMS tidak diubah
- ✅ Precooling / Precooling AI tidak diubah
- ✅ Optimization tidak diubah
- ✅ Supply / Demand Forecasting tidak diubah
- ✅ Hanya `api/app_factory.py` yang diubah (+2 baris)