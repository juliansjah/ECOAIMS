# Repository Hygiene Audit

**Date:** 2026-06-01  
**Tag Baseline:** `optimization-advisory-minimal-ready` (commit `deeb74a`)  
**Total git status lines:** 336  

---

## 1. Ringkasan Kondisi Repo

Working tree setelah `optimization-advisory-minimal-ready` mengandung **336 perubahan** yang tercatat di `git status`:

| Kategori | Jumlah |
|----------|--------|
| Staged Modified | 1 (`.gitignore`) |
| Worktree Modified | 3 (`dashboard/tabs/__init__.py`, `requirements.txt`, `start-be.sh`) |
| Worktree Deleted | ~229 file (157 docs + 69 scripts + data + D_2006_2024.csv) |
| Untracked | ~103 file |

**Kesimpulan awal:** Repo memiliki *massive working tree pollution* yang harus dibersihkan sebelum melanjutkan fitur baru.

---

## 2. Klasifikasi Perubahan

### A. INTENDED FOR OPTIMIZATION (6 files — AMAN)

Perubahan yang merupakan bagian dari implementasi Optimization Advisory:

| File | Status | Keterangan |
|------|--------|------------|
| `backend/optimization_adapter.py` | Untracked | ✅ Intentional — aggregator baru |
| `api/routes/optimization_advisory_api.py` | Untracked | ✅ Intentional — endpoint baru |
| `api/routes/__init__.py` | Modified (commit `deeb74a`) | ✅ Intentional — registered router |
| `api/app_factory.py` | Modified (commit `deeb74a`) | ✅ Intentional — import + include_router |
| `docs/OPTIMIZATION_CODE_INVENTORY.md` | Untracked | ✅ Intentional — doc |
| `docs/OPTIMIZATION_FEASIBILITY_MAP.md` | Untracked | ✅ Intentional — doc |
| `docs/OPTIMIZATION_ADVISORY_ENDPOINT_SKETCH.md` | Untracked | ✅ Intentional — doc |
| `docs/OPTIMIZATION_DATA_DEPENDENCY_MATRIX.md` | Untracked | ✅ Intentional — doc |
| `docs/OPTIMIZATION_ADVISORY_RUNTIME_VERIFICATION.md` | Untracked | ✅ Intentional — doc |
| `docs/OPTIMIZATION_ADVISORY_FINAL_STATUS.md` | Untracked | ✅ Intentional — doc |

**Catatan:** 6 file optimization code sudah masuk di commit `deeb74a` (tag `optimization-advisory-minimal-ready`). Yang terlihat di untracked hanyalah optimization docs yang baru dibuat setelah commit.

### B. LIKELY GENERATED / ARTIFACT (5+ files — HAPUS)

| File | Masalah |
|------|---------|
| `ECOAIMS_Final_Submission_BE.zip` | Zip artifact — tidak perlu di-version control |
| `FINAL_DELIVERABLES/` | Folder berisi zip + log — generated artifact |
| `app(2).py` | File duplikat (copy) — tidak sengaja |
| `test_stress_enhanced.py` | Test artifact — sebaiknya di `.gitignore` |
| `__pycache__/` | Already in `.gitignore` — aman |
| `.DS_Store` | Already in `.gitignore` — aman |

### C. LIKELY ACCIDENTAL DELETE (3 files — RESTORE)

| File | Dampak |
|------|--------|
| `dashboard/tabs/__init__.py` — imports `MonitoringTab`, `ForecastingTab` dihapus | ⚠️ Dashboard tab registration rusak |
| `D_2006_2024.csv` (tracked) | ⚠️ Data CSV yang di-track — tapi pattern `*.csv` di `.gitignore` sudah mencakup ini |
| `data/dlinear_validation_plot.png` | Data artifact — kecil, tapi mungkin diperlukan untuk reproducibility |

### D. LIKELY MOVE/RENAME INCOMPLETE (scripts/ → demand_forecasting/scripts/)

**Pola:** 69 file di `scripts/` di-delete, 71 file di `demand_forecasting/scripts/` muncul sebagai untracked.

| Detail | Value |
|--------|-------|
| `scripts/` deleted (tracked) | 69 files |
| `demand_forecasting/scripts/` untracked | 71 files |
| Overlap (same filename) | ~69 dari 71 cocok 1:1 |
| Ekstra di demand_forecasting | `preprocess/` (directory), `train_baselines_7b.py` |

**Analisis:** Ini adalah *intentional move* dari `scripts/` → `demand_forecasting/scripts/` yang tidak di-stage/di-commit dengan benar. File asli di-delete dari working tree tapi git masih tracking old location.

**Rekomendasi:** 
- Jika move sengaja → `git rm scripts/` + `git add demand_forecasting/scripts/` dalam satu commit
- Jika tidak → `git restore scripts/` dan hapus `demand_forecasting/scripts/`

### E. LIKELY MOVE/RENAME INCOMPLETE (docs/ cleanup)

**Pola:** 157 docs/ file di-delete, hanya 4 file docs baru (non-optimization) di untracked.

| Detail | Value |
|--------|-------|
| docs/ tracked (sebelum cleanup) | 191 files |
| docs/ deleted (worktree) | 157 files |
| docs/ untracked (baru) | 10 files (6 optimization + 4 non-optimization) |

**Analisis:** Ini adalah *intentional cleanup* docs lama — mencakup:
- 100+ `docs/report_*` files (intermediate reports dari fase modeling)
- 10+ `docs/INDOOR_*` files (indoor phase docs yang sudah selesai)
- 6+ `docs/PHASE*` files (phase completion docs yang sudah di-commit)
- 4 `docs/figure_*` files (diagrams)
- Docs `BACKEND_OPS_GUIDE.md`, `ARCHITECTURE.md`, dll.

Dari 157 deleted, sebagian besar aman karena sudah tidak relevan. Namun ada beberapa yang perlu dicek:
- `docs/ARCHITECTURE.md` — mungkin masih berguna
- `docs/QUICKSTART.md` — mungkin masih berguna
- `docs/BATTERY_MANAGEMENT.md` — mungkin masih berguna

### F. NEEDS OWNER DECISION (4 files — MODIFIED)

| File | Perubahan | Risiko |
|------|-----------|--------|
| `.gitignore` (staged) | ⚠️ Tidak jelas perubahannya — diff kosong | Mungkin cuma whitespace |
| `dashboard/tabs/__init__.py` | Import statements dihapus total | ⚠️ **RUSAK** — `MonitoringTab` dan `ForecastingTab` tidak bisa di-import |
| `requirements.txt` | Dari 31 curated deps → 256 pinned dari `pip freeze` | ⚠️ **BERSIHKAN** — harus curated, bukan dump |
| `start-be.sh` | Upgrade ke multi-mode launcher | ✅ Aman — enhancement positif |

### G. UNTRACKED — NEW DIRECTORY STRUCTURE

| Directory | Files | Keterangan |
|-----------|-------|------------|
| `dashboard/tabs/` | 8 untracked (demand_tab, optimization_tab, supply_tab, settings/) | Dashboard tab modularization |
| `dashboard/tabs/settings/` | 3 untracked (demand, optimization, supply) | Settings sub-tabs |
| `backend/` | 6 untracked (anomaly_detector, demand_engine, dll) | Backend services baru |
| `models/` | 2 untracked (`__init__.py`, `demand_manifest.json`) | Model manifest |
| `examples/` | 2 untracked | Demo scripts |
| `tests/` | 2 untracked | Test files |
| `app.py` | Untracked | Dash app entry point |
| `run_backend.sh` | Untracked | Alternative start script |
| `FILE_PATH_FIX_DOCUMENTATION.md` | Untracked | Documentation of file path fixes |
| `PHASE1_VERIFICATION_SUMMARY.md` | Untracked | Phase 1 summary |

---

## 3. File/Directory Paling Berisiko

### 🔴 KRITIS: `dashboard/tabs/__init__.py`
Import `MonitoringTab` dan `ForecastingTab` dihapus. Ini akan menyebabkan `import` error pada kode yang mengakses `dashboard.tabs.MonitoringTab` atau `dashboard.tabs.ForecastingTab`. Perlu direstore segera atau diverifikasi apakah modul-modul ini sudah dipindah.

### 🔴 KRITIS: `requirements.txt`
Dari curated dependency (31 baris) menjadi `pip freeze` dump (256 baris). Ini akan menyebabkan:
- Dependency version terlalu ketat
- Dependency yang tidak diperlukan ikut ter-install
- Konflik dengan environment production

### 🟡 SEDANG: `scripts/` → `demand_forecasting/scripts/` move
69 file di-delete dari tracked, 71 file untracked di lokasi baru. Semua referensi ke `scripts/` di kode akan broken sampai move diresmikan atau di-revert.

### 🟡 SEDANG: 157 docs deleted
Mayoritas aman, tapi beberapa seperti `ARCHITECTURE.md`, `QUICKSTART.md` mungkin masih diperlukan.

### 🟢 RENDAH: `backend/` untracked files
Semua file baru yang mungkin perlu di-track atau di-ignore.

---

## 4. Rekomendasi Langkah Cleanup Paling Aman

### Langkah 1: Stash semua perubahan (SELAMATKAN working tree)
```bash
git stash -u
# Working tree bersih, bisa mulai dari baseline tag
```

### Langkah 2: Branch terpisah untuk setiap grup perubahan
```bash
# Branch untuk docs cleanup
git checkout -b hygiene/docs-cleanup
# Git restore docs yang ingin dipertahankan, git rm docs yang sudah tidak diperlukan
# Setelah bersih → commit + PR

# Branch untuk scripts move
git checkout -b hygiene/scripts-move
# git rm scripts/ && git add demand_forecasting/scripts/
# Setelah bersih → commit + PR

# Branch untuk file modified
git checkout -b hygiene/modified-fixes
# Fix dashboard/tabs/__init__.py, requirements.txt, start-be.sh
# Setelah bersih → commit + PR

# Branch untuk untracked isolation
git checkout -b hygiene/untracked-isolation
# Selective add untuk file yang perlu di-track
# Setelah bersih → commit + PR
```

### Langkah 3: Restore file berisiko
```bash
# Restore dashboard/tabs/__init__.py
git restore dashboard/tabs/__init__.py

# Restore requirements.txt (sementara)
git restore requirements.txt
```

### Langkah 4: Selective stash pop untuk setiap branch
```bash
# Pada branch hygiene/modified-fixes:
git stash pop  # atau git stash apply
# Hanya stage file yang relevan, discard sisanya
```

### Langkah 5: Final cleanup
```bash
# Hapus zip/artifact yang tidak perlu
rm ECOAIMS_Final_Submission_BE.zip
rm -rf FINAL_DELIVERABLES/
rm app\(2\).py
```

---

## 5. Exact Next Commands (Belum Dijalankan)

```bash
# 1. Backup dulu — simpan state saat ini ke branch terpisah
git checkout -b hygiene/backup-current-state
git add -A && git commit -m "chore: backup working tree state before cleanup"
git checkout main

# 2. Restore file berisiko
git restore dashboard/tabs/__init__.py
git restore requirements.txt

# 3. Selective branch cleanup approach
# ... (lanjut sesuai Langkah 2 di atas)
```
