# BMS Demo Presentation Bridge — ECOAIMS

**Date:** 2026-05-31  
**Type:** Read-Only Demo Bridge  
**Endpoint:** `GET /api/bms/summary` (port 8008 — main API)  
**Status:** ✅ Deployed and tested

---

## 1. Tujuan Endpoint

`GET /api/bms/summary` menyediakan **jalur runtime resmi** untuk menampilkan status BMS dalam demo ECOAIMS tanpa membutuhkan:

- Integrasi dengan optimizer (`adaptive_control.py`)
- Control loop baru
- Modifikasi frontend
- BMS API (port 8009) berjalan

Endpoint ini bersifat **READ-ONLY** dan **safe untuk M1 8GB**.

---

## 2. Field Utama Respons

| Field | Type | Description |
|-------|------|-------------|
| `status` | `str` | `"ok"` |
| `mode` | `str` | `"demo_bridge"` — menandakan ini endpoint demo |
| `bms_live_available` | `bool` | Apakah BMS runtime (api.bms_api) sedang berjalan |
| `live_state` | `dict \| null` | Live SOC, protection status, alert count (null jika BMS tidak jalan) |
| `physical_bms_spec` | `dict` | Spesifikasi BMS fisik: 48V, 100Ah, 4.8 kWh, 14 sel, ±50A, SOC 20-80% |
| `site_bess_spec` | `dict` | Spesifikasi site BESS: 80 kWh, 30 kW, 95% RTE, SOC 20-80% |
| `scale_model` | `str` | `"multi_scale"` — BMS = small bank, Optimizer = large BESS |
| `dispatch_coupled` | `bool` | `false` — BMS tidak di-couple ke optimizer |
| `notes` | `dict` | Catatan demo: port, adapter status, rekomendasi demo |

---

## 3. Kenapa Masih Read-Only?

| Alasan | Detail |
|--------|--------|
| **BMS adalah standalone microservice** (port 8009) | Tidak terdaftar di main API. Bridge hanya membaca state jika BMS kebetulan jalan. |
| **BMS dan Optimizer memodelkan aset berbeda** | BMS: 4.8 kWh (small bank). Optimizer: 80 kWh (large BESS). Multi-scale, bukan konflik. |
| **Tidak ada control loop** | Endpoint hanya membaca, tidak mengirim perintah ke BMS atau optimizer. |
| **Fallback graceful** | Jika BMS runtime tidak tersedia, endpoint tetap return spec + `bms_live_available: false`. Tidak crash. |

---

## 4. Kenapa Belum di-Couple ke Optimizer?

| Alasan | Detail |
|--------|--------|
| **Unit mismatch** | BMS output dalam ampere (A), Optimizer dalam kilowatt (kW). Adapter `battery/unit_adapter.py` sudah siap tapi belum dipakai di runtime. |
| **Skala aset berbeda 16.7×** | BMS: 4.8 kWh, Optimizer: 80 kWh. Integrasi langsung akan menghasilkan dispatch error. |
| **Tujuan demo** | Demo terpisah lebih jelas: BMS untuk cell-level monitoring, Optimizer untuk system-level dispatch. |
| **Rekomendasi** | Integrasi penuh hanya untuk deployment produksi dengan satu aset baterai nyata. |

---

## 5. Cara Pakai untuk Demo

### 5.1 Tanpa BMS Runtime (default — selalu jalan)

```bash
curl http://127.0.0.1:8008/api/bms/summary
```

Response akan menyertakan `bms_live_available: false`. Semua spec tetap tersedia.

### 5.2 Dengan BMS Runtime (jika port 8009 ikut jalan)

```bash
# Terminal 1: BMS API
uvicorn api.bms_api:app --port 8009

# Terminal 2: Main API
uvicorn api.app_factory:app --port 8008

# Test
curl http://127.0.0.1:8008/api/bms/summary
```

Response akan menyertakan `bms_live_available: true` + `live_state` dengan SOC aktual.

---

## 6. Dependencies

| Dependency | Required? | Source |
|-----------|-----------|--------|
| `battery/config.py` | ✅ Yes | Canonical dual-scale config |
| `api.bms_api` (BMS runtime) | ❌ No (fallback graceful) | Untuk live state |
| `optimizer/adaptive_control.py` | ❌ No | Tidak disentuh |

**Tidak ada dependency ke:**
- Frontend
- Optimizer dispatch logic
- Model artifacts
- Database

---

## 7. Sample Response (dengan live BMS)

```json
{
    "status": "ok",
    "mode": "demo_bridge",
    "timestamp": "2026-05-31T01:58:35.808692+00:00",
    "bms_live_available": true,
    "live_state": {
        "soc": 0.5,
        "protection": {
            "charge_enable": true,
            "discharge_enable": true,
            "alerts": []
        },
        "update_count": 0,
        "alert_count": 0
    },
    "physical_bms_spec": {
        "voltage_v": 48.0,
        "capacity_ah": 100.0,
        "capacity_kwh": 4.8,
        "cell_count": 14,
        "cell_voltage_range": [3.0, 4.2],
        "max_current_a": 50.0,
        "max_charge_kw": 2.4,
        "max_discharge_kw": 2.4,
        "temperature_range_c": [5.0, 45.0],
        "soc_range": [0.2, 0.8]
    },
    "site_bess_spec": {
        "capacity_kwh": 80.0,
        "max_charge_kw": 30.0,
        "max_discharge_kw": 30.0,
        "charge_efficiency": 0.95,
        "discharge_efficiency": 0.95,
        "soc_range": [0.2, 0.8],
        "cycle_cost_per_kwh": 0.03,
        "label": "Default Site BESS (80 kWh)"
    },
    "scale_model": "multi_scale",
    "dispatch_coupled": false,
    "notes": {
        "bms_is_standalone_microservice": true,
        "bms_port": 8009,
        "optimizer_port": 8008,
        "unit_adapter_ready": true,
        "config_reconciled": true,
        "live_bms_runtime": true,
        "recommended_demo": "Separate — BMS shows cell-level monitoring, Optimizer shows system dispatch"
    }
}
```

---

## 8. File yang Terlibat

| File | Action |
|------|--------|
| `battery/config.py` | ✅ Source of truth (existing, from previous phase) |
| `api/routes/bms_bridge.py` | ✅ **NEW** — Demo bridge endpoint |
| `api/routes/__init__.py` | ✅ **Modified** — Added export |
| `api/app_factory.py` | ✅ **Modified** — Registered router |
| `docs/BMS_DEMO_BRIDGE.md` | ✅ **NEW** — This document |

---

*Prepared: 2026-05-31 | Endpoint: GET /api/bms/summary | Read-only, no optimizer coupling*