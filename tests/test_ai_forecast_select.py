"""Test item 2.21 -- pemilihan model otomatis (ai_forecast/compare/select_best_model.py).

Memakai file metrics sintetis berstruktur persis evaluation.write_metrics_json, jadi tidak butuh
artefak asli. Angka sintetis meniru pola hasil TEST asli: suhu dimenangkan MLP, beban Prophet
(belum mengalahkan seasonal-naive), peramal tunggal LightGBM.
"""

import json

import pytest

from ai_forecast.compare import select_best_model as sb
from ai_forecast.features import forecast_schema as fs


def _block(mae, rmse=None, r2=None, n=100):
    return {"mae": mae, "rmse": rmse if rmse is not None else mae * 1.3,
            "r2": r2 if r2 is not None else 1 - mae / 10, "n": n}


def _metrics(number, name, temp, load, base_temp=0.61, base_load=1.325):
    """temp/load = (mae, rmse, r2, mae_pada_pasangan_baseline)."""
    res = {}
    for task in fs.TASKS:
        res[task] = {}
        for v, (mae, rmse, r2, same), base in (("temp", temp, base_temp), ("load", load, base_load)):
            res[task][v] = {
                "pooled": _block(mae, rmse, r2),
                "per_horizon": {f"h{h:02d}": _block(mae) for h in fs.HORIZONS[task]},
                "baselines": {"persistence": {"baseline": _block(3.0), "model_on_same_pairs": _block(same)},
                              "seasonal_naive": {"baseline": _block(base), "model_on_same_pairs": _block(same)}},
                "unit": fs.TARGETS[v].unit,
            }
    return {"model_number": number, "model_name": name, "algorithm": f"algo {number}",
            "evaluated_on": "test", "results": res}


FIVE = [
    _metrics(1, "model1_xgboost", (0.469, 0.636, 0.943, 0.47), (1.838, 2.366, 0.779, 1.88)),
    _metrics(2, "model2_lightgbm", (0.467, 0.634, 0.943, 0.467), (1.712, 2.209, 0.807, 1.75)),
    _metrics(3, "model3_lstm", (0.468, 0.629, 0.944, 0.468), (2.914, 3.700, 0.460, 2.95)),
    _metrics(4, "model4_prophet", (0.726, 0.982, 0.863, 0.73), (1.642, 2.118, 0.823, 1.679)),
    _metrics(5, "model5_mlp", (0.449, 0.613, 0.947, 0.449), (2.351, 3.110, 0.618, 2.40)),
]


def test_per_variable_winners_follow_rank_rule():
    sel = sb.select(FIVE, fold="test")
    assert sel["models_for_mpc"] == {"temp": "model5_mlp", "load": "model4_prophet"}
    assert sel["winners_per_variable"]["temp"]["beats_baseline"] is True
    assert sel["winners_per_variable"]["load"]["beats_baseline"] is False


def test_rank_scores_are_mean_of_three_ranks():
    rows = sb.rank_variable(FIVE, "temp", fold="test")
    best = rows[0]
    assert best["model_name"] == "model5_mlp"
    assert best["score"] == pytest.approx((best["rank_mae"] + best["rank_rmse"] + best["rank_r2"]) / 3)
    assert [r["position"] for r in rows] == [1, 2, 3, 4, 5]
    assert rows[-1]["model_name"] == "model4_prophet"


def test_warning_when_winner_does_not_beat_baseline():
    sel = sb.select(FIVE, fold="test")
    assert any("beban listrik" in w and "BELUM" in w for w in sel["warnings"])
    assert not any("suhu luar" in w for w in sel["warnings"])


def test_single_strategy_uses_relative_skill():
    sel = sb.select(FIVE, "single", fold="test")
    assert sel["single_forecaster"] == "model2_lightgbm"
    assert sel["models_for_mpc"] == {"temp": "model2_lightgbm", "load": "model2_lightgbm"}
    top = sel["ranking_single"][0]
    assert top["mean_relative_skill"] == pytest.approx((0.467 / 0.61 + 1.75 / 1.325) / 2)


def test_unknown_strategy_rejected():
    with pytest.raises(ValueError):
        sb.select(FIVE, "terserah", fold="test")


def test_tie_broken_by_mae_then_model_number():
    a = _metrics(1, "model_a", (0.5, 0.6, 0.9, 0.5), (1.0, 1.0, 0.9, 1.0))
    b = _metrics(2, "model_b", (0.5, 0.6, 0.9, 0.5), (1.0, 1.0, 0.9, 1.0))
    rows = sb.rank_variable([b, a], "temp", fold="test")
    assert [r["model_name"] for r in rows] == ["model_a", "model_b"]


def test_incomplete_set_gives_warning_but_still_selects():
    sel = sb.select(FIVE[:3], fold="test")
    assert sel["missing_model_numbers"] == [4, 5]
    assert sel["warnings"][0].startswith("Belum lengkap")
    assert sel["models_for_mpc"]["temp"] in {"model1_xgboost", "model2_lightgbm", "model3_lstm"}


def test_write_selection_roundtrip(tmp_path):
    sel = sb.select(FIVE, fold="test")
    path = sb.write_selection(sel, tmp_path)
    assert path.name == sb.OUT_NAME
    again = json.loads(path.read_text(encoding="utf-8"))
    assert again["models_for_mpc"] == sel["models_for_mpc"]
    assert again["item"] == "2.21"


# --- revisi Des 2026: pemilihan bawaan di fold VALIDASI, fold uji tersegel -----------------------------
def _with_val(tmp_path, val_mae):
    """Salin FIVE dan tulis train_summary.json (metrik validasi) per model di tmp_path."""
    out = []
    for m in FIVE:
        m = json.loads(json.dumps(m))
        m["_dir"] = str(tmp_path)
        d = tmp_path / m["model_name"]
        d.mkdir(exist_ok=True)
        summ = {}
        for task in fs.TASKS:
            for v in ("temp", "load"):
                mae = val_mae[m["model_name"]][v]
                summ[f"{task}_{v}"] = {"val_mean_over_horizons": {"mae": mae, "rmse": mae * 1.3, "r2": 1 - mae / 10}}
        (d / "train_summary.json").write_text(json.dumps(summ), encoding="utf-8")
        out.append(m)
    return out


def test_default_fold_is_validation_and_ignores_test(tmp_path):
    # di VALIDASI XGBoost terbaik untuk suhu dan LightGBM untuk beban, berlawanan dengan urutan di UJI
    val = {"model1_xgboost": {"temp": 0.40, "load": 1.6}, "model2_lightgbm": {"temp": 0.45, "load": 1.4},
           "model3_lstm": {"temp": 0.47, "load": 2.2}, "model4_prophet": {"temp": 0.77, "load": 1.7},
           "model5_mlp": {"temp": 0.46, "load": 1.8}}
    metrics = _with_val(tmp_path, val)
    sel = sb.select(metrics)
    assert sel["selection_fold"] == "val"
    assert sel["models_for_mpc"] == {"temp": "model1_xgboost", "load": "model2_lightgbm"}
    # angka uji tetap dilaporkan untuk pemenang, tetapi tidak menentukan pemenang
    assert sel["winners_per_variable"]["temp"]["test_mae"] == pytest.approx(0.469)
    assert sel["winners_per_variable"]["temp"]["mae"] == pytest.approx(0.40)


def test_validation_fold_without_summary_selects_nothing():
    sel = sb.select(FIVE)
    assert sel["models_for_mpc"] == {}
