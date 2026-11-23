# BMS Integration — Next Step

**Date:** 2026-05-31  
**Type:** Next-Step Recommendation (Audit-Only)  
**Based on:** `docs/BMS_INTEGRATION_MAP.md`

---

## Executive Summary

BMS saat ini adalah **STANDALONE microservice** dengan **6 titik integrasi MISSING** dari total 12 titik yang dipetakan. Tidak ada data flow antara BMS API dan Optimizer. `battery/unit_adapter.py` sudah tersedia sebagai fondasi konversi satuan.

---

## Patch Recommendation Priority

### ✅ P0 (SELESAI) — `battery/unit_adapter.py`

Adapter konversi sudah dibuat dan terverifikasi (15/15 tests PASS). Fondasi untuk semua integrasi berikutnya.

| Fungsi | Status |
|--------|--------|
| `ampere_to_kw()` | ✅ Siap |
| `kw_to_ampere()` | ✅ Siap |
| `wh_to_kwh()` | ✅ Siap |
| `kwh_to_wh()` | ✅ Siap |

---

### 🟢 P1 — Dokumentasi Integrasi (0 baris code, urgent)

**Tujuan:** Pastikan developer tahu bahwa BMS output dalam A dan ada adapter siap pakai.

| Task | File Target |
|------|-------------|
| Update `BMS_BACKEND.md` — tambah note unit conversion | `demand_forecasting/docs/BMS_BACKEND.md` |
| Update `README_BE.md` — sebut `battery/unit_adapter.py` | `README_BE.md` |

---

### 🟡 P2 — BMS API Adapter Layer (~10-15 lines, opsional)

**Tujuan:** Sediakan endpoint `/bms/status-kw` yang mengembalikan status BMS dalam kW/kWh tanpa mengubah `bms_backend.py`.

```
POST /bms/integrate-renewable-kw  ← baru
  Input: {"pv_power", "wind_power", "load_power"}  (dalam W)
  Output: {"charge_kw", "discharge_kw", "grid_kw"}  (dalam kW)
```

File target: `api/bms_api.py` (tambah endpoint baru, jangan ubah yang lama)

---

### 🟠 P3 — Sinkronisasi Konfigurasi BMS ↔ Optimizer (~5 lines)

**Tujuan:** Pastikan parameter baterai konsisten antara BMS dan Optimizer.

| Parameter | BMS | Optimizer (saat ini) | Rekomendasi |
|-----------|-----|---------------------|-------------|
| Kapasitas | 100 Ah (4.8 kWh) | 80 kWh | Sinkronkan ke nilai yang sama |
| Max Charge | 2.4 kW (50A @ 48V) | 30 kW | Tentukan nilai yang konsisten |
| Max Discharge | 2.4 kW (50A @ 48V) | 30 kW | Tentukan nilai yang konsisten |

File target: Hanya dokumentasi — parameter diubah saat deploy sesuai baterai aktual.

---

### 🔴 P4 — End-to-End Integration Test (NEW test file)

**Tujuan:** Verifikasi bahwa adapter berfungsi di konteks nyata.

```
tests/test_unit_adapter.py  ← rekomendasi untuk next phase
- test_ampere_to_kw_bms_context()
- test_kw_to_ampere_optimizer_context()
- test_roundtrip_loss()
- test_edge_cases()
```

---

## Quick Win yang Paling Bernilai

Dari semua rekomendasi, **P1 (dokumentasi)** adalah yang paling bernilai dengan usaha paling kecil:

| Patch | Usaha | Dampak | Risiko |
|-------|-------|--------|--------|
| P1 | ~5 menit (dokumentasi) | ✅ Tinggi — mencegah miskomunikasi unit | ✅ Nol |
| P2 | ~30 menit (+2 endpoint) | ✅ Sedang — adapter siap runtime | ✅ Rendah — tidak ubah kode lama |
| P3 | ~10 menit (dokumentasi) | ✅ Sedang — konsistensi parameter | ✅ Nol |
| P4 | ~1 jam (test file baru) | ✅ Tinggi — jaminan integrasi | ✅ Nol — test only |

---

## Kesimpulan Akhir

| Item | Status |
|------|--------|
| BMS integration status | **STANDALONE** (belum terintegrasi) |
| Blocking issue? | **TIDAK** |
| Adapter ready? | ✅ `battery/unit_adapter.py` (15/15 tests PASS) |
| Code changes in this audit? | **NOL** — hanya `unit_adapter.py` (file baru) |
| Docs updated? | ✅ 4 dokumen audit + 1 file adapter |
| Rekomendasi patch berikutnya | **P1:** Dokumentasi unit conversion di `BMS_BACKEND.md` |

---

*Audit performed: 2026-05-31 | Type: Integration Next-Step (Audit-Only)*  
*No existing code modified — only `battery/unit_adapter.py` created as new safe file*