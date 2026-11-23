# ECOAIMS — Demo Runtime Checklist

**Tanggal:** 6 Januari 2026
**Gunakan checklist ini untuk memverifikasi runtime sebelum demo**

---

## Prerequisites

- [ ] Python 3.10+ tersedia
- [ ] Virtual environment aktif (`.venv`)
- [ ] Semua dependencies terinstall: `pip install -r requirements.txt`
- [ ] Frontend repo tersedia di `../ECOAIMS_Adv_FE\ v-4/`
- [ ] Port 8008 (BE) dan 8050 (FE) tidak terpakai

---

## 1. Backend Runtime

**Start command:** `./start-be.sh` atau `./start-be.sh api`

| Check | Command | Expected |
|-------|---------|----------|
| Backend running | `curl -s http://127.0.0.1:8008/health` | `{"status":"ok"}` |
| Deep health | `curl -s http://127.0.0.1:8008/health/deep` | `{"status":"ok","db":{"ok":true,...}}` |
| Backend logs | `tail -f .run/backend.log` | No errors |

---

## 2. Supply Forecasting

| Check | Command | Expected |
|-------|---------|----------|
| Supply predictions | `curl -s http://127.0.0.1:8008/api/v1/forecast/supply/predictions/production` | Array of hourly predictions |

---

## 3. Demand Forecasting

| Check | Command | Expected |
|-------|---------|----------|
| Demand multi-step | `curl -s -X POST http://127.0.0.1:8008/ai/forecast/multi-end-use/multi-step -H "Content-Type: application/json" -d '{"end_use_cols":["total"],"sequence_length":24,"forecast_horizon":24}'` | Multi-step forecast |

---

## 4. BMS Bridge

| Check | Command | Expected |
|-------|---------|----------|
| BMS summary | `curl -s http://127.0.0.1:8008/api/bms/summary` | `{"status":"ok","mode":"demo_bridge",...}` |

---

## 5. Precooling AI Advisory

| Check | Command | Expected |
|-------|---------|----------|
| AI Decision | `curl -s -X POST http://127.0.0.1:8008/api/v5/precooling/ai-decision -H "Content-Type: application/json" -d '{"query_type":"single","current_temp":26.0,"setpoint":24.0,"occupancy_start":"08:00","current_time":"06:00"}'` | AI decision with recommendation |

---

## 6. Optimization Advisory (KRITIS UNTUK FE)

| Check | Command | Expected |
|-------|---------|----------|
| Status | `curl -s http://127.0.0.1:8008/api/v5/optimization/advisory/status` | Component status dari 5 sources |
| Advisory | `curl -s -X POST http://127.0.0.1:8008/api/v5/optimization/advisory/advisory` | Full advisory dengan energy_plan, risks, mode "advisory_only" |
| Root alias | `curl -s -X POST http://127.0.0.1:8008/api/v5/optimization/advisory` | Sama seperti /advisory |

**Response fields:**
- `status` — "ok" atau "degraded"
- `mode` — selalu "advisory_only"
- `human_approval_required` — selalu `true`
- `optimization_score` — skor 0-1
- `energy_plan` — rekomendasi energi
- `precooling_window` — window precooling
- `battery_rec` — rekomendasi baterai
- `risk_assessment` — assessment risiko
- `component_status` — status 5 sumber data

---

## 7. Frontend Dashboard

**Start command:** `./start-be.sh dash` (dari terminal terpisah)

| Check | Expected |
|-------|----------|
| Dashboard loads at `http://127.0.0.1:8050` | ✅ Page renders |
| ⚡ Demand Forecasting Tab | ✅ Build + Callbacks registered |
| ☀️ Supply Forecasting Tab | ✅ Build layout |
| 🎯 Optimization Tab | ✅ Build + Callbacks registered |
| Backend indicator | ✅ "Backend: Connected" di header |

---

## 8. Endpoint FE Optimization (dipakai oleh FE)

| Endpoint | Method | Used By |
|----------|--------|---------|
| `/api/v5/optimization/advisory/status` | GET | Optimization Tab → Status komponen |
| `/api/v5/optimization/advisory/advisory` | POST | Optimization Tab → Advisory |

**Catatan:** FE Optimization menggunakan endpoint di atas.
Pastikan keduanya merespons sebelum demo FE Optimization.

---

## 9. System Limitations (Harus Disebut Saat Demo)

| Limitasi | Penjelasan |
|----------|------------|
| **Advisory only** | Optimization dan Precooling AI tidak mengontrol perangkat secara langsung |
| **Human approval** | Setiap rekomendasi Optimization butuh approval manusia |
| **No live BMS control** | BMS dalam mode read-only, belum terintegrasi ke optimizer |
| **Supply data** | Jika endpoint supply tidak aktif, status Optimization = "degraded" |
| **Single precooling query** | Precooling AI hanya 1 query, bukan loop 24-48h |

---

## 10. Fallback Behavior (Jika Endpoint Tidak Aktif)

| Source | Fallback |
|--------|----------|
| Supply | `{"re_available_kw": 0, "re_confidence": 0}` |
| Demand | `{"peak_demand_kw": 0, "total_energy_kwh": 0}` |
| BMS | SOC 50% (dari spesifikasi statis) |
| Weather | Suhu 30°C, tidak hujan |
| Precooling AI | `{"should_precool": false, "confidence": 0}` |

---

## 11. Quick Troubleshooting

| Problem | Solution |
|---------|----------|
| Backend tidak start | Cek port 8008: `lsof -i :8008`. Kill: `kill $(lsof -t -i :8008)` |
| Dashboard tidak start | Cek port 8050: `lsof -i :8050` |
| Module not found | `pip install -r requirements.txt` dari root proyek |
| `dashboard.tabs` import error | Pastikan `dashboard/tabs/__init__.py` punya imports MonitoringTab + ForecastingTab |
| BMS 404 | BMS bridge di `GET /api/bms/summary` (port 8008), bukan port 8009 |
| Precooling AI 404 | Pastikan `precooling_ai_router` di-import di `api/app_factory.py` |
| Optimization 404 | Pastikan `optimization_advisory_router` di-import di `api/app_factory.py` |

---

## 12. Checklist Final Sebelum Demo

- [ ] Backend menyala: `curl -s http://127.0.0.1:8008/health`
- [ ] Supply endpoint OK: `curl -s http://127.0.0.1:8008/api/v1/forecast/supply/predictions/production`
- [ ] Demand endpoint OK: `curl -s -X POST http://127.0.0.1:8008/ai/forecast/multi-end-use/multi-step ...`
- [ ] BMS endpoint OK: `curl -s http://127.0.0.1:8008/api/bms/summary`
- [ ] Precooling AI OK: `curl -s -X POST http://127.0.0.1:8008/api/v5/precooling/ai-decision ...`
- [ ] **Optimization status OK: `curl -s http://127.0.0.1:8008/api/v5/optimization/advisory/status`**
- [ ] **Optimization advisory OK: `curl -s -X POST http://127.0.0.1:8008/api/v5/optimization/advisory/advisory`**
- [ ] Dashboard menyala di `http://127.0.0.1:8050`
- [ ] Optimization Tab merender dengan benar
- [ ] Semua responses return 200 (degraded status OK untuk demo)
