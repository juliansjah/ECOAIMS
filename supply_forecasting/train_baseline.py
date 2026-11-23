"""
Training Baseline Ringan untuk Forecasting Supply
===================================================
Menjalankan training dua model sederhana (Ridge Regression & Random Forest)
untuk target PV dan WT (physical estimate).

Input:
    artifacts/supply/canonical_supply_daily.csv

Output artifacts:
    - baseline_model_leaderboard.csv
    - test_predictions_baseline.csv
    - model_artifacts/ridge_pv.joblib
    - model_artifacts/ridge_wt.joblib
    - model_artifacts/random_forest_pv.joblib
    - model_artifacts/random_forest_wt.joblib
    - baseline_training_manifest.json

Catatan:
    Target saat ini masih physical estimate (bukan actual production).
    Semua output model adalah estimated/physical-target forecast.

Fitur yang digunakan:
    1. ghi_daily, ghi_mean, ghi_max
    2. temperature_mean, temperature_max, temperature_min
    3. humidity_mean
    4. wind_speed_mean, wind_speed_max
    5. day_of_year_sin, day_of_year_cos
    6. month_sin, month_cos
    7. rolling weather features: ghi_daily_*, wind_speed_mean_*,
       temperature_mean_*, humidity_mean_*
    8. wind_speed_hub_mean_cubed

Split kronologis:
    Train      : 2006-01-01 – 2018-12-31
    Validation : 2019-01-01 – 2021-12-31
    Test       : 2022-01-01 – 2024-12-31
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from supply_forecasting.config import DEFAULT_CONFIG
from supply_forecasting.metrics import make_metrics_row

# ── Logger ────────────────────────────────────────────────────────────
logger = logging.getLogger(__name__)

# ── Konstanta ─────────────────────────────────────────────────────────
ARTIFACT_DIR = DEFAULT_CONFIG.output_path  # artifacts/supply/
MODEL_DIR = ARTIFACT_DIR / "model_artifacts"
CANONICAL_CSV = ARTIFACT_DIR / "canonical_supply_daily.csv"

TARGET_PV = "pv_physical_kWh_day"
TARGET_WT = "wt_physical_kWh_day"
TARGET_TOTAL = "total_physical_supply_kWh_day"

# Kolom target fisik — dilarang sebagai fitur
PHYSICAL_TARGET_COLS = {
    TARGET_PV,
    TARGET_WT,
    TARGET_TOTAL,
}

# Kolom yang sama, didefinisikan ulang sebagai FORBIDDEN_FEATURE_COLS
# untuk kejelasan ekspor publik.
FORBIDDEN_FEATURE_COLS = PHYSICAL_TARGET_COLS

# Kolom redundant/non-feature
NON_FEATURE_COLS = {
    "date",
    "ghi_daily_Wh_m2",
    "ghi_daily_kWh_m2",
    "day_of_year",
    "month",
    "wind_speed_min",
    "wind_speed_hub_mean_cubed",
}

# Rolling dari target fisik — data leakage
PHYSICAL_ROLLING_COLS = {
    "pv_physical_kWh_day_rolling_3d",
    "pv_physical_kWh_day_rolling_7d",
    "pv_physical_kWh_day_rolling_30d",
    "wt_physical_kWh_day_rolling_3d",
    "wt_physical_kWh_day_rolling_7d",
    "wt_physical_kWh_day_rolling_30d",
    "total_physical_supply_kWh_day_rolling_3d",
    "total_physical_supply_kWh_day_rolling_7d",
    "total_physical_supply_kWh_day_rolling_30d",
}

# Kolom rolling dari wind_speed_hub_mean_cubed — juga data leakage derivatif
OTHER_PHYSICAL_ROLLING_COLS: set[str] = set()

# Boundary split
TRAIN_START = pd.Timestamp("2006-01-01")
TRAIN_END = pd.Timestamp("2018-12-31")
VAL_START = pd.Timestamp("2019-01-01")
VAL_END = pd.Timestamp("2021-12-31")
TEST_START = pd.Timestamp("2022-01-01")
TEST_END = pd.Timestamp("2024-12-31")


# ═══════════════════════════════════════════════════════════════════════
# 1. Load Data
# ═══════════════════════════════════════════════════════════════════════
def load_canonical_data(path: Path = CANONICAL_CSV) -> pd.DataFrame:
    """Load canonical CSV dan pastikan kolom date terbaca sebagai datetime.

    Parameters
    ----------
    path : Path
        Path ke canonical_supply_daily.csv.

    Returns
    -------
    pd.DataFrame
        DataFrame dengan date sebagai datetime, terurut ascending.

    Raises
    ------
    FileNotFoundError
        Jika file tidak ditemukan.
    ValueError
        Jika kolom wajib tidak terpenuhi.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Canonical CSV not found: {path}")

    df = pd.read_csv(path)
    logger.info("Loaded %d rows from %s", len(df), path)

    # Konversi date
    if "date" not in df.columns:
        raise ValueError("Kolom 'date' tidak ditemukan di canonical CSV")
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    na_dates = df["date"].isna().sum()
    if na_dates > 0:
        logger.warning("%d baris memiliki date yang tidak valid, akan di-drop", na_dates)
        df = df.dropna(subset=["date"])

    # Pastikan target ada
    for col in [TARGET_PV, TARGET_WT]:
        if col not in df.columns:
            raise ValueError(f"Kolom target '{col}' tidak ditemukan di canonical CSV")

    df = df.sort_values("date").reset_index(drop=True)
    return df


# ═══════════════════════════════════════════════════════════════════════
# 2. Feature Selection (dengan leakage guard)
# ═══════════════════════════════════════════════════════════════════════
def validate_no_feature_leakage(feature_cols: list[str]) -> None:
    """Validasi bahwa tidak ada forbidden feature yang bocor ke feature_cols.

    Parameters
    ----------
    feature_cols : list[str]
        Daftar kolom fitur yang akan digunakan untuk training.

    Raises
    ------
    ValueError
        Jika ditemukan kolom forbidden (target fisik) dalam feature_cols.
    """
    leaked = FORBIDDEN_FEATURE_COLS.intersection(feature_cols)
    if leaked:
        raise ValueError(
            f"Feature leakage detected! Forbidden columns found in features: "
            f"{sorted(leaked)}. Columns {sorted(FORBIDDEN_FEATURE_COLS)} "
            f"must NOT appear in feature_cols."
        )


def select_features(df: pd.DataFrame) -> list[str]:
    """Pilih fitur numerik aman untuk training (tanpa leakage).

    Menyaring kolom numerik yang:
    - Tidak mengandung informasi target fisik (FORBIDDEN_FEATURE_COLS)
    - Tidak termasuk NON_FEATURE_COLS
    - Tidak termasuk PHYSICAL_ROLLING_COLS

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame canonical.

    Returns
    -------
    list[str]
        Daftar nama kolom fitur.
    """
    forbidden = (
        FORBIDDEN_FEATURE_COLS
        | NON_FEATURE_COLS
        | PHYSICAL_ROLLING_COLS
        | OTHER_PHYSICAL_ROLLING_COLS
    )

    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    feature_cols = [c for c in numeric_cols if c not in forbidden]

    logger.info(
        "Feature selection: %d features selected from %d numeric columns",
        len(feature_cols), len(numeric_cols),
    )
    return feature_cols


# ═══════════════════════════════════════════════════════════════════════
# 3. Split kronologis
# ═══════════════════════════════════════════════════════════════════════
def split_chronologically(
    df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Split data berdasarkan tanggal (inklusif).

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame dengan kolom date (datetime), sudah terurut.

    Returns
    -------
    tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]
        train_df, val_df, test_df
    """
    train_df = df[(df["date"] >= TRAIN_START) & (df["date"] <= TRAIN_END)].copy()
    val_df = df[(df["date"] >= VAL_START) & (df["date"] <= VAL_END)].copy()
    test_df = df[(df["date"] >= TEST_START) & (df["date"] <= TEST_END)].copy()

    for name, subset in [("Train", train_df), ("Validation", val_df), ("Test", test_df)]:
        if subset.empty:
            raise ValueError(f"Split '{name}' menghasilkan DataFrame kosong")

    logger.info(
        "Split: train=%d, val=%d, test=%d",
        len(train_df), len(val_df), len(test_df),
    )
    return train_df, val_df, test_df


# ═══════════════════════════════════════════════════════════════════════
# 4. Train model helper
# ═══════════════════════════════════════════════════════════════════════
def train_ridge(
    X_train: np.ndarray,
    y_train: np.ndarray,
    alpha: float = 1.0,
) -> tuple[Any, Any]:
    """Latih Ridge Regression dengan StandardScaler.

    Parameters
    ----------
    X_train : np.ndarray
        Fitur training.
    y_train : np.ndarray
        Target training.
    alpha : float, optional
        Regularization strength, default 1.0.

    Returns
    -------
    tuple[scaler, model]
        scaler (StandardScaler), ridge model (Ridge).
    """
    from sklearn.linear_model import Ridge
    from sklearn.preprocessing import StandardScaler

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_train)

    model = Ridge(alpha=alpha, random_state=42)
    model.fit(X_scaled, y_train)

    logger.info("Ridge trained (alpha=%.2f)", alpha)
    return scaler, model


def train_random_forest(
    X_train: np.ndarray,
    y_train: np.ndarray,
    n_estimators: int = 100,
    max_depth: int = 10,
    min_samples_leaf: int = 3,
    random_state: int = 42,
) -> Any:
    """Latih Random Forest regressor kecil.

    Parameters
    ----------
    X_train : np.ndarray
        Fitur training.
    y_train : np.ndarray
        Target training.
    n_estimators : int, optional
        Jumlah trees, maksimal 100.
    max_depth : int, optional
        Kedalaman maksimal, maksimal 10.
    min_samples_leaf : int, optional
        Minimal sampel per leaf, minimal 3.
    random_state : int, optional
        Seed untuk reproducibility.

    Returns
    -------
    RandomForestRegressor
        Model terlatih.
    """
    from sklearn.ensemble import RandomForestRegressor

    model = RandomForestRegressor(
        n_estimators=min(n_estimators, 100),
        max_depth=min(max_depth, 10),
        min_samples_leaf=max(min_samples_leaf, 3),
        random_state=random_state,
        n_jobs=-1,
    )
    model.fit(X_train, y_train)

    logger.info(
        "Random Forest trained (n_est=%d, depth=%d, min_leaf=%d)",
        model.n_estimators, model.max_depth, model.min_samples_leaf,
    )
    return model


# ═══════════════════════════════════════════════════════════════════════
# 5. Predict helper
# ═══════════════════════════════════════════════════════════════════════
def predict_ridge(scaler: Any, model: Any, X: np.ndarray) -> np.ndarray:
    """Prediksi dengan Ridge + StandardScaler."""
    X_scaled = scaler.transform(X)
    return model.predict(X_scaled)


def predict_rf(model: Any, X: np.ndarray) -> np.ndarray:
    """Prediksi dengan Random Forest."""
    return model.predict(X)


# ═══════════════════════════════════════════════════════════════════════
# 6. Build manifest
# ═══════════════════════════════════════════════════════════════════════
def build_manifest(
    *,
    feature_cols: list[str],
    train_rows: int,
    val_rows: int,
    test_rows: int,
    ridge_pv_params: dict[str, Any],
    ridge_wt_params: dict[str, Any],
    rf_pv_params: dict[str, Any],
    rf_wt_params: dict[str, Any],
    leaderboard_path: str,
    test_pred_path: str,
    elapsed: float,
    ridge_pv_path: str,
    ridge_wt_path: str,
    rf_pv_path: str,
    rf_wt_path: str,
) -> dict[str, Any]:
    """Bangun dictionary manifest training.

    Parameters
    ----------
    feature_cols : list[str]
        Daftar fitur yang digunakan.
    train_rows, val_rows, test_rows : int
        Ukuran setiap split.
    ridge_pv_params, ridge_wt_params : dict
        Parameter Ridge + scaler info.
    rf_pv_params, rf_wt_params : dict
        Parameter RF.
    leaderboard_path, test_pred_path : str
        Path output.
    elapsed : float
        Waktu eksekusi (detik).
    ridge_pv_path, ridge_wt_path, rf_pv_path, rf_wt_path : str
        Path model artifacts.
    """
    manifest: dict[str, Any] = {
        "metadata": {
            "model_family": "baseline",
            "target_type": "physical_estimate",
            "leakage_guard": "passed",
            "target_note": (
                "Semua output model adalah estimated/physical-target forecast, "
                "BUKAN actual production forecast. Target saat ini masih "
                "pv_physical_kWh_day dan wt_physical_kWh_day."
            ),
            "source_data": str(CANONICAL_CSV),
            "training_timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "execution_time_seconds": round(elapsed, 2),
        },
        "splits": {
            "train": {
                "start": str(TRAIN_START.date()),
                "end": str(TRAIN_END.date()),
                "rows": train_rows,
            },
            "validation": {
                "start": str(VAL_START.date()),
                "end": str(VAL_END.date()),
                "rows": val_rows,
            },
            "test": {
                "start": str(TEST_START.date()),
                "end": str(TEST_END.date()),
                "rows": test_rows,
            },
        },
        "features": {
            "count": len(feature_cols),
            "columns": sorted(feature_cols),
        },
        "models": {
            "Ridge_PV": {
                "artifact_path": ridge_pv_path,
                "params": ridge_pv_params,
            },
            "Ridge_WT": {
                "artifact_path": ridge_wt_path,
                "params": ridge_wt_params,
            },
            "RandomForest_PV": {
                "artifact_path": rf_pv_path,
                "params": rf_pv_params,
            },
            "RandomForest_WT": {
                "artifact_path": rf_wt_path,
                "params": rf_wt_params,
            },
        },
        "outputs": {
            "leaderboard": leaderboard_path,
            "test_predictions": test_pred_path,
        },
    }
    return manifest


# ═══════════════════════════════════════════════════════════════════════
# 7. Main training pipeline
# ═══════════════════════════════════════════════════════════════════════
def run_baseline_training(
    csv_path: Path = CANONICAL_CSV,
    output_dir: Path = ARTIFACT_DIR,
    model_dir: Path = MODEL_DIR,
    ridge_alpha: float = 1.0,
    rf_n_estimators: int = 100,
    rf_max_depth: int = 10,
    rf_min_samples_leaf: int = 3,
) -> dict[str, Any]:
    """Jalankan pipeline training baseline lengkap.

    Parameters
    ----------
    csv_path : Path, optional
        Path canonical CSV.
    output_dir : Path, optional
        Direktori output artifact.
    model_dir : Path, optional
        Direktori model artifacts.
    ridge_alpha : float, optional
        Regularization strength Ridge.
    rf_n_estimators : int, optional
        Jumlah trees Random Forest.
    rf_max_depth : int, optional
        Kedalaman maksimal RF.
    rf_min_samples_leaf : int, optional
        Minimal sampel per leaf RF.

    Returns
    -------
    dict[str, Any]
        Dictionary berisi paths semua artifact dan ringkasan.
    """
    # Normalize paths (accept str or Path)
    csv_path = Path(csv_path) if not isinstance(csv_path, Path) else csv_path
    output_dir = Path(output_dir) if not isinstance(output_dir, Path) else output_dir
    model_dir = Path(model_dir) if not isinstance(model_dir, Path) else model_dir

    t0 = time.time()

    # ── 1. Load ──────────────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info("  BASELINE TRAINING — SUPPLY FORECASTING")
    logger.info("=" * 60)
    df = load_canonical_data(csv_path)
    logger.info("Data range: %s — %s", df["date"].min().date(), df["date"].max().date())

    # ── 2. Feature selection ─────────────────────────────────────────
    feature_cols = select_features(df)
    validate_no_feature_leakage(feature_cols)
    logger.info("Feature columns (%d): %s", len(feature_cols), feature_cols)

    # ── 3. Split ─────────────────────────────────────────────────────
    train_df, val_df, test_df = split_chronologically(df)
    logger.info("Train: %d, Val: %d, Test: %d", len(train_df), len(val_df), len(test_df))

    # ── 4. Prepare arrays ────────────────────────────────────────────
    X_train = train_df[feature_cols].values.astype(np.float64)
    X_val = val_df[feature_cols].values.astype(np.float64)
    X_test = test_df[feature_cols].values.astype(np.float64)

    # ── 5. Buat directory output ────────────────────────────────────
    output_dir.mkdir(parents=True, exist_ok=True)
    model_dir.mkdir(parents=True, exist_ok=True)

    # ── 6. Training loop: untuk setiap target ───────────────────────
    targets = {
        "PV": (TARGET_PV, "pv"),
        "WT": (TARGET_WT, "wt"),
    }

    all_leaderboard_rows: list[dict[str, Any]] = []
    test_predictions = test_df[["date"]].copy()
    test_predictions[TARGET_PV] = test_df[TARGET_PV].values
    test_predictions[TARGET_WT] = test_df[TARGET_WT].values
    test_predictions[TARGET_TOTAL] = test_df[TARGET_TOTAL].values

    artifact_paths: dict[str, str] = {}

    for target_label, (target_col, prefix) in targets.items():
        logger.info("-" * 60)
        logger.info("  Training for target: %s (%s)", target_label, target_col)

        y_train = train_df[target_col].values.astype(np.float64)
        y_val = val_df[target_col].values.astype(np.float64)
        y_test = test_df[target_col].values.astype(np.float64)

        # ── Ridge ────────────────────────────────────────────────────
        logger.info("  >> Ridge Regression")
        ridge_scaler, ridge_model = train_ridge(X_train, y_train, alpha=ridge_alpha)
        ridge_val_pred = predict_ridge(ridge_scaler, ridge_model, X_val)
        ridge_test_pred = predict_ridge(ridge_scaler, ridge_model, X_test)

        # Simpan Ridge ke leaderboard
        ridge_val_row = make_metrics_row(
            model_name="Ridge",
            target_name=target_col,
            y_true=y_val,
            y_pred=ridge_val_pred,
            extra={"dataset": "validation", "target_label": target_label},
        )
        ridge_test_row = make_metrics_row(
            model_name="Ridge",
            target_name=target_col,
            y_true=y_test,
            y_pred=ridge_test_pred,
            extra={"dataset": "test", "target_label": target_label},
        )
        all_leaderboard_rows.extend([ridge_val_row, ridge_test_row])

        # Simpan Ridge test predictions
        test_predictions[f"ridge_{prefix}_pred"] = ridge_test_pred

        # Simpan artifact Ridge + scaler
        ridge_path = model_dir / f"ridge_{prefix}.joblib"
        _save_ridge_artifact(ridge_scaler, ridge_model, ridge_path)
        artifact_paths[f"ridge_{prefix}"] = str(ridge_path)

        # ── Random Forest ────────────────────────────────────────────
        logger.info("  >> Random Forest")
        rf_model = train_random_forest(
            X_train, y_train,
            n_estimators=rf_n_estimators,
            max_depth=rf_max_depth,
            min_samples_leaf=rf_min_samples_leaf,
        )
        rf_val_pred = predict_rf(rf_model, X_val)
        rf_test_pred = predict_rf(rf_model, X_test)

        rf_val_row = make_metrics_row(
            model_name="RandomForest",
            target_name=target_col,
            y_true=y_val,
            y_pred=rf_val_pred,
            extra={"dataset": "validation", "target_label": target_label},
        )
        rf_test_row = make_metrics_row(
            model_name="RandomForest",
            target_name=target_col,
            y_true=y_test,
            y_pred=rf_test_pred,
            extra={"dataset": "test", "target_label": target_label},
        )
        all_leaderboard_rows.extend([rf_val_row, rf_test_row])

        test_predictions[f"random_forest_{prefix}_pred"] = rf_test_pred

        rf_path = model_dir / f"random_forest_{prefix}.joblib"
        _save_rf_artifact(rf_model, rf_path)
        artifact_paths[f"random_forest_{prefix}"] = str(rf_path)

    # ── 7. Hitung total prediksi ─────────────────────────────────────
    for model_prefix in ["ridge", "random_forest"]:
        pv_col = f"{model_prefix}_pv_pred"
        wt_col = f"{model_prefix}_wt_pred"
        total_col = f"{model_prefix}_total_pred"
        if pv_col in test_predictions.columns and wt_col in test_predictions.columns:
            test_predictions[total_col] = (
                test_predictions[pv_col].values + test_predictions[wt_col].values
            )

    # ── 8. Leaderboard ───────────────────────────────────────────────
    leaderboard_df = pd.DataFrame(all_leaderboard_rows)
    leaderboard_path = output_dir / "baseline_model_leaderboard.csv"
    leaderboard_df.to_csv(leaderboard_path, index=False)
    logger.info("Leaderboard saved: %s (%d rows)", leaderboard_path, len(leaderboard_df))

    # ── 9. Test predictions ──────────────────────────────────────────
    test_pred_path = output_dir / "test_predictions_baseline.csv"
    test_predictions.to_csv(test_pred_path, index=False)
    logger.info("Test predictions saved: %s", test_pred_path)

    # ── 10. Build & save manifest ────────────────────────────────────
    manifest = build_manifest(
        feature_cols=feature_cols,
        train_rows=len(train_df),
        val_rows=len(val_df),
        test_rows=len(test_df),
        ridge_pv_params={"alpha": ridge_alpha, "scaler": "StandardScaler"},
        ridge_wt_params={"alpha": ridge_alpha, "scaler": "StandardScaler"},
        rf_pv_params={
            "n_estimators": min(rf_n_estimators, 100),
            "max_depth": min(rf_max_depth, 10),
            "min_samples_leaf": max(rf_min_samples_leaf, 3),
        },
        rf_wt_params={
            "n_estimators": min(rf_n_estimators, 100),
            "max_depth": min(rf_max_depth, 10),
            "min_samples_leaf": max(rf_min_samples_leaf, 3),
        },
        leaderboard_path=str(leaderboard_path),
        test_pred_path=str(test_pred_path),
        elapsed=time.time() - t0,
        ridge_pv_path=artifact_paths.get("ridge_pv", ""),
        ridge_wt_path=artifact_paths.get("ridge_wt", ""),
        rf_pv_path=artifact_paths.get("random_forest_pv", ""),
        rf_wt_path=artifact_paths.get("random_forest_wt", ""),
    )
    manifest_path = output_dir / "baseline_training_manifest.json"
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)
    logger.info("Manifest saved: %s", manifest_path)

    t_elapsed = time.time() - t0
    logger.info("=" * 60)
    logger.info("  BASELINE TRAINING COMPLETE — %.2f seconds", t_elapsed)
    logger.info("=" * 60)

    return {
        "leaderboard_path": str(leaderboard_path),
        "test_predictions_path": str(test_pred_path),
        "manifest_path": str(manifest_path),
        "ridge_pv_path": artifact_paths.get("ridge_pv", ""),
        "ridge_wt_path": artifact_paths.get("ridge_wt", ""),
        "rf_pv_path": artifact_paths.get("random_forest_pv", ""),
        "rf_wt_path": artifact_paths.get("random_forest_wt", ""),
        "train_rows": len(train_df),
        "val_rows": len(val_df),
        "test_rows": len(test_df),
        "execution_time_seconds": round(t_elapsed, 2),
    }


# ═══════════════════════════════════════════════════════════════════════
# Save helpers
# ═══════════════════════════════════════════════════════════════════════
def _save_ridge_artifact(scaler: Any, model: Any, path: Path) -> None:
    """Simpan Ridge scaler + model ke file joblib."""
    import joblib

    joblib.dump({"scaler": scaler, "model": model}, path)
    logger.info("Ridge artifact saved: %s", path)


def _save_rf_artifact(model: Any, path: Path) -> None:
    """Simpan Random Forest model ke file joblib."""
    import joblib

    joblib.dump({"model": model}, path)
    logger.info("Random Forest artifact saved: %s", path)


# ═══════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════
def main() -> None:
    """CLI entry point — python -m supply_forecasting.train_baseline."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    summary = run_baseline_training()

    print()
    print("=" * 60)
    print("  BASELINE TRAINING — SUMMARY")
    print("=" * 60)
    print(f"  Leaderboard:       {summary['leaderboard_path']}")
    print(f"  Test Predictions:  {summary['test_predictions_path']}")
    print(f"  Manifest:          {summary['manifest_path']}")
    print(f"  Ridge PV:          {summary['ridge_pv_path']}")
    print(f"  Ridge WT:          {summary['ridge_wt_path']}")
    print(f"  RF PV:             {summary['rf_pv_path']}")
    print(f"  RF WT:             {summary['rf_wt_path']}")
    print(f"  Train rows:        {summary['train_rows']}")
    print(f"  Val rows:          {summary['val_rows']}")
    print(f"  Test rows:         {summary['test_rows']}")
    print(f"  Execution time:    {summary['execution_time_seconds']}s")
    print("=" * 60)


if __name__ == "__main__":
    main()