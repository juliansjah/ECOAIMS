"""
ECOAIMS — Demand Energy Forecasting
config.py — Configuration & ASHRAE Compliance Thresholds

Mengikuti pola supply_forecasting/config.py dengan adaptasi untuk karakteristik
demand: hourly granularity, multi-target, window 24–168 jam, ASHRAE G14 & IPMVP C.

Version: 1.0.0
Status: Active (Tahap 7A — Scaffold)
"""

from pathlib import Path

# ---------------------------------------------------------------------------
# 1. PATH CONFIGURATION
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
ARTIFACTS_DIR = BASE_DIR / "artifacts"
MODELS_DIR    = BASE_DIR / "artifacts" / "model_artifacts"
DOCS_DIR      = BASE_DIR / "docs"
SCRIPTS_DIR   = BASE_DIR / "scripts"
DATA_DIR      = BASE_DIR / "data"

# Sub-direktori artifacts (dibuat otomatis oleh scaffold)
PREDICTIONS_DIR  = ARTIFACTS_DIR / "predictions"
METRICS_DIR      = ARTIFACTS_DIR / "metrics"
LEADERBOARD_PATH = ARTIFACTS_DIR / "demand_model_leaderboard.csv"
MANIFEST_PATH    = ARTIFACTS_DIR / "demand_manifest.json"
AUDIT_7A_PATH    = DOCS_DIR / "report_7a_demand_readiness_audit.md"
DASHBOARD_PATH   = DOCS_DIR / "data_quality_dashboard.html"

# Data source
RAW_DATA_PATH       = DATA_DIR / "D_2006_2024.csv"
CANONICAL_DATA_PATH = DATA_DIR / "demand_canonical_clean.csv"
AUDIT_STATS_PATH    = DATA_DIR / "audit_7a_statistics.json"
GRANGER_REPORT_PATH = DATA_DIR / "feature_selection_granger_report.csv"

# ---------------------------------------------------------------------------
# 2. DATASET CONTRACT
# ---------------------------------------------------------------------------

# Kolom mentah dari D_2006_2024.csv
RAW_COLUMNS = ["YEAR", "MO", "DY", "HR", "kWh_per_jam",
               "suhu_jam", "fraksi_beban_normalisasi", "tipe_hari", "musim"]

# Kolom setelah preprocessing → canonical schema
CANONICAL_TIMESTAMP_COL = "timestamp"          # datetime64[ns], UTC+7
TARGET_COL              = "kWh_per_jam"        # variabel target utama (hourly kWh)
FEATURE_COLS_NUMERIC    = ["suhu_jam", "fraksi_beban_normalisasi"]
FEATURE_COLS_CATEGORICAL = ["tipe_hari", "musim"]

# Kontrak fisik (physical constraint bounds)
PHYSICAL_BOUNDS = {
    "kWh_per_jam": {"min": 0.0,   "max": 6000.0},   # hard physical ceiling
    "suhu_jam":    {"min": 15.0,  "max": 45.0},      # iklim tropis Indonesia
    "fraksi_beban_normalisasi": {"min": 0.0, "max": 1.0},
}

# ---------------------------------------------------------------------------
# 3. TEMPORAL CONFIGURATION
# ---------------------------------------------------------------------------

DATA_GRANULARITY    = "hourly"          # resolusi sampling asli
MODEL_GRANULARITY   = "hourly"          # granularity model (sesuai PRD)
UNIT                = "kWh/hour"
TARGET_NAME         = "demand"

# Chronological split (selaras PRD v2.0 & Kerangka Metodologis 7A)
TRAIN_START = "2006-01-01"
TRAIN_END   = "2018-12-31"   # ~60% (~87.600 baris)
VAL_START   = "2019-01-01"
VAL_END     = "2021-12-31"   # ~20% (~26.280 baris)
TEST_START  = "2022-01-01"
TEST_END    = "2024-12-31"   # ~20% (~26.280 baris)

# Forecasting horizons yang didukung (dalam jam)
FORECAST_HORIZONS = {
    "1h":  1,
    "6h":  6,
    "24h": 24,
    "7d":  168,
}

# Sequence window untuk model sekuensial (LSTM, GRU, Transformer)
# Berdasarkan inersia termal gedung: 24–168 jam (bukan 30 hari seperti supply)
WINDOW_IN_HOURS  = 168    # 7 hari lookback
WINDOW_OUT_HOURS = 24     # 24 jam forecast horizon (default)

# ---------------------------------------------------------------------------
# 4. ASHRAE GUIDELINE 14 & IPMVP OPTION C THRESHOLDS
# ---------------------------------------------------------------------------
# Referensi: ASHRAE Guideline 14-2014 (Measurement of Energy, Demand, and Water Savings)
# Referensi: IPMVP Option C — Whole Facility

ASHRAE_CV_RMSE_THRESHOLD   = 30.0   # CV(RMSE) ≤ 30%   [ASHRAE G14, §4.1.2]
ASHRAE_NMBE_THRESHOLD      = 10.0   # |NMBE| ≤ 10%     [ASHRAE G14, §4.1.2]
IPMVP_PLE_THRESHOLD        = 20.0   # PLE ≤ 20%        [IPMVP Option C]

# Target internal (lebih ketat dari ASHRAE — untuk kualitas akademik Q1)
TARGET_CV_RMSE             = 20.0   # target internal CV(RMSE)
TARGET_R2_MIN              = 0.80   # R² minimum untuk model "valid"
TARGET_SMAPE_MAX           = 15.0   # sMAPE maksimum (%)

# ---------------------------------------------------------------------------
# 5. MISSING VALUE POLICY
# ---------------------------------------------------------------------------

MAX_MISSING_RATE_TARGET    = 0.05   # ≤ 5% missing pada variabel target → strategi imputasi ringan
MAX_MISSING_RATE_BLOCK     = 0.20   # > 20% missing → HOLD, tidak lanjut ke 7B
MAX_TIMESTAMP_GAP_RATE     = 0.05   # ≤ 5% gap timestamp → acceptable
IMPUTATION_FLAG_COL_PREFIX = "is_imputed_"  # flag biner per variabel yang diimputasi

# ---------------------------------------------------------------------------
# 6. FEATURE ENGINEERING CONFIGURATION
# ---------------------------------------------------------------------------

LAG_WINDOWS_HOURS = [1, 2, 3, 6, 12, 24, 48, 168]      # lag dalam jam
ROLLING_WINDOWS_HOURS = [3, 24, 168, 720]                 # rolling stats (3j, 1h, 7h, 30h)
CYCLIC_FEATURES = ["hour_of_day", "day_of_week", "month", "week_of_year"]

# ---------------------------------------------------------------------------
# 7. MODEL CATALOG (12 model, 4 keluarga — selaras PRD v2.0)
# ---------------------------------------------------------------------------

MODEL_FAMILIES = {
    "I_statistical": {
        "models": ["naive", "seasonal_naive", "ets", "sarimax"],
        "tahap": "7B",
        "role": "performance_floor_and_statistical_baseline",
    },
    "II_ml_tabular": {
        "models": ["ridge", "random_forest", "xgboost"],
        "tahap": "7B",
        "role": "ml_baseline_interpretable_fallback",
    },
    "III_deep_learning": {
        "models": ["lstm", "cnn1d", "transformer"],
        "tahap": "7C",
        "role": "sequential_candidate_thermal_inertia",
    },
    "IV_advanced": {
        "models": ["tft", "hybrid_cnn_lstm", "pinn", "transfer_maml"],
        "tahap": "7D_7E",
        "role": "high_complexity_uncertainty_adaptation",
    },
}

PRODUCTION_ENSEMBLE_NAME = "DemandEnsembleWeightedAverage"

# ---------------------------------------------------------------------------
# 8. PROMOTION GATE
# ---------------------------------------------------------------------------

PROMOTION_GATE_ENABLED = True

PROMOTION_GATE_CRITERIA = {
    "cv_rmse_max":      ASHRAE_CV_RMSE_THRESHOLD,
    "nmbe_abs_max":     ASHRAE_NMBE_THRESHOLD,
    "ple_max":          IPMVP_PLE_THRESHOLD,
    "r2_min":           TARGET_R2_MIN,
    "no_leakage":       True,
    "artifacts_complete": True,
}

# ---------------------------------------------------------------------------
# 9. API CONFIGURATION
# ---------------------------------------------------------------------------

DEMAND_API_PREFIX = "/api/v1/forecast/demand"

ENDPOINTS = {
    "predictions":  f"{DEMAND_API_PREFIX}/predictions/comparison/test",
    "leaderboard":  f"{DEMAND_API_PREFIX}/leaderboard",
    "manifest":     f"{DEMAND_API_PREFIX}/manifest",
    "audit_7a":     f"{DEMAND_API_PREFIX}/audit/7a",
    "config":       f"{DEMAND_API_PREFIX}/config",
}

# ---------------------------------------------------------------------------
# 10. LOGGING & REPRODUCIBILITY
# ---------------------------------------------------------------------------

RANDOM_SEED     = 42
LOG_LEVEL       = "INFO"
ARTIFACT_VERSION = "1.0.0"

# Git tagging convention (digunakan pada gate condition)
GIT_TAG_7A_PASS = "demand-7a-audit-passed"
GIT_TAG_7B_PASS = "demand-7b-baseline-complete"
GIT_TAG_PROD    = "demand-forecasting-v1.0-stable"
