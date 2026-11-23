# ECOAIMS — End-to-End Demo Status

**Tanggal:** 6 Januari 2026 — 11:20 WIB
**Milestone:** Final Closure — Setelah BMS, Precooling, Precooling AI advisory, dan Optimization Advisory

---

## 1. Executive Summary

| Aspek | Status |
|-------|--------|
| Backend API | ✅ **READY** — berjalan di `http://127.0.0.1:8008` |
| Frontend Dashboard | ✅ **READY** — berjalan di `http://127.0.0.1:8050` |
| BMS Bridge | ✅ **ACCEPTED & FROZEN** |
| Precooling | ✅ **ACCEPTED & FROZEN** |
| Precooling AI Advisory | ✅ **ACCEPTED & FROZEN** |
| Optimization Advisory | ✅ **ACCEPTED & FROZEN** |
| Supply Forecasting | ✅ **FROZEN** (7D milestone) |
| Demand Forecasting | ✅ **FROZEN** (7D milestone) |
| Overall Decision | ✅ **READY FOR DEMO / FINAL ARCHIVAL** |

---

## 2. Domain Status Matrix

| Domain | Status | Mode | Key Endpoint(s) | Dokumentasi |
|--------|--------|------|-----------------|-------------|
| **Supply Forecasting** | ✅ FROZEN | Production | `GET /api/v1/forecast/supply/predictions/production` | Ridge, RF, XGBoost → EnsembleWeightedAverage |
| **Demand Forecasting** | ✅ FROZEN | Production | `POST /ai/forecast/multi-end-use/multi-step` | TFT rank 1, XGBoost baseline, GRU sequential |
| **BMS** | ✅ FROZEN | READ-ONLY | `GET /api/bms/summary` | Demo bridge, live SOC, multi-scale (BMS 4.8 kWh + BESS 80 kWh) |
| **Precooling** | ✅ FROZEN | READ-ONLY (demo) | `GET/POST /api/v5/precooling/...` | 6 optimizer backends, constraint-based |
| **Precooling AI Advisory** | ✅ FROZEN | Advisory-only | `POST /api/v5/precooling/ai-decision` | Prediction/advisory layer di atas engine |
| **Optimization Advisory** | ✅ FROZEN | Advisory-only | `GET /api/v5/optimization/advisory/status`<br>`POST /api/v5/optimization/advisory/advisory` | 5-source aggregator, rule-based score 0-1 |

---

## 3. Routing Map

```
http://127.0.0.1:8008 (FastAPI Backend)
├── /health                          ✅ Health Check
├── /health/deep                     ✅ Deep Health (DB WAL check)
├── /api/v1/forecast/supply/*        ✅ Supply Forecasting (Production)
├── /ai/forecast/multi-end-use/*     ✅ Demand Forecasting (Production)
├── /api/bms/summary                 ✅ BMS Bridge (READ-ONLY)
├── /api/v5/precooling/*             ✅ Precooling + Precooling AI (READ-ONLY)
├── /api/v5/optimization/advisory/*  ✅ Optimization Advisory (Advisory-only)
└── ...other routes                  ✅ Registered

http://127.0.0.1:8050 (Dash Dashboard)
├── ⚡ Demand Forecasting Tab     ✅ Build + Callbacks registered
├── ☀️ Supply Forecasting Tab      ✅ Build layout
└── 🎯 Optimization Tab            ✅ Build + Callbacks registered
```

---

## 4. Domain Access Pattern

| Client | Endpoint | Fire-and-Forget? | Human Approval? |
|--------|----------|-----------------|-----------------|
| BMS → Dashboard | GET /api/bms/summary | ✅ Ya, read-only | ❌ Tidak perlu |
| Precooling → Dashboard | GET /api/v5/precooling/readings | ✅ Ya, read-only | ❌ Tidak perlu |
| Precooling AI → Dashboard | POST /api/v5/precooling/ai-decision | ✅ Ya, advisory | ✅ Human review required |
| Optimization → Dashboard | POST /api/v5/optimization/advisory | ✅ Ya, advisory | ✅ `human_approval_required: true` |

---

## 5. Demo Flow

```
1. Buka Frontend Dashboard (http://127.0.0.1:8050)
2. Tab Demand Forecasting → Lihat forecast + leaderboard
3. Tab Supply Forecasting → Lihat produksi PV/WT
4. Tab Optimization → Lihat advisory (dari 5 sources)
   - Status komponen (GET /status)
   - Advisory rekomendasi (POST /advisory)
   - Energy plan, battery rec, risk assessment
5. (Optional) Cek BMS status via GET /api/bms/summary
6. (Optional) Cek Precooling AI via POST /api/v5/precooling/ai-decision
```

---

## 6. System Constraints (Must Be Maintained)

| Constraint | Berlaku Untuk | Enforcement |
|------------|--------------|-------------|
| Advisory only, no direct control | Optimization, Precooling AI | `mode: "advisory_only"` di response |
| Human-in-the-loop | Optimization | `human_approval_required: true` |
| Read-only BMS | BMS Bridge | Tidak ada POST/PUT ke BMS |
| No model retraining | Semua domain | Frozen sejak 7D |
| No frontend changes | Dashboard | Dipisahkan dari BE |
| M1 8GB safe | Seluruh sistem | Single process, async, no GPU required |

---

## 7. Known Limitations (Non-Blocking)

| Issue | Domain | Impact |
|-------|--------|--------|
| Supply leaderboard artifact missing | Supply | Non-blocking untuk demo |
| `/startup-info` returns 404 | Backend | Dokumentasi mismatch, non-blocking |
| Precooling AI uses single query (not 24-48h loop) | Precooling AI | Non-blocking untuk Phase 1 |
| Supply & Weather endpoints staging-only | Optimization Advisory | Status "degraded" jika tidak aktif |
| `scripts/` → `demand_forecasting/scripts/` move incomplete | Repo Hygiene | Tidak memengaruhi runtime |

---

## 8. Future Work / Post-Dissertation Scope

| Item | Domain | Priority |
|------|--------|----------|
| 24-48h precooling loop analysis | Precooling AI | Medium |
| Occupancy-based scheduling | Optimization | Low |
| Live BMS control integration | BMS | High (post-dissertation) |
| Real-time optimizer dispatch | Optimization | High (post-dissertation) |
| Full repo hygiene cleanup | Repo | Low |
| Supply leaderboard artifact generation | Supply | Low |
