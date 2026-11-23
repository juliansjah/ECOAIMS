"""
predict_batch.py — Batch inference on raw CSV data using best model
====================================================================

Pipeline untuk melakukan prediksi supply harian (PV & WT) pada data baru
dengan format CSV NASA POWER (*S_2006_2024.csv*), tanpa perlu menjalankan
``run_preprocessing`` atau ``predict_best_model`` terlebih dahulu.

Alur lengkap:
    1. Baca best_model_config.json
    2. Load CSV baru → canonical hourly → daily aggregation
    3. Physical estimates (PV, WT, total)
    4. (Opsional) merge dengan canonical dataset untuk konteks rolling features
    5. Feature engineering: calendar, rolling, wind_cubed
    6. Pemilihan feature columns dengan leakage guard
    7. Load best models dan predict
    8. Return DataFrame hasil

Fungsi publik:
    predict_batch(raw_csv_path, ...)
        Return pd.DataFrame dengan prediksi.

    predict_batch_api(raw_csv_path, ...)
        Return dict siap JSON (untuk endpoint API).

Penggunaan CLI:
    python -m supply_forecasting.predict_batch <path_to_new_csv>

Output:
    DataFrame / dict dengan kolom:
        - date
        - pv_supply_kWh_day
        - wt_supply_kWh_day
        - total_supply_kWh_day
        - pv_model
        - wt_model
        - target_source

Catatan:
    - Tidak memerlukan best_model_test_predictions.csv — inference independen.
    - Rolling features pada 30 hari pertama data baru akan kurang akurat
      jika ``context_canonical_path`` tidak disediakan.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from supply_forecasting.config import DEFAULT_CONFIG, SupplyConfig

logger = logging.getLogger(__name__)

# ── Path artifact ─────────────────────────────────────────────────────
ARTIFACT_DIR = DEFAULT_CONFIG.output_path

# ── Mapping nama model → nama file joblib ────────────────────────────
MODEL_FILE_MAP: dict[str, str] = {
    "Ridge": "ridge.joblib",
    "RandomForestRegressor": "random_forest.joblib",
    "XGBRegressor": "xgboost.joblib",
}

# ── Nama file canonical dataset ──────────────────────────────────────
CANONICAL_PARQUET = "canonical_supply_daily.parquet"
CANONICAL_CSV = "canonical_supply_daily.csv"


# ══════════════════════════════════════════════════════════════════════
# Internal helpers
# ══════════════════════════════════════════════════════════════════════
def _load_best_config(
    best_config_path: str | Path | None = None,
) -> dict[str, Any]:
    """Load best_model_config.json.

    Parameters
    ----------
    best_config_path : str | Path, optional
        Path ke JSON konfigurasi. Default di ``ARTIFACT_DIR``.

    Returns
    -------
    dict[str, Any]
        Konfigurasi berisi ``best_pv_model``, ``best_wt_model``, dll.

    Raises
    ------
    FileNotFoundError
        Jika konfigurasi tidak ditemukan.
    """
    path = Path(best_config_path or ARTIFACT_DIR / "best_model_config.json")
    if not path.is_file():
        raise FileNotFoundError(
            f"best_model_config.json tidak ditemukan: {path}\n"
            f"  Jalankan 'python -m supply_forecasting.compare_models' "
            f"terlebih dahulu."
        )
    with open(path, encoding="utf-8") as f:
        config: dict[str, Any] = json.load(f)
    logger.info(
        "Best config loaded: pv=%s, wt=%s, metric=%s, target=%s",
        config["best_pv_model"],
        config["best_wt_model"],
        config.get("selection_metric", "N/A"),
        config.get("target_source", "physical_estimate"),
    )
    return config


def _load_joblib(model_name: str, target: str) -> Any:
    """Load trained model dari disk.

    Parameters
    ----------
    model_name : str
        Nama model (mis. ``"Ridge"``, ``"RandomForestRegressor"``, ``"XGBRegressor"``).
    target : str
        ``"pv"`` atau ``"wt"`` — menentukan subdirektori.

    Returns
    -------
    Any
        Model yang sudah di-load (sklearn Pipeline atau estimator).

    Raises
    ------
    FileNotFoundError
        Jika file model tidak ditemukan.
    """
    filename = MODEL_FILE_MAP.get(model_name)
    if filename is None:
        raise ValueError(
            f"Model '{model_name}' tidak dikenal. "
            f"Mapping tersedia: {list(MODEL_FILE_MAP.keys())}"
        )

    model_dir = ARTIFACT_DIR / "model_artifacts" / target
    model_path = model_dir / filename

    if not model_path.is_file():
        raise FileNotFoundError(
            f"Model {target} tidak ditemukan: {model_path}\n"
            f"  Jalankan training untuk {model_name} terlebih dahulu."
        )

    import joblib

    model = joblib.load(model_path)
    logger.info("✅ Loaded %s model: %s", target, model_path)
    return model


def _load_canonical_dataset(
    context_path: str | Path | None = None,
) -> pd.DataFrame | None:
    """Load canonical dataset untuk konteks rolling features.

    Parameters
    ----------
    context_path : str | Path, optional
        Path eksplisit ke canonical dataset. Jika None, cari di
        ``ARTIFACT_DIR`` (prioritas parquet, fallback CSV).

    Returns
    -------
    pd.DataFrame | None
        DataFrame canonical, atau None jika tidak ditemukan.
    """
    if context_path is not None:
        path = Path(context_path)
        if not path.is_file():
            logger.warning("context_path tidak ditemukan: %s", path)
            return None
    else:
        parquet_path = ARTIFACT_DIR / CANONICAL_PARQUET
        csv_path = ARTIFACT_DIR / CANONICAL_CSV

        if parquet_path.is_file():
            path = parquet_path
        elif csv_path.is_file():
            path = csv_path
        else:
            logger.info(
                "Canonical dataset tidak ditemukan di %s — "
                "rolling features hanya dari data baru",
                ARTIFACT_DIR,
            )
            return None

    try:
        if path.suffix == ".parquet":
            df = pd.read_parquet(path)
        else:
            df = pd.read_csv(path)

        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"], errors="coerce")
            df = df.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)

        logger.info("Loaded canonical context: %d rows, %s", len(df), path)
        return df
    except Exception as exc:
        logger.warning("Gagal load canonical context: %s", exc)
        return None


# ── Base columns untuk context merge (tanpa feature columns) ─────────
_CONTEXT_BASE_COLS: list[str] = [
    "date",
    "ghi_daily",
    "ghi_mean",
    "ghi_max",
    "ghi_daily_Wh_m2",
    "ghi_daily_kWh_m2",
    "temperature_mean",
    "temperature_max",
    "temperature_min",
    "humidity_mean",
    "wind_speed_mean",
    "wind_speed_max",
    "wind_speed_min",
    "pv_physical_kWh_day",
    "wt_physical_kWh_day",
    "total_physical_supply_kWh_day",
]


# ══════════════════════════════════════════════════════════════════════
# Main prediction function
# ══════════════════════════════════════════════════════════════════════
def predict_batch(
    raw_csv_path: str | Path,
    *,
    config: SupplyConfig | None = None,
    best_config_path: str | Path | None = None,
    context_canonical_path: str | Path | None = None,
) -> pd.DataFrame:
    """Predict PV & WT supply untuk batch data baru menggunakan best model.

    Pipeline:
        1. Load best model config
        2. Load raw CSV → canonical hourly → daily aggregation
        3. Physical estimates: PV, WT, total
        4. (Opsional) merge dengan canonical dataset untuk konteks rolling
        5. Feature engineering: calendar, rolling, wind_cubed
        6. Feature columns dengan leakage guard
        7. Load best models & predict
        8. Return DataFrame hasil

    Parameters
    ----------
    raw_csv_path : str | Path
        Path ke CSV baru dengan format S_2006_2024.csv
        (kolom: YEAR, MO, DY, HR, ALLSKY_SFC_SW_DWN, T2M, RH2M, WS10M).
    config : SupplyConfig, optional
        Konfigurasi supply. Default ``DEFAULT_CONFIG``.
    best_config_path : str | Path, optional
        Path ke ``best_model_config.json``. Default di artifact dir.
    context_canonical_path : str | Path, optional
        Path ke canonical dataset untuk konteks rolling features.
        Jika tidak diberikan, otomatis mencari di ``ARTIFACT_DIR``.

    Returns
    -------
    pd.DataFrame
        DataFrame dengan kolom:
        - ``date``                   (YYYY-MM-DD)
        - ``pv_supply_kWh_day``      (float)
        - ``wt_supply_kWh_day``      (float)
        - ``total_supply_kWh_day``   (float)
        - ``pv_model``               (str)
        - ``wt_model``               (str)
        - ``target_source``          (str)

    Raises
    ------
    FileNotFoundError
        Jika CSV, model, atau best_config tidak ditemukan.
    ValueError
        Jika data harian kosong atau tidak valid.
    """
    cfg = config or DEFAULT_CONFIG

    logger.info("╔" + "═" * 60 + "╗")
    logger.info("║   PREDICT BATCH — Inference on new CSV data          ║")
    logger.info("╚" + "═" * 60 + "╝")

    # ── Step 1: Load best model config ────────────────────────────────
    best_cfg = _load_best_config(best_config_path)
    best_pv_model = best_cfg["best_pv_model"]
    best_wt_model = best_cfg["best_wt_model"]
    target_source = best_cfg.get("target_source", "physical_estimate")

    # ── Step 2: Load & process raw CSV ────────────────────────────────
    logger.info("[1/5] Loading raw CSV: %s", raw_csv_path)
    from supply_forecasting.loader import load_supply_weather_csv, to_daily_weather
    from supply_forecasting.physics import (
        add_pv_physical_estimate,
        add_total_physical_supply,
        add_wt_physical_estimate,
    )
    from supply_forecasting.features import build_feature_table

    hourly = load_supply_weather_csv(path=raw_csv_path, config=cfg)
    new_daily = to_daily_weather(hourly)

    if new_daily.empty:
        raise ValueError(
            "Data harian kosong setelah agregasi — periksa CSV input"
        )

    new_start = new_daily["date"].min()
    new_end = new_daily["date"].max()
    logger.info(
        "   → %d daily rows, range [%s — %s]",
        len(new_daily), new_start.date(), new_end.date(),
    )

    # ── Step 3: Physical estimates ────────────────────────────────────
    logger.info("[2/5] Adding physical estimates")
    new_daily = add_pv_physical_estimate(new_daily, cfg)
    new_daily = add_wt_physical_estimate(new_daily, cfg)
    new_daily = add_total_physical_supply(new_daily)

    # Simpan set tanggal data baru untuk filtering nanti
    new_date_set = set(new_daily["date"])

    # ── Step 4: Context merge (rolling feature accuracy) ──────────────
    logger.info("[3/5] Preparing feature data")

    # Coba load canonical context
    ctx_df = _load_canonical_dataset(context_canonical_path)

    if ctx_df is not None:
        # Ambil data canonical SEBELUM range data baru
        ctx_before = ctx_df[ctx_df["date"] < new_start].copy()

        if ctx_before.empty:
            logger.info("   → No canonical context before %s", new_start.date())
            data_for_features = new_daily
        else:
            # Ambil hanya base columns (tanpa feature columns)
            avail_base = [c for c in _CONTEXT_BASE_COLS if c in ctx_before.columns]
            ctx_base = ctx_before[avail_base].copy()

            data_for_features = pd.concat(
                [ctx_base, new_daily], ignore_index=True
            )
            logger.info(
                "   → Merged: %d context rows + %d new = %d rows",
                len(ctx_base), len(new_daily), len(data_for_features),
            )
    else:
        data_for_features = new_daily
        logger.info("   → No canonical context — rolling from new data only")

    # ── Step 5: Feature engineering ───────────────────────────────────
    logger.info("[4/5] Building feature table")
    feature_df = build_feature_table(data_for_features, cfg)

    # ── Step 6: Extract hanya baris data baru ─────────────────────────
    pred_df = feature_df[
        feature_df["date"].isin(new_date_set)
    ].reset_index(drop=True)

    logger.info("   → Prediction rows: %d", len(pred_df))

    # ── Step 7: Feature columns dengan leakage guard ──────────────────
    from supply_forecasting.training_data import (
        _build_leakage_forbidden_cols,
        get_pv_feature_columns,
        get_wt_feature_columns,
        validate_no_leakage,
    )

    pv_feature_cols = get_pv_feature_columns(pred_df, target_source)
    wt_feature_cols = get_wt_feature_columns(pred_df, target_source)

    pv_forbidden = _build_leakage_forbidden_cols("pv", target_source)
    wt_forbidden = _build_leakage_forbidden_cols("wt", target_source)

    validate_no_leakage(pv_feature_cols, pv_forbidden, "pv_model")
    validate_no_leakage(wt_feature_cols, wt_forbidden, "wt_model")

    logger.info(
        "   → PV features: %d — ✅ Leakage guard", len(pv_feature_cols),
    )
    logger.info(
        "   → WT features: %d — ✅ Leakage guard", len(wt_feature_cols),
    )

    # ── Step 8: Load best models ──────────────────────────────────────
    logger.info("[5/5] Loading models & generating predictions")
    pv_model = _load_joblib(best_pv_model, "pv")
    wt_model = _load_joblib(best_wt_model, "wt")

    # ── Step 9: Predict ───────────────────────────────────────────────
    X_pv = pred_df[pv_feature_cols].values
    X_wt = pred_df[wt_feature_cols].values

    pred_pv = np.clip(pv_model.predict(X_pv), a_min=0.0, a_max=None)
    pred_wt = np.clip(wt_model.predict(X_wt), a_min=0.0, a_max=None)

    # ── Step 10: Build result DataFrame ───────────────────────────────
    result = pd.DataFrame({
        "date": pred_df["date"].values,
        "pv_supply_kWh_day": pred_pv,
        "wt_supply_kWh_day": pred_wt,
        "total_supply_kWh_day": pred_pv + pred_wt,
        "pv_model": best_pv_model,
        "wt_model": best_wt_model,
        "target_source": target_source,
    })

    # Format date ke string YYYY-MM-DD
    result["date"] = pd.to_datetime(result["date"]).dt.strftime("%Y-%m-%d")

    # ── Summary ───────────────────────────────────────────────────────
    logger.info("═" * 64)
    logger.info("✅ PREDICTION COMPLETE")
    logger.info("   Rows         : %d", len(result))
    logger.info("   Range        : %s — %s", result["date"].iloc[0],
                 result["date"].iloc[-1])
    logger.info("   PV mean      : %.4f kWh/day", pred_pv.mean())
    logger.info("   WT mean      : %.4f kWh/day", pred_wt.mean())
    logger.info("   Total mean   : %.4f kWh/day",
                 result["total_supply_kWh_day"].mean())
    logger.info("═" * 64)

    return result


# ══════════════════════════════════════════════════════════════════════
# API-friendly wrapper
# ══════════════════════════════════════════════════════════════════════
def predict_batch_api(
    raw_csv_path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Wrapper ``predict_batch`` yang mengembalikan ``dict`` siap JSON.

    Parameters
    ----------
    raw_csv_path : str | Path
        Path ke CSV baru.
    **kwargs
        Diteruskan ke ``predict_batch()``.

    Returns
    -------
    dict
        Sukses::

            {
                "status": "success",
                "data": [{"date": "...", "pv_supply_kWh_day": ...}, ...],
                "metadata": {
                    "rows": 1096,
                    "start_date": "2022-01-01",
                    "end_date": "2024-12-31",
                    "pv_model": "XGBRegressor",
                    "wt_model": "RandomForestRegressor",
                    "target_source": "physical_estimate",
                    "pv_mean_kWh_day": 183.45,
                    "wt_mean_kWh_day": 97.82,
                    "total_mean_kWh_day": 281.27,
                },
            }

        Error::

            {"status": "error", "error": "..."}
    """
    try:
        df = predict_batch(raw_csv_path, **kwargs)

        metadata = {
            "rows": len(df),
            "start_date": str(df["date"].iloc[0]),
            "end_date": str(df["date"].iloc[-1]),
            "pv_model": str(df["pv_model"].iloc[0]),
            "wt_model": str(df["wt_model"].iloc[0]),
            "target_source": str(df["target_source"].iloc[0]),
            "pv_mean_kWh_day": round(float(df["pv_supply_kWh_day"].mean()), 4),
            "wt_mean_kWh_day": round(float(df["wt_supply_kWh_day"].mean()), 4),
            "total_mean_kWh_day": round(
                float(df["total_supply_kWh_day"].mean()), 4
            ),
        }

        return {
            "status": "success",
            "data": df.to_dict(orient="records"),
            "metadata": metadata,
        }
    except Exception as exc:
        logger.exception("predict_batch_api failed")
        return {"status": "error", "error": str(exc)}


# ══════════════════════════════════════════════════════════════════════
# CLI entry point
# ══════════════════════════════════════════════════════════════════════
def _build_summary(
    df: pd.DataFrame,
    input_path: str,
    output_path: str,
) -> dict[str, Any]:
    """Build ringkasan CLI tanpa data prediksi lengkap."""
    return {
        "status": "success",
        "input_file": str(input_path),
        "output_file": str(output_path),
        "rows": len(df),
        "start_date": str(df["date"].iloc[0]),
        "end_date": str(df["date"].iloc[-1]),
        "pv_model": str(df["pv_model"].iloc[0]),
        "wt_model": str(df["wt_model"].iloc[0]),
        "target_source": str(df["target_source"].iloc[0]),
        "pv_mean_kWh_day": round(float(df["pv_supply_kWh_day"].mean()), 4),
        "wt_mean_kWh_day": round(float(df["wt_supply_kWh_day"].mean()), 4),
        "total_mean_kWh_day": round(
            float(df["total_supply_kWh_day"].mean()), 4
        ),
    }


def main() -> None:
    """CLI entry::

        python -m supply_forecasting.predict_batch <csv_path>
        python -m supply_forecasting.predict_batch <csv_path> --no-context
        python -m supply_forecasting.predict_batch <csv_path> --output out.csv
        python -m supply_forecasting.predict_batch <csv_path> --print-json
    """
    import argparse
    import sys

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    default_output = str(ARTIFACT_DIR / "batch_supply_predictions.csv")

    parser = argparse.ArgumentParser(
        description="Predict supply (PV & WT) from raw CSV using best model."
    )
    parser.add_argument(
        "csv_path",
        type=str,
        help="Path to raw CSV (format S_2006_2024.csv)",
    )
    parser.add_argument(
        "--no-context",
        action="store_true",
        help="Skip canonical context for rolling features",
    )
    parser.add_argument(
        "--context-path",
        type=str,
        default=None,
        help="Explicit path to canonical dataset",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=default_output,
        help=f"Output CSV path (default: {default_output})",
    )
    parser.add_argument(
        "--print-json",
        action="store_true",
        help="Print full JSON prediction data to stdout (verbose)",
    )

    args = parser.parse_args()

    # ── Build kwargs for predict_batch ──────────────────────────────
    context_canonical_path: str | None = (
        None if args.no_context else args.context_path
    )

    # ── Full JSON mode (verbose, uses predict_batch_api) ────────────
    if args.print_json:
        result = predict_batch_api(
            args.csv_path,
            context_canonical_path=context_canonical_path,
        )

        print(json.dumps(result, indent=2, default=str))

        if result["status"] == "error":
            sys.exit(1)

        # Also save CSV for traceability
        if result["status"] == "success":
            pd.DataFrame(result["data"]).to_csv(args.output, index=False)
            logger.info("Predictions saved → %s", args.output)
        return

    # ── Default mode: save CSV + print summary ─────────────────────
    try:
        df = predict_batch(
            args.csv_path,
            context_canonical_path=context_canonical_path,
        )

        # Save CSV
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out_path, index=False)
        logger.info("Predictions saved → %s", out_path)

        # Print summary
        summary = _build_summary(df, args.csv_path, str(out_path))
        print(json.dumps(summary, indent=2))

    except Exception as exc:
        logger.exception("Batch prediction failed")
        error_summary = {
            "status": "error",
            "input_file": args.csv_path,
            "error": str(exc),
        }
        print(json.dumps(error_summary, indent=2))
        sys.exit(1)


if __name__ == "__main__":
    main()