"""
Ensemble Test Predictions Endpoint — FastAPI router for production predictions.
================================================================================

Read-only API for serving ``ensemble_test_predictions.csv`` which contains
Ridge, Random Forest, XGBoost, and ensemble-weighted predictions for both
PV and WT targets, alongside actuals.

Also provides a comparison endpoint that merges archived DLinear predictions.

Endpoints
---------
GET  /api/v1/forecast/supply/predictions/test             (production)
GET  /api/v1/forecast/supply/predictions/comparison/test   (comparison)
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import APIRouter, HTTPException

logger = logging.getLogger(__name__)

ARTIFACT_PATH = Path("supply_forecasting/artifacts/ensemble_test_predictions.csv")
DLINEAR_ARTIFACT_PATH = Path("supply_forecasting/artifacts/dlinear_test_predictions.csv")
BILSTM_ARTIFACT_PATH = Path("supply_forecasting/artifacts/bilstm_test_predictions.csv")
CNNLSTM_ARTIFACT_PATH = Path("supply_forecasting/artifacts/cnn_lstm_candidate_predictions.csv")
LSTM_ARTIFACT_PATH = Path("supply_forecasting/artifacts/lstm_candidate_predictions.csv")
TCN_ARTIFACT_PATH = Path("supply_forecasting/artifacts/tcn_candidate_predictions.csv")
TRANSFORMER_ARTIFACT_PATH = Path("supply_forecasting/artifacts/transformer_candidate_predictions.csv")
GRU_ARTIFACT_PATH = Path("supply_forecasting/artifacts/gru_candidate_predictions.csv")

REQUIRED_COLUMNS: list[str] = [
    "date",
    "pv_actual",
    "pv_ensemble_pred",
    "wt_actual",
    "wt_ensemble_pred",
    "total_actual",
    "total_ensemble_pred",
]

COMPARISON_COLUMNS: list[str] = [
    "date",
    "pv_actual",
    "pv_ridge_pred",
    "pv_random_forest_pred",
    "pv_xgboost_pred",
    "pv_dlinear_pred",
    "pv_bilstm_pred",
    "pv_cnn_lstm_pred",
    "pv_lstm_pred",
    "pv_gru_pred",
    "pv_tcn_pred",
    "pv_transformer_hist_pred",
    "pv_ensemble_pred",
    "wt_actual",
    "wt_ridge_pred",
    "wt_random_forest_pred",
    "wt_xgboost_pred",
    "wt_dlinear_pred",
    "wt_bilstm_pred",
    "wt_cnn_lstm_pred",
    "wt_lstm_pred",
    "wt_gru_pred",
    "wt_tcn_pred",
    "wt_transformer_hist_pred",
    "wt_ensemble_pred",
    "total_actual",
    "total_ridge_pred",
    "total_random_forest_pred",
    "total_xgboost_pred",
    "total_dlinear_pred",
    "total_bilstm_pred",
    "total_cnn_lstm_pred",
    "total_lstm_pred",
    "total_gru_pred",
    "total_tcn_pred",
    "total_transformer_hist_pred",
    "total_ensemble_pred",
]

router = APIRouter(
    prefix="/api/v1/forecast/supply/predictions",
    tags=["forecast-supply-predictions"],
)


@router.get(
    "/test",
    summary="Return ensemble test predictions from CSV",
    description=(
        "Returns all 16 columns from ensemble_test_predictions.csv including "
        "actuals (pv_actual, wt_actual, total_actual), base model predictions "
        "(Ridge, Random Forest, XGBoost), and ensemble-weighted predictions "
        "(pv_ensemble_pred, wt_ensemble_pred, total_ensemble_pred). "
        "Validates that all required columns are present before serving."
    ),
)
def get_test_predictions() -> dict[str, Any]:
    """Return test predictions from ensemble artifact CSV.

    Returns
    -------
    dict
        - status: "ok" or "error"
        - source: path to the CSV file
        - model: "EnsembleWeightedAverage"
        - target_source: "physical_estimate"
        - rows: number of rows in the CSV
        - columns: list of all 16 column names
        - records: list of dict records

    Raises
    ------
    HTTPException 404
        If the CSV file does not exist.
    HTTPException 500
        If the CSV is unreadable or missing required columns.
    """
    # ── 1. Check file exists ──────────────────────────────────────────────
    if not ARTIFACT_PATH.is_file():
        raise HTTPException(
            status_code=404,
            detail={
                "code": "ARTIFACT_NOT_FOUND",
                "message": (
                    f"Ensemble test predictions file not found: {ARTIFACT_PATH}"
                ),
                "path": str(ARTIFACT_PATH),
            },
        )

    # ── 2. Read CSV ───────────────────────────────────────────────────────
    try:
        df: pd.DataFrame = pd.read_csv(ARTIFACT_PATH)
    except Exception as exc:
        logger.exception("Failed to read CSV: %s", ARTIFACT_PATH)
        raise HTTPException(
            status_code=500,
            detail={
                "code": "READ_ERROR",
                "message": f"Failed to read CSV: {exc}",
                "path": str(ARTIFACT_PATH),
            },
        ) from exc

    # ── 3. Validate required columns ──────────────────────────────────────
    actual_cols: list[str] = list(df.columns)
    missing: list[str] = [c for c in REQUIRED_COLUMNS if c not in actual_cols]

    if missing:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "MISSING_COLUMNS",
                "message": (
                    f"Required columns missing: {missing}. "
                    f"Found columns: {actual_cols}"
                ),
                "path": str(ARTIFACT_PATH),
            },
        )

    # ── 4. Build response ─────────────────────────────────────────────────
    records: list[dict[str, Any]] = df.fillna("").to_dict(orient="records")

    return {
        "status": "ok",
        "source": str(ARTIFACT_PATH),
        "model": "EnsembleWeightedAverage",
        "target_source": "physical_estimate",
        "rows": len(df),
        "columns": actual_cols,
        "records": records,
    }


# ===========================================================================
#  Comparison endpoint  —  Tahap 5G-X3A
# ===========================================================================

@router.get(
    "/comparison/test",
    summary="Return model comparison predictions including archived DLinear and candidate deep learning models",
    description=(
        "Returns merged ensemble + DLinear + Bi-LSTM + CNN-LSTM + LSTM + GRU + TCN + Transformer "
        "predictions for model comparison. "
        "Ensemble is the production model; DLinear is archived/removed. "
        "Bi-LSTM, CNN-LSTM, LSTM, GRU, TCN, Transformer are candidate comparison models. "
        "Merges all available candidate columns via left join on date."
    ),
)
def get_comparison_test_predictions() -> dict[str, Any]:
    """Return comparison predictions merging ensemble with archived DLinear and all candidate models.

    Returns
    -------
    dict
        - status: "ok" or "error"
        - purpose: "model_comparison"
        - production_model: "EnsembleWeightedAverage"
        - archived_models: ["DLinear"]
        - candidate_models: ["Bi-LSTM", "CNN-LSTM", "LSTM", "GRU", "TCN", "Transformer"]
        - unavailable_models: []
        - source: dict with paths for ensemble, dlinear, bilstm, cnnlstm, lstm, gru, tcn, transformer
        - rows: total row count from ensemble
        - columns: list of comparison column names
        - records: list of merged dict records (null where model missing)
        - dlinear_available: bool
        - dlinear_status: "archived_removed"
        - dlinear_first_valid_date: str or None
        - dlinear_last_valid_date: str or None
        - dlinear_null_rows: int
        - bilstm_available: bool
        - bilstm_status: "candidate_comparison"
        - bilstm_first_valid_date: str or None
        - bilstm_last_valid_date: str or None
        - bilstm_null_rows: int
        - cnnlstm_available: bool
        - cnnlstm_status: "candidate_comparison"
        - cnnlstm_first_valid_date: str or None
        - cnnlstm_last_valid_date: str or None
        - cnnlstm_null_rows: int
        - lstm_available: bool
        - lstm_status: "candidate"
        - lstm_first_valid_date: str or None
        - lstm_last_valid_date: str or None
        - lstm_null_rows: int
        - tcn_available: bool
        - tcn_status: "candidate"
        - tcn_first_valid_date: str or None
        - tcn_last_valid_date: str or None
        - tcn_null_rows: int
        - transformer_available: bool
        - transformer_status: "candidate"
        - transformer_first_valid_date: str or None
        - transformer_last_valid_date: str or None
        - transformer_null_rows: int
        - gru_available: bool
        - gru_status: "candidate"
        - gru_first_valid_date: str or None
        - gru_last_valid_date: str or None
        - gru_null_rows: int

    Raises
    ------
    HTTPException 404 / 500  for ensemble CSV issues only.
    """
    # ── 1. Check ensemble file exists ─────────────────────────────────────
    if not ARTIFACT_PATH.is_file():
        raise HTTPException(
            status_code=404,
            detail={
                "code": "ARTIFACT_NOT_FOUND",
                "message": (
                    f"Ensemble test predictions file not found: {ARTIFACT_PATH}"
                ),
                "path": str(ARTIFACT_PATH),
            },
        )

    # ── 2. Read ensemble CSV ──────────────────────────────────────────────
    try:
        df_ens: pd.DataFrame = pd.read_csv(ARTIFACT_PATH)
    except Exception as exc:
        logger.exception("Failed to read ensemble CSV: %s", ARTIFACT_PATH)
        raise HTTPException(
            status_code=500,
            detail={
                "code": "READ_ERROR",
                "message": f"Failed to read ensemble CSV: {exc}",
                "path": str(ARTIFACT_PATH),
            },
        ) from exc

    # ── 3. Try reading DLinear CSV ────────────────────────────────────────
    dlinear_available: bool = DLINEAR_ARTIFACT_PATH.is_file()
    dlinear_null_rows: int = 0

    if dlinear_available:
        try:
            df_dl: pd.DataFrame = pd.read_csv(DLINEAR_ARTIFACT_PATH)
        except Exception as exc:
            logger.warning(
                "Failed to read DLinear CSV, falling back to null columns: %s", exc
            )
            dlinear_available = False
            df_dl = pd.DataFrame()

    # ── 3b. Try reading BiLSTM CSV ────────────────────────────────────────
    bilstm_available: bool = BILSTM_ARTIFACT_PATH.is_file()
    bilstm_null_rows: int = 0

    if bilstm_available:
        try:
            df_bi: pd.DataFrame = pd.read_csv(BILSTM_ARTIFACT_PATH)
        except Exception as exc:
            logger.warning(
                "Failed to read BiLSTM CSV, falling back to null columns: %s", exc
            )
            bilstm_available = False
            df_bi = pd.DataFrame()

    # ── 4. Merge DLinear columns into ensemble on date ────────────────────
    if dlinear_available and not df_dl.empty:
        dlinear_cols: list[str] = [
            "date",
            "pv_dlinear_pred",
            "wt_dlinear_pred",
            "total_dlinear_pred",
        ]
        # Keep only the columns that exist in the DLinear CSV
        existing_dl_cols: list[str] = [
            c for c in dlinear_cols if c in df_dl.columns
        ]
        df_merged = df_ens.merge(
            df_dl[existing_dl_cols],
            on="date",
            how="left",
        )
        dlinear_null_rows = int(df_merged["pv_dlinear_pred"].isna().sum())
    else:
        # DLinear columns as null
        df_merged = df_ens.copy()
        df_merged["pv_dlinear_pred"] = None
        df_merged["wt_dlinear_pred"] = None
        df_merged["total_dlinear_pred"] = None
        # All rows considered null for DLinear
        dlinear_null_rows = len(df_merged) if not dlinear_available else 0

    # ── 4b. Merge BiLSTM columns into merged df on date ───────────────────
    if bilstm_available and not df_bi.empty:
        bilstm_cols: list[str] = [
            "date",
            "pv_bilstm_pred",
            "wt_bilstm_pred",
            "total_bilstm_pred",
        ]
        # Keep only the columns that exist in the BiLSTM CSV
        existing_bi_cols: list[str] = [
            c for c in bilstm_cols if c in df_bi.columns
        ]
        df_merged = df_merged.merge(
            df_bi[existing_bi_cols],
            on="date",
            how="left",
        )
        bilstm_null_rows = int(df_merged["pv_bilstm_pred"].isna().sum())
    else:
        # BiLSTM columns as null
        df_merged["pv_bilstm_pred"] = None
        df_merged["wt_bilstm_pred"] = None
        df_merged["total_bilstm_pred"] = None
        # All rows considered null for BiLSTM
        bilstm_null_rows = len(df_merged) if not bilstm_available else 0

    # ── 4c. Merge CNN-LSTM columns into merged df on date ─────────────────
    cnnlstm_available: bool = CNNLSTM_ARTIFACT_PATH.is_file()
    cnnlstm_null_rows: int = 0

    if cnnlstm_available:
        try:
            df_cl: pd.DataFrame = pd.read_csv(CNNLSTM_ARTIFACT_PATH)
        except Exception as exc:
            logger.warning(
                "Failed to read CNN-LSTM CSV, falling back to null columns: %s", exc
            )
            cnnlstm_available = False
            df_cl = pd.DataFrame()

    if cnnlstm_available and not df_cl.empty:
        cnnlstm_cols: list[str] = [
            "date",
            "pv_cnn_lstm_pred",
            "wt_cnn_lstm_pred",
            "total_cnn_lstm_pred",
        ]
        # Keep only the columns that exist in the CNN-LSTM CSV
        existing_cl_cols: list[str] = [
            c for c in cnnlstm_cols if c in df_cl.columns
        ]
        df_merged = df_merged.merge(
            df_cl[existing_cl_cols],
            on="date",
            how="left",
        )
        cnnlstm_null_rows = int(df_merged["pv_cnn_lstm_pred"].isna().sum())
    else:
        # CNN-LSTM columns as null
        df_merged["pv_cnn_lstm_pred"] = None
        df_merged["wt_cnn_lstm_pred"] = None
        df_merged["total_cnn_lstm_pred"] = None
        # All rows considered null for CNN-LSTM
        cnnlstm_null_rows = len(df_merged) if not cnnlstm_available else 0

    # ── 4d. Merge LSTM columns into merged df on date ─────────────────────
    lstm_available: bool = LSTM_ARTIFACT_PATH.is_file()
    lstm_null_rows: int = 0

    if lstm_available:
        try:
            df_lstm: pd.DataFrame = pd.read_csv(LSTM_ARTIFACT_PATH)
        except Exception as exc:
            logger.warning(
                "Failed to read LSTM CSV, falling back to null columns: %s", exc
            )
            lstm_available = False
            df_lstm = pd.DataFrame()

    if lstm_available and not df_lstm.empty:
        lstm_cols: list[str] = [
            "date",
            "pv_lstm_pred",
            "wt_lstm_pred",
            "total_lstm_pred",
        ]
        existing_lstm_cols: list[str] = [
            c for c in lstm_cols if c in df_lstm.columns
        ]
        df_merged = df_merged.merge(
            df_lstm[existing_lstm_cols],
            on="date",
            how="left",
        )
        lstm_null_rows = int(df_merged["pv_lstm_pred"].isna().sum())
    else:
        df_merged["pv_lstm_pred"] = None
        df_merged["wt_lstm_pred"] = None
        df_merged["total_lstm_pred"] = None
        lstm_null_rows = len(df_merged) if not lstm_available else 0

    # ── 4e. Merge TCN columns into merged df on date ──────────────────────
    tcn_available: bool = TCN_ARTIFACT_PATH.is_file()
    tcn_null_rows: int = 0

    if tcn_available:
        try:
            df_tcn: pd.DataFrame = pd.read_csv(TCN_ARTIFACT_PATH)
        except Exception as exc:
            logger.warning(
                "Failed to read TCN CSV, falling back to null columns: %s", exc
            )
            tcn_available = False
            df_tcn = pd.DataFrame()

    if tcn_available and not df_tcn.empty:
        tcn_cols: list[str] = [
            "date",
            "pv_tcn_pred",
            "wt_tcn_pred",
            "total_tcn_pred",
        ]
        existing_tcn_cols: list[str] = [
            c for c in tcn_cols if c in df_tcn.columns
        ]
        df_merged = df_merged.merge(
            df_tcn[existing_tcn_cols],
            on="date",
            how="left",
        )
        tcn_null_rows = int(df_merged["pv_tcn_pred"].isna().sum())
    else:
        df_merged["pv_tcn_pred"] = None
        df_merged["wt_tcn_pred"] = None
        df_merged["total_tcn_pred"] = None
        tcn_null_rows = len(df_merged) if not tcn_available else 0

    # ── 4f. Merge Transformer columns into merged df on date ───────────────
    transformer_available: bool = TRANSFORMER_ARTIFACT_PATH.is_file()
    transformer_null_rows: int = 0

    if transformer_available:
        try:
            df_trans: pd.DataFrame = pd.read_csv(TRANSFORMER_ARTIFACT_PATH)
        except Exception as exc:
            logger.warning(
                "Failed to read Transformer CSV, falling back to null columns: %s", exc
            )
            transformer_available = False
            df_trans = pd.DataFrame()

    if transformer_available and not df_trans.empty:
        transformer_cols: list[str] = [
            "date",
            "pv_transformer_hist_pred",
            "wt_transformer_hist_pred",
            "total_transformer_hist_pred",
        ]
        existing_trans_cols: list[str] = [
            c for c in transformer_cols if c in df_trans.columns
        ]
        df_merged = df_merged.merge(
            df_trans[existing_trans_cols],
            on="date",
            how="left",
        )
        transformer_null_rows = int(df_merged["pv_transformer_hist_pred"].isna().sum())
    else:
        df_merged["pv_transformer_hist_pred"] = None
        df_merged["wt_transformer_hist_pred"] = None
        df_merged["total_transformer_hist_pred"] = None
        transformer_null_rows = len(df_merged) if not transformer_available else 0

    # ── 4g. Merge GRU columns into merged df on date ───────────────────────
    gru_available: bool = GRU_ARTIFACT_PATH.is_file()
    gru_null_rows: int = 0

    if gru_available:
        try:
            df_gru: pd.DataFrame = pd.read_csv(GRU_ARTIFACT_PATH)
        except Exception as exc:
            logger.warning(
                "Failed to read GRU CSV, falling back to null columns: %s", exc
            )
            gru_available = False
            df_gru = pd.DataFrame()

    if gru_available and not df_gru.empty:
        gru_cols: list[str] = [
            "date",
            "pv_gru_pred",
            "wt_gru_pred",
            "total_gru_pred",
        ]
        existing_gru_cols: list[str] = [
            c for c in gru_cols if c in df_gru.columns
        ]
        df_merged = df_merged.merge(
            df_gru[existing_gru_cols],
            on="date",
            how="left",
        )
        gru_null_rows = int(df_merged["pv_gru_pred"].isna().sum())
    else:
        df_merged["pv_gru_pred"] = None
        df_merged["wt_gru_pred"] = None
        df_merged["total_gru_pred"] = None
        gru_null_rows = len(df_merged) if not gru_available else 0

    # ── 5. Ensure all comparison columns exist ────────────────────────────
    for col in COMPARISON_COLUMNS:
        if col not in df_merged.columns:
            df_merged[col] = None

    # ── 6. Build response ─────────────────────────────────────────────────
    response_df = df_merged[COMPARISON_COLUMNS].copy()

    valid_dlinear = response_df["pv_dlinear_pred"].notna()
    dlinear_first_valid_date = (
        str(response_df.loc[valid_dlinear, "date"].min())
        if dlinear_available and valid_dlinear.any()
        else None
    )
    dlinear_last_valid_date = (
        str(response_df.loc[valid_dlinear, "date"].max())
        if dlinear_available and valid_dlinear.any()
        else None
    )

    valid_bilstm = response_df["pv_bilstm_pred"].notna()
    bilstm_first_valid_date = (
        str(response_df.loc[valid_bilstm, "date"].min())
        if bilstm_available and valid_bilstm.any()
        else None
    )
    bilstm_last_valid_date = (
        str(response_df.loc[valid_bilstm, "date"].max())
        if bilstm_available and valid_bilstm.any()
        else None
    )

    valid_cnnlstm = response_df["pv_cnn_lstm_pred"].notna()
    cnnlstm_first_valid_date = (
        str(response_df.loc[valid_cnnlstm, "date"].min())
        if cnnlstm_available and valid_cnnlstm.any()
        else None
    )
    cnnlstm_last_valid_date = (
        str(response_df.loc[valid_cnnlstm, "date"].max())
        if cnnlstm_available and valid_cnnlstm.any()
        else None
    )

    valid_lstm = response_df["pv_lstm_pred"].notna()
    lstm_first_valid_date = (
        str(response_df.loc[valid_lstm, "date"].min())
        if lstm_available and valid_lstm.any()
        else None
    )
    lstm_last_valid_date = (
        str(response_df.loc[valid_lstm, "date"].max())
        if lstm_available and valid_lstm.any()
        else None
    )

    valid_tcn = response_df["pv_tcn_pred"].notna()
    tcn_first_valid_date = (
        str(response_df.loc[valid_tcn, "date"].min())
        if tcn_available and valid_tcn.any()
        else None
    )
    tcn_last_valid_date = (
        str(response_df.loc[valid_tcn, "date"].max())
        if tcn_available and valid_tcn.any()
        else None
    )

    valid_transformer = response_df["pv_transformer_hist_pred"].notna()
    transformer_first_valid_date = (
        str(response_df.loc[valid_transformer, "date"].min())
        if transformer_available and valid_transformer.any()
        else None
    )
    transformer_last_valid_date = (
        str(response_df.loc[valid_transformer, "date"].max())
        if transformer_available and valid_transformer.any()
        else None
    )

    valid_gru = response_df["pv_gru_pred"].notna()
    gru_first_valid_date = (
        str(response_df.loc[valid_gru, "date"].min())
        if gru_available and valid_gru.any()
        else None
    )
    gru_last_valid_date = (
        str(response_df.loc[valid_gru, "date"].max())
        if gru_available and valid_gru.any()
        else None
    )

    records: list[dict[str, Any]] = (
        response_df.astype(object)
        .where(pd.notna(response_df), None)
        .to_dict(orient="records")
    )

    return {
        "status": "ok",
        "purpose": "model_comparison",
        "production_model": "EnsembleWeightedAverage",
        "archived_models": ["DLinear"],
        "candidate_models": ["Bi-LSTM", "CNN-LSTM", "LSTM", "GRU", "TCN", "Transformer"],
        "unavailable_models": [],
        "source": {
            "ensemble": str(ARTIFACT_PATH),
            "dlinear": str(DLINEAR_ARTIFACT_PATH),
            "bilstm": str(BILSTM_ARTIFACT_PATH),
            "cnnlstm": str(CNNLSTM_ARTIFACT_PATH),
            "lstm": str(LSTM_ARTIFACT_PATH),
            "gru": str(GRU_ARTIFACT_PATH),
            "tcn": str(TCN_ARTIFACT_PATH),
            "transformer": str(TRANSFORMER_ARTIFACT_PATH),
        },
        "rows": len(df_merged),
        "columns": COMPARISON_COLUMNS,
        "records": records,
        "dlinear_available": dlinear_available,
        "dlinear_status": "archived_removed",
        "dlinear_first_valid_date": dlinear_first_valid_date,
        "dlinear_last_valid_date": dlinear_last_valid_date,
        "dlinear_null_rows": dlinear_null_rows,
        "bilstm_available": bilstm_available,
        "bilstm_status": "candidate_comparison",
        "bilstm_first_valid_date": bilstm_first_valid_date,
        "bilstm_last_valid_date": bilstm_last_valid_date,
        "bilstm_null_rows": bilstm_null_rows,
        "cnnlstm_available": cnnlstm_available,
        "cnnlstm_status": "candidate_comparison",
        "cnnlstm_first_valid_date": cnnlstm_first_valid_date,
        "cnnlstm_last_valid_date": cnnlstm_last_valid_date,
        "cnnlstm_null_rows": cnnlstm_null_rows,
        "lstm_available": lstm_available,
        "lstm_status": "candidate",
        "lstm_first_valid_date": lstm_first_valid_date,
        "lstm_last_valid_date": lstm_last_valid_date,
        "lstm_null_rows": lstm_null_rows,
        "tcn_available": tcn_available,
        "tcn_status": "candidate",
        "tcn_first_valid_date": tcn_first_valid_date,
        "tcn_last_valid_date": tcn_last_valid_date,
        "tcn_null_rows": tcn_null_rows,
        "transformer_available": transformer_available,
        "transformer_status": "candidate",
        "transformer_first_valid_date": transformer_first_valid_date,
        "transformer_last_valid_date": transformer_last_valid_date,
        "transformer_null_rows": transformer_null_rows,
        "gru_available": gru_available,
        "gru_status": "candidate",
        "gru_first_valid_date": gru_first_valid_date,
        "gru_last_valid_date": gru_last_valid_date,
        "gru_null_rows": gru_null_rows,
    }
