# OPTIMIZATION ADVISORY ENDPOINT SKETCH
**File:** `docs/OPTIMIZATION_ADVISORY_ENDPOINT_SKETCH.md`
**Date:** 2026-06-01
**Status:** Docs-only — no runtime implementation

---

## 1. Tujuan

Mendefinisikan endpoint **docs-only** untuk Optimization Advisory Layer.
Endpoint ini akan menjadi **advisory-only** (sama seperti Precooling AI advisory),
tidak mengontrol equipment secara langsung.

---

## 2. Endpoint Definition

### `GET /api/v5/optimization/advisory/status`

**Purpose:** Cek status semua komponen input yang dibutuhkan.

**Response Schema (`OptimizationAdvisoryStatus`):**

```python
class ComponentStatus(BaseModel):
    available: bool
    last_check_at: str | None = None
    error: str | None = None

class OptimizationAdvisoryStatus(BaseModel):
    status: str = "ok"
    components: dict[str, ComponentStatus] = {
        "supply_forecast": ComponentStatus(available=False),
        "demand_forecast": ComponentStatus(available=False),
        "battery_state": ComponentStatus(available=False),
        "weather": ComponentStatus(available=False),
        "precooling_advisory": ComponentStatus(available=False),
        "optimizer_engine": ComponentStatus(available=False),
    }
    all_components_ready: bool = False
    last_full_check_at: str | None = None
    advisory_endpoint: str = "/api/v5/optimization/advisory"
```

**Response Example (200 OK):**
```json
{
  "status": "ok",
  "components": {
    "supply_forecast": {"available": true, "last_check_at": "2026-06-01T10:00:00Z", "error": null},
    "demand_forecast": {"available": true, "last_check_at": "2026-06-01T10:00:00Z", "error": null},
    "battery_state": {"available": true, "last_check_at": "2026-06-01T10:00:00Z", "error": null},
    "weather": {"available": true, "last_check_at": "2026-06-01T10:00:00Z", "error": null},
    "precooling_advisory": {"available": true, "last_check_at": "2026-06-01T10:00:00Z", "error": null},
    "optimizer_engine": {"available": true, "last_check_at": "2026-06-01T10:00:00Z", "error": null}
  },
  "all_components_ready": true,
  "last_full_check_at": "2026-06-01T10:00:00Z",
  "advisory_endpoint": "/api/v5/optimization/advisory"
}
```

---

### `POST /api/v5/optimization/advisory`

**Purpose:** Dapatkan rekomendasi optimization advisory berdasarkan kondisi terkini.

#### Input Schema (`OptimizationAdvisoryInput`)

```python
class PlanningWindow(BaseModel):
    start_utc: str = Field(..., description="Start of planning window (ISO-8601)")
    end_utc: str = Field(..., description="End of planning window (ISO-8601)")
    horizon_hours: int = Field(default=24, ge=1, le=48)

class OptimizationAdvisoryInput(BaseModel):
    request_id: str = Field(default_factory=lambda: uuid4().hex)
    timestamp_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    
    # Planning window
    planning_window: PlanningWindow = Field(default_factory=lambda: PlanningWindow(
        start_utc=datetime.now(timezone.utc).isoformat(),
        end_utc=datetime.now(timezone.utc).isoformat(),
        horizon_hours=24,
    ))
    
    # Policy selection
    policy: str = Field(default="cost_opt", description="One of: always_on, cost_opt, green, comfort_first")
    
    # Override flags
    force_supply_refresh: bool = False
    force_demand_refresh: bool = False
    
    # Optional overrides (jika FE ingin provide data sendiri)
    supply_overrides: dict[str, Any] | None = None
    demand_overrides: dict[str, Any] | None = None
    battery_overrides: dict[str, Any] | None = None
    weather_overrides: dict[str, Any] | None = None
    precooling_overrides: dict[str, Any] | None = None
    
    # Occupancy schedule (jika FE punya)
    occupancy_start_utc: str | None = None
    occupancy_end_utc: str | None = None
    occupancy_type: str = "office"
```

#### Output Schema (`OptimizationAdvisoryOutput`)

```python
class DispatchStrategySummary(BaseModel):
    strategy: str = Field(..., description="Optimal strategy name")
    battery_dispatch_kw: list[float] = Field(default_factory=list)
    grid_import_kw: list[float] = Field(default_factory=list)
    re_usage_pct: float = 0.0
    estimated_cost_rp: float = 0.0
    estimated_emissions_kgco2: float = 0.0

class OptimizationAdvisoryOutput(BaseModel):
    request_id: str
    timestamp_utc: str
    
    # Core decision
    should_optimize: bool
    confidence: float = Field(..., ge=0, le=1)
    dispatch_strategy: DispatchStrategySummary | None = None
    
    # Context
    supply_summary: dict[str, Any] | None = None
    demand_summary: dict[str, Any] | None = None
    battery_summary: dict[str, Any] | None = None
    precooling_advisory: dict[str, Any] | None = None
    
    # Advisory
    advisory_note: str = ""
    fallback_used: bool = False
    model_version: str = "advisory-phase1"
    
    # Component health
    component_status: dict[str, bool] = {}
```

**Response Example (200 OK):**
```json
{
  "request_id": "abc123",
  "timestamp_utc": "2026-06-01T10:00:00Z",
  "should_optimize": true,
  "confidence": 0.87,
  "dispatch_strategy": {
    "strategy": "cost_opt",
    "battery_dispatch_kw": [-15.0, -15.0, 0.0, 10.0, 20.0, ...],
    "grid_import_kw": [120.0, 130.0, 95.0, ...],
    "re_usage_pct": 68.5,
    "estimated_cost_rp": 2450000,
    "estimated_emissions_kgco2": 312.0
  },
  "supply_summary": {
    "total_pv_kwh": 450.0,
    "total_wt_kwh": 120.0,
    "re_confidence": 0.82
  },
  "demand_summary": {
    "total_hvac_kwh": 850.0,
    "total_other_kwh": 320.0,
    "total_kwh": 1170.0,
    "demand_confidence": 0.85
  },
  "battery_summary": {
    "soc_pct": 65.0,
    "available_capacity_kwh": 52.0,
    "charge_power_kw": 30.0,
    "discharge_power_kw": 30.0
  },
  "precooling_advisory": {
    "should_precool": true,
    "target_setpoint_c": 22.5,
    "precooling_window": "06:00-08:00"
  },
  "advisory_note": "Optimal: gunakan baterai saat puncak siang (12:00-14:00), charge dari RE pagi.",
  "fallback_used": false,
  "model_version": "advisory-phase1",
  "component_status": {
    "supply": true,
    "demand": true,
    "battery": true,
    "weather": true,
    "precooling": true,
    "optimizer": true
  }
}
```

---

## 3. Adapter Pattern (Internal)

Endpoint advisory akan menggunakan **internal HTTP calls** ke endpoint yang sudah ada,
bukan memanggil Python class langsung.

### Flow:

```
POST /api/v5/optimization/advisory
         │
         ▼
  OptimizationInputAggregator
         │
         ├── GET  http://localhost:8008/api/v1/forecast/supply/predictions/production
         ├── POST http://localhost:8008/ai/forecast/multi-end-use/multi-step
         ├── GET  http://localhost:8008/api/bms/summary
         ├── GET  http://localhost:8008/api/v1/weather/aws/latest
         ├── POST http://localhost:8008/api/v5/precooling/ai-decision  (×24-48 untuk tiap jam)
         │
         ▼
  Build OptimizationAdvisoryInput dari aggregated data
         │
         ▼
  Panggil optimizer dispatch dengan input yang sudah di-map
         │
         ▼
  Return OptimizationAdvisoryOutput
```

### Kenapa internal HTTP call, bukan direct import?
- **Isolasi** — endpoint advisory tidak bergantung pada internal class optimizer
- **Resilience** — jika satu komponen error, yang lain tetap bisa jalan
- **Consistency** — format response sama seperti yang diterima FE
- **Testability** — bisa di-test dengan mock HTTP server

---

## 4. Fallback Strategy

| Komponen Gagal | Fallback Action | Confidence Impact |
|----------------|----------------|-------------------|
| Supply forecast | Gunakan rata-rata historis PV/WT per jam | -0.15 |
| Demand forecast | Gunakan rata-rata historis demand per jam | -0.15 |
| BMS | Gunakan spec statis (SOC=50%, power=30kW) | -0.10 |
| Weather | Gunakan data dari timestamp terakhir yang tersedia | -0.10 |
| Precooling AI | Skip precooling advisory (None) | -0.05 |
| Optimizer engine | Return rule-based recommendation | -0.20 |

Jika confidence turun di bawah 0.5 → `should_optimize: false` + advisory note "Insufficient data confidence".

---

## 5. File yang Dibutuhkan

### File Baru:
1. **`backend/optimization_adapter.py`** (~200 baris)
   - `class OptimizationInputAggregator`
   - `async def aggregate_inputs(planning_window) → OptimizationAdvisoryInput`
   - `async def check_component_status() → dict[str, bool]`

2. **`api/routes/optimization_advisory_api.py`** (~300 baris)
   - `GET /api/v5/optimization/advisory/status`
   - `POST /api/v5/optimization/advisory`
   - Pydantic schemas (inline)

### File yang Dimodifikasi (minor):
3. **`api/routes/__init__.py`** (+2 baris)
   - Import `router as optimization_advisory_router`
   - Tambah ke `__all__`

4. **`api/app_factory.py`** (+2 baris)
   - Import router
   - `app.include_router(optimization_advisory_router)`

### Total: 4 file baru + 2 edit minor = NOL perubahan ke runtime logic yang sudah ada.

---

## 6. Catatan Penting

- ✅ **TIDAK** mengubah `optimizer/adaptive_control.py`
- ✅ **TIDAK** mengubah `api/routes/optimizer_dispatch.py`
- ✅ **TIDAK** mengubah `api/routes/optimizer_simple.py`
- ✅ **TIDAK** mengubah precooling engine files
- ✅ **TIDAK** mengubah BMS runtime
- ✅ **TIDAK** mengubah frontend
- ✅ **TIDAK** retrain model
- ✅ **TIDAK** refactor besar
- ⏸️ **Endpoint ini docs-only — belum diimplementasikan**
