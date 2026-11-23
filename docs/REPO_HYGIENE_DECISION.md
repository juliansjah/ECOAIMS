# Repository Hygiene — Decision Report

**Date:** 2026-06-01  
**Baseline:** `optimization-advisory-minimal-ready` (commit `deeb74a`)  
**Decision:** ⛔ REPO TIDAK AMAN untuk lanjut fitur baru — harus dibersihkan dulu  

---

## 1. Temuan Utama

### 🚩 Critical Issues (Harus diperbaiki sebelum fitur baru)

| # | Issue | Severity | Action |
|---|-------|----------|--------|
| 1 | `dashboard/tabs/__init__.py` — imports dihapus total | 🔴 BLOCKER | Restore imports |
| 2 | `requirements.txt` — dari 31 curated → 256 `pip freeze` dump | 🔴 BLOCKER | Kembalikan ke curated list |
| 3 | `scripts/` 69 file deleted + `demand_forecasting/scripts/` 71 file untracked | 🟡 HIGH | Resmi-kan move atau restore |

### 🟡 Moderate Issues

| # | Issue | Action |
|---|-------|--------|
| 4 | 157 docs file deleted — sebagian besar aman, beberapa perlu dicek | Selective restore |
| 5 | `backend/` — 6 file untracked: baru atau leftover? | Verifikasi dan decide |
| 6 | `dashboard/tabs/` — 8 file untracked (demand_tab, optimization_tab, supply_tab, settings/) | Decide apakah ini restructure sengaja |
| 7 | `.gitignore` — staged change tanpa diff jelas | Unstaged dulu |

### 🟢 Low Issues

| # | Issue | Action |
|---|-------|--------|
| 8 | `ECOAIMS_Final_Submission_BE.zip`, `FINAL_DELIVERABLES/`, `app(2).py` | Hapus (artifact) |
| 9 | `test_stress_enhanced.py` | Add to `.gitignore` or hapus |
| 10 | `app.py`, `run_backend.sh` — untracked | Decide apakah akan di-track |

---

## 2. Analisis Perubahan Modified Files

### dashboard/tabs/__init__.py
```
Sebelum: from .monitoring import MonitoringTab; from .forecasting import ForecastingTab
Sesudah: """dashboard.tabs — modular tab components for ECOAIMS Dashboard"""
```
**Verdict:** ACCIDENTAL DELETE. Import statements tidak boleh dihapus tanpa verifikasi bahwa modul-modul tersebut sudah tidak digunakan lagi. `MonitoringTab` dan `ForecastingTab` masih di-refer oleh kode lain.

**Rekomendasi:** RESTORE segera. Jika ingin merestructure, lakukan dalam branch terpisah dengan refactor menyeluruh.

### requirements.txt
```
Sebelum: 31 baris curated dependencies (numpy, scipy, pandas, dll — dengan version bounds)
Sesudah: 256 baris hasil `pip freeze` (semua dependency termasuk transitive)
```
**Verdict:** OVERWRITE TIDAK SENGAJA. File ini seharusnya berisi curated list, bukan dump.

**Rekomendasi:** RESTORE ke versi sebelumnya. Simpan dump requirements jika perlu sebagai `requirements-full.txt` untuk reproducibility.

### start-be.sh
```
Sebelum: Single-mode launcher (FastAPI backend only)
Sesudah: Multi-mode launcher (api|dash) dengan case statement
```
**Verdict:** INTENTIONAL ENHANCEMENT. Perubahan ini positif.

**Rekomendasi:** PERTAHANKAN.

### .gitignore (staged)
**Verdict:** Diff kosong — kemungkinan perubahan whitespace atau encoding. Tidak berdampak.

**Rekomendasi:** Unstage sementara.

---

## 3. Analisis scripts/ → demand_forecasting/scripts/ Move

**Observasi detail:** 
- 69 file dari `scripts/` di-delete dari working tree
- 71 file muncul di `demand_forecasting/scripts/` sebagai untracked
- Hampir semua filename identik 1:1
- Hanya `preprocess/` subdir dan `train_baselines_7b.py` yang benar-benar baru

**Verdict:** Ini adalah *intentional refactoring* (organize scripts ke domain-specific folder) yang tidak di-commit dengan benar. File di old location dihapus secara fisik, tapi git masih tracking mereka.

**Rekomendasi:**
- **Jika ingin move final:** `git rm scripts/*` + `git add demand_forecasting/scripts/` → 1 commit
- **Jika ingin revert:** `git restore scripts/` + hapus `demand_forecasting/scripts/` → restore semua file
- **Rekomendasi kami:** PERTIMBANGKAN dengan hati-hati karena `scripts/` mungkin dirujuk oleh dokumentasi, CI/CD, atau workflow lain

---

## 4. Analisis docs/ Cleanup

**Observasi detail:**
- 157 dari 191 docs/ file di-delete
- Kebanyakan adalah intermediate reports dari pipeline modeling (report_5d*, report_6*, report_7*)
- Beberapa adalah duplicate/copy files (INDOOR_* copy.md, FPA_REPORT_* copy.*)
- Beberapa adalah docs fase lama yang sudah selesai (PHASE3_*, PHASE4_*, PHASE5_*)
- Tersisa 34 docs/ file masih di-track (termasuk yang bernilai seperti BMS_*, OPTIMIZATION_*, PRECOOLING_*)

**Verdict:** Sebagian besar aman untuk dihapus. Namun ada beberapa yang perlu dipertimbangkan:

| File | Rekomendasi |
|------|-------------|
| `docs/ARCHITECTURE.md` | ⚠️ PERTIMBANGKAN RESTORE — mungkin masih relevan |
| `docs/QUICKSTART.md` | ⚠️ PERTIMBANGKAN RESTORE — berguna untuk onboarding |
| `docs/BATTERY_MANAGEMENT.md` | ⚠️ PERTIMBANGKAN RESTORE — dokumentasi battery |
| `docs/BACKEND_OPS_GUIDE.md` | ⚠️ PERTIMBANGKAN RESTORE — ops guide |
| `docs/PRD_BACKEND.md` | ⚠️ PERTIMBANGKAN RESTORE — product requirements |
| 100+ docs/report_* files | ✅ HAPUS — intermediate audit trail yang sudah tidak diperlukan |
| 10+ docs/INDOOR_* files | ✅ HAPUS — fase sudah selesai |
| 6 docs/figure_3_* files | ✅ HAPUS — sudah tidak sesuai diagram |

---

## 5. Analisis Untracked Files

### ⚠️ Perlu Owner Decision

| File | Analisis | Rekomendasi |
|------|----------|-------------|
| `app.py` | Dash app entry point | TRACK jika aktif digunakan |
| `run_backend.sh` | Alternative start script | TRACK — useful |
| `backend/__init__.py` | Init for backend package | TRACK — perlu untuk package |
| `backend/anomaly_detector.py` | New backend service | TRACK jika selesai |
| `backend/demand_engine.py` | New backend service | TRACK jika selesai |
| `backend/simulation_trigger.py` | New backend service | TRACK jika selesai |
| `backend/schemas/` | Schema definitions | TRACK |
| `dashboard/tabs/demand_tab.py` | New dashboard tab | TRACK |
| `dashboard/tabs/optimization_tab.py` | New dashboard tab | TRACK |
| `dashboard/tabs/supply_tab.py` | New dashboard tab | TRACK |
| `dashboard/tabs/settings/*` | Settings sub-tabs | TRACK |
| `dashboard/tabs/optimization.py` | Optimization module | TRACK |
| `models/__init__.py` | Model package init | TRACK |
| `models/demand_manifest.json` | Model manifest | TRACK |
| `tests/test_phase1_verification.py` | Test file | TRACK |
| `FILE_PATH_FIX_DOCUMENTATION.md` | Path fix documentation | TRACK |
| `PHASE1_VERIFICATION_SUMMARY.md` | Phase summary | TRACK |
| `examples/*` | Demo scripts | TRACK atau defer |

### ✅ Harus Di-ignore / Dihapus

| File | Alasan |
|------|--------|
| `ECOAIMS_Final_Submission_BE.zip` | Binary zip artifact |
| `FINAL_DELIVERABLES/` | Generated deliverables folder |
| `app(2).py` | Duplikat tidak sengaja |
| `test_stress_enhanced.py` | Test artifact sementara |

---

## 6. Ringkasan Rekomendasi Per Grup

| Grup | # Files | Rekomendasi |
|------|---------|-------------|
| Optimization docs | 6 untracked | ✅ PERTAHANKAN — bagian dari fitur |
| Optimization code | 6 files (in commit) | ✅ SUDAH DI-COMMIT |
| scripts/ deleted | 69 files | 🟡 DECIDE — move atau restore? |
| demand_forecasting/scripts/ | 71 untracked | 🟡 DECIDE — track atau hapus? |
| docs/ deleted | 157 files | ✅ HAPUS — mayoritas aman (kecuali 5 perlu dicek) |
| dashboard/tabs/__init__.py | 1 modified | 🔴 RESTORE imports |
| requirements.txt | 1 modified | 🔴 RESTORE ke curated |
| start-be.sh | 1 modified | ✅ PERTAHANKAN |
| Artifact files | 5-7 files | 🗑️ HAPUS |
| backend/ untracked | 5-6 files | ✅ TRACK (backend services) |
| dashboard/tabs/ untracked | 8 files | ✅ TRACK (dashboard tabs) |
| Lain-lain | 10-15 files | 🟡 DECIDE per-file |

---

## 7. Urutan Eksekusi yang Direkomendasikan

**Peringatan: Perintah-perintah di bawah ini BELUM dijalankan. Hanya rekomendasi.**

### Fase 1 — Backup State Saat Ini
```bash
git checkout -b hygiene/backup-pre-cleanup
git add -A
git commit -m "chore: snapshot working tree before hygiene cleanup"
git checkout main
```

### Fase 2 — Restore Critical Files
```bash
git restore dashboard/tabs/__init__.py
git restore requirements.txt
```

### Fase 3 — Clean Artifacts
```bash
rm ECOAIMS_Final_Submission_BE.zip
rm -rf FINAL_DELIVERABLES/
rm "app(2).py"
```

### Fase 4 — Handle scripts/ Move
**Opsi A (Finalize move):**
```bash
git rm scripts/__init__.py scripts/audit_dash_callbacks.py ...  # semua 69 file
git add demand_forecasting/scripts/
```
**Opsi B (Revert move):**
```bash
git restore scripts/
rm -rf demand_forecasting/scripts/
```

### Fase 5 — Selective Docs Restore
```bash
git restore docs/ARCHITECTURE.md
git restore docs/QUICKSTART.md
git restore docs/BATTERY_MANAGEMENT.md
git restore docs/BACKEND_OPS_GUIDE.md
git restore docs/PRD_BACKEND.md
```

### Fase 6 — Track Untracked Files
```bash
git add backend/ dashboard/tabs/demand_tab.py dashboard/tabs/optimization_tab.py dashboard/tabs/supply_tab.py dashboard/tabs/settings/ models/ app.py run_backend.sh
```

### Fase 7 — Commit Hygiene Changes
```bash
git add -A
git commit -m "chore: repo hygiene — restore critical files, finalize scripts move, clean artifacts"
```

---

## 8. Kesimpulan

**⚠️ REPO TIDAK AMAN UNTUK FITUR BARU**

Repo dalam kondisi *working tree sangat kotor* dengan 336 perubahan belum ter-commit. Risiko melanjutkan fitur baru tanpa cleanup:

1. **Blocker:** `dashboard/tabs/__init__.py` — broken import → dashboard error
2. **Blocker:** `requirements.txt` — 256 pinned deps → install/update error
3. **Confusion:** scripts/ deleted tapi belum final → workflow broken
4. **Pollution:** 100+ file tidak relevan di git status → sulit membedakan perubahan intentional vs accidental

**Keputusan:**
- ✅ **Tidak ada code yang diubah** selama audit ini
- ✅ **Dokumentasi audit lengkap** (2 files: `REPO_HYGIENE_AUDIT.md` + `REPO_HYGIENE_DECISION.md`)
- ⛔ **Tidak lanjut fitur baru** sebelum hygiene selesai
- 🟡 **Rekomendasi branch-based cleanup** seperti dijelaskan di atas
