"""Test item 2.20 -- script pembanding 5 model (ai_forecast/compare/compare_forecast_models.py)."""

import json

import pandas as pd
import pytest

from ai_forecast.compare import compare_forecast_models as cmp
from ai_forecast.features import forecast_schema as fs


def _block(mae, n=100):
    return {"mae": mae, "rmse": mae * 1.3, "r2": 1 - mae / 10, "n": n}


def _metrics(number, name, temp_mae, load_mae):
    """File metrics sintetis dgn struktur persis evaluation.write_metrics_json."""
    res = {}
    for task in fs.TASKS:
        res[task] = {}
        for v, mae in (("temp", temp_mae), ("load", load_mae)):
            per_h = {f"h{h:02d}": _block(mae * (1 + 0.05 * h)) for h in fs.HORIZONS[task]}
            r = {"pooled": _block(mae), "per_horizon": per_h,
                 "baselines": {"persistence": {"baseline": _block(3.0), "model_on_same_pairs": _block(mae)},
                               "seasonal_naive": {"baseline": _block(0.9), "model_on_same_pairs": _block(mae)}},
                 "unit": fs.TARGETS[v].unit}
            if task == "dayahead":
                r["issue_20_00"] = {"pooled": _block(mae * 0.9), "n_issues": 10}
            res[task][v] = r
    return {"model_number": number, "model_name": name, "algorithm": f"algo {number}",
            "evaluated_on": "test", "headline": {}, "results": res}


FIVE = [(1, "model1_xgboost", 0.47, 1.84), (2, "model2_lightgbm", 0.47, 1.71), (3, "model3_lstm", 0.47, 2.91),
        (4, "model4_prophet", 0.73, 1.64), (5, "model5_mlp", 0.45, 2.35)]


@pytest.fixture()
def metrics_dir(tmp_path):
    for n, name, t, l in FIVE:
        (tmp_path / f"metrics_{name}.json").write_text(json.dumps(_metrics(n, name, t, l)), encoding="utf-8")
    (tmp_path / "metrics_modelX_rusak.json").write_text("{bukan json", encoding="utf-8")   # harus dilewati
    return tmp_path


def test_load_all_five_sorted(metrics_dir):
    with pytest.warns(UserWarning):   # file rusak dilaporkan, tidak menghentikan
        ms = cmp.load_metrics(metrics_dir)
    assert [m["model_number"] for m in ms] == [1, 2, 3, 4, 5]
    assert cmp.check_complete(ms) == []


def test_table_has_all_models_side_by_side(metrics_dir):
    ms = cmp.load_metrics(metrics_dir)
    t = cmp.comparison_table(ms, "dayahead")
    assert len(t) == 5                                              # WAJIB 5 model berdampingan
    assert list(t.columns[:7]) == ["algorithm", "temp_MAE", "temp_RMSE", "temp_R2", "temp_n", "load_MAE", "load_RMSE"]
    assert t.loc["#5 model5_mlp", "temp_MAE"] == pytest.approx(0.45)
    assert t.loc["#4 model4_prophet", "load_MAE"] == pytest.approx(1.64)
    # angka dibaca apa adanya dari file, tidak dihitung ulang
    assert t.loc["#1 model1_xgboost", "temp_RMSE"] == pytest.approx(0.47 * 1.3)


def test_best_and_ranking(metrics_dir):
    ms = cmp.load_metrics(metrics_dir)
    t = cmp.comparison_table(ms, "dayahead")
    best = cmp.best_per_column(t)
    assert best["temp_MAE"] == "#5 model5_mlp" and best["load_MAE"] == "#4 model4_prophet"
    assert best["temp_R2"] == "#5 model5_mlp"                       # R2: terbesar = terbaik
    assert cmp.ranking(t, "load")[:2] == ["#4 model4_prophet", "#2 model2_lightgbm"]
    txt = cmp.format_table(t, cmp.baseline_table(ms, "dayahead"))
    assert "0.450 *" in txt and "0.470 *" not in txt and "baseline seasonal-naive" in txt
    assert "SUHU R2 |" in txt or "SUHU R2" in txt                   # R2 tanpa satuan


def test_per_horizon_and_issue_20(metrics_dir):
    ms = cmp.load_metrics(metrics_dir)
    ph = cmp.per_horizon_table(ms, "dayahead", "temp")
    assert ph.shape == (24, 5) and ph.index[0] == "h01"
    t20 = cmp.comparison_table(ms, "dayahead", pooled_key="issue_20_00")
    assert t20.loc["#5 model5_mlp", "temp_MAE"] == pytest.approx(0.45 * 0.9)
    tn = cmp.comparison_table(ms, "nowcast", pooled_key="issue_20_00")   # nowcast tidak punya subset 20:00
    assert tn["temp_MAE"].isna().all()


def test_missing_model_is_reported(tmp_path):
    for n, name, t, l in FIVE[:4]:
        (tmp_path / f"metrics_{name}.json").write_text(json.dumps(_metrics(n, name, t, l)))
    ms = cmp.load_metrics(tmp_path)
    assert cmp.check_complete(ms) == [5]
    md, summary = cmp.build_report(ms)
    assert "belum lengkap 5 model" in md and summary["missing_model_numbers"] == [5]
    assert cmp.main(["--metrics-dir", str(tmp_path), "--out", str(tmp_path / "o")]) == 0
    assert cmp.main(["--metrics-dir", str(tmp_path), "--out", str(tmp_path / "o"), "--strict"]) == 2


def test_cli_writes_outputs(metrics_dir, tmp_path, capsys):
    out = tmp_path / "compare"
    with pytest.warns(UserWarning):
        assert cmp.main(["--metrics-dir", str(metrics_dir), "--out", str(out), "--strict"]) == 0
    printed = capsys.readouterr().out
    assert "DAY-AHEAD" in printed and printed.index("DAY-AHEAD") < printed.index("NOWCAST")   # tabel utama dulu
    assert all(f"#{n} {name}" in printed for n, name, _, _ in FIVE)
    assert (out / "compare_forecast_models.md").exists()
    s = json.loads((out / "compare_forecast_models.json").read_text(encoding="utf-8"))
    assert s["n_models"] == 5 and s["missing_model_numbers"] == []
    assert s["ranking"]["dayahead"]["temp"][0] == "#5 model5_mlp"
    csv = pd.read_csv(out / "compare_dayahead.csv", index_col=0)
    assert len(csv) == 7                                             # 5 model + 2 baseline
    assert (out / "per_horizon_nowcast_load.csv").exists()


def test_empty_dir_returns_1(tmp_path):
    assert cmp.main(["--metrics-dir", str(tmp_path), "--out", str(tmp_path / "o")]) == 1
