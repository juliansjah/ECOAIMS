# Laporan Functional Point Analysis (FPA) Terintegrasi — ECOAIMS (FE+BE)

**Tanggal penyusunan**: 2026-04-11  
**Boundary (integrated application)**: FE (Dash UI) + BE (FastAPI) + storage/pipeline internal yang dikelola aplikasi  
**URL akses user**: `http://127.0.0.1:8050/`  
**URL API kanonik**: `http://127.0.0.1:8008/`  

Dokumen ini menyajikan:
- Definisi boundary dan aturan hitung FPA yang dipakai (audit-friendly).
- Inventori data functions (ILF/EIF) terintegrasi.
- Lampiran EP “besar” (Optimization/Precooling/KPI/Export) dengan **DET terkunci dari respons nyata** + **SHA256 bukti** + **curl reproduksi**.

---

## 1) Acuan dan Definisi

### 1.1 Metode dan pembobotan
Pembobotan mengikuti skema bobot Function Point (IFPUG) untuk 5 komponen:
- EI: Low=3, Avg=4, High=6
- EO: Low=4, Avg=5, High=7
- EQ: Low=3, Avg=4, High=6
- ILF: Low=7, Avg=10, High=15
- EIF: Low=5, Avg=7, High=10

Kompleksitas ditentukan dari:
- Transaksional (EI/EO/EQ): DET dan FTR.
- Data function (ILF/EIF): DET dan RET.

### 1.2 Definisi operasional (audit)
- **EP (Elementary Process)**: fungsi pada level tujuan pengguna (user goal), bukan jumlah endpoint internal.
- **DET (Data Element Types)**: elemen data unik yang user-recognizable yang melintasi boundary pada 1 EP.
- **FTR (File Types Referenced)**: jumlah ILF/EIF yang direferensikan EP (read dan/atau maintain).
- **RET (Record Element Types)**: sub-group logis dalam ILF/EIF.

### 1.3 Aturan hitung DET (yang digunakan untuk mengunci EP “besar”)
Aturan ini dipakai untuk menghitung DET dari contoh respons nyata API:
- Leaf path = key terdalam (contoh `kpi.average_soc`, `artifacts.kpi_json`).
- DET dihitung sebagai union: `DET_total = leaf(input) ∪ leaf(output)`.
- Input untuk GET = query params yang dipakai; input untuk POST = JSON body request.
- List/array: union struktur leaf dari **maksimum 50 item pertama**.
- Dikecualikan dari perhitungan DET: `contract_manifest_id`, `contract_manifest_version`, `contract_manifest_hash`.
- “DET path list (ringkas)” = 10 path teratas setelah sort lexicographic (deterministik).

---

## 2) Boundary Sistem (Terintegrasi)

### 2.1 Di dalam boundary
- FE: UI Dashboard (Dash) sebagai kanal interaksi pengguna.
- BE: FastAPI sebagai penyedia layanan/data/komputasi, termasuk kontrak endpoint.
- Storage internal: DB `.run/ecoaims.db`, cache runtime, dan artefak `output/` yang dihasilkan/dikelola aplikasi.

### 2.2 Di luar boundary
- Sumber data yang dipelihara sistem lain (mis. dataset historis CSV eksternal, sensor/BMS eksternal, broker MQTT eksternal) diperlakukan sebagai EIF (bila file/interface data) atau EI (bila input transaksi).

---

## 3) Data Functions (ILF/EIF) — Inventori Terintegrasi

Tabel berikut adalah inventori data functions yang digunakan dalam perhitungan FTR/RET. Angka RET/DET pada ILF/EIF adalah estimasi berbasis artefak code/config dan dapat “dikunci” lewat workshop data model bila dibutuhkan.

| DF ID | Logical File | Type | Evidence/Storage | RET (asumsi) | DET (asumsi) | Kompleksitas | Bobot |
|---|---|---|---|---:|---:|---|---:|
| D1 | Precooling Settings Store | ILF | [config_models.py](file:///Users/juliansyah/Documents/UNDIP/Disertasi/4.%20Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_BE%20v-4/precooling/config_models.py), [config_store.py](file:///Users/juliansyah/Documents/UNDIP/Disertasi/4.%20Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_BE%20v-4/precooling/config_store.py) | 10 | 60 | High | 15 |
| D2 | Dashboard History Store (forecast/dispatch/kpi/alerts) | ILF | [monitoring.py](file:///Users/juliansyah/Documents/UNDIP/Disertasi/4.%20Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_BE%20v-4/dashboard/monitoring.py), [models.py](file:///Users/juliansyah/Documents/UNDIP/Disertasi/4.%20Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_BE%20v-4/api/models.py) | 4 | 45 | Avg | 10 |
| D3 | Precooling Engine State & Audit Store | ILF | [service.py](file:///Users/juliansyah/Documents/UNDIP/Disertasi/4.%20Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_BE%20v-4/precooling/service.py) | 2 | 30 | Avg | 10 |
| D4 | Live Energy Payload Store | ILF | [monitoring_dashboard.py](file:///Users/juliansyah/Documents/UNDIP/Disertasi/4.%20Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_BE%20v-4/api/routes/dashboard/monitoring_dashboard.py) | 2 | 20 | Low | 7 |
| D5 | Reports Repository (bundle/list/download/export) | ILF | [reports_files.py](file:///Users/juliansyah/Documents/UNDIP/Disertasi/4.%20Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_BE%20v-4/api/routes/reports_files.py) | 3 | 30 | Avg | 10 |
| D6 | QA Scorecard Store (per tanggal, json/csv) | ILF | [scorecard.py](file:///Users/juliansyah/Documents/UNDIP/Disertasi/4.%20Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_BE%20v-4/api/routes/qa/scorecard.py) | 2 | 30 | Avg | 10 |
| D7 | Calibration Export Artifacts | ILF | [calibration.py](file:///Users/juliansyah/Documents/UNDIP/Disertasi/4.%20Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_BE%20v-4/api/routes/calibration.py) | 1 | 20 | Low | 7 |
| E1 | Demand History Dataset (`D_2006_2024.csv`) | EIF | File repo: [D_2006_2024.csv](file:///Users/juliansyah/Documents/UNDIP/Disertasi/4.%20Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_BE%20v-4/D_2006_2024.csv) | 1 | 60 | Avg | 7 |
| E2 | Supply History Dataset (`S_2006_2024.csv`) | EIF | File repo: [S_2006_2024.csv](file:///Users/juliansyah/Documents/UNDIP/Disertasi/4.%20Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_BE%20v-4/S_2006_2024.csv) | 1 | 60 | Avg | 7 |

---

## 4) Lampiran Audit — EP “besar” dengan DET terkunci (snapshot respons nyata)

### 4.1 Metadata snapshot (reproducible)
- Snapshot generator: [fpa_det_snapshot.py](file:///Users/juliansyah/Documents/UNDIP/Disertasi/4.%20Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_BE%20v-4/scripts/fpa_det_snapshot.py)
- Snapshot output (JSON): [.run/fpa_det_snapshot.json](file:///Users/juliansyah/Documents/UNDIP/Disertasi/4.%20Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_BE%20v-4/.run/fpa_det_snapshot.json)
- Parameter snapshot:
  - `base_url`: `http://127.0.0.1:8008`
  - `sample_list_items`: 50
  - `sample_paths_limit`: 10

### 4.2 Tabel EP “besar”
Catatan: EP `T28` (job status) ditampilkan lebih dari 1 baris karena setiap `job_id` menghasilkan respons berbeda; **SHA256 juga dapat berubah** antar run karena status job dan timestamp.

| EP ID | Endpoint | Type | FTR refs | DET_total | DET path list (ringkas, 10 contoh) | Response SHA256 | curl_example |
|---|---|---|---|---:|---|---|---|
| T18 | `GET /dashboard/kpi` | EO | D2,D4 | 49 | `alerts.code`<br>`alerts.context.field`<br>`alerts.context.renewable_fraction`<br>`alerts.context.threshold`<br>`alerts.message`<br>`alerts.severity`<br>`alerts.stream_id`<br>`alerts.timestamp`<br>`eui_numerator_source`<br>`kpi.average_soc` | `23e37e76263f8055451f7814391e288460fdb2f2b8d906bc25196cb368a83e6c` | `curl -sS -X GET 'http://127.0.0.1:8008/dashboard/kpi' -G --data-urlencode 'stream_id=default' --data-urlencode 'tz=UTC'` |
| T22 | `POST /dashboard/export` | EO | D2,D5 | 14 | `artifact_type`<br>`artifacts.alerts_json`<br>`artifacts.battery_soc_plot_png`<br>`artifacts.dispatch_csv`<br>`artifacts.dispatch_plot_png`<br>`artifacts.forecast_csv`<br>`artifacts.forecast_plot_png`<br>`artifacts.kpi_json`<br>`artifacts.snapshot_json`<br>`file_path` | `c73d25f36177b341a561c0b5cba655bfe4443a7c1248d643502b33f388343761` | `curl -sS -X POST 'http://127.0.0.1:8008/dashboard/export' -H 'Content-Type: application/json' -d '{\"stream_id\": \"default\", \"artifact_type\": \"greenship\", \"user\": \"audit\", \"time_range\": null}'` |
| T26 | `POST /api/optimizer/tuner/suggest` | EO | - | 26 | `demand_total_kwh`<br>`effective_params.allow_grid_export`<br>`effective_params.charge_before_export`<br>`effective_params.objective_weight_comfort`<br>`effective_params.objective_weight_cost`<br>`effective_params.objective_weight_emission`<br>`effective_params.objective_weight_peak`<br>`effective_params.objective_weight_self_consumption`<br>`end_use_cols`<br>`meta.epsilon` | `2428bb35e0788a4733dc3ae43bc829dd033630f9f01769cdb2226c9d1b0833ee` | `curl -sS -X POST 'http://127.0.0.1:8008/api/optimizer/tuner/suggest' -H 'Content-Type: application/json' -d '{\"stream_id\": \"default\", \"optimizer_backend\": \"hybrid\", \"end_use_cols\": [\"HVAC\", \"Lighting\", \"Pump\"], \"soc\": 0.55, \"demand_total_kwh\": 80.0, \"renewable_potential_kwh\": 20.0, \"timestamp\": \"2026-04-11T11:43:19+00:00\"}'` |
| T27 | `POST /api/optimizer/policy/propose` | EO | - | 19 | `demand_total_kwh`<br>`end_use_cols`<br>`meta.action_idx`<br>`meta.epsilon`<br>`meta.policy_backend`<br>`meta.strategy`<br>`ok`<br>`optimizer_backend`<br>`projected_action.battery_action_level`<br>`projected_action.biofuel_on` | `ca4750ed4983f2cba30277c67184505bccfef85af5647cc85f0f866b8433e1b0` | `curl -sS -X POST 'http://127.0.0.1:8008/api/optimizer/policy/propose' -H 'Content-Type: application/json' -d '{\"stream_id\": \"default\", \"optimizer_backend\": \"hybrid\", \"end_use_cols\": [\"HVAC\", \"Lighting\", \"Pump\"], \"soc\": 0.55, \"demand_total_kwh\": 80.0, \"renewable_potential_kwh\": 20.0, \"timestamp\": \"2026-04-11T11:43:19+00:00\"}'` |
| T29 | `POST /ai/optimizer/dispatch` | EI | D2 | 72 | `demand_row.HVAC`<br>`demand_row.Lighting`<br>`demand_row.Pump`<br>`demand_row.timestamp`<br>`effective_optimizer_config.allow_grid_export`<br>`effective_optimizer_config.battery_capacity_kwh`<br>`effective_optimizer_config.battery_charge_efficiency`<br>`effective_optimizer_config.battery_cycle_cost_per_kwh`<br>`effective_optimizer_config.battery_discharge_efficiency`<br>`effective_optimizer_config.battery_max_charge_kw` | `8a7bc5e66e3801dee3b51de4b02f7b8ad9484c66582d8158ab08277fdf4411dc` | `curl -sS -X POST 'http://127.0.0.1:8008/ai/optimizer/dispatch' -H 'Content-Type: application/json' -d '{\"stream_id\": \"default\", \"optimizer_backend\": \"hybrid\", \"end_use_cols\": [\"HVAC\", \"Lighting\", \"Pump\"], \"demand_row\": {\"timestamp\": \"2026-04-11T11:43:19+00:00\", \"HVAC\": 10, \"Lighting\": 5, \"Pump\": 2}, \"supply_row\": {\"timestamp\": \"2026-04-11T11:43:19+00:00\", \"PV_potential_kWh\": 0, \"WT_potential_kWh\": 0}, \"optimizer_config\": {\"grid_import_limit_kw\": 80.0}}'` |
| T30 | `POST /ai/optimizer/dispatch/batch` | EI | D2 | 72 | `demand_rows.HVAC`<br>`demand_rows.Lighting`<br>`demand_rows.Pump`<br>`demand_rows.timestamp`<br>`effective_optimizer_config.allow_grid_export`<br>`effective_optimizer_config.battery_capacity_kwh`<br>`effective_optimizer_config.battery_charge_efficiency`<br>`effective_optimizer_config.battery_cycle_cost_per_kwh`<br>`effective_optimizer_config.battery_discharge_efficiency`<br>`effective_optimizer_config.battery_max_charge_kw` | `ccb3a6c7b04a51483c004b0b5f00a360baca987cbf2feca95a288bd97b109880` | `curl -sS -X POST 'http://127.0.0.1:8008/ai/optimizer/dispatch/batch' -H 'Content-Type: application/json' -d '{\"stream_id\": \"default\", \"optimizer_backend\": \"hybrid\", \"end_use_cols\": [\"HVAC\", \"Lighting\", \"Pump\"], \"demand_rows\": [{\"timestamp\": \"2026-04-11T11:43:19+00:00\", \"HVAC\": 10, \"Lighting\": 5, \"Pump\": 2}, {\"timestamp\": \"2026-04-11T11:43:19+00:00\", \"HVAC\": 11, \"Lighting\": 5, \"Pump\": 2}], \"supply_rows\": [{\"timestamp\": \"2026-04-11T11:43:19+00:00\", \"PV_potential_kWh\": 0, \"WT_potential_kWh\": 0}, {\"timestamp\": \"2026-04-11T11:43:19+00:00\", \"PV_potential_kWh\": 0, \"WT_potential_kWh\": 0}], \"optimizer_config\": {\"grid_import_limit_kw\": 80.0}}'` |
| T28 | `GET /ai/optimizer/jobs/{job_id}` | EQ | - | 16 | `job.completed_at`<br>`job.endpoint_key`<br>`job.error`<br>`job.job_id`<br>`job.last_dashboard_timestamp`<br>`job.mode`<br>`job.optimizer_backend`<br>`job.policy_snapshot`<br>`job.reason_code`<br>`job.requested_at` | `8d6204f504723148838607b7b8a455e1c203897291c51eadf6cb292796d210a2` | `curl -sS 'http://127.0.0.1:8008/ai/optimizer/jobs/a97f20c8-de24-4cb4-a01c-246bb78c9b82'` |
| T28 | `GET /ai/optimizer/jobs/{job_id}` | EQ | - | 16 | `job.completed_at`<br>`job.endpoint_key`<br>`job.error`<br>`job.job_id`<br>`job.last_dashboard_timestamp`<br>`job.mode`<br>`job.optimizer_backend`<br>`job.policy_snapshot`<br>`job.reason_code`<br>`job.requested_at` | `58b34a34d549e3abf49f84b952c4c912cb5e622b63e037f60abe2d3979d7c75a` | `curl -sS 'http://127.0.0.1:8008/ai/optimizer/jobs/587d1f1a-3a05-4b9c-98ab-a8f1add7ab3d'` |
| T33 | `GET /api/precooling/status_v2` | EO/EQ | D1,D3 | 51 | `active`<br>`battery_charge_kwh`<br>`battery_discharge_kwh`<br>`battery_throughput_kwh`<br>`comfort_risk_pct`<br>`constraint_status`<br>`data_health`<br>`exergy.efficiency`<br>`exergy.input`<br>`exergy.loss` | `88da4fe7c47b51b88116ba5fa02d19d7db71505cbaa9be204489db56a0279e79` | `curl -sS -X GET 'http://127.0.0.1:8008/api/precooling/status_v2' -G --data-urlencode 'zone_id=floor1_a'` |
| T36 | `POST /api/precooling/simulate` | EO | D1,D3 | 115 | `audit_trail.action`<br>`audit_trail.backend`<br>`audit_trail.candidate_count`<br>`audit_trail.note`<br>`audit_trail.result`<br>`audit_trail.scenario`<br>`audit_trail.selected_index`<br>`audit_trail.status`<br>`audit_trail.timestamp`<br>`comparison.baseline.kpi.co2_reduction_kg` | `e1559c1f13b3871f4cf0e19b995dc51adf7f1de932d9453668f550763d0d31cd` | `curl -sS -X POST 'http://127.0.0.1:8008/api/precooling/simulate' -H 'Content-Type: application/json' -d '{\"zone_id\": \"floor1_a\", \"scenario\": \"optimized\", \"payload\": {}}'` |
| T37 | `POST /api/precooling/selector/preview` | EO | D1 | 67 | `audit_notes.backend`<br>`audit_notes.note`<br>`audit_notes.status`<br>`backend`<br>`candidates_count`<br>`constraint_check.battery_soc`<br>`constraint_check.humidity`<br>`constraint_check.hvac_capacity`<br>`constraint_check.temperature`<br>`fallback_recommended` | `e94a3024340d8bde60efba178efb47e9792c36e51f0194373a6ea0e304ccc50b` | `curl -sS -X POST 'http://127.0.0.1:8008/api/precooling/selector/preview' -H 'Content-Type: application/json' -d '{\"zone_id\": \"floor1_a\", \"payload\": {}, \"return_candidates\": false}'` |
| T45 | `GET /api/precooling/settings/default` | EQ | D1 | 62 | `default.advanced.enable_candidate_ranking_debug`<br>`default.advanced.enable_exergy_model`<br>`default.advanced.enable_experimental_scenario_runner`<br>`default.advanced.enable_latent_model`<br>`default.advanced.enable_psychrometric_diagnostics`<br>`default.building_parameters.ach_infiltration_rate`<br>`default.building_parameters.floor_area_m2`<br>`default.building_parameters.internal_gain_estimate_w_m2`<br>`default.building_parameters.shgc`<br>`default.building_parameters.thermal_mass_class` | `4a9ee047f8015f34ecc934afb48c1b2a26bd243f579d02f30d154740199d0e12` | `curl -sS -X GET 'http://127.0.0.1:8008/api/precooling/settings/default'` |

---

## 5) Cara Reproduksi Snapshot (untuk audit)

Jalankan:

```bash
./.venv/bin/python scripts/fpa_det_snapshot.py \
  --base-url http://127.0.0.1:8008 \
  --sample-list-items 50 \
  --sample-paths-limit 10 \
  > .run/fpa_det_snapshot.json
```

Catatan:
- Jika endpoint menghasilkan respons yang bergantung waktu/status (mis. `jobs/{job_id}`), hash dapat berubah antar pengambilan.
- Untuk audit formal, simpan juga *raw response* (mis. dengan `curl -sS ... > file.json`) sebagai artefak pendukung.

