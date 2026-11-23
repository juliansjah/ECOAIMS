# BMS Specification Reconciliation — Decision

**Date:** 2026-05-31  
**Decision based on:** `docs/BMS_SPEC_RECONCILIATION_AUDIT.md`  
**Type:** Audit Decision (Audit-Only, no code changed)

---

## Executive Decision

> **BMS dan Optimizer memodelkan aset yang BERBEDA pada skala yang berbeda.**
> Ini BUKAN konflik — ini adalah model multi-skala yang valid.

---

## Decision Details

### Q1: Apakah BMS dan optimizer memodelkan aset yang sama?

| Komponen | Skala | Representasi |
|----------|-------|-------------|
| BMS (`bms_backend.py`) | **Small battery bank** — 4.8 kWh (100 Ah @ 48V) | Low-level: cell voltage, ampere, temperature |
| Optimizer (`adaptive_control.py`) | **Large BESS** — 80 kWh | High-level: kW, kWh, cost, emission |

**Decision:** ❌ **BUKAN aset yang sama.** BMS = battery bank skala kecil (rumah/solar home). Optimizer = BESS skala besar (gedung/industri).

### Q2: Apakah ini konflik nyata atau model multi-skala?

| Kriteria | Temuan |
|----------|--------|
| Perbedaan kapasitas | 16.7× (4.8 kWh vs 80 kWh) |
| Perbedaan max power | 12.5× (2.4 kW vs 30 kW) |
| SOC bounds | ✅ Sama (20%-80%) — konsisten |
| Level abstraksi | Berbeda (cell-level vs system-level) |
| Domain fokus | Berbeda (safety vs ekonomi/energi) |

**Decision:** ✅ **Model multi-skala yang valid.** Keduanya benar untuk domainnya masing-masing. Ini adalah desain yang sengaja dibuat untuk tujuan berbeda, bukan kesalahan konfigurasi.

### Q3: Apakah perlu patch untuk demo sidang?

| Scenario | Rekomendasi | Alasan |
|----------|-------------|--------|
| Demo BMS sendiri | ✅ **Aman — jalan terpisah** | BMS API port 8009, Optimizer port 8008 |
| Demo Optimizer sendiri | ✅ **Aman — jalan terpisah** | Tidak tergantung BMS |
| Demo terintegrasi | ❌ **Tidak disarankan** | Skala berbeda akan membingungkan audiens |
| Tanya audiens tentang integrasi | 🟡 **Siapkan jawaban** | "Multi-scale model — BMS untuk monitoring sel, Optimizer untuk dispatch system-level" |

**Decision:** ✅ **Demo terpisah.** Jangan paksakan integrasi.

### Q4: Source of truth untuk demo?

| If demo asks... | Jawab |
|-----------------|-------|
| "Battery capacity berapa?" | "BMS: 4.8 kWh (48V, 100Ah). Optimizer: 80 kWh. Keduanya adalah skenario berbeda." |
| "Kenapa berbeda?" | "BMS fokus pada monitoring sel dan proteksi (low-level). Optimizer fokus pada dispatch energi building-scale (high-level)." |
| "Bisa disatukan?" | "Bisa dengan adapter, tapi untuk demo ini kami tunjukkan capability masing-masing secara independen." |

---

## Rekomendasi Patch (Prioritas)

| Priority | Action | Usaha | Dampak | Risiko |
|----------|--------|-------|--------|--------|
| **P1 🟢** | Dokumentasi di `BMS_BACKEND.md` dan `README_BE.md` — jelaskan skala aset | ~5 menit | ✅ Tinggi | ✅ Nol |
| **P2 🟡** | Buat `battery/config.py` dengan `BATTERY_SPEC` constants | ~15 menit | ✅ Sedang | ✅ Rendah (file baru) |
| **P3 🟠** | Override parameter via env var (`ECO_BATTERY_*`) | ~30 menit | ✅ Sedang | ✅ Rendah |
| **P4 🔴** | Sinkronisasi default parameter BMS ↔ Optimizer | ~1 jam | ✅ Tinggi | ⚠️ Sedang (ubah default) |

**Rekomendasi:** Kerjakan P1 sekarang. Evaluasi P2-P4 setelah demo sidang.

---

## Confirmation

| Item | Status |
|------|--------|
| Code diubah? | **TIDAK** |
| `bms_backend.py` diubah? | **TIDAK** |
| `bms_api.py` diubah? | **TIDAK** |
| `adaptive_control.py` diubah? | **TIDAK** |
| `unit_adapter.py` diubah? | **TIDAK** (hanya dibuat sebagai file baru) |
| Dokumen baru dibuat | ✅ `BMS_SPEC_RECONCILIATION_AUDIT.md`, `BMS_SPEC_RECONCILIATION_DECISION.md` |
| BMS vs Optimizer memodelkan aset SAMA? | **TIDAK** — multi-scale, bukan konflik |

---

*Decision prepared: 2026-05-31 | Verdict: Multi-scale models — NOT a conflict, NO patch required*