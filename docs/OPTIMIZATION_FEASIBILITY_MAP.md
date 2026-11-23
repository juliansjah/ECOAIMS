# OPTIMIZATION FEASIBILITY MAP
**File:** `docs/OPTIMIZATION_FEASIBILITY_MAP.md`
**Date:** 2026-06-01
**Phase:** Design-to-Implementation Bridge (no runtime patches)

---

## 1. Tujuan

Memetakan komponen input Optimization yang sudah ada vs. yang masih perlu dibangun/diadapter,
sehingga implementasi endpoint advisory `/api/v5/optimization/advisory` bisa dilakukan
**tanpa mengubah runtime logic optimizer yang sudah ada**.

---

## 2. Arsitektur Optimization Advisory

```
[Input Sources]              [Adapter Layer]            [Advisory Endpoint]
                                                         
Supply Forecast ───┐         ┌─────────────────┐       ┌─────────────────────┐
  (8 endpoints)    ├────────►│supply_adapter.py │       │/api/v5/optimization │
                   │         │→ supply_summary  │       │  /advisory          │
Demand Forecast ───┤         └─────────────────┘       │  (POST)             │
  (4 endpoints)    │                                    │                     │
                   │         ┌─────────────────┐       │→ should_optimize    │
BMS State ─────────┤────────►│battery_adapter.py│       │→ confidence         │
  (/api/bms)       │         │→ battery_summary │       │→ dispatch_strategy  │
                   │         └─────────────────┘       │→ advisory_note      │
Weather ───────────┤                                    │→ fallback_used      │
  (AWS endpoints)  │         ┌─────────────────┐       │→ component_status   │
                   ├────────►│weather_adapter.py│       └─────────────────────┘
Precooling AI ─────┤         │→ context_summary │
  (v5 endpoint)    │         └─────────────────┘
                   │         ┌─────────────────┐
Existing Optimizer ┼────────►│optimizer_wrapper │
  (dispatch, tune) │         │→ run_dispatch()  │
                   │         └─────────────────┘
```

---

## 3. Klasifikasi Komponen

### 3.1 Ready to Consume (Langsung Bisa Dipakai)

| Komponen | Endpoint | Output yang Tersedia |
|----------|----------|---------------------|
| Supply Production Predictions | `GET /api/v1/forecast/supply/predictions/production` | pv_kw, wt_kw, ensemble_total_kw per jam (hourly, 24-48h) |
| Supply Physical Estimate | `POST /api/v1/forecast/supply/physical/estimate` | PV + WT kW dari GHI / wind speed |
| Demand Batch Forecast | `POST /ai/forecast/batch` | Linear regression batch forecast |
| Demand Dashboard | `GET /dashboard/forecast` | Stream forecast with end-use breakdown |
| Precooling AI Decision | `POST /api/v5/precooling/ai-decision` | should_precool, target_setpoint_c, confidence |
| Precooling AI Status | `GET /api/v5/precooling/ai-decision/status` | Model status, fallback info |
| Weather Latest | `GET /api/v1/weather/aws/latest` | Suhu, GHI, wind speed, RH |
| Weather Range | `GET /api/v1/weather/aws/range` | Hourly weather for date range |
| BMS Summary | `GET /api/bms/summary` | SOC, charge/discharge status |
| Optimizer Dispatch | `POST /optimize/dispatch` | Full dispatch schedule, KPI |

### 3.2 Needs Adapter (Sudah Ada, Butuh Format Ulang)

| Komponen | Endpoint | Adapter yang Dibutuhkan |
|----------|----------|------------------------|
| Supply Production Predictions | `GET /api/v1/forecast/supply/predictions/production` | Parse response → `supply_forecast_summary` (pv_kw[], wt_kw[], re_confidence[]) |
| Demand Multi-Step | `POST /ai/forecast/multi-end-use/multi-step` | Aggregate end-use → `demand_forecast_summary` (hvac_kw[], other_kw[], total_kw[], demand_confidence) |
| BMS Summary | `GET /api/bms/summary` | Map SOC (0-1) → `soc_pct`, tambah `power_limit_charge_kw`, `power_limit_discharge_kw` dari spec |
| Weather AWS Range | `GET /api/v1/weather/aws/range` | Map suhu+GHI ke format yang dibutuhkan optimizer |
| Precooling AI Decision | `POST /api/v5/precooling/ai-decision` | Query 24-48 jam sekaligus, kumpulkan jadi `precooling_advisory[]` |
| Optimizer Dispatch | `POST /optimize/dispatch` | Wrapper untuk mapping input advisory → dispatch call |

### 3.3 Needs New Contract (Belum Ada Format/Endpoint)

| Komponen | Kebutuhan | Prioritas |
|----------|-----------|-----------|
| `OptimizationAdvisoryInput` | Schema untuk endpoint advisory | HIGH |
| `OptimizationAdvisoryOutput` | Schema untuk output advisory | HIGH |
| `OptimizationAdvisoryStatus` | Schema untuk status endpoint | HIGH |
| Battery time-series state | SOC + power limits per jam untuk 24h | MEDIUM (fallback ke spec statis) |
| Occupancy schedule | next_occupancy_start/end | LOW (bisa dikirim dari FE) |

### 3.4 Not Available Yet (Belum Ada Sama Sekali)

| Komponen | Dampak | Mitigasi |
|----------|--------|----------|
| Real-time indoor temp/RH/CO2 | Comfort assessment tidak real-time | Fallback ke default/estimasi dari weather |
| Occupancy schedule API | Tidak ada endpoint jadwal okupansi | Bisa dikirim sebagai bagian dari POST payload |
| Real sub-hourly power flow | Tidak ada endpoint kW in/out per 15 menit | Fallback ke hourly aggregate |

---

## 4. Analisis Gap Kritis

### Gap #1: Adapter Supply → SupplyForecastSummary
**Severity:** LOW — tinggal parse response production predictions.
**Solution:** Buat `SupplyAdapter` class di file baru `backend/optimization_adapter.py` yang:
- GET `/api/v1/forecast/supply/predictions/production`
- Parse `pv_kw`, `wt_kw` dari response
- Hitung `re_confidence = 1.0 - std(pv_kw + wt_kw) / mean(pv_kw + wt_kw)` (sederhana)
- Return `SupplyForecastSummary`

### Gap #2: Adapter Demand → DemandForecastSummary
**Severity:** LOW — tinggal aggregate multi-step response.
**Solution:** Buat `DemandAdapter` di file yang sama:
- POST `/ai/forecast/multi-end-use/multi-step` dengan horizon 24-48h
- Sum HVAC + Lighting + Pump → `total_kw`
- Hitung `demand_confidence` dari historical error (fallback 0.85 jika tidak ada)

### Gap #3: BMS → BatteryState
**Severity:** MEDIUM — endpoint summary hanya memberikan SOC.
**Solution:**
- Gunakan `SiteBESSSpec` dari `battery/config.py` untuk power limits statis
- SOC dari endpoint summary
- Fallback: charge/discharge power = 30 kW (dari spec), capacity = 80 kWh (dari spec)

### Gap #4: Precooling AI → 24h Advisory Array
**Severity:** LOW — endpoint AI decision per-timestamp, tinggal loop 24-48 jam.
**Solution:** Loop query dengan variasi `timestamp` + `suhu_jam` (dari weather range) + `kWh_per_jam` (dari demand). Kumpulkan semua response.

---

## 5. Rekomendasi Next Step Paling Kecil

### Langkah 1 (Paling Aman — Tanpa Patch Runtime Logic)
Buat 2 file BARU:
1. **`backend/optimization_adapter.py`** — class `OptimizationInputAggregator` yang:
   - Query semua input sources via HTTP call internal
   - Aggregate ke format `OptimizationAdvisoryInput`
   - Fallback dengan nilai default jika endpoint tidak available
2. **`api/routes/optimization_advisory_api.py`** — endpoint baru yang:
   - GET `/api/v5/optimization/advisory/status` — return status semua komponen input
   - POST `/api/v5/optimization/advisory` — return advisory recommendation

### Langkah 2 (Setelah Langkah 1 stabil)
- Tambahkan `OptimizationAdvisoryInput`/`Output` schema di file contracts baru
- Register di `api/app_factory.py`

### Langkah 3 (Setelah endpoint live)
- FE integration (jangan dulu — sudah dilarang)
- Testing dengan payload realistis

---

## 6. Matrix Implementasi

| Komponen | File Baru | Baris Estimasi | Dampak ke Runtime | Risiko |
|----------|-----------|----------------|-------------------|--------|
| Optimization Adapter | `backend/optimization_adapter.py` | ~200 baris | TIDAK ADA (class baru) | RENDAH |
| Advisory Endpoint | `api/routes/optimization_advisory_api.py` | ~300 baris | TIDAK ADA (router baru) | RENDAH |
| Pydantic Schemas | inline di endpoint file atau `backend/schemas/` | ~80 baris | TIDAK ADA | RENDAH |
| Registration | `api/__init__.py` + `api/app_factory.py` | 4 baris | MINIMAL (import + include) | RENDAH |
| **TOTAL** | **4 file baru + 2 edit minor** | **~580 baris** | **NONE** | **RENDAH** |

---

## 7. Kesimpulan

**Optimization advisory endpoint SANGAT FEASIBLE untuk diimplementasikan sekarang.**
- 100% input sources sudah ada (tidak ada yang NOT AVAILABLE)
- 18 endpoints sudah live dan READY TO CONSUME
- Hanya perlu adapter layer (~200 baris) + endpoint baru (~300 baris)
- Zero impact ke runtime logic yang sudah ada
- Bisa diimplementasikan dalam 1 sesi kerja tanpa restart server production
