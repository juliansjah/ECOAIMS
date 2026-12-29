"""
ai_forecast/stats_eval.py
=========================
Metrik evaluasi tambahan dan uji statistik untuk mendukung klaim perbandingan (revisi reviewer Des 2026).

Isi
  metrics_ext        MAE, RMSE, bias (prediksi - aktual), MAPE (aktual >= batas), n
  dm_test            uji Diebold-Mariano dengan koreksi Harvey-Leybourne-Newbold (HLN) untuk horizon h
  block_bootstrap_ci selang kepercayaan rata-rata deret berautokorelasi (moving block bootstrap)
  cluster_bootstrap_ci selang kepercayaan rata-rata dengan resampling per kelompok (mis. per hari)
  wilson_ci          selang kepercayaan proporsi (mis. tingkat persetujuan operator)
  welch_test         uji t Welch dua sampel independen + selang kepercayaan selisih rata-rata
  acf, ljung_box     autokorelasi residual dan uji Ljung-Box
  conformal_halfwidth, coverage   interval prediksi split-conformal dari residual VALIDASI

Semua fungsi hanya memakai numpy/scipy (statsmodels tidak wajib).
"""
from __future__ import annotations

import numpy as np
from scipy import stats


def _clean(*arrs):
    a = [np.asarray(x, dtype=float) for x in arrs]
    ok = np.ones(len(a[0]), dtype=bool)
    for x in a:
        ok &= np.isfinite(x)
    return [x[ok] for x in a]


def metrics_ext(y_true, y_pred, mape_min: float = 1.0) -> dict:
    """MAE, RMSE, bias (rata-rata prediksi - aktual), MAPE (%) untuk |aktual| >= mape_min, dan n."""
    y, p = _clean(y_true, y_pred)
    if len(y) == 0:
        return {"mae": None, "rmse": None, "bias": None, "mape_pct": None, "n": 0}
    e = p - y
    m = np.abs(y) >= mape_min
    return {"mae": float(np.mean(np.abs(e))), "rmse": float(np.sqrt(np.mean(e ** 2))), "bias": float(np.mean(e)),
            "mape_pct": float(100 * np.mean(np.abs(e[m]) / np.abs(y[m]))) if m.any() else None, "n": int(len(y))}


def _lrv(d: np.ndarray, lags: int) -> float:
    """Varians jangka panjang (Newey-West, kernel Bartlett)."""
    d = d - d.mean()
    n = len(d)
    v = float(np.dot(d, d) / n)
    for k in range(1, min(lags, n - 1) + 1):
        w = 1 - k / (lags + 1)
        v += 2 * w * float(np.dot(d[k:], d[:-k]) / n)
    return v


def dm_test(e_model, e_base, h: int = 1, power: int = 1) -> dict:
    """Uji Diebold-Mariano H0: akurasi sama. d = |e_model|^p - |e_base|^p.
    Statistik dikoreksi HLN dan dibandingkan dengan distribusi t (n-1). mean_diff < 0 berarti model lebih baik."""
    a, b = _clean(e_model, e_base)
    d = np.abs(a) ** power - np.abs(b) ** power
    n = len(d)
    if n < 10:
        return {"dm": None, "p_value": None, "mean_diff": None, "n": n}
    lrv = _lrv(d, max(h - 1, 0) if h > 1 else 0)
    if lrv <= 0:
        lrv = float(np.var(d)) or 1e-12
    dm = d.mean() / np.sqrt(lrv / n)
    k = np.sqrt((n + 1 - 2 * h + h * (h - 1) / n) / n)
    dm_hln = float(dm * k)
    p = float(2 * stats.t.sf(abs(dm_hln), df=n - 1))
    return {"dm": dm_hln, "p_value": p, "mean_diff": float(d.mean()), "n": int(n)}


def block_bootstrap_ci(x, block: int = 24, n_boot: int = 2000, alpha: float = 0.05, seed: int = 0) -> tuple:
    """Selang kepercayaan (1-alpha) rata-rata x dengan moving block bootstrap (x berurutan waktu)."""
    (x,) = _clean(x)
    n = len(x)
    if n == 0:
        return (None, None)
    block = max(1, min(block, n))
    rng = np.random.default_rng(seed)
    nb = int(np.ceil(n / block))
    starts = rng.integers(0, n - block + 1, size=(n_boot, nb))
    idx = (starts[..., None] + np.arange(block)).reshape(n_boot, -1)[:, :n]
    means = x[idx].mean(axis=1)
    return (float(np.quantile(means, alpha / 2)), float(np.quantile(means, 1 - alpha / 2)))


def block_bootstrap_ratio_ci(num, den, block: int = 24, n_boot: int = 2000, alpha: float = 0.05, seed: int = 0) -> tuple:
    """Selang kepercayaan sum(num)/sum(den) dengan moving block bootstrap atas urutan waktu
    (mis. num = jumlah selisih |galat| per waktu asal, den = jumlah pasangan per waktu asal)."""
    num, den = _clean(num, den)
    n = len(num)
    if n == 0:
        return (None, None)
    block = max(1, min(block, n))
    rng = np.random.default_rng(seed)
    nb = int(np.ceil(n / block))
    starts = rng.integers(0, n - block + 1, size=(n_boot, nb))
    idx = (starts[..., None] + np.arange(block)).reshape(n_boot, -1)[:, :n]
    r = num[idx].sum(axis=1) / np.maximum(den[idx].sum(axis=1), 1e-12)
    return (float(np.quantile(r, alpha / 2)), float(np.quantile(r, 1 - alpha / 2)))


def cluster_bootstrap_ci(values, groups, n_boot: int = 5000, alpha: float = 0.05, seed: int = 0, stat=np.mean) -> tuple:
    """Selang kepercayaan statistik dengan resampling kelompok utuh (mis. hari) agar autokorelasi di dalam
    kelompok tidak membuat selang terlalu sempit."""
    v = np.asarray(values, dtype=float)
    g = np.asarray(groups)
    keys = np.unique(g)
    parts = [v[g == k] for k in keys]
    rng = np.random.default_rng(seed)
    res = np.empty(n_boot)
    for i in range(n_boot):
        pick = rng.integers(0, len(parts), size=len(parts))
        res[i] = stat(np.concatenate([parts[j] for j in pick]))
    return (float(np.quantile(res, alpha / 2)), float(np.quantile(res, 1 - alpha / 2)))


def wilson_ci(k: int, n: int, alpha: float = 0.05) -> tuple:
    if n == 0:
        return (None, None)
    z = stats.norm.ppf(1 - alpha / 2)
    p = k / n
    den = 1 + z ** 2 / n
    c = (p + z ** 2 / (2 * n)) / den
    hw = z * np.sqrt(p * (1 - p) / n + z ** 2 / (4 * n ** 2)) / den
    return (float(c - hw), float(c + hw))


def welch_test(a, b, alpha: float = 0.05) -> dict:
    """Uji t Welch (a - b) dan selang kepercayaan selisih rata-rata."""
    (a,), (b,) = _clean(a), _clean(b)
    va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
    diff = float(a.mean() - b.mean())
    se = float(np.sqrt(va + vb))
    df = float((va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1)))
    t = diff / se
    q = stats.t.ppf(1 - alpha / 2, df)
    u = stats.mannwhitneyu(a, b, alternative="two-sided")
    return {"diff": diff, "ci": (diff - q * se, diff + q * se), "t": float(t), "df": df,
            "p_value": float(2 * stats.t.sf(abs(t), df)), "mannwhitney_p": float(u.pvalue),
            "n_a": int(len(a)), "n_b": int(len(b))}


def acf(x, nlags: int = 24) -> np.ndarray:
    (x,) = _clean(x)
    x = x - x.mean()
    den = float(np.dot(x, x))
    return np.array([1.0] + [float(np.dot(x[k:], x[:-k]) / den) for k in range(1, nlags + 1)])


def ljung_box(x, lags: int = 10) -> dict:
    (x,) = _clean(x)
    n = len(x)
    r = acf(x, lags)[1:]
    q = float(n * (n + 2) * np.sum(r ** 2 / (n - np.arange(1, lags + 1))))
    return {"q": q, "lags": lags, "p_value": float(stats.chi2.sf(q, lags)), "n": int(n)}


def conformal_halfwidth(abs_resid_val, level: float = 0.9) -> float:
    """Setengah lebar interval split-conformal dari |residual| VALIDASI (kuantil terkoreksi sampel hingga)."""
    (r,) = _clean(abs_resid_val)
    n = len(r)
    if n == 0:
        return float("nan")
    k = min(n, int(np.ceil((n + 1) * level)))
    return float(np.sort(r)[k - 1])


def coverage(y_true, y_pred, halfwidth: float) -> float:
    y, p = _clean(y_true, y_pred)
    return float(np.mean(np.abs(y - p) <= halfwidth)) if len(y) else float("nan")
