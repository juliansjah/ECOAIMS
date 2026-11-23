"""
ECOAIMS — Demand Energy Forecasting
metrics.py — Evaluation Metrics (ASHRAE G14 & IPMVP Option C)

Semua metrik dihitung pada skala fisik asli (inverse-transformed kWh/hour).
Tidak ada metrik yang dihitung pada data yang masih di-scale.

Referensi:
    ASHRAE Guideline 14-2014 — §4.1.2 (CV-RMSE, NMBE)
    IPMVP Option C (PLE)
    Hyndman & Athanasopoulos (2021) — sMAPE
"""
import numpy as np
from config import (
    ASHRAE_CV_RMSE_THRESHOLD, ASHRAE_NMBE_THRESHOLD,
    IPMVP_PLE_THRESHOLD, TARGET_R2_MIN
)


def rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Root Mean Squared Error."""
    return float(np.sqrt(np.mean((y_true - y_pred) ** 2)))


def mae(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Mean Absolute Error."""
    return float(np.mean(np.abs(y_true - y_pred)))


def mbe(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Mean Bias Error (positif = overprediksi, negatif = underprediksi)."""
    return float(np.mean(y_pred - y_true))


def r2(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Coefficient of Determination (R²)."""
    ss_res = np.sum((y_true - y_pred) ** 2)
    ss_tot = np.sum((y_true - np.mean(y_true)) ** 2)
    return float(1 - ss_res / ss_tot) if ss_tot > 0 else 0.0


def smape(y_true: np.ndarray, y_pred: np.ndarray, eps: float = 1e-8) -> float:
    """Symmetric Mean Absolute Percentage Error (robust terhadap nilai mendekati nol)."""
    denom = (np.abs(y_true) + np.abs(y_pred)) / 2 + eps
    return float(np.mean(np.abs(y_true - y_pred) / denom) * 100)


def cv_rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """CV(RMSE) — Coefficient of Variation of RMSE [ASHRAE G14].
    CV(RMSE) = RMSE / mean(y_true) * 100  [%]
    """
    mean_actual = np.mean(y_true)
    if mean_actual == 0:
        return float("inf")
    return float(rmse(y_true, y_pred) / mean_actual * 100)


def nmbe(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Normalized Mean Bias Error [ASHRAE G14].
    NMBE = MBE / mean(y_true) * 100  [%]
    """
    mean_actual = np.mean(y_true)
    if mean_actual == 0:
        return float("inf")
    return float(mbe(y_true, y_pred) / mean_actual * 100)


def peak_load_error(y_true: np.ndarray, y_pred: np.ndarray, top_pct: float = 0.05) -> float:
    """Peak Load Error (PLE) [IPMVP Option C].
    Dihitung pada 5% teratas beban aktual.
    PLE = |mean(y_pred_peak) - mean(y_true_peak)| / mean(y_true_peak) * 100  [%]
    """
    n_peak = max(1, int(len(y_true) * top_pct))
    peak_idx = np.argsort(y_true)[-n_peak:]
    y_true_peak = y_true[peak_idx]
    y_pred_peak = y_pred[peak_idx]
    mean_actual_peak = np.mean(y_true_peak)
    if mean_actual_peak == 0:
        return float("inf")
    return float(np.abs(np.mean(y_pred_peak) - mean_actual_peak) / mean_actual_peak * 100)


def compute_all_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    """Hitung semua metrik dan tentukan status ASHRAE compliance."""
    _cv_rmse = cv_rmse(y_true, y_pred)
    _nmbe    = nmbe(y_true, y_pred)
    _ple     = peak_load_error(y_true, y_pred)
    _r2      = r2(y_true, y_pred)

    ashrae_pass = (
        _cv_rmse <= ASHRAE_CV_RMSE_THRESHOLD
        and abs(_nmbe) <= ASHRAE_NMBE_THRESHOLD
        and _ple <= IPMVP_PLE_THRESHOLD
        and _r2 >= TARGET_R2_MIN
    )

    return {
        "rmse":          rmse(y_true, y_pred),
        "mae":           mae(y_true, y_pred),
        "mbe":           mbe(y_true, y_pred),
        "r2":            _r2,
        "smape":         smape(y_true, y_pred),
        "cv_rmse":       _cv_rmse,
        "nmbe":          _nmbe,
        "ple":           _ple,
        "ashrae_compliant": ashrae_pass,
        "ashrae_thresholds": {
            "cv_rmse_max": ASHRAE_CV_RMSE_THRESHOLD,
            "nmbe_abs_max": ASHRAE_NMBE_THRESHOLD,
            "ple_max": IPMVP_PLE_THRESHOLD,
            "r2_min": TARGET_R2_MIN,
        },
    }
