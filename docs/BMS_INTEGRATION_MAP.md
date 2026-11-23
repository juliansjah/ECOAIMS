# BMS Integration Map — ECOAIMS

**Date:** 2026-05-31  
**Audit Type:** Integration Mapping (Audit-Only)  
**Domain:** Battery Management System (BMS)  
**Scope:** `battery/unit_adapter.py` → `battery/bms_backend.py` → `api/bms_api.py` → `optimizer/adaptive_control.py`

---

## 1. Ringkasan Arsitektur Integrasi

```
battery/bms_backend.py          api/bms_api.py             optimizer/adaptive_control.py
┌─────────────────────┐       ┌──────────────────┐        ┌────────────────────────────┐
│ BatteryManagement   │       │ FastAPI (port 8009)│       │ AdaptiveDispatchOptimizer  │
│ System              │──────▶│                  │        │                            │
│                     │       │ POST /bms/       │        │ OptimizerConfig (battery   │
│ - SOC (0-1)         │       │   measurement    │        │   params in kW/kWh)        │
│ - integrate_renew() │       │ POST /bms/       │        │ optimize_dispatch()         │
│   → charge_a (A)    │       │   integrate-     │        │   → battery_charge_kwh     │
│   → discharge_a (A) │       │   renewable      │        │   → battery_discharge_kwh  │
│   → grid_a (A)      │       │   → result in A  │        │   → soc                    │
│ - balance_cells()   │       │ GET /bms/status  │        │ project_policy_action()    │
│   → per-cell bal A  │       │ POST /bms/       │        │   → battery_action_level   │
│ - update_soc(Ah)    │       │   log-event      │        │   (0.0±1.0 normalized)     │
│ - log (Ah, V, °C)   │       │ GET /bms/        │        │                            │
│                     │       │   export-log     │        └────────────────────────────┘
└─────────────────────┘       └──────────────────┘
                                      │
                                      │ (standalone port 8009)
                                      ▼
                              battery/unit_adapter.py  ← NEW (safe, reusable)
                              ┌─────────────────────────┐
                              │ ampere_to_kw(A) → kW    │
                              │ kw_to_ampere(kW) → A    │
                              │ wh_to_kwh(Wh) → kWh     │
                              │ kwh_to_wh(kWh) → Wh     │
                              │ BATTERY_VOLTAGE_V = 48V │
                              └─────────────────────────┘
```

**Kesimpulan Arsitektur:** BMS saat ini **STANDALONE** — tidak ada data yang mengalir dari BMS API ke Optimizer secara langsung. Keduanya beroperasi secara independen dengan asumsi dan satuan yang berbeda.

---

## 2. Titik Integrasi — Mapping Detail

### 2.1 Output BMS yang Perlu Diadaptasi (dari A/Wh ke kW/kWh)

| # | Source | Function | Output Unit | Target Consumer | Status |
|---|--------|----------|-------------|-----------------|--------|
| I-1 | `bms_backend.py` | `integrate_renewable()` | `charge_a: float` (A) | Tidak ada — hanya via API response | **MISSING** |
| I-2 | `bms_backend.py` | `integrate_renewable()` | `discharge_a: float` (A) | Tidak ada — hanya via API response | **MISSING** |
| I-3 | `bms_backend.py` | `integrate_renewable()` | `grid_a: float` (A) | Tidak ada — hanya via API response | **MISSING** |
| I-4 | `bms_backend.py` | `balance_cells()` | `dict[cell_id]: float` (A) | Read-only (visualization) | **READ_ONLY** |
| I-5 | `bms_backend.py` | `update_soc()` | `delta_ah: float` (Ah) | Internal BMS state | **ACTIVE** (internal) |
| I-6 | `bms_backend.py` | `allow_charge()` | `bool` | Protection gate | **ACTIVE** (internal) |
| I-7 | `bms_backend.py` | `allow_discharge()` | `bool` | Protection gate | **ACTIVE** (internal) |
| I-8 | `bms_backend.py` | `check_protection()` | `dict[str, bool]` | Read-only (API response) | **READ_ONLY** |

### 2.2 Input BMS yang Mungkin dari Optimizer (dari kW ke A)

| # | Source | Function | Input Unit | Currently Provided? | Status |
|---|--------|----------|-----------|---------------------|--------|
| I-9 | `bms_backend.py` | `update_soc(current_a, dt_hours)` | `current_a: float` (A) | Tidak — tidak ada yang memanggil dari luar BMS API | **MISSING** |
| I-10 | `bms_backend.py` | `update_pack_measurement()` | `pack_voltage/current/temp` | Hanya via POST `/bms/measurement` | **CANDIDATE** |
| I-11 | `bms_backend.py` | `integrate_renewable()` | `pv_power/wind_power/load_power` (W) | Hanya via POST `/bms/integrate-renewable` | **CANDIDATE** |

### 2.3 Parameter BMS vs Optimizer — Konfigurasi Default Berbeda

| Parameter | BMS (`bms_backend.py`) | Optimizer (`adaptive_control.py`) | Match? |
|-----------|------------------------|-----------------------------------|--------|
| Capacity | 100 Ah (4.8 kWh @ 48V) | 80 kWh | **❌ TIDAK** |
| SOC Min | 0.2 (20%) | 0.2 (20%) | **✅ SAMA** |
| SOC Max | 0.8 (80%) | 0.8 (80%) | **✅ SAMA** |
| Max Charge | 50 A (2.4 kW @ 48V) | 30 kW | **❌ TIDAK** (BMS: 2.4 kW, Opt: 30 kW) |
| Max Discharge | 50 A (2.4 kW @ 48V) | 30 kW | **❌ TIDAK** (BMS: 2.4 kW, Opt: 30 kW) |
| Voltage | 48 V (asumsi DC) | Tidak eksplisit | **N/A** |

### 2.4 Endpoints API BMS yang Tidak Terintegrasi

| Endpoint | Optimizer Consumer? | Dashboard Consumer? | Main API Consumer? | Status |
|----------|-------------------|--------------------|--------------------|--------|
| `POST /bms/measurement` | ✗ | ✗ | ✗ | **MISSING** |
| `POST /bms/integrate-renewable` | ✗ | ✗ | ✗ | **MISSING** |
| `GET /bms/status` | ✗ | ✗ | ✗ | **MISSING** |
| `POST /bms/log-event` | ✗ | ✗ | ✗ | **MISSING** |
| `GET /bms/export-log` | ✗ | ✗ | ✗ | **MISSING** |

---

## 3. Klasifikasi Titik Integrasi

| Klasifikasi | Definisi | Jumlah |
|-------------|----------|--------|
| **ACTIVE** | Data mengalir langsung antara BMS dan konsumen dengan unit yang konsisten | 2 (I-5, I-7) — internal BMS state |
| **CANDIDATE** | Fungsi siap untuk diintegrasikan tetapi belum terhubung (API ada, unit adapter tersedia) | 2 (I-10, I-11) |
| **MISSING** | Titik integrasi yang diperlukan untuk data flow end-to-end tetapi belum ada implementasinya | 6 (I-1, I-2, I-3, I-9, + 5 endpoints API) |
| **READ_ONLY** | Output hanya untuk reporting/visualisasi, bukan untuk kontrol loop | 2 (I-4, I-8) |

**Rasio: ACTIVE 2 / CANDIDATE 2 / MISSING 6 / READ_ONLY 2**

---

## 4. Status Integrasi: STANDALONE (Belum Terintegrasi)

BMS saat ini beroperasi sebagai **microservice standalone** dengan karakteristik:

1. **Tidak ada data flow BMS → Optimizer:** Optimizer tidak pernah memanggil BMS API atau `BatteryManagementSystem` secara langsung. Optimizer menggunakan `OptimizerConfig.battery_*` parameter yang nilainya **independen** dari BMS dan bisa berbeda secara signifikan (kapasitas 80 kWh vs 4.8 kWh).

2. **Tidak ada data flow Optimizer → BMS:** Optimizer tidak mengirimkan keputusan dispatch (charge/discharge setpoint) kembali ke BMS. BMS tidak mengetahui aksi aktual yang diambil oleh optimizer.

3. **Unit mismatch belum teratasi:** Optimizer bekerja dalam kW/kWh, BMS dalam A/Wh/Ah. `battery/unit_adapter.py` sudah tersedia sebagai adapter tapi belum digunakan.

4. **Parameter konfigurasi divergen:** BMS dan Optimizer memiliki kapasitas dan batas daya default yang berbeda (lihat 2.3). Belum ada mekanisme sinkronisasi konfigurasi.

---

## 5. Rekomendasi Patch Paling Kecil Berikutnya

### Patch P1: Dokumentasi Integrasi (urgent, zero code)

Tambahkan catatan di `BMS_BACKEND.md` bahwa:
- `integrate_renewable` mengembalikan ampere (A), bukan kW
- Gunakan `battery.unit_adapter.ampere_to_kw()` untuk konversi ke kW
- Asumsi tegangan 48V DC
- Efisiensi converter belum termasuk

### Patch P2: Adapter Aware Wrapper (minimal, opsional)

Buat wrapper sederhana yang memanggil `BatteryManagementSystem` dan mengkonversi outputnya ke kW menggunakan `ampere_to_kw()`. Tidak perlu ubah `bms_backend.py` — cukup gunakan adapter di layer API atau service baru:

```python
# Concept (not implemented in this audit):
from battery.unit_adapter import ampere_to_kw
result_a = bms.integrate_renewable(pv, wind, load)
result_kw = {k: ampere_to_kw(v) for k, v in result_a.items()}
```

### Patch P3: Optimizer BMS-Aware Config (moderate)

Sinkronisasi parameter default antara BMS dan Optimizer. Rekomendasi awal:
- Gunakan BMS config sebagai source of truth untuk parameter fisik baterai
- Optimizer config menerima parameter dari BMS (atau dari konfigurasi terpusat)

### Tidak Direkomendasikan Saat Ini

❌ **End-to-end control loop** — terlalu besar untuk fase audit.  
❌ **Migrasi BMS ke main API** — perubahan arsitektur besar.  
❌ **Realtime data pipeline** — kompleksitas tinggi.

---

## 6. Summary Mapping Table

| Dari | Ke | Unit Source | Unit Target | Adapter? | Status |
|------|----|------------|-------------|----------|--------|
| BMS `integrate_renewable()` | Optimizer dispatch decision | A (Ampere) | kW | ✅ `ampere_to_kw()` | **MISSING** (tidak ada data flow) |
| Optimizer battery setpoint | BMS `update_soc()` | kW | A (Ampere) | ✅ `kw_to_ampere()` | **MISSING** (tidak ada data flow) |
| BMS `battery_capacity_ah` | Optimizer `battery_capacity_kwh` | Ah | kWh | ✅ `wh_to_kwh()` (Ah×V→Wh→kWh) | **MISSING** (config divergen) |
| BMS `pack_voltage/current` | Optimizer state | V, A | kW | ✅ `ampere_to_kw(P=V×I)` | **CANDIDATE** (API tersedia) |
| BMS balance current | Visualization | A | A | N/A | **READ_ONLY** |
| BMS protection status | Dashboard alerts | bool | bool | N/A | **READ_ONLY** |

---

*Audit performed: 2026-05-31 | Type: Integration Mapping (Audit-Only)*  
*Status: BMS is STANDALONE — no active data integration with optimizer*