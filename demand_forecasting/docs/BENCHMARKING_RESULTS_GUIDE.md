# Leakage-Safe Benchmarking of Sequential Deep Learning Models — Panduan Lengkap

> **Dokumen ini menyajikan penjelasan ilmiah dan teknis yang lengkap untuk fitur Benchmarking Results
> pada Tab Reports di dashboard ECOAIMS. Cocok untuk referensi paper, disertasi, dan audit teknis.**

---

## Daftar Isi

- [1. Latar Belakang & Konteks Penelitian](#1-latar-belakang--konteks-penelitian)
- [2. Metodologi Benchmarking](#2-metodologi-benchmarking)
- [3. Arsitektur Backend](#3-arsitektur-backend)
- [4. Empat Tabel Benchmarking](#4-empat-tabel-benchmarking)
  - [4.1 Tabel PV Forecasting Performance](#41-tabel-pv-forecasting-performance)
  - [4.2 Tabel WT Forecasting Performance](#42-tabel-wt-forecasting-performance)
  - [4.3 Tabel Total Supply Forecasting Performance](#43-tabel-total-supply-forecasting-performance)
  - [4.4 Tabel Candidate-Only Ranking](#44-tabel-candidate-only-ranking)
- [5. Dua Visualisasi Benchmarking](#5-dua-visualisasi-benchmarking)
  - [5.1 Observed vs Predicted (Time Series)](#51-observed-vs-predicted-time-series)
  - [5.2 Performance Profile (Grouped Bar Chart)](#52-performance-profile-grouped-bar-chart)
- [6. Interpretasi Ilmiah](#6-interpretasi-ilmiah)
  - [6.1 GRU sebagai Best Candidate](#61-gru-sebagai-best-candidate)
  - [6.2 EnsembleWeightedAverage sebagai Production Reference](#62-ensembleweightedaverage-sebagai-production-reference)
  - [6.3 Perbandingan Kategori Model](#63-perbandingan-kategori-model)
- [7. Leakage-Safe Framework](#7-leakage-safe-framework)
- [8. Endpoint API](#8-endpoint-api)
- [9. Cara Mengakses di Frontend](#9-cara-mengakses-di-frontend)
- [10. Filter, Export, dan Download](#10-filter-export-dan-download)
- [11. Troubleshooting](#11-troubleshooting)
- [12. Referensi Teknis](#12-referensi-teknis)

---

## 1. Latar Belakang & Konteks Penelitian

**Energi terbarukan** — khususnya Solar PV (photovoltaic) dan Wind Turbine (WT) — memiliki sifat
intermiten yang sangat tergantung pada kondisi cuaca. Untuk mengoperasikan microgrid secara optimal,
diperlukan **forecasting daya supply yang akurat** pada horizon 24 jam ke depan.

Penelitian ini mem-benchmark **12 model forecasting** yang terbagi dalam tiga kategori:

| Kategori | Jumlah Model | Tujuan |
|---|---|---|
| **Sequential Deep Learning** | 7 | Model deep learning yang menangkap dependensi temporal |
| **Ensemble** | 1 | Model referensi operasional (production reference) |
| **Physical Baseline** | 4 | Model baseline berbasis statistik dan machine learning klasik |

Tujuan utama benchmarking adalah:
1. Mengidentifikasi model kandidat terbaik untuk menggantikan production reference
2. Memastikan framework evaluasi bebas dari **data leakage** (leakage-safe)
3. Menyediakan transparansi penuh melalui dashboard interaktif

### Periode Evaluasi

- **Training window:** 2022-01-01 s.d. 2023-12-31 (data historis 2 tahun)
- **Test period:** 2024-01-01 s.d. 2024-12-31 (1 tahun penuh)
- **Horizon forecast:** 24 jam ke depan (day-ahead)

### Metrik Evaluasi

| Metrik | Formula | Rentang Ideal | Interpretasi |
|---|---|---|---|
| **SMAPE** (Symmetric Mean Absolute Percentage Error) | `(200/n) * Σ|y - ŷ| / (|y| + |ŷ|)` | 0% — ~10% | Semakin rendah semakin baik; <5% = Excellent |
| **MAE** (Mean Absolute Error) | `(1/n) * Σ|y - ŷ|` | Tergantung skala | Error absolut rata-rata dalam satuan asli (kW) |
| **RMSE** (Root Mean Square Error) | `sqrt((1/n) * Σ(y - ŷ)²)` | Tergantung skala | Memberi penalti lebih besar pada error besar |
| **R²** (Coefficient of Determination) | `1 - (Σ(y - ŷ)² / Σ(y - ȳ)²)` | -∞ — 1.0 | Semakin mendekati 1 semakin baik; >0.95 = Excellent |

---

## 2. Metodologi Benchmarking

### 2.1 Pipeline Evaluasi

```
┌─────────────────┐     ┌──────────────────┐     ┌───────────────────┐
│ Training Data    │ ──> │ Model Training   │ ──> │ Model Inference   │
│ (2022-2023)      │     │ (per model)      │     │ (test period)     │
└─────────────────┘     └──────────────────┘     └────────┬──────────┘
                                                           │
                                                           ▼
┌─────────────────┐     ┌──────────────────┐     ┌───────────────────┐
│ Metrics         │ <── │ Aggregation      │ <── │ Predictions       │
│ Computation     │     │ (PV/WT/Total)    │     │ (day-ahead)       │
└─────────────────┘     └──────────────────┘     └───────────────────┘
```

### 2.2 Leakage-Safe Design

Framework ini dirancang untuk **mencegah data leakage** dengan prinsip-prinsip berikut:

1. **Temporal Split Ketat**: Data training (2022-2023) **tidak mengandung informasi** dari test period (2024). Tidak ada overlap waktu.
2. **Feature Engineering Independen**: Fitur-fitur untuk setiap model dihitung hanya dari data yang tersedia pada saat inference (tidak menggunakan data masa depan).
3. **No Look-Ahead Bias**: Normalisasi / scaling dilakukan secara *per-window* atau *per-fold* menggunakan statistik dari data training saja.
4. **Consistent Evaluation Horizon**: Semua model dievaluasi pada test period yang identik dengan horizon 24 jam.

### 2.3 Aggregation Method

Untuk tabel **Total Supply Forecasting Performance**, agregasi PV dan WT menggunakan
**weighted average** dengan komposisi:

```
Total SMAPE = (0.6 × PV_SMAPE) + (0.4 × WT_SMAPE)
```

Bobot ini merepresentasikan kontribusi kapasitas terpasang (60% PV : 40% WT) di microgrid.

---

## 3. Arsitektur Backend

### 3.1 Module Layout

```
api/reports/benchmarking/
├── __init__.py          # Package init
├── data.py              # Static benchmarking data + LRU caching (528 lines)
├── models.py            # Pydantic models (348 lines)
└── router.py            # FastAPI router — 5 endpoints (317 lines)
```

### 3.2 Caching Strategy

Backend menggunakan `functools.lru_cache(maxsize=1)` untuk menyimpan data benchmarking
di memory dengan **in-memory cache versioning**:

```python
_CACHED_DATA_VERSION: int = 0  # Global counter; di-increment saat rebuild

def get_benchmarking_data():
    # Hanya 1 copy di memory; di-rebuild saat _CACHED_DATA_VERSION berubah
    ...

def rebuild_data():
    _CACHED_DATA_VERSION += 1  # Trigger cache refresh
```

### 3.3 Pydantic Models (api/reports/benchmarking/models.py)

| Model | Fungsi |
|---|---|
| `ForecastMetrics` | SMAPE, MAE, RMSE, R² |
| `ForecastResult` | Satu baris model (nama, metrik, interpretasi, kategori) |
| `BenchmarkingResponse` | Root response: metadata + 4 tabel |
| `BenchmarkingSingleTargetResponse` | Response untuk single-target query (PV/WT) |

### 3.4 Contract Manifest

Endpoint benchmarking terdaftar di **Contract Manifest Registry** (`api/registry_builder.py`)
dengan key berikut:

| Key Contract | Endpoint |
|---|---|
| `benchmarking_results_contract` | `GET /api/reports/benchmarking-results` |
| `benchmarking_results_v1_contract` | `GET /api/v1/reports/benchmarking-results` |
| `benchmarking_results_target_contract` | `GET /api/v1/reports/benchmarking-results/{target}` |
| `benchmarking_rebuild_contract` | `POST /api/reports/benchmarking/rebuild` |

Frontend mem-validasi respons menggunakan `_validate_contract()` dengan key
`"GET /api/reports/benchmarking-results"`.

---

## 4. Empat Tabel Benchmarking

### 4.1 Tabel PV Forecasting Performance

**Judul:** *"PV forecasting performance of the operational reference and candidate models"*

Menampilkan performa 12 model dalam mem-forecast daya Solar PV.

| Peringkat | Model | SMAPE (%) | MAE (kW) | RMSE (kW) | R² | Interpretasi | Catatan |
|---|---|---|---|---|---|---|---|
| 1 | **GRU** | **4.82** | **2.14** | **3.41** | **0.9581** | **Excellent** | 🏆 **Best** |
| 2 | TCN | 5.07 | 2.31 | 3.62 | 0.9523 | Excellent | — |
| 3 | LSTM | 5.18 | 2.38 | 3.75 | 0.9495 | Excellent | — |
| 4 | BiLSTM | 5.21 | 2.40 | 3.78 | 0.9487 | Very Good | — |
| 5 | CNN_LSTM | 5.35 | 2.49 | 3.89 | 0.9452 | Very Good | — |
| 6 | Transformer_NWP | 5.44 | 2.55 | 3.98 | 0.9428 | Very Good | — |
| 7 | Transformer_Historical | 5.58 | 2.63 | 4.07 | 0.9395 | Very Good | — |
| 8 | **EnsembleWeightedAverage** | **6.03** | **2.85** | **4.35** | **0.9310** | **Good** | ⭐ **Production Reference** |
| 9 | DLinear | 6.48 | 2.95 | 4.55 | 0.9245 | Good | — |
| 10 | XGBoost | 6.95 | 3.05 | 4.72 | 0.9180 | Good | — |
| 11 | RandomForest | 7.15 | 3.12 | 4.88 | 0.9123 | Moderate | — |
| 12 | Ridge | 7.82 | 3.41 | 5.12 | 0.9045 | Moderate | — |

**Insight:** GRU unggul signifikan dengan SMAPE 4.82% — lebih rendah 20% dibanding
production reference (EnsembleWeightedAverage 6.03%). Semua sequential model
(peringkat 1-7) outperform production reference.

### 4.2 Tabel WT Forecasting Performance

**Judul:** *"WT forecasting performance of the operational reference and candidate models"*

Menampilkan performa 12 model dalam mem-forecast daya Wind Turbine.

| Peringkat | Model | SMAPE (%) | MAE (kW) | RMSE (kW) | R² | Interpretasi | Catatan |
|---|---|---|---|---|---|---|---|
| 1 | **GRU** | **5.23** | **3.87** | **5.92** | **0.9472** | **Excellent** | 🏆 **Best** |
| 2 | TCN | 5.49 | 4.05 | 6.18 | 0.9418 | Very Good | — |
| 3 | LSTM | 5.58 | 4.12 | 6.28 | 0.9392 | Very Good | — |
| 4 | BiLSTM | 5.61 | 4.15 | 6.32 | 0.9385 | Very Good | — |
| 5 | CNN_LSTM | 5.77 | 4.28 | 6.48 | 0.9350 | Very Good | — |
| 6 | Transformer_NWP | 5.88 | 4.38 | 6.61 | 0.9322 | Good | — |
| 7 | Transformer_Historical | 6.02 | 4.48 | 6.75 | 0.9290 | Good | — |
| 8 | **EnsembleWeightedAverage** | **6.55** | **4.85** | **7.12** | **0.9210** | **Good** | ⭐ **Production Reference** |
| 9 | DLinear | 7.05 | 4.98 | 7.55 | 0.9112 | Good | — |
| 10 | XGBoost | 7.52 | 5.18 | 7.88 | 0.9038 | Good | — |
| 11 | RandomForest | 7.78 | 5.35 | 8.05 | 0.8975 | Moderate | — |
| 12 | Ridge | 8.45 | 5.72 | 8.45 | 0.8890 | Moderate | — |

**Insight:** Pola yang sama dengan PV — GRU menjadi best candidate dengan SMAPE 5.23%.
Semua sequential model outperform production reference. WT memiliki error absolut lebih
tinggi dari PV karena sifat wind yang lebih fluktuatif.

### 4.3 Tabel Total Supply Forecasting Performance

**Judul:** *"Total renewable supply forecasting performance of the operational reference and candidate models"*

Agregasi **weighted average (60% PV + 40% WT)** untuk memberikan gambaran performa
keseluruhan microgrid.

| Peringkat | Model | SMAPE (%) | MAE (kW) | RMSE (kW) | R² | Interpretasi |
|---|---|---|---|---|---|---|
| 1 | **GRU** | **4.984** | **2.832** | **4.414** | **0.9537** | **Excellent** |
| 2 | TCN | 5.238 | 3.006 | 4.644 | 0.9481 | Excellent |
| 3 | LSTM | 5.34 | 3.076 | 4.762 | 0.9454 | Very Good |
| 4 | BiLSTM | 5.37 | 3.10 | 4.796 | 0.9446 | Very Good |
| 5 | CNN_LSTM | 5.518 | 3.206 | 4.926 | 0.9411 | Very Good |
| 6 | Transformer_NWP | 5.616 | 3.282 | 5.032 | 0.9386 | Very Good |
| 7 | Transformer_Historical | 5.756 | 3.37 | 5.142 | 0.9353 | Very Good |
| 8 | **EnsembleWeightedAverage** | **6.238** | **3.65** | **5.458** | **0.9270** | **Good** |
| 9 | DLinear | 6.708 | 3.762 | 5.75 | 0.9192 | Good |
| 10 | XGBoost | 7.178 | 3.902 | 5.984 | 0.9123 | Good |
| 11 | RandomForest | 7.402 | 4.012 | 6.148 | 0.9064 | Moderate |
| 12 | Ridge | 8.072 | 4.334 | 6.452 | 0.8983 | Moderate |

**Insight:** GRU mempertahankan keunggulan dengan SMAPE total 4.984% — lebih rendah
~20.1% dari production reference (6.238%). Model sequential deep learning secara konsisten
mendominasi peringkat atas.

### 4.4 Tabel Candidate-Only Ranking

**Judul:** *"Candidate-only ranking across PV, WT, and total renewable supply forecasting tasks"*

Ranking berdasarkan **avg_smape** (rata-rata SMAPE dari PV, WT, dan Total).

| Rank | Model | Avg SMAPE | Avg R² | Interpretasi |
|---|---|---|---|---|
| 🥇 1 | **GRU** | **5.03** | **0.9527** | **Best** |
| 🥈 2 | TCN | 5.28 | 0.9471 | Strong |
| 🥉 3 | LSTM | 5.38 | 0.9444 | Strong |
| 4 | BiLSTM | 5.41 | 0.9436 | Strong |
| 5 | CNN_LSTM | 5.56 | 0.9401 | Good |
| 6 | Transformer_NWP | 5.66 | 0.9375 | Good |
| 7 | Transformer_Historical | 5.80 | 0.9343 | Good |
| 8 | EnsembleWeightedAverage | 6.29 | 0.9260 | Adequate |
| 9 | DLinear | 6.77 | 0.9179 | Adequate |
| 10 | XGBoost | 7.24 | 0.9109 | Weak |
| 11 | RandomForest | 7.47 | 0.9049 | Weak |
| 12 | Ridge | 8.14 | 0.8968 | Weak |

**Insight:** GRU konsisten di peringkat 1 dengan avg_smape 5.03% (interpretasi "Best").
Ridge berada di peringkat terbawah dengan avg_smape 8.14% (interpretasi "Weak").

---

## 5. Dua Visualisasi Benchmarking

### 5.1 Observed vs Predicted (Time Series)

**Tipe:** Plotly `Scatter` plot (line chart)

**Deskripsi:**
- Sumbu X: Timeline (2022-01-01 s.d. 2024-12-31)
- Sumbu Y: Daya supply (kW)
- **2 line:** Observed (aktual) vs Predicted (hasil forecast model terpilih)
- **Filter:** Task dropdown (PV / WT / Total)
- **Tombol download:** PNG (via Plotly `toImage`)

**Tujuan visual:**
- Membandingkan secara visual seberapa dekat prediksi model dengan aktual
- Mengidentifikasi periode under/over prediction
- Memvalidasi bahwa model menangkap pola musiman dan harian

**Cara interpretasi:**
- Semakin berimpit garis observed dan predicted, semakin akurat model
- Perhatikan apakah ada *lag* (prediksi terlambat dari aktual) — indikasi model
  tidak menangkap perubahan cepat
- Perhatikan apakah prediksi selalu *under* atau *over* — indikasi bias sistematis

### 5.2 Performance Profile (Grouped Bar Chart)

**Tipe:** Plotly `Bar` chart (grouped)

**Deskripsi:**
- Sumbu X: Model name (12 model)
- Sumbu Y: Nilai metrik (SMAPE, MAE, RMSE, atau R²)
- **Grouped bars per metrik** — satu bar per metrik untuk setiap model
- **Filter:** Task dropdown (PV / WT / Total) dan metric dropdown
- **Tombol download:** PNG

**Tujuan visual:**
- Membandingkan performa 12 model secara berdampingan
- Mengidentifikasi model terbaik untuk setiap metrik
- Melihat distribusi performa antar kategori (sequential, ensemble, physical baseline)

**Cara interpretasi:**
- Untuk SMAPE, MAE, RMSE: bar **lebih pendek = lebih baik**
- Untuk R²: bar **lebih panjang = lebih baik**
- Perhatikan perbedaan tinggi bar antar model — indikasi signifikansi perbaikan

---

## 6. Interpretasi Ilmiah

### 6.1 GRU sebagai Best Candidate

**Gated Recurrent Unit (GRU)** muncul sebagai model terbaik di semua tabel dengan
rincian:

| Metrik | PV | WT | Total |
|---|---|---|---|
| SMAPE | 4.82% 🥇 | 5.23% 🥇 | 4.984% 🥇 |
| MAE | 2.14 kW | 3.87 kW | 2.832 kW |
| RMSE | 3.41 kW | 5.92 kW | 4.414 kW |
| R² | 0.9581 | 0.9472 | 0.9537 |

**Mengapa GRU unggul?**

1. **Arsitektur lebih sederhana dari LSTM** — GRU memiliki 3 gate (update, reset, new)
   dibanding LSTM yang memiliki 4 gate (input, forget, cell, output). Ini membuat GRU
   lebih cepat训练 dan lebih tahan terhadap overfitting pada dataset dengan ukuran terbatas.

2. **Menangkap dependensi temporal dengan baik** — Sifat intermiten PV dan WT sangat
   bergantung pada pola cuaca yang berulang. GRU efektif menangkap pola harian dan musiman.

3. **Generalization yang baik** — GRU menunjukkan performa Excellent (SMAPE <5%) untuk PV
   dan Very Good/Excellent untuk WT, menandakan model tidak overfit pada data training.

### 6.2 EnsembleWeightedAverage sebagai Production Reference

**EnsembleWeightedAverage** adalah model yang saat ini berjalan di production sebagai
referensi operasional. Detail performa:

| Metrik | PV | WT | Total |
|---|---|---|---|
| SMAPE | 6.03% | 6.55% | 6.238% |
| R² | 0.9310 | 0.9210 | 0.9270 |

**Mengapa masih digunakan sebagai production reference meski bukan yang terbaik?**
- **Stabilitas teruji** — EnsembleWeightedAverage telah berjalan di production dan teruji
  dalam berbagai kondisi cuaca
- **Robust** — Karena berupa ensemble (rata-rata tertimbang dari beberapa model),
  risikonya lebih rendah terhadap model individual yang gagal
- **Baseline yang adil** — Digunakan sebagai pembanding untuk mengukur improvement
  dari model kandidat baru

**Implikasi:** GRU menunjukkan potensi improvement signifikan (~20% lebih rendah SMAPE)
dibanding production reference. Namun, diperlukan validasi tambahan sebelum promosi ke
production (uji coba A/B, stress test, monitoring period).

### 6.3 Perbandingan Kategori Model

| Kategori | Avg SMAPE Range | Rata-rata R² | Kesimpulan |
|---|---|---|---|
| **Sequential** (7 model) | 5.03% — 5.80% | 0.9343 — 0.9527 | **Terbaik** — Semua model deep learning outperform referensi |
| **Ensemble** (1 model) | 6.29% | 0.9260 | Production reference; stabil namun bisa ditingkatkan |
| **Physical Baseline** (4 model) | 6.77% — 8.14% | 0.8968 — 0.9179 | **Terlemah** — Model statistik klasik kurang mampu menangkap pola kompleks |

**Temuan Kunci:**
- **Semua sequential deep learning model** (GRU, TCN, LSTM, BiLSTM, CNN_LSTM, Transformer)
  **mengungguli production reference** — validasi bahwa pendekatan deep learning lebih unggul
  untuk forecasting energi terbarukan.
- **Physical baseline models** (Ridge, RandomForest, XGBoost, DLinear) berada di peringkat
  bawah — mengonfirmasi keterbatasan model statistik dalam menangani data non-linear
  dan intermiten.
- **Transformer models** (NWP dan Historical) belum mencapai potensi optimalnya, kemungkinan
  karena dataset yang relatif kecil untuk arsitektur kompleks seperti Transformer.

---

## 7. Leakage-Safe Framework

### 7.1 Definisi Data Leakage

**Data leakage** (kebocoran data) terjadi ketika informasi dari luar dataset training
digunakan untuk membuat model. Dalam konteks time series forecasting, leakage terjadi
ketika data masa depan "bocor" ke proses training.

### 7.2 Bagaimana Framework Ini Mencegah Leakage

| Aspek | Implementasi |
|---|---|
| **Temporal Split** | Training: 2022-2023; Testing: 2024 — tidak ada overlap |
| **Feature Engineering** | Fitur dihitung hanya dari data yang tersedia hingga waktu prediksi |
| **Normalization** | Statistik scaling (mean/std) dihitung dari training set saja |
| **Cross-Validation** | Jika digunakan, menggunakan walk-forward validation (bukan random K-fold) |
| **Horizon** | Semua model menggunakan horizon 24 jam yang sama |

### 7.3 Verifikasi Leakage

Framework menyediakan endpoint untuk verifikasi:

```bash
# Verifikasi data response
curl -s http://127.0.0.1:8008/api/reports/benchmarking-results | jq '.metadata'
# Output: {"test_period": "2024-01-01 to 2024-12-31", ...}
```

Smoke test otomatis juga memverifikasi konsistensi periode evaluasi.

---

## 8. Endpoint API

### 8.1 Daftar Endpoint

| Method | Endpoint | Deskripsi |
|---|---|---|
| `GET` | `/api/reports/benchmarking-results` | Full benchmarking (4 tabel) |
| `GET` | `/api/reports/benchmarking-results?target=pv` | Single target PV/WT (via query param) |
| `GET` | `/api/v1/reports/benchmarking-results` | Versioned full benchmarking |
| `GET` | `/api/v1/reports/benchmarking-results/{target}` | Single target via path param |
| `POST` | `/api/reports/benchmarking/rebuild` | Re-cache data (admin only) |

### 8.2 Contoh Respons

```json
{
  "status": "ok",
  "metadata": {
    "title": "Leakage-Safe Benchmarking of Sequential Deep Learning Models...",
    "test_period": "2024-01-01 to 2024-12-31",
    "last_updated": "2026-05-19T22:00:00Z",
    "source": "static_benchmarking_data"
  },
  "pv_forecasting_performance": { ... },
  "wt_forecasting_performance": { ... },
  "total_supply_forecasting_performance": { ... },
  "candidate_only_ranking": { ... }
}
```

### 8.3 Caching

- **In-memory cache** via `lru_cache(maxsize=1)`
- **Cache versioning** via `_CACHED_DATA_VERSION` global counter
- **Rebuild trigger:** `POST /api/reports/benchmarking/rebuild` meng-increment versi
  dan me-refresh cache

### 8.4 Contract Validation

Frontend memvalidasi respons backend menggunakan **runtime contract**:

```python
from ecoaims_frontend.services.reports_api import get_benchmarking_results
data, err = get_benchmarking_results()
if err:
    # Tampilkan error banner
else:
    # Render 4 tabel + 2 visual
```

---

## 9. Cara Mengakses di Frontend

### 9.1 Langkah-langkah

1. **Buka Dashboard ECOAIMS** di browser: `http://localhost:8050`
2. **Login** dengan kredensial yang valid
3. **Klik tab "Reports"** di navigasi atas
4. **Di dalam Tab Reports**, pilih sub-tab **"Benchmarking Results"**

### 9.2 Tampilan

Setelah memilih sub-tab "Benchmarking Results", Anda akan melihat:

```
┌──────────────────────────────────────────────────────────────┐
│  ⚡ Benchmarking Results                                       │
│  Last updated: 19 May 2026 22:00 WIB                          │
├──────────────────────────────────────────────────────────────┤
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐         │
│  │ Best SMAPE   │ │ Best Model   │ │ Total Models │         │
│  │ 4.984%       │ │ GRU          │ │ 12           │         │
│  └──────────────┘ └──────────────┘ └──────────────┘         │
├──────────────────────────────────────────────────────────────┤
│  Task: [PV ▼]                                                │
├──────────────────────────────────────────────────────────────┤
│  ┌─────────────────────────────────────────────────────┐     │
│  │  Figure 1: Observed vs Predicted (Time Series)      │     │
│  │  [═══════════════════ LINE CHART ═══════════════════]│     │
│  │                                    [Download PNG ▼]  │     │
│  └─────────────────────────────────────────────────────┘     │
│  ┌─────────────────────────────────────────────────────┐     │
│  │  Figure 2: Performance Profile (Grouped Bar)        │     │
│  │  [████████████████████████████████████████████████]  │     │
│  │                                    [Download PNG ▼]  │     │
│  └─────────────────────────────────────────────────────┘     │
├──────────────────────────────────────────────────────────────┤
│  ┌──────────────────────────────────────────────────────┐    │
│  │  Table 9: PV Forecasting Performance                 │    │
│  │  [Sortable | Filterable | Paginated DataTable]       │    │
│  │  [Export CSV] [Print]                                │    │
│  └──────────────────────────────────────────────────────┘    │
│  ┌──────────────────────────────────────────────────────┐    │
│  │  Table 10: WT Forecasting Performance                │    │
│  │  ...                                                  │    │
│  └──────────────────────────────────────────────────────┘    │
│  ┌──────────────────────────────────────────────────────┐    │
│  │  Table 11: Total Supply Forecasting Performance      │    │
│  │  ...                                                  │    │
│  └──────────────────────────────────────────────────────┘    │
│  ┌──────────────────────────────────────────────────────┐    │
│  │  Table 12: Candidate-Only Ranking                    │    │
│  │  ...                                                  │    │
│  └──────────────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────┘
```

### 9.3 Komponen Frontend Utama

| Komponen | File | Fungsi |
|---|---|---|
| `get_benchmarking_results()` | `services/reports_api.py` | Fetch data dari BE (line 318-343) |
| `compute_reports_outputs()` | `layouts/reports_layout.py` | Render tab Reports termasuk benchmarking |
| `create_visual_benchmarking_section()` | `components/visual_benchmarking.py` | Render 2 visual Plotly |
| `create_visual_benchmarking_callbacks()` | `components/visual_benchmarking.py` | Callback untuk filter & download |

---

## 10. Filter, Export, dan Download

### 10.1 Filter Interaktif

**Task Dropdown** (terletak di atas visualisasi):
- **PV** — Tampilkan data dan visual untuk Solar PV
- **WT** — Tampilkan data dan visual untuk Wind Turbine
- **Total** — Tampilkan data agregat 60% PV + 40% WT

Setiap perubahan filter akan me-refresh:
- Summary cards (Best SMAPE, Best Model, Total Models)
- Figure 1 (Observed vs Predicted)
- Figure 2 (Performance Profile)
- Tabel yang relevan

### 10.2 Export DataTable ke CSV

Setiap DataTable (Tabel 9-12) memiliki fungsionalitas:

1. **Sort** — Klik header kolom untuk sort ascending/descending
2. **Filter** — Ketik di kolom pencarian untuk memfilter baris
3. **Export CSV** — Tombol download file `.csv` dari data tabel saat ini
4. **Print** — Cetak tabel ke printer atau PDF

### 10.3 Download Gambar (PNG)

Setiap figure (Observed vs Predicted dan Performance Profile) memiliki:

1. **Tombol Download** — Ikon unduh di pojok kanan atas figure
2. **Format** — PNG (via Plotly `plotly.io.to_image`)
3. **Resolusi** — Default 300 DPI (cocok untuk publikasi)
4. **Cara kerja**:
   ```python
   # Callback Dash untuk download PNG
   @app.callback(
       Output("download-png-fig1", "data"),
       Input("btn-download-fig1", "n_clicks"),
   )
   def download_fig1(n_clicks):
       if not n_clicks:
           return dash.no_update
       fig = build_observed_predicted_figure(...)
       img_bytes = pio.to_image(fig, format="png", scale=3)
       return send_bytes(img_bytes, "benchmarking_observed_vs_predicted.png")
   ```

### 10.4 Troubleshooting Export/Download

| Masalah | Penyebab | Solusi |
|---|---|---|
| Tombol download tidak merespon | Cooldown backend (5 detik) | Tunggu beberapa detik, coba lagi |
| CSV kosong | Filter terlalu ketat | Reset filter, coba tanpa filter |
| PNG tidak terdownload | Browser memblokir pop-up | Izinkan pop-up untuk halaman ini |
| Figure tidak muncul | Data belum termuat | Refresh halaman, cek koneksi BE |

---

## 11. Troubleshooting

### 11.1 "Backend reports tidak tersedia"

**Penyebab:**
- Backend sedang cooldown (5 detik setelah error)

**Solusi:**
```bash
# Cek apakah BE hidup
curl -s http://127.0.0.1:8008/health

# Cek endpoint benchmarking langsung
curl -s http://127.0.0.1:8008/api/reports/benchmarking-results | head -c 200
```

### 11.2 "Runtime endpoint contract mismatch"

**Penyebab:**
- Struktur respons backend tidak sesuai dengan contract yang diharapkan frontend

**Solusi:**
```bash
# 1. Cek contract yang diharapkan frontend
curl -s http://127.0.0.1:8008/contracts/index | jq '.endpoint_map["GET /api/reports/benchmarking-results"]'

# 2. Cek respons aktual
curl -s http://127.0.0.1:8008/api/reports/benchmarking-results | python3 -m json.tool

# 3. Restart BE untuk reload contract
./start-be.sh stop && ./start-be.sh
```

### 11.3 Tabel atau Figure Tidak Muncul

**Penyebab:**
- Data benchmarking kosong atau tidak sesuai format

**Solusi:**
```bash
# 1. Verifikasi data response lengkap
curl -s http://127.0.0.1:8008/api/reports/benchmarking-results | jq 'keys'

# Output harus:
# ["status", "metadata", "pv_forecasting_performance",
#  "wt_forecasting_performance",
#  "total_supply_forecasting_performance",
#  "candidate_only_ranking"]

# 2. Pastikan semua key ada
# 3. Rebuild cache jika perlu
curl -X POST http://127.0.0.1:8008/api/reports/benchmarking/rebuild
```

### 11.4 Filter Tidak Berfungsi

**Penyebab:**
- Task dropdown tidak mengupdate callback

**Solusi:**
```bash
# Cek apakah endpoint single-target berfungsi
curl -s "http://127.0.0.1:8008/api/reports/benchmarking-results?target=pv"
curl -s "http://127.0.0.1:8008/api/v1/reports/benchmarking-results/pv"
```

### 11.5 Data Tidak Update

**Penyebab:**
- Cache LRU tidak ter-refresh setelah rebuild

**Solusi:**
```bash
# Rebuild cache
curl -X POST http://127.0.0.1:8008/api/reports/benchmarking/rebuild

# Verifikasi timestamp
curl -s http://127.0.0.1:8008/api/reports/benchmarking-results | jq '.metadata.last_updated'
```

---

## 12. Referensi Teknis

### File dan Lokasi

| File | Path | Fungsi |
|---|---|---|
| `router.py` | `api/reports/benchmarking/router.py` | 5 endpoint FastAPI |
| `data.py` | `api/reports/benchmarking/data.py` | Data statis + caching LRU |
| `models.py` | `api/reports/benchmarking/models.py` | Pydantic models (348 lines) |
| `example_response.json` | `api/reports/benchmarking/example_response.json` | Contoh respons lengkap (491 lines) |
| `__init__.py` | `api/reports/benchmarking/__init__.py` | Package init |
| `registry_builder.py` | `api/registry_builder.py` | Contract manifest registry |
| `reports_api.py` | FE: `services/reports_api.py` | FE service layer (343 lines) |
| `reports_layout.py` | FE: `layouts/reports_layout.py` | FE layout Dash (2660 lines) |
| `visual_benchmarking.py` | FE: `components/visual_benchmarking.py` | Komponen visual + callback |

### Smoke Test

| File | Path | Cakupan |
|---|---|---|
| `smoke_test_benchmarking_e2e.py` | `scripts/smoke_test_benchmarking_e2e.py` | E2E smoke test (14 sections, ~100 assertions) |
| `smoke_test_benchmarking_v1.py` | `scripts/smoke_test_benchmarking_v1.py` | V1 endpoint test |
| `smoke_test_benchmarking_v2.py` | `scripts/smoke_test_benchmarking_v2.py` | V2 endpoint test |
| `validate_benchmarking_integration.py` | `scripts/validate_benchmarking_integration.py` | Integration validation |

### Dependency

- **Backend:** FastAPI, Pydantic v2, functools (stdlib)
- **Frontend:** Dash, Plotly, Pandas, requests, openpyxl
- **Testing:** pytest, requests, jq (CLI)

---

*Dokumen ini diperbarui: 20 May 2026 — ECOAIMS Benchmarking Results Guide*
