# OPTIMIZATION CODE INVENTORY
**File:** `docs/OPTIMIZATION_CODE_INVENTORY.md`
**Date:** 2026-06-01
**Phase:** Code Inventory Review (no runtime patches)

---

## 1. Komponen Inti Optimization

### 1.1 Optimizer Runtime (`optimizer/adaptive_control.py`)

| Item | Status | Detail |
|------|--------|--------|
| `OptimizerConfig` (dataclass) | ✅ LENGKAP | ~84 fields: battery, biofuel, grid, cost/emission weights, RL, tuner, policy |
| `AdaptiveDispatchOptimizer` | ✅ LENGKAP | Full optimizer class with dispatch, simulation, meta-tuning |
| `TabularQAgent` | ✅ LENGKAP | Q-Learning agent with `act()`, `update()`, `decode_action()` |
| `_DispatchMetaTuner` | ✅ LENGKAP | Meta-tuner with profile-based weight selection |
| `_PolicyProposer` | ✅ LENGKAP | Epsilon-greedy policy proposer |
| `simulate_optimizer_forecasts()` | ✅ LENGKAP | Generates synthetic PV/WT + demand for demo/testing |

**Total:** ~1,791 lines production-grade optimization engine.

---

### 1.2 Optimization Endpoints

| Endpoint | Method | File | Status |
|----------|--------|------|--------|
| `/optimize/dispatch` | POST | `optimizer_dispatch.py` | ✅ LIVE |
| `/optimize/meta-tune` | POST | `optimizer_dispatch.py` | ✅ LIVE |
| `/optimize/history` | GET | `optimizer_dispatch.py` | ✅ LIVE |
| `/optimize/simple` | POST | `optimizer_simple.py` | ✅ LIVE |
| `/api/v5/optimization/advisory/status` | GET | **BELUM ADA** | ❌ MISSING |
| `/api/v5/optimization/advisory` | POST | **BELUM ADA** | ❌ MISSING |

---

## 2. Komponen Input Optimization

### 2.1 Supply Forecasting

| Item | Path / Endpoint | Status | Kesiapan |
|------|----------------|--------|----------|
| Baseline status | `GET /api/v1/forecast/supply/baseline/status` | ✅ LIVE | READY TO CONSUME |
| Baseline leaderboard | `GET /api/v1/forecast/supply/baseline/leaderboard` | ✅ LIVE | READY TO CONSUME |
| Baseline test predictions | `GET /api/v1/forecast/supply/baseline/predictions/test` | ✅ LIVE | READY TO CONSUME |
| Supply leaderboard | `GET /api/v1/forecast/supply/leaderboard` | ✅ LIVE | READY TO CONSUME |
| Supply status + diagnostics | `GET /api/v1/forecast/supply/status` | ✅ LIVE | READY TO CONSUME |
| Physical estimate (PV/WT) | `POST /api/v1/forecast/supply/physical/estimate` | ✅ LIVE | NEEDS ADAPTER* |
| Model manifest | `GET /api/v1/forecast/supply/manifest` | ✅ LIVE | READY TO CONSUME |
| Ensemble test predictions | `GET /api/v1/forecast/supply/predictions/test` | ✅ LIVE | READY TO CONSUME |
| Ensemble production predictions | `GET /api/v1/forecast/supply/predictions/production` | ✅ LIVE | READY TO CONSUME |

**Artifacts:** Ridge (896 B), Random Forest (13 MB), XGBoost (3 MB), Ensemble weights + 26k hourly predictions.
**Gap (*):** `physical/estimate` computes PV/WT per-timestep, tapi belum ada endpoint yang return hourly `supply_forecast_summary` dalam format yang langsung dikonsumsi optimizer (pv_kw + wt_kw + re_confidence per jam untuk 24-48 jam ke depan).

---

### 2.2 Demand Forecasting

| Item | Path / Endpoint | Status | Kesiapan |
|------|----------------|--------|----------|
| Multi-end-use forecast | `POST /ai/forecast/multi-end-use` | ✅ LIVE | NEEDS ADAPTER* |
| Multi-step forecast | `POST /ai/forecast/multi-end-use/multi-step` | ✅ LIVE | NEEDS ADAPTER* |
| Batch forecast | `POST /ai/forecast/batch` | ✅ LIVE | READY TO CONSUME |
| Dashboard forecast | `GET /dashboard/forecast` | ✅ LIVE | READY TO CONSUME |
| Model status | `GET /ai/models/available` | ✅ LIVE | READY TO CONSUME |
| Model info | `GET /ai/models/{model_type}/info` | ✅ LIVE | READY TO CONSUME |
| TensorFlow status | `GET /ai/models/status` | ✅ LIVE | READY TO CONSUME |

**Artifacts:** 19 model artifacts, 10 prediction CSVs (26k hourly rows 2022-2024), Linear/LSTM/BiLSTM/GRU/TF/Transformer.
**Gap (*):** `multi-step` endpoint returns raw end-use columns (HVAC, Lighting, Pump, etc.), belum ada aggregation ke `demand_forecast_summary` (hvac_kw + other_kw + total_kw + demand_confidence per jam).

---

### 2.3 BMS (Battery Management System)

| Item | Path / Endpoint | Status | Kesiapan |
|------|----------------|--------|----------|
| BMS summary | `GET /api/bms/summary` | ✅ LIVE | NEEDS ADAPTER* |
| BMS static spec | `battery/config.py` (`PhysicalBMSSpec`, `SiteBESSSpec`) | ✅ DEFINED | READY TO CONSUME |
| BMS runtime (internal) | `battery/bms_backend.py` | ✅ LENGKAP | NOT EXPOSED VIA API |
| BMS simulation | `battery/simulation.py` | ✅ LENGKAP | NOT EXPOSED VIA API |
| BMS unit adapter | `battery/unit_adapter.py` | ✅ LENGKAP | NOT EXPOSED VIA API |

**Gap (*):** `GET /api/bms/summary` adalah demo read-only bridge. Belum ada endpoint yang menyediakan `soc_pct`, `power_limit_charge_kw`, `power_limit_discharge_kw`, `available_capacity_kwh` dalam format yang dibutuhkan optimizer.

---

### 2.4 Weather

| Item | Path / Endpoint | Status | Kesiapan |
|------|----------------|--------|----------|
| AWS ingest | `POST /api/v1/weather/aws/ingest` | ✅ LIVE | NOT NEEDED DIRECTLY |
| Latest observations | `GET /api/v1/weather/aws/latest` | ✅ LIVE | READY TO CONSUME |
| Range query | `GET /api/v1/weather/aws/range` | ✅ LIVE | READY TO CONSUME |
| Daily aggregates | `GET /api/v1/weather/aws/daily` | ✅ LIVE | READY TO CONSUME |

**Stations:** BMKG_KOTA (24km), AWS_KAMPUS (0.5km), AWS_GEDUNG (0km on-site).
**Fields:** suhu, rh, ghi, dhi, dni, wind_speed_avg/max, rainfall.
**Granularity:** Hourly (table `weather_aws_hourly`), Daily aggregated.
**Kesiapan:** Weather bisa langsung dipakai — tapi perlu adapter untuk mapping dari field AWS ke `suhu_jam` + GHI yang dibutuhkan optimizer.

---

### 2.5 Precooling Advisory

| Item | Path / Endpoint | Status | Kesiapan |
|------|----------------|--------|----------|
| AI decision | `POST /api/v5/precooling/ai-decision` | ✅ LIVE | READY TO CONSUME |
| AI status | `GET /api/v5/precooling/ai-decision/status` | ✅ LIVE | READY TO CONSUME |
| Precooling read-only | `GET /api/v5/precooling/readonly/...` | ✅ LIVE | READY TO CONSUME |
| Precooling impact report | Report router | ✅ LIVE | READY TO CONSUME |

**AI Schema output:** `should_precool`, `confidence`, `target_setpoint_c`, `is_precooling_window`, `mode`, `advisory_note`, `fallback_used`.
**Gap:** Advisory per-timestamp (single query), bukan 24h plan. Needs adapter untuk query 24-48 jam sekaligus.

---

## 3. Design Documents (Optimization)

| Document | Status | Isi |
|----------|--------|-----|
| `docs/OPTIMIZATION_IO_CONTRACT.md` | ✅ LENGKAP | 7 data groups input, 3 output modes, validation rules |
| `docs/OPTIMIZATION_DECISION_POLICY.md` | ✅ LENGKAP | 4 policy tiers (Always-On, Cost-Opt, Green, Comfort-First) |
| `docs/OPTIMIZATION_ORCHESTRATION_STRATEGY.md` | ✅ LENGKAP | 6-phase orchestration flow |
| `docs/OPTIMIZATION_IMPLEMENTATION_PHASE_PLAN.md` | ✅ LENGKAP | 5-phase plan (Phase 0-4) |
| `docs/PRECOOLING_TO_OPTIMIZATION_PLAN.md` | ✅ LENGKAP | Integration bridge design |
| `docs/OPTIMIZATION_ADVISORY_ENDPOINT_SKETCH.md` | ❌ BELUM ADA | Akan dibuat |

---

## 4. Ringkasan Status Gap

| Komponen | READY | NEEDS ADAPTER | NEEDS NEW CONTRACT | NOT AVAILABLE |
|----------|-------|---------------|-------------------|---------------|
| Supply Forecast | 8 endpoints | 1 (physical→summary) | 0 | 0 |
| Demand Forecast | 2 endpoints | 2 (multi-step→summary) | 0 | 0 |
| BMS State | 1 spec | 1 (summary→battery_state) | 1 (time-series contract) | 0 |
| Weather | 3 endpoints | 1 (field mapping) | 0 | 0 |
| Precooling Advisory | 2 endpoints | 1 (single→24h plan) | 0 | 0 |
| Optimizer Runtime | 3 endpoints, 1 engine | 0 | 0 | 0 |
| **Advisory Endpoint** | **0** | **0** | **2 (status + decision)** | **0** |

**Total: 18 endpoints READY, 6 NEED ADAPTER, 3 NEED NEW CONTRACT, 0 NOT AVAILABLE.**
