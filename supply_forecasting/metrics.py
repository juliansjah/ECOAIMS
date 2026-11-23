"""
Metrics Utility untuk Forecasting Supply (PV & WT)
===================================================

Modul ini menyediakan fungsi metrik evaluasi regresi yang digunakan
pada tahap training dan validasi model Forecasting Supply.

Semua fungsi menerima input dalam format list, numpy array, atau pandas
Series dan mengembalikan nilai float skalar.

Metrik yang tersedia:
  1. MAE    — Mean Absolute Error
  2. RMSE   — Root Mean Squared Error
  3. nRMSE  — Normalized RMSE (oleh mean aktual), aman terhadap zero-division
  4. MAPE   — Mean Absolute Percentage Error (safe variant)
  5. sMAPE  — Symmetric Mean Absolute Percentage Error
  6. R²     — Coefficient of Determination
  7. Bias   — Mean Error (rata-rata selisih prediksi − aktual)

Sklearn tersedia di proyek ini (scikit-learn>=1.5.0 di requirements.txt),
digunakan untuk MAE, RMSE, dan R². Semua fungsi lain dihitung secara
manual dengan numpy untuk transparansi dan portabilitas.
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

# ── Konversi input ke numpy array float ─────────────────────────────────


def _to_float_array(y: Any) -> np.ndarray:
    """Konversi input ke numpy array float64 (safe wrapper).

    Parameters
    ----------
    y : Any
        Input: list, tuple, numpy array, atau pandas Series.

    Returns
    -------
    np.ndarray
        Array float64 1D.
    """
    arr = np.asarray(y, dtype=float)
    if arr.ndim > 2:
        arr = arr.ravel()
    return arr.ravel()


# ═══════════════════════════════════════════════════════════════════════
# 1. sMAPE — Symmetric Mean Absolute Percentage Error
# ═══════════════════════════════════════════════════════════════════════
def smape(y_true: Any, y_pred: Any) -> float:
    """Hitung Symmetric Mean Absolute Percentage Error.

    ``sMAPE = 200/n × Σ |y_pred − y_true| / (|y_true| + |y_pred|)``

    Rentang: 0% – 200%. Nilai lebih kecil = lebih akurat.

    Notes
    -----
    - Denominator di-clip ke epsilon untuk menghindari zero-division.
    - Formula ini sesuai dengan yang digunakan di M4-competition.
    """
    y_true = _to_float_array(y_true)
    y_pred = _to_float_array(y_pred)

    denominator = np.abs(y_true) + np.abs(y_pred)
    denominator = np.maximum(denominator, np.finfo(float).eps)

    return float(np.mean(200.0 * np.abs(y_pred - y_true) / denominator))


# ═══════════════════════════════════════════════════════════════════════
# 2. MAPE Safe — aman terhadap aktual nol
# ═══════════════════════════════════════════════════════════════════════
def mape_safe(y_true: Any, y_pred: Any) -> float:
    """Hitung MAPE dengan proteksi terhadap aktual nol.

    Points dengan ``|y_true| < epsilon`` dikeluarkan dari perhitungan.

    ``MAPE = 100/n × Σ |(y_true − y_pred) / y_true|``
    (hanya untuk sample dengan y_true != 0)
    """
    y_true = _to_float_array(y_true)
    y_pred = _to_float_array(y_pred)

    mask = np.abs(y_true) >= np.finfo(float).eps
    n_valid = mask.sum()

    if n_valid == 0:
        logger.warning("mape_safe: semua nilai aktual adalah nol — returning NaN")
        return float("nan")

    pct_error = np.abs((y_true[mask] - y_pred[mask]) / y_true[mask])
    return float(np.mean(100.0 * pct_error))


# ═══════════════════════════════════════════════════════════════════════
# 3. regression_metrics — metrik lengkap dalam satu dict
# ═══════════════════════════════════════════════════════════════════════
def regression_metrics(
    y_true: Any,
    y_pred: Any,
    prefix: str = "",
) -> dict[str, float]:
    """Hitung semua metrik regresi dan kembalikan sebagai dict.

    Parameters
    ----------
    y_true : array-like
        Nilai aktual.
    y_pred : array-like
        Nilai prediksi.
    prefix : str, optional
        Prefix untuk key output (misal ``"pv_"``).

    Returns
    -------
    dict[str, float]
        Dict dengan keys:
        ``{prefix}mae``, ``{prefix}rmse``, ``{prefix}nrmse``,
        ``{prefix}mape_safe``, ``{prefix}smape``, ``{prefix}r2``,
        ``{prefix}bias``.

    Notes
    -----
    nRMSE: ``= RMSE / |mean(y_true)|``. Jika mean(y_true) ≈ 0, return NaN.
    Bias: ``= mean(y_pred − y_true)``. Positif = overestimate.
    """
    y_true = _to_float_array(y_true)
    y_pred = _to_float_array(y_pred)

    # ── Gunakan sklearn jika tersedia ──────────────────────────────────
    try:
        from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

        mae = float(mean_absolute_error(y_true, y_pred))
        rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
        r2 = float(r2_score(y_true, y_pred))

    except ImportError:
        # Fallback numpy-only
        logger.info("sklearn tidak tersedia — menggunakan fallback numpy")
        abs_error = np.abs(y_pred - y_true)
        sq_error = (y_pred - y_true) ** 2

        mae = float(np.mean(abs_error))
        rmse = float(np.sqrt(np.mean(sq_error)))

        ss_res = np.sum(sq_error)
        ss_tot = np.sum((y_true - np.mean(y_true)) ** 2)
        r2 = float(1.0 - ss_res / ss_tot) if ss_tot > np.finfo(float).eps else float("nan")

    # ── nRMSE ──────────────────────────────────────────────────────────
    mean_true = float(np.mean(y_true))
    if abs(mean_true) > np.finfo(float).eps:
        nrmse = rmse / abs(mean_true)
    else:
        nrmse = float("nan")

    # ── MAPE safe ──────────────────────────────────────────────────────
    _mape = mape_safe(y_true, y_pred)

    # ── sMAPE ──────────────────────────────────────────────────────────
    _smape = smape(y_true, y_pred)

    # ── Bias ───────────────────────────────────────────────────────────
    bias = float(np.mean(y_pred - y_true))

    metrics = {
        f"{prefix}mae": mae,
        f"{prefix}rmse": rmse,
        f"{prefix}nrmse": nrmse,
        f"{prefix}mape_safe": _mape,
        f"{prefix}smape": _smape,
        f"{prefix}r2": r2,
        f"{prefix}bias": bias,
    }

    logger.debug(
        "Metrics computed (prefix=%s): MAE=%.4f, RMSE=%.4f, R²=%.4f, MAPE=%.2f%%, sMAPE=%.2f%%",
        prefix,
        mae,
        rmse,
        r2,
        _mape if not np.isnan(_mape) else 0.0,
        _smape,
    )
    return metrics


# ═══════════════════════════════════════════════════════════════════════
# 4. make_metrics_row — satu baris untuk DataFrame hasil
# ═══════════════════════════════════════════════════════════════════════
def make_metrics_row(
    model_name: str,
    target_name: str,
    y_true: Any,
    y_pred: Any,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Buat satu baris dict siap dikonversi ke DataFrame hasil evaluasi.

    Parameters
    ----------
    model_name : str
        Nama model (misal ``"LGBM"``, ``"DLinear"``, ``"TCN"``).
    target_name : str
        Nama target (misal ``"pv_physical_kWh_day"``, ``"wt_physical_kWh_day"``).
    y_true : array-like
        Nilai aktual.
    y_pred : array-like
        Nilai prediksi.
    extra : dict, optional
        Kolom tambahan untuk dict output (misal ``{"dataset": "test"}``).

    Returns
    -------
    dict
        Baris dengan keys:
        ``model_name``, ``target_name``, ditambah semua metrik dari
        ``regression_metrics()`` tanpa prefix, dan ``extra`` (jika ada).
    """
    metrics = regression_metrics(y_true, y_pred, prefix="")

    row: dict[str, Any] = {
        "model_name": model_name,
        "target_name": target_name,
        **metrics,
    }

    if extra:
        row.update(extra)

    return row


# ═══════════════════════════════════════════════════════════════════════
# 5. Fungsi bantuan individual (optional, untuk penggunaan terpisah)
# ═══════════════════════════════════════════════════════════════════════
def mae(y_true: Any, y_pred: Any) -> float:
    """Mean Absolute Error."""
    try:
        from sklearn.metrics import mean_absolute_error
        return float(mean_absolute_error(y_true, y_pred))
    except ImportError:
        y_true, y_pred = _to_float_array(y_true), _to_float_array(y_pred)
        return float(np.mean(np.abs(y_pred - y_true)))


def rmse(y_true: Any, y_pred: Any) -> float:
    """Root Mean Squared Error."""
    try:
        from sklearn.metrics import mean_squared_error
        return float(np.sqrt(mean_squared_error(y_true, y_pred)))
    except ImportError:
        y_true, y_pred = _to_float_array(y_true), _to_float_array(y_pred)
        return float(np.sqrt(np.mean((y_pred - y_true) ** 2)))


def r2_score_custom(y_true: Any, y_pred: Any) -> float:
    """R² Score (Coefficient of Determination)."""
    try:
        from sklearn.metrics import r2_score
        return float(r2_score(y_true, y_pred))
    except ImportError:
        y_true, y_pred = _to_float_array(y_true), _to_float_array(y_pred)
        ss_res = np.sum((y_pred - y_true) ** 2)
        ss_tot = np.sum((y_true - np.mean(y_true)) ** 2)
        if ss_tot > np.finfo(float).eps:
            return float(1.0 - ss_res / ss_tot)
        return float("nan")


def bias_metric(y_true: Any, y_pred: Any) -> float:
    """Mean Error (bias): positif = overestimate, negatif = underestimate."""
    y_true, y_pred = _to_float_array(y_true), _to_float_array(y_pred)
    return float(np.mean(y_pred - y_true))