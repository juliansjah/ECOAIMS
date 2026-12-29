"""Tes ai_forecast/compare/hybrid_load.py (gerbang b2: ramalan beban hibrida per horizon)."""

import numpy as np
import pandas as pd

from ai_forecast.compare import hybrid_load as hl

IDX = pd.date_range("2026-06-01", periods=48, freq="1h")
COLS = ["y_load_kw_h01", "y_load_kw_h02"]


def _frames(seed=0):
    rng = np.random.default_rng(seed)
    y = pd.DataFrame(rng.normal(5, 1, (48, 2)), index=IDX, columns=COLS)
    # model bagus di h01, buruk di h02; pembanding sedang di keduanya
    p = y.copy(); p["y_load_kw_h01"] += 0.1; p["y_load_kw_h02"] += 2.0
    b = y + 0.5
    return y, p, b


def test_pilihan_per_horizon_dari_validasi():
    y, p, b = _frames()
    assert hl.choose_per_horizon(y, p, b) == {"y_load_kw_h01": "model", "y_load_kw_h02": "baseline"}
    b2 = b.copy(); b2["y_load_kw_h02"] = np.nan
    assert hl.choose_per_horizon(y, p, b2)["y_load_kw_h02"] == "baseline"   # tanpa pasangan -> pembanding


def test_hibrida_dinilai_di_pasangan_sama():
    y, p, b = _frames(1)
    choice = {"y_load_kw_h01": "model", "y_load_kw_h02": "baseline"}
    b.iloc[:4, 0] = np.nan                                # pasangan tanpa pembanding tidak dihitung
    r = hl.evaluate_hybrid(y, p, b, choice)
    assert r["n_pairs"] == 48 * 2 - 4
    assert abs(r["hybrid_mae"] - (0.1 * 44 + 0.5 * 48) / 92) < 1e-9
    assert abs(r["baseline_mae"] - 0.5) < 1e-9 and r["hybrid_beats_baseline"] and not r["model_beats_baseline"]
    assert r["horizons_model"] == ["h01"]


def test_best_per_task_dan_markdown():
    res = {"generated_at": "x", "models": {
        "model1_xgboost": {"nowcast": {"model_mae": 1.2, "hybrid_mae": 1.1, "baseline_mae": 1.3,
                                       "hybrid_beats_baseline": True, "horizons_model": ["h01"], "n_pairs": 10},
                           "dayahead": {"error": "bundle belum ada"}},
        "model5_mlp": {"nowcast": {"model_mae": 2.0, "hybrid_mae": 1.25, "baseline_mae": 1.3,
                                   "hybrid_beats_baseline": True, "horizons_model": [], "n_pairs": 10}}}}
    best = hl.best_per_task(res)
    assert best["nowcast"]["model"] == "model1_xgboost" and "dayahead" not in best
    res["best"] = best
    md = hl.to_markdown(res)
    assert "| model1_xgboost | 1.200 | 1.100 | 1.300 | ya | h01 |" in md and "bundle belum ada" in md


def test_best_per_task_dipilih_dari_validasi():
    # MLP lebih baik di UJI, tetapi XGBoost lebih baik di VALIDASI -> XGBoost yang dipilih (uji tersegel)
    res = {"models": {
        "model1_xgboost": {"nowcast": {"model_mae": 1.2, "hybrid_mae": 1.20, "baseline_mae": 1.3, "val_hybrid_mae": 0.9,
                                       "hybrid_beats_baseline": True, "horizons_model": ["h01"], "n_pairs": 10}},
        "model5_mlp": {"nowcast": {"model_mae": 1.1, "hybrid_mae": 1.05, "baseline_mae": 1.3, "val_hybrid_mae": 1.0,
                                   "hybrid_beats_baseline": True, "horizons_model": ["h01"], "n_pairs": 10}}}}
    best = hl.best_per_task(res)
    assert best["nowcast"]["model"] == "model1_xgboost"
    assert best["nowcast"]["selection_fold"] == "val" and best["nowcast"]["hybrid_mae"] == 1.20
