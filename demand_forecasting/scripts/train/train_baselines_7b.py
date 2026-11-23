"""
ECOAIMS — Demand Energy Forecasting
scripts/train/train_baselines_7b.py — Tahap 7B: Baseline Model Training

Melatih dan mengevaluasi 5 model baseline (Keluarga I & II):
  [I]  Seasonal Naïve         — performance floor wajib dilampaui semua kandidat
  [II] Ridge Regression       — ML baseline linier, interpretabel
  [II] Random Forest          — ML baseline nonlinier
  [II] XGBoost                — ML baseline boosting (state-of-the-art tabular)
  [II] LightGBM               — ML baseline boosting (efisien, fallback operasional)

Protokol identik dengan supply_forecasting/:
  - Chronological split 2006–2018 / 2019–2021 / 2022–2024
  - StandardScaler fit HANYA pada train
  - Evaluasi pada TEST split (hold-out)
  - Semua metrik dihitung pada skala fisik asli (kWh/jam, inverse-transformed)
  - Artefak: predictions CSV + metrics JSON per model + leaderboard CSV

Output:
  artifacts/predictions/predictions_{model}.csv
  artifacts/metrics/metrics_{model}.json
  artifacts/demand_model_leaderboard.csv
  docs/report_7b_baseline_demand_models.md

Usage:
    python scripts/train/train_baselines_7b.py [--horizon 24h]

Version: 1.0.0
Tahap: 7B
"""

import argparse
import json
import logging
import sys
import warnings
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Path resolution
# ---------------------------------------------------------------------------
SCRIPT_DIR  = Path(__file__).resolve().parent
DEMAND_DIR  = SCRIPT_DIR.parent.parent
sys.path.insert(0, str(DEMAND_DIR))
sys.path.insert(0, str(SCRIPT_DIR.parent / "utils"))

from config import (
    CANONICAL_DATA_PATH, CANONICAL_TIMESTAMP_COL, TARGET_COL,
    ARTIFACTS_DIR, PREDICTIONS_DIR, METRICS_DIR, LEADERBOARD_PATH,
    MODELS_DIR, DOCS_DIR,
    ASHRAE_CV_RMSE_THRESHOLD, ASHRAE_NMBE_THRESHOLD, IPMVP_PLE_THRESHOLD,
    TARGET_R2_MIN, RANDOM_SEED,
    GIT_TAG_7B_PASS,
)
from metrics import compute_all_metrics
from splitter import chronological_split
from feature_builder import (
    build_features, get_feature_columns,
    fit_scaler, prepare_Xy,
)

warnings.filterwarnings("ignore")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

np.random.seed(RANDOM_SEED)

# ---------------------------------------------------------------------------
# Ensure output directories exist
# ---------------------------------------------------------------------------
for d in [PREDICTIONS_DIR, METRICS_DIR, MODELS_DIR, DOCS_DIR]:
    d.mkdir(parents=True, exist_ok=True)

SCALER_PATH = MODELS_DIR / "scaler_7b.joblib"


# ---------------------------------------------------------------------------
# Model registry
# ---------------------------------------------------------------------------

def _get_models():
    """Import dan return dict model. Graceful fallback jika library tidak ada."""
    from sklearn.linear_model import Ridge
    from sklearn.ensemble import RandomForestRegressor

    models = {
        "ridge": Ridge(alpha=1.0, random_state=RANDOM_SEED),
        "random_forest": RandomForestRegressor(
            n_estimators=200,
            max_depth=15,
            min_samples_leaf=5,
            n_jobs=-1,
            random_state=RANDOM_SEED,
        ),
    }

    try:
        from xgboost import XGBRegressor
        models["xgboost"] = XGBRegressor(
            n_estimators=500,
            learning_rate=0.05,
            max_depth=6,
            subsample=0.8,
            colsample_bytree=0.8,
            n_jobs=-1,
            random_state=RANDOM_SEED,
            verbosity=0,
        )
    except ImportError:
        log.warning("XGBoost tidak tersedia — dilewati. pip install xgboost")

    try:
        from lightgbm import LGBMRegressor
        models["lightgbm"] = LGBMRegressor(
            n_estimators=500,
            learning_rate=0.05,
            max_depth=6,
            subsample=0.8,
            colsample_bytree=0.8,
            n_jobs=-1,
            random_state=RANDOM_SEED,
            verbose=-1,
        )
    except ImportError:
        log.warning("LightGBM tidak tersedia — dilewati. pip install lightgbm")

    return models


# ---------------------------------------------------------------------------
# Seasonal Naïve baseline
# ---------------------------------------------------------------------------

def seasonal_naive_predict(
    df_train: pd.DataFrame,
    df_test: pd.DataFrame,
    seasonality: int = 168,       # 168 jam = 1 minggu
) -> np.ndarray:
    """
    Seasonal Naïve: ŷ_t = y_{t - s}
    Menggunakan lookback dari akhir train set.
    seasonality=168 (mingguan) lebih relevan dari 24 (harian) untuk demand gedung.
    """
    ts_col = CANONICAL_TIMESTAMP_COL
    all_df = pd.concat([df_train, df_test]).sort_values(ts_col).reset_index(drop=True)

    target = all_df[TARGET_COL].values
    train_end_idx = len(df_train)

    preds = []
    for i in range(train_end_idx, len(all_df)):
        lag_idx = i - seasonality
        if lag_idx >= 0:
            preds.append(target[lag_idx])
        else:
            preds.append(target[0])   # fallback jika tidak cukup history

    return np.array(preds)


# ---------------------------------------------------------------------------
# Save artifacts per model
# ---------------------------------------------------------------------------

def save_artifacts(
    model_name: str,
    df_test: pd.DataFrame,
    y_true: np.ndarray,
    y_pred: np.ndarray,
    metrics: dict,
    feature_cols: list[str] | None = None,
) -> None:
    """Simpan predictions CSV dan metrics JSON."""

    # Predictions CSV
    pred_df = pd.DataFrame({
        CANONICAL_TIMESTAMP_COL: df_test[CANONICAL_TIMESTAMP_COL].values[:len(y_pred)],
        "y_true":                y_true,
        "y_pred":                y_pred,
        "residual":              y_true - y_pred,
    })
    pred_path = PREDICTIONS_DIR / f"predictions_{model_name}.csv"
    pred_df.to_csv(pred_path, index=False)

    # Metrics JSON
    metrics_out = {
        "model":          model_name,
        "tahap":          "7B",
        "generated_at":   datetime.now().isoformat(),
        "split":          "test (2022–2024)",
        "n_samples":      len(y_true),
        "target":         TARGET_COL,
        "metrics":        metrics,
        "feature_count":  len(feature_cols) if feature_cols else None,
    }
    m_path = METRICS_DIR / f"metrics_{model_name}.json"
    with open(m_path, "w") as f:
        json.dump(metrics_out, f, indent=2)

    status = "✅ ASHRAE PASS" if metrics["ashrae_compliant"] else "⚠️  ASHRAE FAIL"
    log.info(
        f"    {model_name:<20} | "
        f"RMSE={metrics['rmse']:.2f} | "
        f"R²={metrics['r2']:.4f} | "
        f"CV-RMSE={metrics['cv_rmse']:.1f}% | "
        f"NMBE={metrics['nmbe']:.1f}% | "
        f"{status}"
    )


# ---------------------------------------------------------------------------
# Build leaderboard
# ---------------------------------------------------------------------------

def build_leaderboard(all_metrics: dict) -> pd.DataFrame:
    rows = []
    for model_name, m in all_metrics.items():
        rows.append({
            "model":           model_name,
            "tahap":           "7B",
            "rmse":            round(m["rmse"], 4),
            "mae":             round(m["mae"], 4),
            "r2":              round(m["r2"], 6),
            "smape":           round(m["smape"], 3),
            "cv_rmse":         round(m["cv_rmse"], 3),
            "nmbe":            round(m["nmbe"], 3),
            "ple":             round(m["ple"], 3),
            "ashrae_compliant": m["ashrae_compliant"],
            "status":          "CANDIDATE" if m["ashrae_compliant"] else "EVALUATED",
        })
    df = pd.DataFrame(rows).sort_values("rmse").reset_index(drop=True)
    df.insert(0, "rank", range(1, len(df) + 1))
    return df


# ---------------------------------------------------------------------------
# Generate 7B report
# ---------------------------------------------------------------------------

def generate_report_7b(leaderboard: pd.DataFrame, all_metrics: dict) -> None:
    gate_pass = leaderboard["ashrae_compliant"].any()
    gate_badge = "🟢 **PASS**" if gate_pass else "🔴 **HOLD**"
    n_pass = leaderboard["ashrae_compliant"].sum()

    lines = [
        "# Baseline Demand Model Report — ECOAIMS Tahap 7B",
        "",
        f"| Metadata | Detail |",
        f"|---|---|",
        f"| **Generated** | {datetime.now().isoformat()} |",
        f"| **Split Evaluasi** | Test: 2022–2024 (hold-out) |",
        f"| **Target** | `{TARGET_COL}` (kWh/jam) |",
        f"| **Gate 7B → 7C** | {gate_badge} |",
        f"| **Model ASHRAE Compliant** | {n_pass}/{len(leaderboard)} |",
        "",
        "---",
        "",
        "## Leaderboard",
        "",
        "| Rank | Model | RMSE | R² | CV-RMSE (%) | NMBE (%) | ASHRAE |",
        "|---|---|---|---|---|---|---|",
    ]

    for _, row in leaderboard.iterrows():
        badge = "✅" if row["ashrae_compliant"] else "⚠️"
        lines.append(
            f"| {row['rank']} | `{row['model']}` | {row['rmse']} | {row['r2']} "
            f"| {row['cv_rmse']} | {row['nmbe']} | {badge} |"
        )

    lines += [
        "",
        "---",
        "",
        "## ASHRAE Guideline 14 Thresholds",
        "",
        f"| Metrik | Threshold | Referensi |",
        f"|---|---|---|",
        f"| CV(RMSE) | ≤ {ASHRAE_CV_RMSE_THRESHOLD}% | ASHRAE G14 §4.1.2 |",
        f"| \\|NMBE\\| | ≤ {ASHRAE_NMBE_THRESHOLD}% | ASHRAE G14 §4.1.2 |",
        f"| PLE | ≤ {IPMVP_PLE_THRESHOLD}% | IPMVP Option C |",
        f"| R² | ≥ {TARGET_R2_MIN} | Target internal |",
        "",
        "---",
        "",
        "## Gate Condition: 7B → 7C",
        "",
        f"**{gate_badge}** — {'Minimal satu model baseline ASHRAE compliant. Lanjut ke Tahap 7C (Deep Learning).' if gate_pass else 'Tidak ada model baseline yang ASHRAE compliant. Periksa data dan feature engineering.'}",
        "",
        f"```bash",
        f"# Jika PASS:",
        f"git tag {GIT_TAG_7B_PASS}",
        f"python scripts/train/train_sequential_7c.py",
        f"```",
        "",
        "---",
        "",
        "*Laporan dihasilkan otomatis oleh `scripts/train/train_baselines_7b.py`*  ",
        "*ECOAIMS — Demand Energy Forecasting Tahap 7B*",
    ]

    report_path = DOCS_DIR / "report_7b_baseline_demand_models.md"
    report_path.write_text("\n".join(lines))
    log.info(f"  📄  Report: {report_path}")


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------

def main(horizon: str = "24h") -> None:
    log.info("\n" + "=" * 60)
    log.info("  ECOAIMS — Tahap 7B: Baseline Demand Model Training")
    log.info(f"  Horizon: {horizon}")
    log.info("=" * 60)

    # ------------------------------------------------------------------
    # 1. Load canonical data
    # ------------------------------------------------------------------
    log.info("\n📂 Loading demand_canonical_clean.csv...")
    if not CANONICAL_DATA_PATH.exists():
        raise FileNotFoundError(
            f"Dataset canonical tidak ditemukan: {CANONICAL_DATA_PATH}\n"
            "Jalankan run_audit_7a.py terlebih dahulu."
        )
    df_raw = pd.read_csv(CANONICAL_DATA_PATH, parse_dates=[CANONICAL_TIMESTAMP_COL])
    log.info(f"  Loaded: {len(df_raw):,} baris")

    # ------------------------------------------------------------------
    # 2. Feature engineering
    # ------------------------------------------------------------------
    log.info("\n🔧 Building features...")
    df_feat = build_features(df_raw)
    feature_cols = get_feature_columns(df_feat)
    log.info(f"  Feature count: {len(feature_cols)}")
    log.info(f"  Dropping NaN rows dari lag/rolling...")
    df_feat = df_feat.dropna(subset=feature_cols + [TARGET_COL]).reset_index(drop=True)
    log.info(f"  Baris setelah dropna: {len(df_feat):,}")

    # ------------------------------------------------------------------
    # 3. Chronological split
    # ------------------------------------------------------------------
    log.info("\n✂️  Chronological split...")
    df_train, df_val, df_test = chronological_split(df_feat)
    log.info(f"  Train: {len(df_train):,} | Val: {len(df_val):,} | Test: {len(df_test):,}")

    # ------------------------------------------------------------------
    # 4. Prepare X, y
    # ------------------------------------------------------------------
    X_train, y_train = prepare_Xy(df_train, feature_cols)
    X_val,   y_val   = prepare_Xy(df_val,   feature_cols)
    X_test,  y_test  = prepare_Xy(df_test,  feature_cols)

    y_train_arr = y_train.values
    y_val_arr   = y_val.values
    y_test_arr  = y_test.values

    # ------------------------------------------------------------------
    # 5. Fit scaler pada train ONLY
    # ------------------------------------------------------------------
    log.info("\n⚖️  Fitting StandardScaler pada train split...")
    scaler = fit_scaler(X_train.values, SCALER_PATH)
    X_train_sc = scaler.transform(X_train.values)
    X_val_sc   = scaler.transform(X_val.values)
    X_test_sc  = scaler.transform(X_test.values)
    log.info(f"  Scaler disimpan: {SCALER_PATH}")

    # ------------------------------------------------------------------
    # 6. Seasonal Naïve (tidak menggunakan scaler — pure lag)
    # ------------------------------------------------------------------
    log.info("\n📊 Training & Evaluating models...")
    log.info("─" * 60)

    all_metrics = {}

    log.info("  [I] Seasonal Naïve (s=168, weekly)...")
    # Naïve bekerja pada df sebelum dropna feature (hanya butuh target)
    df_naive_train = df_raw[
        (pd.to_datetime(df_raw[CANONICAL_TIMESTAMP_COL]) >= "2006-01-01") &
        (pd.to_datetime(df_raw[CANONICAL_TIMESTAMP_COL]) <= "2018-12-31")
    ].copy()
    df_naive_test = df_raw[
        (pd.to_datetime(df_raw[CANONICAL_TIMESTAMP_COL]) >= "2022-01-01") &
        (pd.to_datetime(df_raw[CANONICAL_TIMESTAMP_COL]) <= "2024-12-31")
    ].copy()

    naive_pred = seasonal_naive_predict(df_naive_train, df_naive_test, seasonality=168)
    naive_true = df_naive_test[TARGET_COL].values[:len(naive_pred)]

    naive_metrics = compute_all_metrics(naive_true, naive_pred)
    all_metrics["seasonal_naive"] = naive_metrics
    save_artifacts("seasonal_naive", df_naive_test, naive_true, naive_pred, naive_metrics)

    # ------------------------------------------------------------------
    # 7. ML models (Ridge, RF, XGBoost, LightGBM)
    # ------------------------------------------------------------------
    models = _get_models()

    for model_name, model in models.items():
        log.info(f"  [II] {model_name}...")

        # Ridge menggunakan scaled features; tree-based tidak wajib tapi konsisten
        if model_name == "ridge":
            model.fit(X_train_sc, y_train_arr)
            y_pred = model.predict(X_test_sc)
        else:
            model.fit(X_train.values, y_train_arr)
            y_pred = model.predict(X_test.values)

        # Clip prediksi negatif (tidak masuk akal secara fisik)
        y_pred = np.clip(y_pred, 0, None)

        metrics = compute_all_metrics(y_test_arr, y_pred)
        all_metrics[model_name] = metrics

        # Simpan model checkpoint
        import joblib
        model_path = MODELS_DIR / f"{model_name}_7b.joblib"
        joblib.dump(model, model_path)

        save_artifacts(
            model_name, df_test, y_test_arr, y_pred, metrics, feature_cols
        )

    # ------------------------------------------------------------------
    # 8. Leaderboard
    # ------------------------------------------------------------------
    log.info("\n📋 Building leaderboard...")
    leaderboard = build_leaderboard(all_metrics)
    leaderboard.to_csv(LEADERBOARD_PATH, index=False)
    log.info(f"  Leaderboard disimpan: {LEADERBOARD_PATH}")

    print("\n" + "=" * 65)
    print(f"{'RANK':<5} {'MODEL':<22} {'RMSE':>8} {'R²':>8} {'CV-RMSE%':>10} {'ASHRAE':>8}")
    print("─" * 65)
    for _, row in leaderboard.iterrows():
        badge = "✅" if row["ashrae_compliant"] else "⚠️ "
        print(
            f"{int(row['rank']):<5} {row['model']:<22} "
            f"{row['rmse']:>8.2f} {row['r2']:>8.4f} "
            f"{row['cv_rmse']:>9.1f}% {badge:>8}"
        )
    print("=" * 65)

    # ------------------------------------------------------------------
    # 9. Report & gate condition
    # ------------------------------------------------------------------
    generate_report_7b(leaderboard, all_metrics)

    n_pass = leaderboard["ashrae_compliant"].sum()
    gate_pass = n_pass > 0

    log.info("\n" + "=" * 60)
    log.info(f"  TAHAP 7B SELESAI")
    log.info(f"  Model ASHRAE compliant: {n_pass}/{len(leaderboard)}")
    log.info(f"  Gate 7B → 7C: {'🟢 PASS' if gate_pass else '🔴 HOLD'}")
    log.info("=" * 60)

    if gate_pass:
        log.info("\n  Artefak tersimpan:")
        log.info(f"    📊  {PREDICTIONS_DIR}/predictions_*.csv")
        log.info(f"    📊  {METRICS_DIR}/metrics_*.json")
        log.info(f"    📋  {LEADERBOARD_PATH}")
        log.info(f"    📄  {DOCS_DIR}/report_7b_baseline_demand_models.md")
        log.info(f"\n  🟢  Lanjutkan ke Tahap 7C:")
        log.info(f"      python scripts/train/train_sequential_7c.py")
        log.info(f"\n  Tandai milestone:")
        log.info(f"      git add demand_forecasting/artifacts/ demand_forecasting/docs/")
        log.info(f"      git commit -m 'Tahap 7B: baseline demand models complete'")
        log.info(f"      git tag {GIT_TAG_7B_PASS}")
    else:
        log.warning("\n  🔴  HOLD — Tidak ada model yang ASHRAE compliant.")
        log.warning("  Periksa feature_builder.py dan kualitas data canonical.")
        sys.exit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ECOAIMS Tahap 7B — Baseline Training")
    parser.add_argument(
        "--horizon", type=str, default="24h",
        choices=["1h", "6h", "24h", "7d"],
        help="Forecasting horizon (default: 24h)",
    )
    args = parser.parse_args()
    main(horizon=args.horizon)
