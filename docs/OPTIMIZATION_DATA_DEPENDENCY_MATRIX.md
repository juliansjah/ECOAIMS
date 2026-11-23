# OPTIMIZATION DATA DEPENDENCY MATRIX
**File:** `docs/OPTIMIZATION_DATA_DEPENDENCY_MATRIX.md`
**Date:** 2026-06-01
**Phase:** Code Inventory Review (no runtime patches)

---

## 1. Dependency Overview

Matrix ini memetakan **setiap field input** yang dibutuhkan oleh Optimization Advisory
ke **sumber data yang ada**, menunjukkan:
- ✅ READY — field tersedia langsung dari endpoint yang sudah live
- ⚠️ NEEDS ADAPTER — field tersedia tapi perlu transformasi format
- 🔷 NEEDS NEW CONTRACT — field belum punya endpoint/schema
- ❌ NOT AVAILABLE — field belum tersedia sama sekali

---

## 2. Data Dependency Matrix

### 2.1 Supply Forecast Fields

| Field | Type | Required | Source Endpoint | Status | Adapter Needed |
|-------|------|----------|-----------------|--------|----------------|
| `pv_kw[]` | array[float] | YES | `GET /api/v1/forecast/supply/predictions/production` | ✅ READY | Parse array dari response JSON |
| `wt_kw[]` | array[float] | YES | `GET /api/v1/forecast/supply/predictions/production` | ✅ READY | Parse array dari response JSON |
| `ensemble_total_kw[]` | array[float] | NO | `GET /api/v1/forecast/supply/predictions/production` | ✅ READY | Optional — bisa dihitung dari pv+wt |
| `re_confidence` | float (0-1) | YES | Derived dari pv_kw + wt_kw | ⚠️ NEEDS ADAPTER | Hitung dari std/mean ratio |
| `timestamp[]` | array[string] | YES | `GET /api/v1/forecast/supply/predictions/production` | ✅ READY | Sama dari response |

### 2.2 Demand Forecast Fields

| Field | Type | Required | Source Endpoint | Status | Adapter Needed |
|-------|------|----------|-----------------|--------|----------------|
| `hvac_kw[]` | array[float] | YES | `POST /ai/forecast/multi-end-use/multi-step` | ✅ READY | Extract dari response per-end-use |
| `lighting_kw[]` | array[float] | YES | `POST /ai/forecast/multi-end-use/multi-step` | ✅ READY | Extract dari response per-end-use |
| `pump_kw[]` | array[float] | YES | `POST /ai/forecast/multi-end-use/multi-step` | ✅ READY | Extract dari response per-end-use |
| `other_kw[]` | array[float] | YES | Derived (sum lighting+pump+other) | ⚠️ NEEDS ADAPTER | Aggregate non-HVAC |
| `total_kw[]` | array[float] | YES | Derived (sum all end-uses) | ⚠️ NEEDS ADAPTER | Sum HVAC + other |
| `demand_confidence` | float (0-1) | YES | Derived / fallback | ⚠️ NEEDS ADAPTER | Fallback 0.85 atau dari historical error |
| `timestamp[]` | array[string] | YES | `POST /ai/forecast/multi-end-use/multi-step` | ✅ READY | Sama dari response |

### 2.3 Battery State Fields

| Field | Type | Required | Source Endpoint | Status | Adapter Needed |
|-------|------|----------|-----------------|--------|----------------|
| `soc_pct` | float (0-100) | YES | `GET /api/bms/summary` → `soc` | ✅ READY | Convert SOC (0-1) → SOC_PCT (0-100) |
| `power_limit_charge_kw` | float | YES | `battery/config.py` → `SiteBESSSpec.max_charge_kw` | ✅ READY | Static from spec (30 kW) |
| `power_limit_discharge_kw` | float | YES | `battery/config.py` → `SiteBESSSpec.max_discharge_kw` | ✅ READY | Static from spec (30 kW) |
| `available_capacity_kwh` | float | YES | `battery/config.py` → `SiteBESSSpec.capacity_kwh` | ✅ READY | Static from spec (80 kWh) |
| `soc_min_safe` | float | YES | `battery/config.py` → `SiteBESSSpec.min_soc` | ✅ READY | Static from spec (20%) |
| `soc_max_safe` | float | YES | `battery/config.py` → `SiteBESSSpec.max_soc` | ✅ READY | Static from spec (80%) |
| `power_flow_kw[]` | array[float] | NO | NOT AVAILABLE | ❌ NOT AVAILABLE | Tidak ada history sub-hourly |
| `soc_history[]` | array[float] | NO | NOT AVAILABLE | ❌ NOT AVAILABLE | Tidak ada history sub-hourly |

### 2.4 Weather Fields

| Field | Type | Required | Source Endpoint | Status | Adapter Needed |
|-------|------|----------|-----------------|--------|----------------|
| `suhu_jam` | float | YES | `GET /api/v1/weather/aws/latest` → `suhu` | ✅ READY | Field name mapping |
| `ghi_w_m2` | float | YES | `GET /api/v1/weather/aws/latest` → `ghi` | ✅ READY | Field name mapping |
| `rh_pct` | float | NO | `GET /api/v1/weather/aws/latest` → `rh` | ✅ READY | Optional comfort context |
| `wind_speed_ms` | float | YES | `GET /api/v1/weather/aws/latest` → `wind_speed_avg` | ✅ READY | Field name mapping |
| `timestamp` | string | YES | `GET /api/v1/weather/aws/latest` → `timestamp` | ✅ READY | Sama dari response |

### 2.5 Precooling Advisory Fields

| Field | Type | Required | Source Endpoint | Status | Adapter Needed |
|-------|------|----------|-----------------|--------|----------------|
| `should_precool` | bool | YES | `POST /api/v5/precooling/ai-decision` | ✅ READY | Single query per jam |
| `target_setpoint_c` | float | YES | `POST /api/v5/precooling/ai-decision` | ✅ READY | Single query per jam |
| `confidence` | float | YES | `POST /api/v5/precooling/ai-decision` | ✅ READY | Single query per jam |
| `is_precooling_window` | bool | YES | `POST /api/v5/precooling/ai-decision` | ✅ READY | Single query per jam |
| `advisory_note` | string | NO | `POST /api/v5/precooling/ai-decision` | ✅ READY | Single query per jam |
| `fallback_used` | bool | NO | `POST /api/v5/precooling/ai-decision` | ✅ READY | Single query per jam |

### 2.6 Occupancy Schedule Fields

| Field | Type | Required | Source Endpoint | Status | Adapter Needed |
|-------|------|----------|-----------------|--------|----------------|
| `next_occupancy_start_utc` | string | YES | Tidak ada endpoint khusus | 🔷 NEEDS NEW CONTRACT | Bisa dikirim dari POST payload (FE) |
| `next_occupancy_end_utc` | string | YES | Tidak ada endpoint khusus | 🔷 NEEDS NEW CONTRACT | Bisa dikirim dari POST payload (FE) |
| `occupancy_type` | string | NO | Default "office" | ✅ READY | Hardcode fallback |

### 2.7 Existing Optimizer Engine Fields

| Field | Type | Required | Source Endpoint | Status | Adapter Needed |
|-------|------|----------|-----------------|--------|----------------|
| `OptimizerConfig` | dataclass | YES | `optimizer/adaptive_control.py` | ✅ READY | Mapping dari input advisory |
| `dispatch result` | dict | YES | `POST /optimize/dispatch` | ✅ READY | Call internal HTTP |
| `meta-tune result` | dict | NO | `POST /optimize/meta-tune` | ✅ READY | Optional enhancement |

---

## 3. Visual Dependency Graph

```
POST /api/v5/optimization/advisory
  │
  ├── REQUIRED FIELDS (20)
  │   │
  │   ├── Supply (4 fields)
  │   │   ├── pv_kw[]       ← GET /api/v1/forecast/supply/predictions/production  ✅
  │   │   ├── wt_kw[]       ← GET /api/v1/forecast/supply/predictions/production  ✅
  │   │   ├── re_confidence ← Derived (adapter needed)                          ⚠️
  │   │   └── timestamp[]   ← GET /api/v1/forecast/supply/predictions/production  ✅
  │   │
  │   ├── Demand (5 fields)
  │   │   ├── hvac_kw[]     ← POST /ai/forecast/multi-end-use/multi-step         ✅
  │   │   ├── lighting_kw[] ← POST /ai/forecast/multi-end-use/multi-step         ✅
  │   │   ├── pump_kw[]     ← POST /ai/forecast/multi-end-use/multi-step         ✅
  │   │   ├── total_kw[]    ← Derived (adapter needed)                          ⚠️
  │   │   └── confidence    ← Fallback (adapter needed)                          ⚠️
  │   │
  │   ├── Battery (5 fields)
  │   │   ├── soc_pct       ← GET /api/bms/summary + convert                     ✅
  │   │   ├── charge_kw     ← Static from battery/config.py                      ✅
  │   │   ├── discharge_kw  ← Static from battery/config.py                      ✅
  │   │   ├── capacity_kwh  ← Static from battery/config.py                      ✅
  │   │   └── soc_limits    ← Static from battery/config.py                      ✅
  │   │
  │   ├── Weather (3 fields)
  │   │   ├── suhu_jam      ← GET /api/v1/weather/aws/latest                     ✅
  │   │   ├── ghi           ← GET /api/v1/weather/aws/latest                     ✅
  │   │   └── wind_speed    ← GET /api/v1/weather/aws/latest                     ✅
  │   │
  │   ├── Precooling (5 fields)
  │   │   ├── should_precool   ← POST /api/v5/precooling/ai-decision             ✅
  │   │   ├── target_setpoint  ← POST /api/v5/precooling/ai-decision             ✅
  │   │   ├── confidence       ← POST /api/v5/precooling/ai-decision             ✅
  │   │   ├── is_window        ← POST /api/v5/precooling/ai-decision             ✅
  │   │   └── advisory_note    ← POST /api/v5/precooling/ai-decision             ✅
  │   │
  │   └── Occupancy (2 fields)
  │       ├── start_utc     ← From POST payload (FE)                           🔷
  │       └── end_utc       ← From POST payload (FE)                           🔷
  │
  └── OUTPUT FIELDS (10)
      ├── should_optimize     ← Computed                                       ⚙️
      ├── confidence          ← Computed                                       ⚙️
      ├── dispatch_strategy   ← POST /optimize/dispatch                         ✅
      ├── supply_summary      ← Aggregated                                     ⚙️
      ├── demand_summary      ← Aggregated                                     ⚙️
      ├── battery_summary     ← Aggregated                                     ⚙️
      ├── precooling_advisory ← Aggregated                                     ⚙️
      ├── advisory_note       ← Generated                                      ⚙️
      ├── fallback_used       ← Computed                                       ⚙️
      └── component_status    ← Computed                                       ⚙️

Legend:
  ✅ = READY — endpoint live, data available
  ⚠️ = NEEDS ADAPTER — perlu transformasi format
  🔷 = NEEDS NEW CONTRACT — belum ada endpoint
  ❌ = NOT AVAILABLE
  ⚙️ = Computed by advisory logic
```

---

## 4. Field Count Summary

| Kategori | ✅ READY | ⚠️ NEEDS ADAPTER | 🔷 NEEDS NEW CONTRACT | ❌ NOT AVAILABLE | Total |
|----------|----------|------------------|----------------------|------------------|-------|
| Supply | 3 | 1 | 0 | 0 | 4 |
| Demand | 3 | 2 | 0 | 0 | 5 |
| Battery | 5 | 0 | 0 | 2 (non-critical) | 7 |
| Weather | 3 | 0 | 0 | 0 | 3 |
| Precooling | 5 | 0 | 0 | 0 | 5 |
| Occupancy | 0 | 0 | 2 | 0 | 2 |
| Optimizer | 2 | 0 | 0 | 0 | 2 |
| **TOTAL** | **21** | **3** | **2** | **2 (non-critical)** | **28** |

---

## 5. Critical Path

### Minimum Viable Payload (MVP) — 15 fields

Endpoint advisory bisa jalan dengan **hanya 15 field** dari 28 total:

1. `supply/pv_kw[]` — dari endpoint production predictions
2. `supply/wt_kw[]` — dari endpoint production predictions
3. `supply/re_confidence` — derived
4. `demand/total_kw[]` — dari aggregate multi-step
5. `demand/confidence` — fallback 0.85
6. `battery/soc_pct` — dari BMS summary
7. `battery/limit_charge_kw` — dari static spec (30 kW)
8. `battery/limit_discharge_kw` — dari static spec (30 kW)
9. `battery/capacity_kwh` — dari static spec (80 kWh)
10. `battery/soc_min` — dari static spec (20%)
11. `battery/soc_max` — dari static spec (80%)
12. `weather/suhu_jam` — dari AWS latest
13. `weather/ghi` — dari AWS latest
14. `precooling/should_precool` — dari AI decision
15. `precooling/target_setpoint` — dari AI decision

### Fields yang bisa di-skip di fase awal:
- `demand/hvac_kw[]` (cukup total_kw)
- `demand/lighting_kw[]` (cukup total_kw)
- `demand/pump_kw[]` (cukup total_kw)
- `occupancy/start/end` (fallback: 08:00-17:00)
- `battery/power_flow[]` (tidak ada)
- `battery/soc_history[]` (tidak ada)

---

## 6. Rekomendasi Order Implementasi

### Batch 1 (MVP — 15 fields, ~500 baris)
1. Buat `backend/optimization_adapter.py` — aggregator + adapter layer
2. Buat `api/routes/optimization_advisory_api.py` — endpoint + schemas
3. Register di `api/app_factory.py` + `__init__.py`

### Batch 2 (Enhanced — 20 fields, ~200 baris tambahan)
4. Tambah occupancy schedule dari POST payload
5. Tambah demand end-use breakdown (hvac, lighting, pump)
6. Integrasi dengan weather range (bukan hanya latest)

### Batch 3 (Full — 28 fields, ~300 baris tambahan)
7. Buat endpoint battery time-series (jika diperlukan)
8. Tambah indoor temp/RH/CO2 sensor bridge
9. Optimasi precooling loop 24-48 jam (parallel queries)

---

## 7. Kesimpulan

**21 dari 28 field (75%) sudah READY secara langsung.**
Hanya 3 field yang butuh adapter ringan, 2 field butuh contract baru (occupancy),
dan 2 field non-critical tidak tersedia (battery history).

**Tidak ada showstopper.** Implementasi endpoint advisory bisa langsung dimulai
tanpa menunggu komponen lain selesai.
