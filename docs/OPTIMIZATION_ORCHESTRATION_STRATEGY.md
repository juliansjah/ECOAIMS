# Optimization Orchestration Strategy — ECOAIMS

**Date:** 2026-05-31  
**Author:** Design Review  
**Domain:** Supervisory Energy Optimization & Orchestration  
**Status:** ⚡ DESIGN PHASE — No runtime code changes yet  

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Optimization Layer Role](#2-optimization-layer-role)
3. [Primary Objectives](#3-primary-objectives)
4. [Hard Constraints](#4-hard-constraints)
5. [Soft Constraints & Preferences](#5-soft-constraints--preferences)
6. [Relationship to BMS & Precooling](#6-relationship-to-bms--precooling)
7. [Human-in-the-Loop Architecture](#7-human-in-the-loop-architecture)
8. [Decision Scope](#8-decision-scope)

---

## 1. Executive Summary

The **Optimization layer** is a **supervisory orchestrator** that synthesizes energy forecasts, battery state, building conditions, and Precooling AI advisories to recommend an integrated energy and comfort management plan. It does **not** autonomously execute HVAC commands; rather, it produces human-reviewed recommendations that feed into the `precooling` engine and downstream dispatch systems.

```
┌────────────────────────────────────────────────────────┐
│           Optimization Orchestration Layer              │
│  (supervisory + human-in-the-loop decision support)    │
│                                                         │
│  Input: forecasts + state + advisory                    │
│  Output: energy plan + battery use + precooling rec.    │
│  Review: human reviews & decides / can override         │
└────────────┬──────────────────────────────────────────┘
             │ recommendations
             ▼
┌────────────────────────────────────────────────────────┐
│         Precooling Engine (constraint enforcer)         │
│  - validates rec. against hard constraints              │
│  - produces final HVAC schedule                         │
└────────────┬──────────────────────────────────────────┘
             │ schedule
             ▼
┌────────────────────────────────────────────────────────┐
│         BMS / Site Operations (execution)               │
│  - applies HVAC setpoints                               │
│  - monitors battery discharge/charge                    │
│  - enforces safety interlocks                           │
└────────────────────────────────────────────────────────┘
```

---

## 2. Optimization Layer Role

### 2.1 What Optimization Does

- **Synthesizes** multiple forecasts and real-time state into a unified energy plan.
- **Scores** trade-offs: maximize RE utilization vs. minimize cost vs. maintain comfort vs. battery safety.
- **Recommends** timing and intensity of precooling, battery dispatch, and HVAC setpoints.
- **Provides** explainability: why this plan? what are the risks? what if scenario?
- **Supports** human decision-making without replacing it.

### 2.2 What Optimization Does NOT Do (yet)

- **Direct HVAC control** — that is the `precooling` engine's responsibility.
- **Autonomous battery dispatch** — BMS retains override control.
- **Real-time closed-loop feedback** — this phase is planning/advisory only.

---

## 3. Primary Objectives

### Ranked by priority:

1. **Maintain occupied comfort** — comfort zone bounds are hard constraints, not trade-offs.
2. **Maximize renewable utilization** — shift loads to times of high PV/WT availability (within comfort bounds).
3. **Minimize grid import cost** — prefer times of low tariff or high RE availability.
4. **Preserve battery health** — avoid aggressive charge/discharge cycling; respect SOC bounds.
5. **Maintain IAQ/health** — CO₂, humidity, temperature bounds for occupied zones.
6. **Minimize peak demand** — secondary to cost, but reduces grid strain.

---

## 4. Hard Constraints

| Constraint | Range | Source | Enforced By |
|-----------|-------|--------|------------|
| **Occupied zone temperature** | [comfort_min, comfort_max] | occupancy + schedule | Optimization (recommend), Precooling engine (final enforce) |
| **Humidity / RH** | [rh_min, rh_max] | health / comfort standard | Precooling engine |
| **CO₂ / IAQ** | [co2_min, co2_max] | health standard | Precooling engine (if monitored) |
| **HVAC power** | [0, hvac_max_kw] | equipment rating | Precooling engine |
| **HVAC ramp rate** | [ramp_down, ramp_up] rate/min | equipment spec | Precooling engine |
| **Battery SOC** | [soc_min, soc_max] | BMS / safety | BMS (direct override) |
| **Battery power** | [discharge_limit, charge_limit] | inverter rating | BMS (direct override) |
| **Occupancy schedule** | as defined | calendar + facility mgmt | Optimization (as input constraint) |

---

## 5. Soft Constraints & Preferences

| Preference | Range | Weight | Purpose |
|-----------|-------|--------|---------|
| **RE preference** | [0..1] | high | prefer high-RE periods for flexible loads (e.g., precooling) |
| **Cost minimization** | [0..1] | medium | shift loads to low-tariff periods |
| **Battery stress** | [0..1] | medium | minimize charge/discharge cycles to extend battery life |
| **Comfort readiness** | [0..1] | medium | use Precooling advisory to prepare comfort early |
| **Peak shaving** | [0..1] | low | reduce coincident peak demand if feasible without comfort cost |

---

## 6. Relationship to BMS & Precooling

### 6.1 To BMS
- Optimization receives: battery SOC, power limits, safety status.
- Optimization recommends: discharge now (if beneficial), charge later, reserve headroom.
- BMS retains: final override; SOC is always a hard constraint enforced by BMS hardware.
- **No direct command** — Optimization only advises via message/API.

### 6.2 To Precooling AI & Engine
- Optimization **receives** Precooling AI advisory output: `start_at`, `stop_at`, `target_temp`, `comfort_readiness_score`, `RE_gain`, `cost_savings`.
- Optimization **weighs** precooling recommendation against energy plan: Is RE abundant? Is comfort margin safe? Can battery support?
- Optimization **recommends** acceptance/rejection/modification of precooling.
- Precooling engine **validates** final schedule against hard constraints and executes.

---

## 7. Human-in-the-Loop Architecture

### 7.1 Human Role

- **Reviews** Optimization output in dashboard / Optimization tab.
- **Can override** any recommendation before it becomes schedule.
- **Receives** explainability: why this plan? Sensitivity to forecast errors?
- **Can adjust** weights: prefer comfort over cost? Or vice versa?
- **Approves** critical decisions: e.g., aggressive battery discharge, extended precooling.

### 7.2 Fallback
- If Optimization produces no feasible plan (e.g., forecast error, conflict): **human notified + fallback mode triggered**.
- Fallback = conservative defaults (minimal precooling, maintain comfort, don't discharge battery).

---

## 8. Decision Scope

### Optimization CAN decide:
- Precooling timing and intensity (recommend to engine).
- Battery charge/discharge priority (recommend to BMS).
- HVAC setpoint preference (recommend to engine).
- Energy load shifting within comfort margin.

### Optimization CANNOT decide (reserved for human or other systems):
- Override comfort bounds (hard constraint).
- Emergency BMS actions (BMS retains direct override).
- Occupancy schedule changes (external decision).
- Facility maintenance windows (external).

