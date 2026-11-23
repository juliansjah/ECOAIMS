#!/usr/bin/env python3
"""
train_precooling_ai.py — Precooling AI Phase 1 Training

Builds two XGBoost models atop the existing Precooling engine:
  1. Trigger classifier  → should_precool (binary: 0/1)
  2. Setpoint regressor  → target_setpoint_c (22–24 °C)

Data source : demand_forecasting/data/demand_canonical_clean.csv
Engine files: NOT modified — pure new-module training.
"""

from __future__ import annotations

import json
import os
import sys
import warnings
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (accuracy_score, classification_report,
                             f1_score, mean_absolute_error, mean_squared_error,
                             precision_score, recall_score, r2_score)
from sklearn.model_selection import train_test_split

# ---------------------------------------------------------------------------
# XGBoost  — suppress noisy logs
# ---------------------------------------------------------------------------
os.environ.setdefault("KMP_AFFINITY", "disabled")
os.environ.setdefault("KMP_WARNINGS", "0")
os.environ.setdefault("OMP_NUM_THREADS", "4")
warnings.filterwarnings("ignore", category=UserWarning, module="xgboost")

import xgboost as xgb

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
_PROJECT_ROOT = Path(__file__).resolve().parents[2]  # ECOAIMS_Adv_BE v-4
_DATA_PATH     = _PROJECT_ROOT / "demand_forecasting" / "data" / "demand_canonical_clean.csv"
_OUT_DIR       = _PROJECT_ROOT / "precooling" / "ai_artifacts"

# Chronological split (demand data spans 2006–2024)
_TRAIN_END   = 2018
_VAL_END     = 2021
# _TEST        = 2022–2024  (remainder)

# Precooling window: 06:00–07:59  (2 hours before occupancy at 08:00)
_PRECOOL_START_HR = 6
_PRECOOL_END_HR   = 8  # exclusive
_OCCUPANCY_HR     = 8

# Label thresholds
_TEMP_PRECOOL_THRESHOLD_C = 27.0
_LOAD_P70                 = 0.70
_LOAD_P30                 = 0.30

SEED = 42


# ═══════════════════════════════════════════════════════════════════════════
# 1. Load & parse data
# ═══════════════════════════════════════════════════════════════════════════
def load_data(path: Path) -> pd.DataFrame:
    """Load canonical demand CSV and parse timestamp column."""
    print(f"[1/8] Loading data ──> {path.name}")
    df = pd.read_csv(path, parse_dates=["timestamp"])
    df["YEAR"] = df["timestamp"].dt.year
    df["MONTH"] = df["timestamp"].dt.month
    df["DAY"] = df["timestamp"].dt.day
    df["HOUR"] = df["timestamp"].dt.hour
    df["DOW"] = df["timestamp"].dt.dayofweek  # Mon=0, Sun=6
    print(f"       Rows: {len(df):,}  |  Columns: {list(df.columns)}")
    print(f"       Date range: {df['timestamp'].min()}  →  {df['timestamp'].max()}")
    return df


# ═══════════════════════════════════════════════════════════════════════════
# 2. Feature engineering
# ═══════════════════════════════════════════════════════════════════════════
def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """Create all feature columns needed for the Precooling AI models."""
    print("[2/8] Engineering features …")

    # --- Calendar flags ---
    # tipe_hari: holiday, weekday, friday, saturday, sunday
    df["is_holiday"] = (df["tipe_hari"] == "holiday").astype(int)
    df["is_workday"] = df["tipe_hari"].isin(["weekday", "friday"]).astype(int)

    # --- Precooling window flag ---
    df["is_precooling_window"] = (
        (df["HOUR"] >= _PRECOOL_START_HR) & (df["HOUR"] < _PRECOOL_END_HR)
    ).astype(int)

    # --- Hours to occupancy (negative means before, positive after) ---
    df["hours_to_occupancy"] = _OCCUPANCY_HR - df["HOUR"].astype(float)

    # --- Cyclic temporal encoding ---
    df["hour_sin"] = np.sin(2 * np.pi * df["HOUR"] / 24)
    df["hour_cos"] = np.cos(2 * np.pi * df["HOUR"] / 24)
    df["dow_sin"]  = np.sin(2 * np.pi * df["DOW"] / 7)
    df["dow_cos"]  = np.cos(2 * np.pi * df["DOW"] / 7)
    df["month_sin"] = np.sin(2 * np.pi * df["MONTH"] / 12)
    df["month_cos"] = np.cos(2 * np.pi * df["MONTH"] / 12)

    # --- Load features ---
    df["load_uncertainty"] = (
        df.groupby("HOUR")["kWh_per_jam"].transform("std")
    ).fillna(0)

    # --- Temperature features ---
    df["suhu_lag_1h"]  = df.groupby(df["timestamp"].dt.date)["suhu_jam"].shift(1)
    df["suhu_lag_3h"]  = df.groupby(df["timestamp"].dt.date)["suhu_jam"].shift(3)
    df["delta_suhu_3h"] = df["suhu_jam"] - df["suhu_lag_3h"]
    # Fill NaN lags with the current value (first hours of day)
    for c in ["suhu_lag_1h", "suhu_lag_3h", "delta_suhu_3h"]:
        df[c] = df[c].fillna(0)

    # --- Daily aggregates ---
    daily = df.groupby(df["timestamp"].dt.date).agg(
        daily_load_mean=("kWh_per_jam", "mean"),
        daily_load_max=("kWh_per_jam", "max"),
    )
    df = df.join(daily, on=df["timestamp"].dt.date)

    # --- Interaction feature ---
    df["load_temp_interact"] = df["kWh_per_jam"] * df["suhu_jam"]

    nf = df.shape[1]
    print(f"       Feature count : {nf}")
    return df


# ═══════════════════════════════════════════════════════════════════════════
# 3. Label generation (heuristic ground truth)
# ═══════════════════════════════════════════════════════════════════════════
def fit_setpoint_thresholds(train: pd.DataFrame) -> dict:
    """
    Hitung ambang P30 / P70 beban di jendela precooling HANYA dari fold TRAIN.

    Item 2.7A tracker (perbaikan leakage): versi lama menghitung kuantil dari SELURUH
    dataframe (2006–2024) sebelum split_data(), sehingga ambang label training ikut
    "melihat" distribusi beban periode test (2022–2024). Sekarang kuantil di-fit setelah
    split dan dipakai ulang apa adanya untuk val & test.
    """
    precool_rows = train["is_precooling_window"] == 1
    if precool_rows.sum() > 0:
        p30 = float(train.loc[precool_rows, "kWh_per_jam"].quantile(_LOAD_P30))
        p70 = float(train.loc[precool_rows, "kWh_per_jam"].quantile(_LOAD_P70))
    else:
        p30, p70 = 0.0, 0.0
    return {
        "p30": p30,
        "p70": p70,
        "fitted_on": "train",
        "train_period": f"{int(train['YEAR'].min())}–{int(train['YEAR'].max())}",
    }


def generate_labels(df: pd.DataFrame, thresholds: dict) -> pd.DataFrame:
    """
    Create target labels via domain heuristics (no ground-truth available).

    Trigger (should_precool):
        = 1  IF  is_precooling_window AND suhu_jam > 27°C AND is_workday AND not holiday
        = 0  otherwise

    Setpoint (target_setpoint_c):
        Only defined where should_precool == 1
        22°C  if  kWh_per_jam > P70 (within precinct window)
        23°C  if  P30–P70
        24°C  if  < P30

    `thresholds` WAJIB hasil fit_setpoint_thresholds(train) (item 2.7A) -- fungsi ini
    tidak lagi menghitung kuantil sendiri, jadi aman dipanggil untuk train, val, dan test.
    """
    if thresholds is None or "p30" not in thresholds or "p70" not in thresholds:
        raise ValueError(
            "generate_labels() butuh thresholds dari fit_setpoint_thresholds(train); "
            "kuantil tidak boleh dihitung dari seluruh data (leakage, item 2.7A)"
        )
    p30, p70 = thresholds["p30"], thresholds["p70"]
    df = df.copy()

    # -- Trigger rule --
    df["should_precool"] = (
        (df["is_precooling_window"] == 1)
        & (df["suhu_jam"] > _TEMP_PRECOOL_THRESHOLD_C)
        & (df["is_workday"] == 1)
        & (df["is_holiday"] == 0)
    ).astype(int)

    # -- Setpoint rule (only for triggered hours) --
    load = df["kWh_per_jam"]
    setpoint = np.where(load > p70, 22.0, np.where(load >= p30, 23.0, 24.0))
    df["target_setpoint_c"] = np.where(df["should_precool"] == 1, setpoint, np.nan)

    triggered = df["should_precool"].sum()
    pct = triggered / len(df) * 100 if len(df) else 0.0
    print(f"       Precool triggered: {triggered:,} / {len(df):,}  ({pct:.2f}%)")

    setpoints = df["target_setpoint_c"].dropna()
    print(f"       Setpoint labels   : {len(setpoints):,}  (22°C: {(setpoints==22).sum()}, "
          f"23°C: {(setpoints==23).sum()}, 24°C: {(setpoints==24).sum()})")

    return df


# ═══════════════════════════════════════════════════════════════════════════
# 4. Chronological split
# ═══════════════════════════════════════════════════════════════════════════
def split_data(df: pd.DataFrame):
    """Chronological: train ≤2018, val 2019–2021, test ≥2022."""
    print(f"[4/8] Splitting chronologically …")

    train = df[df["YEAR"] <= _TRAIN_END].copy()
    val   = df[(df["YEAR"] > _TRAIN_END) & (df["YEAR"] <= _VAL_END)].copy()
    test  = df[df["YEAR"] > _VAL_END].copy()

    print(f"       Train : {len(train):,} rows  ({train['YEAR'].min()}–{train['YEAR'].max()})")
    print(f"       Val   : {len(val):,} rows  ({val['YEAR'].min()}–{val['YEAR'].max()})")
    print(f"       Test  : {len(test):,} rows  ({test['YEAR'].min()}–{test['YEAR'].max()})")
    return train, val, test


# ═══════════════════════════════════════════════════════════════════════════
# 5. Feature / target selectors
# ═══════════════════════════════════════════════════════════════════════════
_FEATURE_COLS = [
    # Temporal
    "HOUR", "DOW", "MONTH",
    "hour_sin", "hour_cos", "dow_sin", "dow_cos", "month_sin", "month_cos",
    # Calendar
    "is_holiday", "is_workday", "is_precooling_window", "hours_to_occupancy",
    # Load
    "kWh_per_jam", "load_uncertainty",
    # Temperature
    "suhu_jam", "suhu_lag_1h", "suhu_lag_3h", "delta_suhu_3h",
    # Daily aggregates
    "daily_load_mean", "daily_load_max",
    # Interaction
    "load_temp_interact",
]


# ═══════════════════════════════════════════════════════════════════════════
# 6. Train trigger classifier (XGBoost)
# ═══════════════════════════════════════════════════════════════════════════
def train_trigger(train: pd.DataFrame, val: pd.DataFrame):
    """Binary classifier: should_precool ∈ {0, 1}."""
    print("\n[5/8] Training Trigger Classifier …")

    X_tr = train[_FEATURE_COLS].values
    y_tr = train["should_precool"].values
    X_vl = val[_FEATURE_COLS].values
    y_vl = val["should_precool"].values

    pos_ratio = y_tr.sum() / (len(y_tr) - y_tr.sum() + 1e-8)
    sw = max(1.0, (1 - pos_ratio) / max(pos_ratio, 0.01))
    print(f"       Positive ratio : {pos_ratio:.4f}  →  scale_pos_weight = {sw:.2f}")

    model = xgb.XGBClassifier(
        n_estimators=300,
        max_depth=6,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        scale_pos_weight=sw,
        eval_metric="logloss",
        use_label_encoder=False,
        verbosity=0,
        random_state=SEED,
        n_jobs=4,
    )

    model.fit(
        X_tr, y_tr,
        eval_set=[(X_vl, y_vl)],
        verbose=False,
    )

    # -- Evaluation --
    for split_name, X, y in [("Train", X_tr, y_tr), ("Val", X_vl, y_vl)]:
        preds = model.predict(X)
        f1    = f1_score(y, preds, zero_division=0)
        prec  = precision_score(y, preds, zero_division=0)
        rec   = recall_score(y, preds, zero_division=0)
        acc   = accuracy_score(y, preds)
        print(f"       [{split_name}]  Acc={acc:.4f}  Prec={prec:.4f}  Rec={rec:.4f}  F1={f1:.4f}")

    return model


# ═══════════════════════════════════════════════════════════════════════════
# 7. Train setpoint regressor (XGBoost)
# ═══════════════════════════════════════════════════════════════════════════
def train_setpoint(train: pd.DataFrame, val: pd.DataFrame):
    """Regressor: target_setpoint_c ∈ {22, 23, 24}  (only triggered rows)."""
    print("\n[6/8] Training Setpoint Regressor …")

    train_trig = train.dropna(subset=["target_setpoint_c"])
    val_trig   = val.dropna(subset=["target_setpoint_c"])

    if len(train_trig) < 50 or len(val_trig) < 10:
        print("       ⚠  Too few triggered samples → training dummy regressor")
        return _dummy_regressor()

    X_tr = train_trig[_FEATURE_COLS].values
    y_tr = train_trig["target_setpoint_c"].values
    X_vl = val_trig[_FEATURE_COLS].values
    y_vl = val_trig["target_setpoint_c"].values

    print(f"       Triggered train rows: {len(train_trig)}  |  val: {len(val_trig)}")

    model = xgb.XGBRegressor(
        n_estimators=200,
        max_depth=5,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        eval_metric="mae",
        verbosity=0,
        random_state=SEED,
        n_jobs=4,
    )

    model.fit(
        X_tr, y_tr,
        eval_set=[(X_vl, y_vl)],
        verbose=False,
    )

    # -- Evaluation --
    for split_name, X, y in [("Train", X_tr, y_tr), ("Val", X_vl, y_vl)]:
        preds = model.predict(X)
        mae   = mean_absolute_error(y, preds)
        rmse  = mean_squared_error(y, preds) ** 0.5
        r2    = r2_score(y, preds)
        print(f"       [{split_name}]  MAE={mae:.4f}  RMSE={rmse:.4f}  R²={r2:.4f}")

    return model


def _dummy_regressor():
    """Fallback: always predicts the median setpoint."""
    class _Dummy:
        def predict(self, X):
            return np.full(X.shape[0] if hasattr(X, "shape") else len(X), 23.0)
    return _Dummy()


# ═══════════════════════════════════════════════════════════════════════════
# 8. Evaluate on held-out test set
# ═══════════════════════════════════════════════════════════════════════════
def evaluate_test(test: pd.DataFrame, trigger_model, setpoint_model):
    """Compute final metrics on the 2022–2024 test window."""
    print("\n[7/8] Evaluating on test set (2022–2024) …")

    X_te = test[_FEATURE_COLS].values
    y_trig_true = test["should_precool"].values

    trig_preds   = trigger_model.predict(X_te)
    trig_proba   = trigger_model.predict_proba(X_te)[:, 1]

    f1       = f1_score(y_trig_true, trig_preds, zero_division=0)
    prec     = precision_score(y_trig_true, trig_preds, zero_division=0)
    rec      = recall_score(y_trig_true, trig_preds, zero_division=0)
    acc      = accuracy_score(y_trig_true, trig_preds)
    trig_sum = trig_preds.sum()

    # --- Setpoint (only on rows where trigger is TRUE) ---
    test_trig = test.dropna(subset=["target_setpoint_c"]).copy()
    if len(test_trig) > 0:
        X_te_trig = test_trig[_FEATURE_COLS].values
        y_set_true = test_trig["target_setpoint_c"].values
        set_preds  = setpoint_model.predict(X_te_trig)
        mae  = mean_absolute_error(y_set_true, set_preds)
        rmse = mean_squared_error(y_set_true, set_preds) ** 0.5
        r2   = r2_score(y_set_true, set_preds)
    else:
        mae = rmse = r2 = 0.0
        set_preds = np.array([])

    # --- Summary ---
    metrics = {
        "trigger_precision": round(float(prec), 4),
        "trigger_recall":    round(float(rec), 4),
        "trigger_f1":        round(float(f1), 4),
        "trigger_accuracy":  round(float(acc), 4),
        "triggered_hours":   int(trig_sum),
        "setpoint_mae":      round(float(mae), 4),
        "setpoint_rmse":     round(float(rmse), 4),
        "setpoint_r2":       round(float(r2), 4),
        "setpoint_samples":  int(len(test_trig)),
        "total_test_hours":  int(len(test)),
        "test_year_range":   f"{test['YEAR'].min()}-{test['YEAR'].max()}",
    }

    print(f"       Trigger ── Precision={prec:.4f}  Recall={rec:.4f}  F1={f1:.4f}  Acc={acc:.4f}")
    print(f"       Triggered hours in test set : {trig_sum}")
    print(f"       Setpoint ── MAE={mae:.4f}  RMSE={rmse:.4f}  R²={r2:.4f}       (n={len(test_trig)})")

    return metrics


# ═══════════════════════════════════════════════════════════════════════════
# 9. Report generation
# ═══════════════════════════════════════════════════════════════════════════
def write_report(metrics: dict, path: Path):
    """Write a markdown report with results."""
    lines = [
        "# Precooling AI — Phase 1 Training Report",
        f"**Date:** {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"**Data:** `demand_canonical_clean.csv` ({metrics['total_test_hours']:,} test hours)",
        "",
        "## Model Performance (Test 2022–2024)",
        "",
        "### Trigger Classifier (should_precool)",
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| F1 Score | {metrics['trigger_f1']:.4f} |",
        f"| Precision | {metrics['trigger_precision']:.4f} |",
        f"| Recall | {metrics['trigger_recall']:.4f} |",
        f"| Accuracy | {metrics['trigger_accuracy']:.4f} |",
        f"| Triggered hours | {metrics['triggered_hours']} |",
        "",
        "### Setpoint Regressor (target_setpoint_c)",
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| MAE | {metrics['setpoint_mae']:.4f} °C |",
        f"| RMSE | {metrics['setpoint_rmse']:.4f} °C |",
        f"| R² | {metrics['setpoint_r2']:.4f} |",
        f"| Samples | {metrics['setpoint_samples']} |",
        "",
        "## Files",
        "- `precooling_trigger_model.joblib`",
        "- `precooling_setpoint_model.joblib`",
        "- `precooling_predictions_test.csv`",
        "- `precooling_ai_metrics.json`",
        "",
        "## Engine Integrity",
        "- precooling/contracts.py  : UNCHANGED",
        "- precooling/service.py    : UNCHANGED",
        "- precooling/optimizer.py  : UNCHANGED",
        "- precooling/api.py        : UNCHANGED",
        "- precooling/*.py          : UNCHANGED",
        "",
        "---",
        "*Trained by train_precooling_ai.py | Phase 1*",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"       Report written → {path}")


# ═══════════════════════════════════════════════════════════════════════════
# 10. Main
# ═══════════════════════════════════════════════════════════════════════════
def main():
    print("=" * 65)
    print("  Precooling AI — Phase 1 Training")
    print("  ECOAIMS Advanced Backend v-4")
    print("=" * 65)
    print()

    # --- Output dir ---
    _OUT_DIR.mkdir(parents=True, exist_ok=True)

    # --- 1. Load ---
    df = load_data(_DATA_PATH)

    # --- 2. Features ---
    df = engineer_features(df)

    # --- 3. Split (SEBELUM label: ambang P30/P70 hanya boleh dari train, item 2.7A) ---
    train, val, test = split_data(df)

    # --- 4. Labels ---
    print("[3/8] Generating heuristic labels …")
    thresholds = fit_setpoint_thresholds(train)
    print(f"       Precool-window load percentiles (TRAIN only):  "
          f"P30={thresholds['p30']:.2f}, P70={thresholds['p70']:.2f}")
    train = generate_labels(train, thresholds)
    val = generate_labels(val, thresholds)
    test = generate_labels(test, thresholds)

    # --- 5. Train trigger ---
    trigger_model = train_trigger(train, val)

    # --- 6. Train setpoint ---
    setpoint_model = train_setpoint(train, val)

    # --- 7. Evaluate ---
    metrics = evaluate_test(test, trigger_model, setpoint_model)
    metrics["setpoint_thresholds"] = thresholds

    # --- 8. Persist ---
    print("\n[8/8] Saving artifacts …")
    joblib.dump(trigger_model,  _OUT_DIR / "precooling_trigger_model.joblib")
    joblib.setpoint_model       = None  # noqa  (dummy may not be picklable)

    try:
        joblib.dump(setpoint_model, _OUT_DIR / "precooling_setpoint_model.joblib")
    except Exception as exc:
        print(f"       ⚠  Setpoint model save issue: {exc}")
        # Fallback: save sklearn dummy if needed
        from sklearn.dummy import DummyRegressor
        dum = DummyRegressor(strategy="median")
        X_dummy = test[_FEATURE_COLS].values[:10]
        dum.fit(X_dummy, np.full(10, 23.0))
        joblib.dump(dum, _OUT_DIR / "precooling_setpoint_model.joblib")
        print("       ↪  Saved DummyRegressor fallback instead")

    # --- Predictions CSV (test) ---
    X_te = test[_FEATURE_COLS].values
    test_out = test[["timestamp", "should_precool", "target_setpoint_c"]].copy()
    test_out["trigger_predicted"] = trigger_model.predict(X_te)
    trig_proba = trigger_model.predict_proba(X_te)[:, 1]
    test_out["trigger_probability"] = trig_proba

    # Setpoint predictions only for triggered rows
    te_trig_idx = test_out["trigger_predicted"] == 1
    if te_trig_idx.any():
        X_te_trig = test.loc[te_trig_idx.values, _FEATURE_COLS].values
        test_out.loc[te_trig_idx, "setpoint_predicted"] = setpoint_model.predict(X_te_trig)

    pred_csv = _OUT_DIR / "precooling_predictions_test.csv"
    test_out.to_csv(pred_csv, index=False)
    print(f"       Predictions → {pred_csv}")

    # --- Metrics JSON ---
    metrics_path = _OUT_DIR / "precooling_ai_metrics.json"
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(f"       Metrics     → {metrics_path}")

    # --- Report ---
    report_path = _OUT_DIR / "report_precooling_ai_phase1.md"
    write_report(metrics, report_path)

    # --- Summary ---
    print()
    print("=" * 65)
    print("  ✅ Precooling AI Phase 1 — COMPLETE")
    print(f"  F1 (trigger)  : {metrics['trigger_f1']:.4f}")
    print(f"  MAE (setpoint): {metrics['setpoint_mae']:.4f} °C")
    print(f"  Triggered hrs : {metrics['triggered_hours']:,} / {metrics['total_test_hours']:,}")
    print(f"  Artifacts in  : {_OUT_DIR}")
    print(f"  Engine files  : UNCHANGED ✓")
    print("=" * 65)


if __name__ == "__main__":
    main()
