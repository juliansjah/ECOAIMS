# BMS Preliminary Audit — ECOAIMS

**Date:** 2026-05-31  
**Audit Type:** Preliminary / Initial Domain Audit  
**Domain:** Battery Management System (BMS)  
**Auditor:** Automated preliminary reviewer (subagent-assisted)

---

## 1. Scope Audit

- **Fase:** Pendahuluan / awal audit domain Battery Management System (BMS).
- **Tujuan:**
  1. Inventarisasi semua komponen terkait BMS (route/endpoint, module/service/helper, docs, config, report, callback/consumer).
  2. Klasifikasi status tiap komponen (ACTIVE / PARTIAL / READ_ONLY / LEGACY / OBSOLETE).
  3. Audit input-output contract BMS.
  4. Audit safety/fallback/guardrail.
  5. Audit dokumentasi vs runtime.
  6. Identifikasi blocking vs non-blocking issues.
- **Batasan:**
  - Tidak menyentuh frontend.
  - Tidak mengubah artifact model.
  - Tidak mengubah launcher (`app.py`, `start-be.sh`, `run_backend.sh`).
  - Tidak melakukan refactor besar.
  - Audit dulu, patch belakangan.
  - Jika tidak ada bug blocking nyata, cukup dokumentasikan.
  - Jika ada patch, harus minimal dan sangat terjustifikasi.

---

## 2. Daftar Komponen BMS yang Ditemukan

### 2.1 Core BMS Components

| # | Path | Deskripsi | Status |
|---|------|-----------|--------|
| 1 | `battery/bms_backend.py` | Core BMS logic: `BatteryManagementSystem` class (SOC, proteksi, balancing, logging, renewable integration) + `BatteryCell` model | **ACTIVE** |
| 2 | `api/bms_api.py` | FastAPI standalone BMS API server (port 8009): 5 endpoints (`/bms/measurement`, `/bms/integrate-renewable`, `/bms/status`, `/bms/log-event`, `/bms/export-log`) + `/health` | **ACTIVE** |
| 3 | `battery/simulation.py` | Battery simulation engine: `Battery` class (health-conscious rule-based strategy) + `simulate_battery_system()` function | **PARTIAL** |
| 4 | `visualization/battery.py` | Plotting functions: `plot_battery_soc()`, `plot_battery_operations()`, `plot_energy_balance_stacked()`, `plot_battery_stats()`, `plot_soc_heatmap()` | **READ_ONLY** |
| 5 | `tests/test_bms_backend.py` | Unit tests: 5 test cases (init, SOC bounds, voltage protection, balancing, renewable integration) | **READ_ONLY** |

### 2.2 Documentation

| # | Path | Deskripsi | Status |
|---|------|-----------|--------|
| 6 | `demand_forecasting/docs/BMS_BACKEND.md` | Dokumentasi API BMS (endpoints, payload example, konfigurasi) | **READ_ONLY** |
| 7 | `docs/BMS_PRELIMINARY_AUDIT.md` | Previous audit document (this file) | **READ_ONLY** |
| 8 | `docs/BMS_PRELIMINARY_STATUS.md` | Previous status summary | **READ_ONLY** |
| 9 | `README_BE.md` | Menyebut guardrail baterai (SoC 20%-80%) dan DRL policy proposer untuk aksi baterai | **READ_ONLY** |

### 2.3 Dependent Consumers (Partial Dependency)

| # | Path | Deskripsi | Status |
|---|------|-----------|--------|
| 10 | `optimizer/adaptive_control.py` | `OptimizerConfig` menggunakan parameter baterai: `battery_capacity_kwh`, `battery_soc_min/max`, `battery_max_charge/discharge_kw`, `battery_charge/discharge_efficiency`, `battery_cycle_cost_per_kwh`. Tidak memanggil `BatteryManagementSystem` secara langsung. | **PARTIAL** |
| 11 | `calibration/certification.py` | `CalibrationTestingCertificationService._run_end_to_end_validation()` menghitung `battery_utilization` dari schedule optimizer (kolom `battery_charge_kwh`, `battery_discharge_kwh`) | **PARTIAL** |

### 2.4 Supporting Components

| # | Path | Deskripsi | Status |
|---|------|-----------|--------|
| 12 | `api/help_api.py` | FAQ menyertakan BMS endpoints dan port 8009 dalam API reference dan troubleshooting | **READ_ONLY** |
| 13 | `battery/__init__.py` | Empty package init | **LEGACY** |

### 2.5 Components NOT Found (verified absent)

| Item | Status |
|------|--------|
| BMS routes di `app.py` | TIDAK ADA — BMS adalah microservice standalone (port 8009), tidak terintegrasi di main app |
| BMS di `api/app_factory.py` | TIDAK ADA — Tidak ada import atau route registration untuk BMS |
| BMS di `api/registry_builder.py` | TIDAK ADA — Tidak ada contract entry untuk BMS endpoints |
| BMS di `api/routes/__init__.py` or any route file | TIDAK ADA — BMS tidak memiliki route di main API |
| BMS di `backend/simulation_trigger.py` | TIDAK ADA — Simulation trigger tidak menyentuh BMS |
| BMS di dashboard (`dashboard/`) | TIDAK ADA — Tidak ada tab dashboard khusus BMS |
| BMS di forecasting (`forecasting/`, `demand_forecasting/`) | TIDAK ADA — Kecuali dokumentasi |
| BMS di pipelines (`pipelines/`) | TIDAK ADA — Pipeline E2E tidak menyertakan BMS |
| BMS di config files (`.env`, `docker-compose.yml`, `Makefile`) | TIDAK ADA — Tidak ada konfigurasi khusus BMS |
| Test files selain `tests/test_bms_backend.py` | TIDAK ADA — Hanya 1 file test |

---

## 3. Input-Output Contract Summary

### 3.1 API Endpoints (runtime - `api/bms_api.py`)

| Endpoint | Method | Input | Output | State/Status |
|----------|--------|-------|--------|-------------|
| `/bms/measurement` | POST | `MeasurementIn`: `pack_voltage: float`, `pack_current: float`, `pack_temp: float`, `cell_voltages: list[float]`, `cell_temps: list[float]` | `{"status": "ok", "alerts": list[str]}` | Memperbarui `bms.pack_*`, `bms.cells[*]`, `bms.alerts` |
| `/bms/integrate-renewable` | POST | `RenewableIn`: `pv_power: float`, `wind_power: float`, `load_power: float` | `{"status": "ok", "result": {"charge_a": float, "discharge_a": float, "grid_a": float}}` | Memperbarui `bms.soc` via log event |
| `/bms/status` | GET | None | `{"soc": float, "protection": {...}, "balance": {...}, "alerts": list[str]}` | Read-only (tidak mengubah state) |
| `/bms/log-event` | POST | `event: str`, `data: dict | None` (plain params, NOT Pydantic model) | `{"status": "logged"}` | Menambahkan entry ke `bms.log` |
| `/bms/export-log` | GET | None | `{"log_file": str, "entries": int}` | Menulis file `output/bms_log.json` |
| `/health` | GET | None | `{"status": "ok", "time": str}` | Read-only |

### 3.2 Internal Contracts (battery modules)

#### `BatteryManagementSystem` (`battery/bms_backend.py`)

| Method | Input | Output | Description |
|--------|-------|--------|-------------|
| `__init__` | `pack_capacity_ah=100.0`, `cell_count=14` | None | Init state: `soc=0.5`, SOC bounds `[0.2, 0.8]`, cells, limits |
| `update_soc(current_a, dt_hours)` | Arus (A), waktu (jam) | `soc: float (0-1)` | Coulomb counting SOC update |
| `get_soc()` | None | `soc: float (0-1)` | Returns current SOC |
| `update_pack_measurement(pack_voltage, pack_current, pack_temp)` | 3 floats | None | Updates pack state & triggers protection checks |
| `update_cell_measurement(cell_voltages, cell_temps)` | List[float], List[float] | None | Updates per-cell state & triggers cell limit checks |
| `allow_charge()` | None | `bool` | SOC < 80% && no critical alert |
| `allow_discharge()` | None | `bool` | SOC > 20% && no critical alert |
| `_has_critical_alert()` | None | `bool` | Checks for OVER_VOLTAGE, UNDER_VOLTAGE, OVER_CURRENT, OVER_TEMP, UNDER_TEMP |
| `balance_cells()` | None | `dict[str, float]` | Returns per-cell balancing current (A) |
| `check_protection()` | None | `dict: {charge_enable, discharge_enable, alerts}` | Protection status |
| `log_event(event, data=None)` | Event string, optional data dict | None | Appends to internal log |
| `save_log(path)` | Path object | None | Writes JSON log file |
| `integrate_renewable(pv_power, wind_power, load_power)` | 3 floats (W) | `dict: {charge_a, discharge_a, grid_a}` (A) | Returns currents in **amperes** (assumes 48V) |

#### `Battery` (simulation - `battery/simulation.py`)

| Method | Input | Output | Description |
|--------|-------|--------|-------------|
| `__init__` | `capacity_kwh`, `max_charge_kw`, `max_discharge_kw`, `efficiency*`, `soc_min/max`, `initial_soc` | None | Uses **kW** units |
| `get_soc()` | None | `soc: float (0-1)` | Returns current SOC |
| `step(net_load_kw, dt_hours, dispatch_signal, grid_cost, grid_emission, ...)` | Float kwargs | `dict: {soc, battery_energy_kwh, charge_kw, discharge_kw, grid_import_kw, grid_export_kw, net_load_before_battery_kw}` | **kW** units |
| `_health_conscious_strategy(net_load_kw, ...)` | Float kwargs | `target_power_kw: float` | Rule-based health-aware strategy |
| `simulate_battery_system(df, battery, ...)` | DataFrame, Battery, col names | `DataFrame` | Batch simulation over DataFrame |

### 3.3 State/Status yang Dipakai

- **BMS Runtime:** `bms.soc` (0-1), `bms.cells[*].voltage/current/temperature`, `bms.pack_voltage/pack_current/pack_temp`, `bms.alerts` (list of strings), `bms.log` (list of event dicts)
- **BMS Config (hardcoded):** `pack_capacity_ah=100.0`, `cell_count=14`, `v_min=3.0V`, `v_max=4.2V`, `i_charge_max=50A`, `i_discharge_max=50A`, `temp_min=5°C`, `temp_max=45°C`, `soc_min=0.2`, `soc_max=0.8`
- **Optimizer Config:** `battery_capacity_kwh=80.0`, `battery_soc_initial=0.5`, `battery_soc_min=0.2`, `battery_soc_max=0.8`, `battery_max_charge_kw=30.0`, `battery_max_discharge_kw=30.0`, `battery_charge_efficiency=0.95`, `battery_discharge_efficiency=0.95`, `battery_cycle_cost_per_kwh=0.03` — **nilai default ini berbeda dengan BMS**
- **Simulation:** `current_energy_kwh` (tracked internally), SOC derived from `current_energy_kwh / capacity_kwh`

---

## 4. Safety / Fallback / Guardrail Summary

### 4.1 Implemented Protections (in `battery/bms_backend.py`)

| Protection | Trigger | Action |
|-----------|---------|--------|
| Per-cell over voltage | `voltage > 4.2V` | Alert `OVER_VOLTAGE_cell_X` added to `alerts` list |
| Per-cell under voltage | `voltage < 3.0V` | Alert `UNDER_VOLTAGE_cell_X` added to `alerts` list |
| Pack over current (charge) | `current > +50A` | Alert `OVER_CURRENT_CHARGE` |
| Pack over current (discharge) | `current < -50A` | Alert `OVER_CURRENT_DISCHARGE` |
| Over temperature | `temp > 45°C` | Alert `OVER_TEMP` |
| Under temperature | `temp < 5°C` | Alert `UNDER_TEMP` |
| SOC charge guard | `soc >= soc_max (0.8)` | `allow_charge()` returns `False` |
| SOC discharge guard | `soc <= soc_min (0.2)` | `allow_discharge()` returns `False` |
| Critical alert gate | Any critical alert active | `allow_charge()` AND `allow_discharge()` return `False` |
| Passive cell balancing | Delta voltage between cells | Returns per-cell balancing current suggestion |

### 4.2 Observations / Gaps

| Issue | Severity | Detail |
|-------|----------|--------|
| No external actuator interface | **Non-blocking** | Protection flags returned via API but no actuator commands emitted (software-only BMS) |
| Unit mismatch (A vs kW) | **Non-blocking** | `integrate_renewable` returns amps (48V assumption), optimizer/simulation use kW. Risiko jika diintegrasikan tanpa adapter. |
| No circuit breaker pattern | **Non-blocking** | Protection is local to BMS object; no global circuit breaker or persistent fault state |
| No persistent state | **Non-blocking** | BMS state is in-memory only; restart loses all state and log |
| `balance_cells()` docstring vs code | **Cosmetic** | Comment: "100 mA per 100 mV delta", Code: `delta * 1.0` — unit scale mismatch |
| No rate limiting / auth on BMS API | **Low** | BMS API (port 8009) does not inherit main API security (no auth middleware, no rate limiting) |

### 4.3 Optimizer Guardrail

| Guardrail | Mechanism |
|-----------|-----------|
| SOC clamping | `battery_soc_min`/`max` clipped to `[0.2, 0.8]` in `OptimizerConfig.__post_init__()` |
| Battery action projection | `project_policy_action()` clips battery action level to feasible range |
| Feasibility enforcement | Discharge limited by available energy; Charge limited by available capacity + SOC max |

---

## 5. Dokumentasi vs Runtime (Mismatches)

### 5.1 What is Documented

| Document | What it says |
|----------|-------------|
| `demand_forecasting/docs/BMS_BACKEND.md` | 5 endpoints (measurement, integrate-renewable, status, export-log), payload example, config parameters (14 cells, 100Ah, 48V, 3.0-4.2V, 5-45°C, 50A). **Missing:** `/bms/log-event` endpoint |
| `README_BE.md` | Guardrail baterai SoC 20%-80%, DRL policy proposer untuk aksi baterai, safety projection |
| `api/help_api.py` | BMS API port 8009, endpoints list: `/bms/measurement`, `/bms/integrate-renewable`, `/bms/status`. **Missing:** `/bms/log-event`, `/bms/export-log` |
| Previous `docs/BMS_PRELIMINARY_AUDIT.md` | Comprehensive audit from prior run |

### 5.2 What Actually Exists in Code/Runtime

| Aspect | Code Reality |
|--------|-------------|
| Endpoints | 5 endpoints + `/health` (1 more than documented in help_api) |
| `/bms/log-event` contract | Uses plain function parameters (`event: str`, `data: dict | None = None`) — **tidak ada Pydantic model**, ambiguity untuk JSON body |
| `balance_cells()` units | Code uses `delta * 1.0`, docstring says "100 mA per 100 mV" — scale mismatch |
| `integrate_renewable` units | Returns A (amps), not kW — **tidak terdokumentasi secara eksplisit di BMS_BACKEND.md** |
| BMS configuration | Hardcoded in `battery/bms_backend.py` — **tidak ada external config file atau env var** |
| Standalone architecture | BMS is NOT part of main API — **tidak terdokumentasi secara eksplisit** di README_BE |
| Port 8009 | Konsisten di semua dokumentasi |

### 5.3 Mismatch Summary

| Mismatch | Severity | Detail |
|----------|----------|--------|
| `/bms/log-event` missing from docs | Non-blocking | Endpoint exists in code but not listed in `BMS_BACKEND.md` or `help_api.py` |
| `/bms/log-event` no Pydantic model | Low | Plain parameters create ambiguity for JSON POST requests |
| `integrate_renewable` units (A vs kW) | Medium | Not explicitly documented; potential integration bug |
| `balance_cells()` comment vs code | Cosmetic | Docstring scale doesn't match implementation |

---

## 6. Blocking vs Non-Blocking Findings

### 6.1 Blocking Issues

**None found.**

The BMS components are self-contained, runnable, and covered by unit tests. No blocker prevents:
- The BMS API from starting and serving requests
- The battery backend logic from functioning correctly
- The existing tests from passing

### 6.2 Non-Blocking Issues (Recommended for Later Action)

| # | Issue | Impact | Recommended Action |
|---|-------|--------|-------------------|
| NB-1 | Unit mismatch: BMS returns amps, optimizer/simulation use kW | Integration risk jika digabung | Add explicit documentation + conversion adapter before integrating control loops |
| NB-2 | `/bms/log-event` parameter binding ambiguity | Client confusion | Add `LogEvent` Pydantic model (minimal patch) |
| NB-3 | `balance_cells()` docstring vs code scale mismatch | Confusion during maintenance | Fix comment or code to match (cosmetic) |
| NB-4 | No persistent state for BMS | State lost on restart | Document as known limitation; consider file-based persistence if needed |
| NB-5 | BMS API has no auth/rate limiting | Security gap jika exposed | Inherit main API middleware if exposed publicly |
| NB-6 | BMS config hardcoded, no external configuration | Tidak fleksibel | Consider config file or env vars untuk parameter baterai |
| NB-7 | No integration test between BMS and optimizer | Integration coverage gap | Add end-to-end test yang menghubungkan BMS API → optimizer |

---

## 7. Keputusan Awal

### 7.1 Domain Status: **READY FOR DEEPER AUDIT**

Justifikasi:
- Core BMS (backend + API) **ACTIVE**: Berfungsi, memiliki test, dan dapat dijalankan secara independen.
- Tidak ada blocking issue yang mencegah operasi inti.
- Gap yang ditemukan bersifat non-blocking dan dapat diatasi dengan dokumentasi atau patch minimal.

### 7.2 Rekomendasi Domain Classification

| Komponen | Klasifikasi | Alasan |
|----------|-------------|--------|
| `battery/bms_backend.py` | **ACTIVE** | Core BMS logic, digunakan oleh API dan tests |
| `api/bms_api.py` | **ACTIVE** | Standalone FastAPI, endpoints jelas, siap dijalankan |
| `battery/simulation.py` | **PARTIAL** | Simulator lengkap untuk offline testing, tidak terhubung ke runtime control loop |
| `visualization/battery.py` | **READ_ONLY** | Utility plotting, tidak mengubah state |
| `tests/test_bms_backend.py` | **READ_ONLY** | Unit tests, memverifikasi perilaku |
| `demand_forecasting/docs/BMS_BACKEND.md` | **READ_ONLY** | Dokumentasi, aligned dengan API |
| `api/help_api.py` | **READ_ONLY** | FAQ/help surface |
| `optimizer/adaptive_control.py` | **PARTIAL** | Konsumen parameter baterai, tidak memanggil BMS langsung |
| `calibration/certification.py` | **PARTIAL** | Konsumen derived metric dari optimizer output |
| `battery/__init__.py` | **LEGACY** | Empty init, tidak ada konten |
| `docs/BMS_PRELIMINARY_AUDIT.md` | **READ_ONLY** | Dokumentasi audit |
| `docs/BMS_PRELIMINARY_STATUS.md` | **READ_ONLY** | Dokumentasi status |

### 7.3 Recommended Next Steps (Non-Invasive)

1. **Dokumentasi (urgent):**
   - Tambahkan unit conversion note di `BMS_BACKEND.md`: `integrate_renewable` returns amps, convert ke kW dengan asumsi 48V (kW = A × 48 / 1000).
   - Tambahkan `/bms/log-event` ke daftar endpoint di `BMS_BACKEND.md` dan `help_api.py`.

2. **Patch minimal (opsional, jika owner setuju):**
   - Tambahkan `LogEvent` Pydantic model di `api/bms_api.py` untuk parameter binding yang jelas.
   - Fix docstring di `balance_cells()` atau kode agar konsisten.

3. **Deeper audit (next phase):**
   - Audit actuator interfaces (bagaimana `protection` flags ditegakkan).
   - End-to-end scenario tests (BMS → optimizer integration).
   - Unit/scale consistency verification across all modules.

### 7.4 Confirmation

| Item | Status |
|------|--------|
| Patch applied? | **NO** — Tidak ada code patch yang diterapkan selama audit ini |
| Files created by this audit | `docs/BMS_PRELIMINARY_AUDIT.md`, `docs/BMS_PRELIMINARY_STATUS.md` |
| Blocking bug found? | **NO** |
| Domain status | **READY FOR DEEPER AUDIT** |

---

*Audit performed: 2026-05-31 | Auditor: Automated preliminary reviewer*
*Next phase: Deep integration audit (actuator interfaces, unit adapters, e2e simulation tests)*