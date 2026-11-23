# ECOAIMS Final Audit Report

Tanggal: 2026-03-12  
Scope: Backend + Dashboard (Dash) + Precooling/LAEOPF + Settings > Precooling  
Prinsip: stabilisasi, keterbacaan, observability, tanpa refactor besar

## Freeze Baseline (Stable Reference Point)
Baseline stabil dibekukan sebagai titik acuan resmi sebelum pengembangan lanjutan.

- Branch: `baseline/stable-fastapi-dashboard`
- Tag: `baseline-fastapi-stable-v1`
- Quality gate yang wajib dijaga: `make check`

## 1. Ringkasan Sistem
### Backend kanonik
- FastAPI Main API (source of truth): `api.qa_scorecard_fastapi:app`
- Precooling Engine + Settings dilayani oleh Main API: `/api/precooling/*` dan `/api/precooling/settings*`

### Frontend kanonik
- Dash Integrated Dashboard: `dashboard/integrated_dashboard.py` (port default 8050)

### Env var kanonik
- `ECOAIMS_API_BASE_URL`: base URL untuk frontend/Dash memanggil backend FastAPI (default `http://127.0.0.1:8008`)

### Persistence config kanonik
- Precooling Settings Store:
  - Saved: `output/precooling/settings.json`
  - Active: `output/precooling/settings_active.json`

## 2. Keputusan Arsitektur Final
- FastAPI adalah source of truth kanonik untuk backend.
- Flask path bukan source of truth dan diperlakukan sebagai legacy/compatibility only.
- `ECOAIMS_API_BASE_URL` adalah env var utama untuk mengarahkan frontend/Dash ke backend.
- Settings aktif yang dipakai engine adalah yang disimpan di `output/precooling/settings_active.json` dan dikelola via endpoint FastAPI `settings/apply`.

## 3. Struktur Modul Utama
### Backend
- API:
  - Main: `api/qa_scorecard_fastapi.py`
  - BMS: `api/bms_api.py`
  - Reports: `api/report_api.py`
  - Help/FAQ: `api/help_api.py`
- Precooling:
  - Engine/service: `precooling/*`
  - Config models/service/store: `precooling/config_models.py`, `precooling/config_service.py`, `precooling/config_store.py`
  - Router FastAPI: `precooling/api.py`
- Pipeline:
  - Core pipeline data: `pipelines/data.py`
  - End-to-end pipeline: `pipelines/end_to_end.py`
  - Optimization pipeline (script): `pipelines/optimization.py`
- Validation:
  - Schema: `validation/schema_validator.py`
  - Quality: `validation/quality_check.py`, `validation/quality_flagger.py`
  - Physical constraints: `validation/physical_constraints_validator.py`

### Frontend (Dash)
- Entrypoint dashboard: `dashboard/integrated_dashboard.py`
- Tabs:
  - Monitoring: `dashboard/tabs/monitoring.py`
  - Forecasting: `dashboard/tabs/forecasting.py`
  - Precooling/LAEOPF: `dashboard/tabs/precooling/*`
  - Settings > Precooling: `dashboard/tabs/settings/*`
- API client untuk Precooling (Dash → FastAPI):
  - `dashboard/tabs/precooling/services/precooling_api.py`

## 4. Hasil Audit yang Telah Dilakukan
### Cleanup pipeline
- Mengurangi side-effect konfigurasi logging global saat import (menghindari perubahan perilaku logging ketika modul dipakai oleh test/API).
- Hardening ingestion: logging failure lebih spesifik dan traceback lebih utuh (`raise`), timestamp handling lebih aman.
- Output manager: mencegah penumpukan file handler pada root logger (menghindari log duplikat).

### Cleanup callback Dash
- Ditambahkan tooling scan ringan untuk mendeteksi duplicate callback outputs statik.
- Duplicate outputs dibersihkan dengan konsolidasi callback agar setiap Output(id, prop) hanya memiliki satu callback.

### Stabilisasi settings
- Settings > Precooling memiliki alur load/validate/save/reset/apply yang konsisten dan tidak konflik output.
- Propagation ke Precooling Engine dilakukan via aksi apply; refresh token dikelola di Precooling tab (tanpa konflik lintas-tab).

### Penyatuan jalur kanonik
- Jalur kanonik yang didokumentasikan dan dipakai workflow developer adalah FastAPI.
- Jalur legacy (Flask dan HTTP server lain) ditandai eksplisit sebagai compatibility only dan tidak direkomendasikan untuk workflow utama.

### Hardening error handling
- Logging error pada jalur penting menggunakan traceback (tanpa broad try/except tambahan yang menyembunyikan akar masalah).
- Health endpoints ditambahkan untuk beberapa service API untuk troubleshooting dasar.

## 5. Source of Truth Final
- Backend entrypoint utama: `api.qa_scorecard_fastapi:app`
- Startup command utama (dev):
  - Backend: `make run-api` (port default 8008)
  - Frontend: `make run-dashboard` (port default 8050)
  - Full dev: `make dev` (menjalankan backend + dashboard)
- Env var utama:
  - `ECOAIMS_API_BASE_URL`
- Config store utama:
  - `output/precooling/settings.json` (saved)
  - `output/precooling/settings_active.json` (active)

## 6. Legacy Path yang Masih Ada
- `api/settings_flask_api.py`:
  - Status: legacy/compatibility only
  - Alasan belum dihapus: menjaga kompatibilitas jika ada consumer lama; tidak dipakai sebagai jalur utama.
- `qa_scorecard_api.py` dan `scripts/run_scorecard_api.py`:
  - Status: legacy/compatibility only
  - Alasan belum dihapus: kompatibilitas test/consumer sederhana; default port dipisahkan dari FastAPI kanonik.

## 7. Quality Gate Final
Target yang tersedia:
- `make test`: `pytest`
- `make lint`: `ruff check .`
- `make audit-callbacks`: audit statik duplicate Dash callback outputs
- `make check`: gabungan lint + test + audit-callbacks
 - `make smoke`: smoke test ringan dashboard + error-path API client

Rekomendasi minimal sebelum merge:
- `make check`

## 8. Smoke Test Lintas Tab
Tujuan: memastikan runtime utama sehat tanpa memerlukan backend eksternal/real data.

Tooling:
- `python scripts/smoke_dashboard.py`

Yang diverifikasi:
- Import dan inisialisasi dashboard berhasil.
- Callback registration idempotent dan tidak error.
- Layout tab utama dapat dibentuk tanpa crash.
- API client Precooling mengembalikan error payload yang aman ketika backend tidak tersedia (tidak melempar exception).

Known limitation:
- Smoke test ini tidak melakukan browser-level test; fokus pada kestabilan runtime import/layout/callback registration dan error-path.

## 9. Dev Workflow / Startup Flow
### Cara menjalankan backend kanonik
- `make run-api`
- Default: `http://127.0.0.1:8008`

### Cara menjalankan frontend kanonik
- `make run-dashboard`
- Default: `http://127.0.0.1:8050`

### Jalankan backend + frontend sekaligus
- `make dev`

### Env var utama
- `ECOAIMS_API_BASE_URL` (default `http://127.0.0.1:8008`)

### Cara menghentikan proses
- Proses foreground: `Ctrl-C`
- Jika port bentrok: cek dan hentikan proses yang listen:
  - `lsof -nP -iTCP:8008 -sTCP:LISTEN`
  - `lsof -nP -iTCP:8050 -sTCP:LISTEN`

## 9. Rekomendasi Maintenance & Pengembangan Aman
- Jalankan `make check` sebelum merge.
- Hindari menambah `logging.basicConfig` pada modul library; gunakan logger per-modul dan konfigurasi logging di entrypoint.
- Untuk perubahan UI/callback:
  - Pastikan setiap Output(id, prop) hanya punya satu callback.
  - Jalankan `make audit-callbacks` setelah perubahan callback.
- Untuk perubahan Precooling/Settings:
  - Jaga kontrak endpoint FastAPI `/api/precooling/*` tetap stabil.
  - Tambahkan test kecil untuk bugfix kontrak (request/response) yang berdampak ke Dash.

## 10. Kerangka Regulatory Report — Static Analysis (SonarQube)

Bagian ini adalah kerangka laporan yang stabil dan audit-friendly untuk memuat hasil static analysis (mis. SonarQube) ke lampiran metodologi/disertasi. Kerangka ini sengaja tidak mengikat pada tool tertentu; tetapi field disiapkan agar kompatibel dengan SonarQube (overall vs new code, quality gate, dan accepted issues).

### 10.1 Scope
- System boundary: ECOAIMS (BE+FE) atau BE-only (pilih salah satu dan konsisten).
- Repo/komponen yang dianalisis:
  - BE: `ECOAIMS_Adv_BE v-4` (FastAPI + modul domain + dashboard code yang berada di repo BE)
  - FE: `ECOAIMS_Adv_FE v-4` (jika scan dilakukan terpisah atau monorepo)
- Bahasa/stack utama: Python (FastAPI + Dash), tooling lint/test internal: `ruff`, `pytest`.
- Exclusions yang dimaksudkan (contoh kategori, bukan daftar final): artefak build, output runtime, vendor, dataset besar non-code.

### 10.2 Baseline Commit (Reference Point)
- Branch: `post-freeze/quickstart-browser-smoke`
- Baseline commit:
  - short: `9cfd985`
  - full: `9cfd985f01094c4322c7af01f399af47473f3869`
- Definisi “new code” (pilih salah satu):
  - Since baseline branch / PR target branch
  - Since date (mis. sejak 2026-04-11)
  - Since version tag (mis. `baseline-fastapi-stable-v1`)

### 10.3 Ruleset
Tuliskan ruleset sebagai kombinasi:
- Default rules dari tool (mis. Sonar Way / SonarPython)
- Tambahan rule organisasi (mis. forbids secrets, forbids weak crypto, forbids risky subprocess)
- Pengecualian terukur untuk domain riset energi (MILP/RL) yang memang memerlukan kompleksitas:
  - Contoh: toleransi cognitive complexity pada modul solver/optimizer tertentu, dengan syarat ada test dan guardrail.

### 10.4 Quality Gate (Threshold)
Pisahkan 2 layer supaya aman untuk codebase riset:

**A. Gate wajib untuk New Code (recommended)**
- Bugs (new): 0
- Vulnerabilities (new): 0
- Security Hotspots (new): reviewed
- Coverage (new): target minimal (mis. ≥ 80% untuk modul baru yang menyentuh kontrak/endpoint)
- Duplications (new): target maksimal (mis. ≤ 3%)
- Maintainability rating (new): A/B

**B. Gate observasi untuk Overall Code**
- Metric overall hanya dipantau sebagai tren (tidak memblok merge di fase awal), lalu dinaikkan bertahap setelah baseline stabil.

### 10.5 Results — Overall
Laporkan snapshot hasil overall dalam format yang deterministik:
- Date/time scan:
- Tool version:
- Project key / branch:
- Summary table:
  - Reliability: bugs, rating
  - Security: vulnerabilities, hotspots, rating
  - Maintainability: code smells, debt ratio/rating
  - Coverage (overall):
  - Duplications (overall):
- Top findings (top 5) dengan link/ID rule.

### 10.6 Results — New Code
Laporkan snapshot “new code” (PR/branch) untuk menunjukkan progres yang tidak terdistorsi legacy:
- New code period definition: (lihat 10.2)
- Summary table: bugs/vulns/coverage/duplications/maintainability (new)
- Delta vs baseline: ringkas perubahan baik/buruk

### 10.7 Accepted Issues Register (dengan justifikasi algoritmik)
Gunakan format tabel berikut untuk menjaga accepted issues audit-friendly:

| Item ID | Rule/Issue | Location (file/module) | Severity | Why accepted (algoritmik/teknis) | Risk | Mitigation | Revisit trigger |
|---|---|---|---|---|---|---|---|
| AI-001 | (contoh) cognitive complexity | `optimizer/*` | Major | Kompleksitas berasal dari constraint MILP; memisah fungsi justru menurunkan traceability constraint | Medium | Unit test + guardrail + job observability | Jika modul disentuh untuk perubahan kontrak/endpoint |

### 10.8 Evidence Pack (untuk lampiran metodologi)
Untuk setiap baseline scan, simpan artefak minimal:
- Export report PDF/HTML (atau screenshot ringkas halaman summary + new code)
- File register accepted issues (tabel 10.7)
- Referensi commit/tag yang dipakai (10.2)
- Catatan konfigurasi scan (project key, exclusions, new code definition)

### 10.9 KPI Progres (New vs Overall)
Rekomendasi KPI yang aman untuk narasi disertasi:
- KPI utama: kualitas “new code” (mencegah regresi sambil membayar technical debt secara bertahap)
- KPI sekunder: tren “overall code” per milestone (tidak memaksa refactor besar yang mengganggu riset)

### 10.10 Mode Gratis (Tanpa SonarQube/SonarCloud)
Jika tidak tersedia anggaran/lisensi SonarCloud/SonarQube, baseline scan dan quality gate dapat dijalankan sepenuhnya di lokal dengan toolchain open-source yang sudah dipakai repo ini.

Target minimal (baseline + gate untuk “new code”):
- `make lint` (ruff)
- `make test` (pytest)
- `make static-baseline BASELINE_REF=<commit/tag>` (lint+test + menulis ringkasan JSON ke `.run/static_analysis_report.json`)

Security checks gratis (opsional):
- Install tools sekali: `make sec-install`
- Jalankan:
  - `make sec-bandit` (security lint Python)
  - `make sec-pip-audit` (dependency vulnerability)
  - `make sec-semgrep` (SAST auto ruleset)

Konvensi pelaporan untuk lampiran metodologi:
- Bugs: `ruff(F*)` + kegagalan `pytest` (exit_code != 0)
- Vulnerability: `bandit`, `pip-audit`, `semgrep` (opsional; dicatat sebagai evidence bila dijalankan)
- Code Smell/Maintainability: `ruff(non-F codes)`

Catatan “new code” tanpa Sonar:
- Definisi “new code” direkam sebagai statistik diff Git dari `BASELINE_REF..HEAD` (jumlah file berubah, lines added/deleted) di `.run/static_analysis_report.json`.
