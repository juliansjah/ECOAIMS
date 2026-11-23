# Reports v2 Router Patch — ECOAIMS

## Patch Summary

**Blocker B1**: Benchmarking v2 router (6 endpoint) tidak diregistrasi di `app_factory.py`.

### File Diubah

| File | Change | Lines |
|---|---|---|
| `api/app_factory.py` | Tambah import `benchmarking_v2_router` | +1 line (line 90) |
| `api/app_factory.py` | Tambah `app.include_router(benchmarking_v2_router)` | +1 line (line 389) |

### Sebelum Patch (import section, line 88-89):
```python
# Benchmarking v2 Dynamic Query, Snapshots & Regenerate API
from api.reports.benchmarking.router import router as benchmarking_router, v1_router as benchmarking_v1_router
```

### Sesudah Patch (import section, line 88-90):
```python
# Benchmarking v2 Dynamic Query, Snapshots & Regenerate API
from api.reports.benchmarking.router import router as benchmarking_router, v1_router as benchmarking_v1_router
from api.reports.benchmarking_v2.router import router as benchmarking_v2_router
```

### Sebelum Patch (registration, line 385-387):
```python
    app.include_router(benchmarking_router)
    app.include_router(benchmarking_v1_router)
    register_reports_files_routes(app, reports_dir=reports_dir)
```

### Sesudah Patch (registration, line 385-388):
```python
    app.include_router(benchmarking_router)
    app.include_router(benchmarking_v1_router)
    app.include_router(benchmarking_v2_router)
    register_reports_files_routes(app, reports_dir=reports_dir)
```

### Patch Verification

| Check | Result |
|---|---|
| `python3 -m py_compile api/app_factory.py` | ✅ COMPILE OK |
| Backend restart | ✅ Success (port 8008) |
| `/health` still returns 200 | ✅ `{"status":"ok"}` |

### Catatan

- **Minimal patch**: Hanya 2 line perubahan (1 import, 1 include_router).
- **Tidak ada perubahan logic**: Router eksisting (`benchmarking_v2_router`) sudah memiliki prefix `/api/v2/reports/benchmarking` dan semua endpoint sudah didefinisikan.
- **Tidak menyentuh domain frozen**: BMS, Precooling, Optimization, Supply/Demand Forecasting tidak diubah.
- **B2 sengaja belum disentuh**: `api/report_api.py` (standalone app) masih LEGACY.