# FASE 2 — Prompt Guide untuk Terminal/Cline
## ECOAIMS Dashboard — Implementasi UI/UX

> **Prasyarat:** Fase 1 selesai (demand_manifest.json v2, demand_engine.py v2,
> demand_response_schema.py v2, simulation_trigger.py tersedia di repo Anda)

---

## Konteks untuk Cline (copy-paste ke awal sesi Cline)

```
Saya sedang mengerjakan disertasi PhD tentang BEMS (Building Energy Management System).
Proyek bernama ECOAIMS (ECOAIMS_Adv_BE v-4). Stack: Python, Dash, Plotly, DBC.
Root proyek: ~/ECOAIMS_Adv_BE v-4/

Arsitektur yang sudah ada:
- backend/demand_engine.py    → DemandModelFactory, get_demand_forecast(model_id)
- backend/anomaly_detector.py → detect_anomaly(data, method, threshold)
- backend/schemas/demand_response_schema.py → DemandResponseSchema (Pydantic V2)
- backend/simulation_trigger.py → run_stress_test(scenario_key)
- models/demand_manifest.json  → 12 model dengan metadata lengkap
- dashboard/alerts.py          → AlertManager
- app.py                       → Dash single-page app (sudah berjalan)

Aturan:
1. Jangan ubah backend/anomaly_detector.py dan backend/schemas/
2. Semua perubahan UI di dashboard/tabs/ (modular, bukan di app.py langsung)
3. Gunakan dcc.Tabs (bukan dcc.Location) untuk navigasi
4. Tema warna: background #0d1117, accent #00d4aa, card #161b22
```

---

## PROMPT 1 — Buat Tab Demand Forecasting yang Modular

**Jalankan di Cline (BE+FE):**

```
Buat file `dashboard/tabs/demand_tab.py` yang berisi:

1. Fungsi `build_demand_layout()` yang mengembalikan html.Div lengkap dengan:
   - Dropdown model selector (12 model dari demand_manifest.json, default: model_12)
   - Dropdown anomaly method selector (zscore / iqr)
   - Row 4 KPI cards: MAPE, Inference Time, Compliance Rate, Anomali Terdeteksi
   - Alert banner div (id="demand-alert-banner")
   - Grafik forecast vs aktual (id="demand-forecast-chart") dengan "Safety-Zone Border"
     yaitu garis horizontal pada 280 kW (constraint_capacity_kw dari manifest)
   - Grafik residual dengan garis ±2σ (id="demand-residual-chart")
   - Grafik perbandingan 12 model dual-axis: MAPE (bar) + Inference Time (line)
     dengan model yang dipilih di-highlight warna accent (#00d4aa)

2. Fungsi `register_demand_callbacks(app)` yang mendaftarkan semua callback
   untuk tab ini. Callback utama:
   - Input: model-selector value + anomaly-method value
   - Output: semua chart + KPI + alert banner
   - Panggil `from backend.demand_engine import get_demand_forecast` untuk data nyata
   - Highlight titik-titik yang melanggar constraint (melampaui 280 kW) dengan warna merah

Pastikan SEMUA array (timestamp, predicted_load, constraint_violation_flag)
panjangnya 96 titik (24 jam × 15 menit).
```

---

## PROMPT 2 — Buat Tab Optimization dengan Mode-Switcher

**Jalankan di Cline (FE):**

```
Buat file `dashboard/tabs/optimization_tab.py` yang berisi:

1. Fungsi `build_optimization_layout()` dengan:
   - Toggle switch dbc.Switch id="demand-supply-toggle" (label: "Supply | Demand")
   - Panel Supply (default): radar chart multi-objective (Cost, Carbon, Comfort,
     Reliability, Peak Shaving) — Baseline vs Optimized
   - Panel Demand (muncul saat toggle aktif): dropdown model selector + grafik
     "The Cost of Accuracy vs The Value of Compliance":
     * Scatter plot: sumbu X = MAPE (%), sumbu Y = Compliance Rate (%)
     * Setiap titik = satu model, label nama model
     * Model 12 (Hybrid-Cascade) di-highlight dengan bintang besar (#00d4aa)
     * Tambahkan garis vertikal "Compliance Threshold = 95%"
     * Annotasi: "Zona Operasional Aman" untuk model dengan compliance ≥ 95%

2. Fungsi `register_optimization_callbacks(app)` untuk toggle visibility panel.

Data scatter plot diambil dari demand_manifest.json (bukan hardcoded).
```

---

## PROMPT 3 — Update app.py untuk Integrasi Modular

**Jalankan di Cline (FE+BE):**

```
Update app.py untuk menggunakan tab modular:

1. Ganti isi tab Demand dengan: `from dashboard.tabs.demand_tab import build_demand_layout, register_demand_callbacks`
2. Ganti isi tab Optimization dengan: `from dashboard.tabs.optimization_tab import build_optimization_layout, register_optimization_callbacks`
3. Panggil register_demand_callbacks(app) dan register_optimization_callbacks(app)
   setelah definisi app.layout
4. Tambahkan dcc.Interval id="health-check-interval" interval=30000 (30 detik)
   untuk auto-refresh status backend
5. Pastikan suppress_callback_exceptions=True di inisialisasi Dash

Jangan ubah struktur header dan tab Supply Forecasting yang sudah ada.
```

---

## PROMPT 4 — Auto-Logging Validation ke Markdown

**Jalankan di Cline (BE):**

```
Update `backend/simulation_trigger.py` untuk menambahkan fungsi
`run_all_scenarios()` yang:

1. Iterasi semua 4 skenario: normal, high_load, extreme_spike, ramp_event
2. Jalankan stress test untuk semua 12 model per skenario
3. Tulis hasil ke docs/MODEL_VALIDATION_LOG.md dengan format tabel Markdown
4. Tambahkan Summary section:
   - Tabel rangkuman: Model | Best Scenario | Worst Scenario | Avg Compliance
   - Kesimpulan otomatis: model mana saja yang PASS di SEMUA skenario
5. Tambahkan entri ke log setiap kali user mengganti model di dashboard
   (trigger dari callback demand_tab.py dengan call ke run_stress_test)

File log harus bisa dibuka langsung sebagai lampiran disertasi.
```

---

## VERIFIKASI FASE 2 — Checklist

Setelah semua prompt dijalankan, verifikasi dengan:

```bash
# Di terminal proyek
python -c "
from backend.demand_engine import get_demand_forecast
r = get_demand_forecast('model_12')
print('✅ model_12 compliance:', r['compliance_rate_realtime'])
r2 = get_demand_forecast('model_01')
print('⚠️  model_01 compliance:', r2['compliance_rate_realtime'])
print('✅ Violations model_01:', r2['total_violations'])
"

python backend/simulation_trigger.py extreme_spike
# → Harus: model_12 PASS, model_01–11 sebagian besar FAIL

python app.py
# → Buka http://127.0.0.1:8050
# → Ganti model di dropdown → chart update + KPI berubah
# → Pilih model_01: garis merah violation muncul di atas 280 kW
# → Pilih model_12: tidak ada garis violation, semua di bawah safety line
```

---

## Argumen Disertasi yang Siap Digunakan

Setelah Fase 2 selesai, Anda memiliki:

**Visual evidence (dari dashboard):**
- Scatter plot "Accuracy vs Compliance" — Hybrid-Cascade di zona aman, model lain di bawah threshold
- Safety-Zone Border pada grafik forecast — terlihat jelas model mana yang violation
- KPI card Compliance Rate yang berubah real-time saat ganti model

**Textual evidence (dari log):**
- `docs/MODEL_VALIDATION_LOG.md` — tabel otomatis, setiap skenario tercatat
- Bisa dikutip langsung di Bab 4 (Hasil & Pembahasan)

**Argumen untuk penguji:**
> "Model dipilih bukan karena MAPE terkecil, melainkan karena satu-satunya
> yang memenuhi hard constraint operasional pada seluruh skenario uji,
> termasuk extreme spike. Seluruh proses pemilihan transparan dan
> terdokumentasi secara otomatis di MODEL_VALIDATION_LOG.md."
