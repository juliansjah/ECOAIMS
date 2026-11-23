# BMS Specification Reconciliation Audit — ECOAIMS

**Date:** 2026-05-31  
**Audit Type:** Specification Reconciliation (Audit-Only)  
**Domain:** Battery Management System (BMS) vs Optimizer  
**Scope:** `battery/bms_backend.py`, `api/bms_api.py`, `optimizer/adaptive_control.py`, `battery/simulation.py`

---

## 1. Parameter Comparison — BMS vs Optimizer

### 1.1 Side-by-Side Parameter Table

| Parameter | BMS (`bms_backend.py`) | Optimizer (`adaptive_control.py`) | Simulation (`simulation.py`) | Selisih |
|-----------|------------------------|-----------------------------------|------------------------------|---------|
| **Kapasitas** | 100 Ah | 80 kWh | parameter (`capacity_kwh`) | **16.7×** (4.8 kWh vs 80 kWh) |
| **Tegangan** | 48 V (DC nominal) | Tidak eksplisit | Tidak eksplisit | N/A |
| **SOC Min** | 0.2 (20%) | 0.2 (20%) | 0.2 (default) | ✅ Sama |
| **SOC Max** | 0.8 (80%) | 0.8 (80%) | 0.85 (default) | ✅ Sama (BMS/Opt) |
| **Max Charge** | 50 A (≈ 2.4 kW @ 48V) | 30 kW | parameter (`max_charge_kw`) | **12.5×** |
| **Max Discharge** | 50 A (≈ 2.4 kW @ 48V) | 30 kW | parameter (`max_discharge_kw`) | **12.5×** |
| **Eff. Charge** | Tidak dimodelkan (Coulomb counting) | 0.95 (95%) | 1.0 (default) | BMS: ideal, Opt: realistis |
| **Eff. Discharge** | Tidak dimodelkan | 0.95 (95%) | 1.0 (default) | BMS: ideal, Opt: realistis |
| **Cycle Cost** | Tidak dimodelkan | $0.03/kWh | Tidak dimodelkan | BMS tidak punya ekonomi |
| **Voltage per Cell** | 3.0 – 4.2 V | N/A | N/A | Hanya BMS |
| **Pack Current** | ±50 A | N/A (kW scale) | N/A (kW scale) | Unit berbeda |
| **Temperature** | 5 – 45 °C | N/A | N/A | Hanya BMS |

### 1.2 Interpretasi: Apakah Ini Konflik atau Multi-Skala?

**Kesimpulan: Ini BUKAN konflik — ini adalah model multi-skala untuk aset yang BERBEDA.**

| Aspek | BMS | Optimizer |
|-------|-----|-----------|
| **Skala aset** | Small battery bank (≈5 kWh) | Large BESS (80 kWh) |
| **Level abstraksi** | Low-level (sel, ampere, volt, °C) | High-level (kW, kWh, dispatch) |
| **Domain fokus** | Safety, cell health, protection | Energy dispatch, cost, emission |
| **Tujuan** | Monitor proteksi baterai | Optimasi energi building-scale |
| **Cakupan** | Per-cell (14 sel) | System-level (1 agregat baterai) |

**BMS mendeskripsikan baterai skala kecil** — cocok untuk:
- Battery bank DC 48V (misal: off-grid solar home system, small UPS, atau EV battery pack)
- Total energi terpakai: 4.8 kWh (cukup untuk ~1-2 jam operasi rumah kecil)

**Optimizer mendeskripsikan baterai skala besar** — cocok untuk:
- Building Energy Storage System (BESS) komersial/industri
- Total energi terpakai: 80 kWh (cukup untuk ~8-10 jam operasi gedung)

---

## 2. Analisis Kesesuaian untuk Demo Sidang

### 2.1 Scenario yang Mungkin

| Scenario | BMS + Optimizer Sama? | Masalah |
|----------|----------------------|---------|
| Demo terpisah (BMS sendiri, Optimizer sendiri) | ✅ Aman | Tidak perlu integrasi |
| Demo terintegrasi (BMS → Optimizer) | ❌ **Tidak cocok** | Skala berbeda 16.7× |
| Demo BMS sebagai sensor (protection status) | ✅ Oke | Hanya baca `protection` flags |
| Demo Optimizer pakai battery config dari BMS | ❌ **Tidak cocok** | Parameter fisik berbeda |

### 2.2 Rekomendasi untuk Demo Sidang

**Opsi A: Demo Terpisah (Recommended)**
- BMS API demo: monitoring baterai 48V (4.8 kWh) dengan endpoint `/bms/status`, `/bms/measurement`
- Optimizer demo: dispatch energi dengan battery config 80 kWh
- **Kelebihan:** Masing-masing menunjukkan capability secara independen
- **Kekurangan:** Tidak menunjukkan integrasi end-to-end

**Opsi B: Demo Terintegrasi dengan Adapter (Jika diperlukan)**
- Gunakan `battery/unit_adapter.py` untuk konversi
- TAPI: parameter fisik tetap berbeda (kapasitas, max power)
- **Rekomendasi:** Hanya jika audiens secara spesifik menanyakan integrasi

**Opsi C: Sinkronisasi Parameter**
- Ubah parameter BMS atau Optimizer agar konsisten (misal: set Optimizer `battery_capacity_kwh=4.8`)
- **Rekomendasi:** Tidak untuk demo — ubah parameter hanya untuk deployment aktual

---

## 3. Root Cause: Tidak Ada Shared Configuration

Akar masalahnya bukan pada kode, tetapi pada **ketiadaan shared configuration**:

```
bms_backend.py              adaptive_control.py
┌─────────────────┐        ┌─────────────────────────┐
│ capacity=100 Ah  │        │ battery_capacity=80 kWh │
│ i_max=50 A       │        │ max_charge=30 kW        │
│ v_nominal=48 V   │        │ (no voltage assumption) │
│                  │        │                         │
│ HARDCODED        │        │ HARDCODED (default)     │
└─────────────────┘        └─────────────────────────┘
         │                           │
         │     ⚠️ TIDAK ADA          │
         │     SHARED CONFIG         │
         └───────────────────────────┘
```

Tidak ada file konfigurasi terpusat, tidak ada env var, tidak ada mekanisme sync. Keduanya menggunakan default hardcoded yang ditulis untuk use case yang berbeda.

---

## 4. Source of Truth untuk Demo Sidang

### 4.1 Jika Demo Fokus pada BMS (Battery Management)

| Parameter | Nilai | Sumber |
|-----------|-------|--------|
| Tipe baterai | Li-ion 48V | `bms_backend.py` line 22-23 |
| Kapasitas | 100 Ah (4.8 kWh) | `bms_backend.py` line 24 |
| Jumlah sel | 14 | `bms_backend.py` line 24 |
| Tegangan sel | 3.0 – 4.2 V | `bms_backend.py` line 35-36 |
| Arus maks | ±50 A | `bms_backend.py` line 38-39 |
| Suhu | 5 – 45 °C | `bms_backend.py` line 41-42 |
| SOC operasi | 20% – 80% | `bms_backend.py` line 29-30 |

### 4.2 Jika Demo Fokus pada Optimizer (Energy Dispatch)

| Parameter | Nilai | Sumber |
|-----------|-------|--------|
| Kapasitas BESS | 80 kWh | `adaptive_control.py` line 19 |
| Max charge | 30 kW | `adaptive_control.py` line 23 |
| Max discharge | 30 kW | `adaptive_control.py` line 24 |
| SOC operasi | 20% – 80% | `adaptive_control.py` line 21-22 |
| Efisiensi | 95% RTE | `adaptive_control.py` line 25-26 |
| Cycle cost | $0.03/kWh | `adaptive_control.py` line 39 |

### 4.3 Jika Demo Fokus pada Simulasi

`battery/simulation.py` fleksibel — semua parameter bisa di-set saat inisialisasi:

```python
# Bisa untuk small battery (4.8 kWh) atau large BESS (80 kWh)
battery_small = Battery(capacity_kwh=4.8, max_charge_kw=2.4, max_discharge_kw=2.4)
battery_large = Battery(capacity_kwh=80.0, max_charge_kw=30.0, max_discharge_kw=30.0)
```

---

## 5. Verdict: Conflict or Multi-Scale?

| Kriteria | Hasil |
|----------|-------|
| Apakah BMS dan optimizer memodelkan aset yang sama? | **TIDAK** — BMS: 4.8 kWh kecil, Optimizer: 80 kWh besar |
| Apakah ini konfigurasi yang salah? | **TIDAK** — Masing-masing benar untuk domainnya |
| Apakah ini model multi-skala? | **YA** — BMS granular (cell-level), Optimizer agregat (system-level) |
| Apakah perlu diperbaiki untuk demo sidang? | **TIDAK** — Demo terpisah sudah cukup |
| Apakah perlu diperbaiki untuk produksi? | **YA** — Jika satu aset baterai digunakan, parameter harus sinkron |

**Kesimpulan: Ini adalah MODEL MULTI-SKALA yang valid, BUKAN konflik.**

---

## 6. Rekomendasi Patch Paling Kecil

### Patch S1: Dokumentasi Skala (urgent, zero code)

Tambahkan di `BMS_BACKEND.md` dan `README_BE.md`:
- BMS: small battery bank (48V, 100Ah, 4.8 kWh) — detail per-cell
- Optimizer: large BESS (80 kWh) — agregat system-level
- Simulation: parameter fleksibel untuk kedua skala

### Patch S2: Shared Config Constants (minimal, ~5 lines baru)

Buat file `battery/config.py` yang berisi satu set parameter referensi:

```python
# Konsep (belum implementasi):
BATTERY_SPEC = {
    "small_bank": {"capacity_kwh": 4.8, "max_charge_kw": 2.4},
    "large_bess": {"capacity_kwh": 80.0, "max_charge_kw": 30.0},
}
```

### Patch S3: Parameter Override via Env Var (minimal)

Enable override parameter baterai via env var untuk deployment fleksibel:
- `ECO_BATTERY_CAPACITY_KWH`
- `ECO_BATTERY_MAX_CHARGE_KW`
- `ECO_BATTERY_MAX_DISCHARGE_KW`

**Tidak direkomendasikan untuk fase audit ini — cukup dokumentasi.**

---

## 7. Summary

| Item | Status |
|------|--------|
| Apakah BMS dan optimizer memodelkan aset SAMA? | **TIDAK** (BMS: 4.8 kWh, Opt: 80 kWh) |
| Apakah ini konflik nyata? | **BUKAN** — ini model multi-skala yang valid |
| Apakah perlu patch segera? | **TIDAK** — dokumentasi sudah cukup untuk fase ini |
| Source of truth demo sidang | **Pisahkan demo BMS dan Optimizer** |
| Code diubah? | **TIDAK** |

---

*Audit performed: 2026-05-31 | Type: Specification Reconciliation (Audit-Only)*  
*Verdict: Multi-scale models — NOT a conflict*