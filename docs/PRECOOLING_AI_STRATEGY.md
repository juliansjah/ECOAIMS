# Precooling AI Strategy — ECOAIMS

**Date:** 2026-05-31  
**Author:** Automated design review  
**Domain:** Precooling AI Prediction/Advisory Layer  
**Status:** ⚡ DESIGN PHASE — No runtime code changes yet  

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Two Operation Modes](#2-two-operation-modes)
3. [Mode 1 — Pre-Occupancy Preconditioning](#3-mode-1--pre-occupancy-preconditioning)
4. [Mode 2 — Occupied Comfort Maintenance](#4-mode-2--occupied-comfort-maintenance)
5. [Option C Temperature Target for Mode 1](#5-option-c-temperature-target-for-mode-1)
6. [AI Position: Prediction/Advisory Only](#6-ai-position-predictionadvisory-only)
7. [Precooling AI vs Existing Engine](#7-precooling-ai-vs-existing-engine)
8. [Guardrail Philosophy](#8-guardrail-philosophy)
9. [Classification: Already Exists vs Needs New Code](#9-classification-already-exists-vs-needs-new-code)
10. [Implementation Roadmap](#10-implementation-roadmap)

---

## 1. Executive Summary

Precooling AI adalah **prediction/advisory layer** yang berada **di atas** engine Precooling yang sudah ada (`precooling/`). AI layer ini **tidak menggantikan** MPC/MILP/CEM/GA optimizer yang sudah ada — engine tetap menjadi constraint enforcer yang mengeksekusi.

**Prinsip arsitektur:**

```
┌──────────────────────────────────────────────┐
│              Precooling AI                    │
│     (prediction + advisory layer)             │
│  - Kapan mulai precooling?                    │
│  - Berapa target suhu?                        │
│  - Seberapa siap comfort-nya?                 │
│  - Berapa RE utilization gain?                │
│  - Confidence & fallback recommendation       │
└───────────────┬──────────────────────────────┘
                │ recommendation
                ▼
┌──────────────────────────────────────────────┐
│         Precooling Engine (existing)          │
│  - Candidate generation (grid/bandit)         │
│  - Constraint checking (comfort, HVAC)        │
│  - Multi-objective optimization (6 backends)  │
│  - Fallback mechanism                         │
│  - Schedule production                        │
└───────────────┬──────────────────────────────┘
                │ schedule + setpoint
                ▼
┌──────────────────────────────────────────────┐
│         Optimization Tab (dashboard)          │
│  - Menampilkan advisory + rekomendasi         │
│  - Visualisasi trade-off                      │
│  - Manusia membuat keputusan akhir            │
└──────────────────────────────────────────────┘
```

### Key Decision: Mode Operasi

| Mode | Name | Description |
|------|------|-------------|
| **Mode 1** | Pre-occupancy Preconditioning | Precooling dilakukan **sebelum** penghuni datang. Target: memanfaatkan RE surplus sambil menyiapkan thermal mass. |
| **Mode 2** | Occupied Comfort Maintenance | Setelah penghuni tiba, HVAC bertujuan menjaga comfort zone. Precooling AI memberi rekomendasi batas atas/bawah yang efisien. |

---

## 2. Two Operation Modes

### 2.1 Mode Transition Logic

```
Occupancy Schedule
     │
     ▼
┌─────────────────────────────────────┐
│  Waktu sekarang < occupancy_start?  │────────► Mode 1: Pre-occupancy
└─────────────────────────────────────┘
     │ No
     ▼
┌─────────────────────────────────────┐
│  Waktu sekarang ≥ occupancy_start   │
│  && < occupancy_end?                │────────► Mode 2: Occupied comfort
└─────────────────────────────────────┘
     │ No
     ▼
     Idle / Monitoring hanya
```

### 2.2 Mode 1 vs Mode 2 - Key Differences

| Aspect | Mode 1 (Pre-occupancy) | Mode 2 (Occupied) |
|--------|----------------------|-------------------|
| **Comfort priority** | Relaxed — comfort not enforced fully | Full comfort compliance |
| **Temperature target** | Opsi C (floor tetap + target dinamis) | Comfort zone (21–25°C default) |
| **RE utilization** | Primary objective — charge thermal mass | Secondary to comfort |
| **Battery discharge for cooling** | Allowed if RE insufficient | Only if grid tariff high |
| **Occupants present** | No | Yes |
| **Humidity/IAQ** | Hard constraint tetap berlaku | Hard constraint tetap berlaku |
| **Duration** | Typically 1–3 hours before occupancy | Continuous during occupied hours |

---

## 3. Mode 1 — Pre-Occupancy Preconditioning

### 3.1 Primary Objective

Memaksimalkan **pemanfaatan Renewable Energy (PV/WT surplus)** untuk mendinginkan thermal mass gedung **sebelum** occupancy dimulai, sehingga:

1. Peak cooling load saat occupancy berkurang (peak shaving)
2. Biaya energi lebih rendah (RE gratis vs grid tariff)
3. Emisi CO₂ lebih rendah (RE displaces grid)
4. Thermal mass siap membantu mempertahankan comfort

### 3.2 Hard Constraints (ditegakkan oleh engine)

| Constraint | Value | Source |
|-----------|-------|--------|
| Floor temperature min | 18°C | `HVACConstraints.setpoint_lower_bound_c` |
| Floor temperature max | 28°C | `HVACConstraints.setpoint_upper_bound_c` |
| Humidity min | 40% RH | `ComfortLimits.minimum_rh_pct` |
| Humidity max | 65% RH | `HVACConstraints.rh_upper_bound_pct` |
| CO₂ max | 1000 ppm | `ComfortLimits` (indoor air quality) |
| HVAC capacity limit | cooling_capacity_limit_kw | `HVACConstraints` |
| Battery SOC min | 15% | `EnergyCoordination.battery_soc_min_for_precooling` |
| Battery SOC max | 85% | `EnergyCoordination.battery_soc_max_for_precooling` |

### 3.3 Duration Constraints (Pre-occupancy Specific)

| Parameter | Value | Justifikasi |
|-----------|-------|-------------|
| Earliest start | 04:00 | Tidak mengganggu malam |
| Latest start | 09:00 | Cukup waktu untuk precooling |
| Min duration | 60 minutes | Thermal mass butuh waktu |
| Max duration | 150 minutes | Mencegah overcooling |

---

## 4. Mode 2 — Occupied Comfort Maintenance

### 4.1 Primary Objective

Setelah occupancy dimulai, HVAC bertujuan **menjaga comfort zone** dengan efisiensi energi optimal:

- Temperature target: 21–25°C (konfigurabel via `ComfortLimits`)
- RH target: 40–60%
- Precooling AI memberikan **rekomendasi setpoint** yang paling efisien di dalam comfort zone
- Battery discharge diizinkan hanya jika grid tariff > threshold

### 4.2 AI Role in Mode 2

Precooling AI tidak mengubah mode HVAC, hanya memberi rekomendasi:

| Recommendation | Description |
|---------------|-------------|
| `recommended_target_temp` | Suhu target optimal di dalam comfort zone (misal 24°C statt 21°C jika RE melimpah) |
| `expected_RE_fraction` | Berapa persen kebutuhan cooling dapat dipasok dari RE |
| `comfort_risk` | Risiko comfort violation jika setpoint dinaikkan |

---

## 5. Option C Temperature Target for Mode 1

### 5.1 What is Option C?

Opsi C adalah kombinasi:
- **Floor tetap** (fixed lower bound) — suhu lantai tidak boleh turun di bawah batas aman untuk mencegah kondensasi dan thermal shock
- **Target dinamis** — suhu precooling target ditentukan dinamis berdasarkan forecast RE surplus, thermal mass state, dan durasi yang tersedia

### 5.2 Why Option C?

| Opsi | Approach | Why Not? |
|------|----------|----------|
| **A** | Fixed target temperature (e.g., 22°C) | Tidak adaptif terhadap RE availability; overcooling jika RE sedikit |
| **B** | Fully dynamic (AI decides temp) | Risiko thermal comfort violation; sulit dijelaskan ke operator |
| **✅ C** | Floor tetap + target dinamis | **Dipilih.** Aman untuk thermal mass, adaptif terhadap RE, mudah dijelaskan |

### 5.3 Option C Formula

```
Target temperature for Mode 1:

    T_precool = max( T_floor_min,
                     min( T_comfort_min,
                          T_ambient - ΔT_re_surplus - ΔT_thermal_mass ))

Dimana:
    T_floor_min    = 18°C (setpoint_lower_bound_c)
    T_comfort_min  = 21°C (minimum_indoor_temperature_c)
    T_ambient      = outdoor temperature forecast rata-rata
    ΔT_re_surplus  = f(PV_surplus_kwh, WT_surplus_kwh, durasi_precooling)
    ΔT_thermal_mass = f(thermal_capacitance, current_temp, target_temp)
```

### 5.4 Justifikasi Pemilihan Opsi C

1. **Safety first**: Floor tetap melindungi dari kondensasi dan thermal stress pada material bangunan
2. **Adabtif**: Target dinamis menyesuaikan dengan RE forecast — jika RE surplus besar, precooling lebih agresif
3. **Explainable**: Operator dapat memahami logika: "RE banyak → precooling lebih dingin"
4. **Minimal risk**: Tidak pernah melanggar batas aman floor temperature
5. **Implementation simplicity**: Tidak perlu model AI yang kompleks; cukup rule-based + forecast lookup

---

## 6. AI Position: Prediction/Advisory Only

### 6.1 What AI Does (and Does NOT)

| ✅ AI Does (Prediction/Advisory) | ❌ AI Does NOT (Control) |
|--------------------------------|------------------------|
| Memprediksi RE surplus untuk precooling | Tidak mengubah setpoint HVAC secara langsung |
| Merekomendasikan waktu mulai precooling | Tidak menggantikan MPC/MILP/CEM/GA engine |
| Menghitung expected comfort readiness | Tidak meng-override constraint engine |
| Memberi confidence score untuk rekomendasi | Tidak mengirim perintah ke BACnet/modbus |
| Menentukan fallback recommendation | Tidak mengambil keputusan otonom tanpa manusia |

### 6.2 Why Advisory Only?

1. **Demo sudah ACCEPTED** — engine precooling sudah bekerja dengan baik; AI layer cukup menambah nilai tanpa mengganggu
2. **Risk mitigation** — advisory layer bisa digagalkan oleh operator tanpa konsekuensi sistemik
3. **Gradual adoption** — operator bisa mulai dengan "read-only" sebelum beralih ke "advisory"
4. **Regulatory compliance** — keputusan energi tetap di tangan manusia

---

## 7. Precooling AI vs Existing Engine

### 7.1 What the Existing Engine Already Does

| Capability | Existing Engine | Notes |
|-----------|-----------------|-------|
| Candidate generation | ✅ Grid / bandit selector | `precooling/candidate_generator.py` |
| Constraint checking | ✅ Comfort + HVAC | `precooling/constraints.py` |
| Multi-objective scoring | ✅ Cost, CO₂, comfort, peak, battery, exergy | `precooling/objective.py` |
| 6 optimizer backends | ✅ grid, MILP, random, MPC, CEM, GA | `precooling/optimizer.py` |
| Fallback mechanism | ✅ Rule-based fallback | `precooling/fallback.py` |
| Schedule production | ✅ PrecoolingSchedule contract | `precooling/contracts.py` |
| Settings management | ✅ Full config hierarchy | `precooling/config_models.py` |
| Psychrometrics | ✅ Dewpoint, enthalpy, wetbulb | `precooling/psychrometrics.py` |
| API endpoints | ✅ 7 endpoints | `precooling/api.py` |

### 7.2 What Precooling AI Adds

| Capability | New / Enhancement | Description |
|-----------|-------------------|-------------|
| **RE surplus prediction** | **New model component** | Memprediksi PV + WT surplus untuk window precooling ke depan |
| **Optimal start time** | **New advisory output** | `start_precooling_at` berdasarkan RE forecast + thermal model |
| **Comfort readiness score** | **New metric** | Confidence level bahwa precooling cukup untuk mencapai comfort saat occupancy |
| **Expected RE utilization gain** | **New metric** | Perkiraan penghematan dari RE vs grid-only |
| **Fallback recommendation** | **New advisory** | "Precooling tidak direkomendasikan" jika kondisi tidak menguntungkan |
| **Mode-aware dispatch** | **New logic** | Engine dipanggil dengan parameter berbeda untuk Mode 1 vs Mode 2 |

---

## 8. Guardrail Philosophy

### 8.1 Three Layers of Guardrails

```
Layer 1: Precooling AI Advisory
  - Tidak ada guardrail langsung (rekomendasi saja)
  - Output bisa diabaikan oleh operator

Layer 2: Precooling Engine (existing)
  - Hard constraints selalu ditegakkan
  - Comfort, HVAC, battery bounds
  - Fallback jika optimizer gagal

Layer 3: HVAC Physical Layer
  - BACnet/Modbus limits
  - Anti short-cycle
  - Equipment protection
```

### 8.2 Guardrail Matrix

| Guardrail | Enforced By | Mode 1 | Mode 2 |
|-----------|-------------|--------|--------|
| Floor temp min (18°C) | Engine constraints | ✅ Always | ✅ Always |
| Floor temp max (28°C) | Engine constraints | ✅ Always | ✅ Always |
| RH min (40%) | Engine constraints | ✅ Always | ✅ Always |
| RH max (65%) | Engine constraints | ✅ Always | ✅ Always |
| CO₂ max (1000 ppm) | Engine constraints | Not applicable | ✅ Always |
| HVAC capacity limit | Engine constraints | ✅ Always | ✅ Always |
| Battery SOC min (15%) | Engine constraints | ✅ Always | ✅ Always |
| Comfort compliance | Engine constraints | Relaxed in Mode 1 | ✅ Full |
| Anti short-cycle | HVAC firmware | ✅ Always | ✅ Always |
| AI confidence threshold | Advisory logic | ✅ If < 0.3 → fallback | ✅ If < 0.3 → fallback |

---

## 9. Classification: Already Exists vs Needs New Code

### 9.1 Already Exists in Code (NO new code needed)

| Component | File | Status |
|-----------|------|--------|
| Precooling engine contracts | `precooling/contracts.py` | ✅ ACTIVE |
| Hierarchical settings model | `precooling/config_models.py` | ✅ ACTIVE |
| Config validation & service | `precooling/config_{validator,service,store}.py` | ✅ ACTIVE |
| Candidate generation | `precooling/candidate_generator.py` | ✅ ACTIVE |
| Constraint checking | `precooling/constraints.py` | ✅ ACTIVE |
| Multi-objective scoring | `precooling/objective.py` | ✅ ACTIVE |
| 6 optimizer backends | `precooling/optimizer.py` | ✅ ACTIVE |
| Fallback mechanism | `precooling/fallback.py` | ✅ ACTIVE |
| API endpoints (7) | `precooling/api.py` | ✅ ACTIVE |
| Psychrometric utilities | `precooling/psychrometrics.py` | ✅ READ_ONLY |
| Service layer | `precooling/service.py` | ✅ ACTIVE |

### 9.2 Needs New Contract (IO Contract document)

| Item | Description | Priority |
|------|-------------|----------|
| `PrecoolingAIInput` | Input contract khusus untuk AI layer | **High** |
| `PrecoolingAIOutput` | Output contract dengan advisory fields | **High** |
| `PrecoolingAISchedule` | Waktu mulai/berhenti + target dinamis | **High** |
| `ComfortReadinessScore` | Confidence bahwa precooling cukup | **Medium** |

### 9.3 Needs New AI Model

| Model | Description | Priority |
|-------|-------------|----------|
| **RE surplus forecaster** | Predict PV + WT surplus for next N hours (1–4h horizon) | **High** — but can start with existing supply forecast |
| **Thermal response estimator** | Estimate how fast thermal mass responds to precooling | **Medium** — can use existing building params initially |
| **Comfort readiness predictor** | Given precooling schedule, predict comfort at occupancy start | **Medium** — heuristic initially |

### 9.4 Needs New Data Pipeline

| Pipeline | Description | Priority |
|----------|-------------|----------|
| **Supply forecast → Precooling AI bridge** | Feed supply energy forecast into AI advisory | **High** — interface already defined via `EnergyContextPoint` |
| **BMS battery state → Precooling AI bridge** | Battery SOC + power limits for energy coordination | **High** — BMS bridge already exists |
| **Occupancy schedule → Mode selector** | Determine Mode 1 vs Mode 2 based on schedule | **Medium** — simple config check |
| **Weather forecast → Precooling AI** | Outdoor temp, RH, GHI for thermal prediction | **Already exists** via API input contract |

---

## 10. Implementation Roadmap

### Phase 0: Design & Contract (CURRENT) — No code changes
- [x] Preliminary audit completed
- [x] Precooling AI Strategy (this document)
- [ ] Precooling AI IO Contract (next document)
- [ ] Precooling to Optimization Plan (third document)

### Phase 1: IO Contract Implementation — Minimal code
- [ ] Create `precooling/ai_contracts.py` — Pydantic models for AI input/output
- [ ] Add mode-awareness to existing config models
- [ ] No engine changes, no optimizer changes

### Phase 2: Advisory Service — New service, no engine changes
- [ ] Create `precooling/ai_service.py` — advisory recommendation logic
- [ ] Add `/api/precooling/ai/advisory` endpoint (read-only)
- [ ] Wire energy forecast + BMS state → advisory

### Phase 3: Optimization Tab Integration
- [ ] Optimization tab reads Precooling AI output as advisory
- [ ] Display comfort readiness, RE utilization gain, cost reduction
- [ ] No direct HVAC command from tab

### Phase 4: Optional — AI Model Enhancement
- [ ] RE surplus forecaster (if supply forecast resolution insufficient)
- [ ] Thermal response estimator (if heuristic not adequate)

---

## Confirmation

| Item | Value |
|------|-------|
| Documents created | `docs/PRECOOLING_AI_STRATEGY.md` (+ 2 more) |
| Code patches applied | **NONE** |
| Existing engine modified | **NO** |
| BMS domain touched | **NO** |
| Optimizer global touched | **NO** |
| Frontend touched | **NO** |
| Strategy status | **DESIGN PHASE** |

---

*Design prepared: 2026-05-31 | Domain: Precooling AI (advisory layer) | Mode: Design-first, no runtime code changes*