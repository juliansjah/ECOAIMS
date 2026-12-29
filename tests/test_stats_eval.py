"""Uji fungsi metrik dan uji statistik ai_forecast/stats_eval.py."""
import numpy as np
import pytest

from ai_forecast import stats_eval as se


def test_metrics_ext_bias_dan_mape():
    m = se.metrics_ext([10, 20, 0.5], [11, 18, 0.7], mape_min=1.0)
    assert m["bias"] == pytest.approx((1 - 2 + 0.2) / 3)
    assert m["mae"] == pytest.approx((1 + 2 + 0.2) / 3)
    assert m["mape_pct"] == pytest.approx(100 * (0.1 + 0.1) / 2)   # aktual 0,5 tidak ikut MAPE
    assert m["n"] == 3


def test_dm_mendeteksi_model_lebih_baik_dan_tidak_beda():
    rng = np.random.default_rng(1)
    e_base = rng.normal(0, 1.0, 2000)
    good = se.dm_test(rng.normal(0, 0.5, 2000), e_base, h=1)
    assert good["mean_diff"] < 0 and good["p_value"] < 0.001
    same = se.dm_test(rng.normal(0, 1.0, 2000), rng.normal(0, 1.0, 2000), h=6)
    assert same["p_value"] > 0.01


def test_wilson_dan_conformal():
    lo, hi = se.wilson_ci(28, 91)
    assert lo < 28 / 91 < hi and 0.2 < lo and hi < 0.45
    r = np.arange(1, 101, dtype=float)
    assert se.conformal_halfwidth(r, 0.9) == 91.0
    assert se.coverage([0, 0, 0, 0], [0.5, 1.5, -0.2, 3], 1.0) == 0.5


def test_ljung_box_white_noise_vs_ar1():
    rng = np.random.default_rng(2)
    wn = rng.normal(size=1000)
    ar = np.zeros(1000)
    for i in range(1, 1000):
        ar[i] = 0.8 * ar[i - 1] + wn[i]
    assert se.ljung_box(wn, 10)["p_value"] > 0.01
    assert se.ljung_box(ar, 10)["p_value"] < 1e-6
    assert se.acf(ar, 1)[1] == pytest.approx(0.8, abs=0.05)


def test_bootstrap_dan_welch():
    rng = np.random.default_rng(3)
    x = rng.normal(1.0, 1.0, 500)
    lo, hi = se.block_bootstrap_ci(x, block=10)
    assert lo < 1.0 < hi
    lo, hi = se.cluster_bootstrap_ci(x, np.repeat(np.arange(50), 10))
    assert lo < 1.0 < hi
    w = se.welch_test(rng.normal(0, 1, 40), rng.normal(1, 1, 40))
    assert w["diff"] < 0 and w["ci"][1] < 0 and w["p_value"] < 0.01
