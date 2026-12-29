"""Test item 2.21 -- data dashboard (ai_forecast/dashboard_data.py) dan router
api/routes/ai_forecast_dashboard.py (endpoint /api/v1/ai-forecast/*).

Router diuji pada aplikasi FastAPI kecil (bukan create_app) supaya tidak bergantung pada
middleware/auth; satu test terpisah memastikan router memang terdaftar di create_app (penyebab
404 yang pernah terjadi: router dan pendaftarannya tidak ikut di BE_NEW).
"""

import json

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai_forecast import dashboard_data as dd
from ai_forecast.features import forecast_schema as fs

from tests.test_ai_forecast_select import FIVE

MODELS = [m["model_name"] for m in FIVE]


def _predictions(name: str, offset: float) -> pd.DataFrame:
    rows = []
    t0s = pd.date_range("2024-12-01", periods=30 * 24, freq="1h")
    for task in fs.TASKS:
        for v in fs.VARIABLES:
            for h in (1, 6) if task == "nowcast" else (1, 24):
                actual = 28 + np.sin(np.arange(len(t0s)) / 24 * 2 * np.pi)
                rows.append(pd.DataFrame({
                    "model_name": name, "task": task, "variable": v, "unit": fs.TARGETS[v].unit,
                    "t0": t0s, "target_time": t0s + pd.Timedelta(hours=h), "horizon": h,
                    "actual": actual, "predicted": actual + offset}))
    return pd.concat(rows, ignore_index=True)


@pytest.fixture()
def art(tmp_path, monkeypatch):
    for m in FIVE:
        (tmp_path / f"metrics_{m['model_name']}.json").write_text(json.dumps(m), encoding="utf-8")
        # metrik validasi (pemilihan bawaan di fold val) disamakan dengan metrik uji sintetis
        (tmp_path / m["model_name"]).mkdir()
        summ = {f"{t}_{v}": {"val_mean_over_horizons": m["results"][t][v]["pooled"]}
                for t in fs.TASKS for v in fs.VARIABLES}
        (tmp_path / m["model_name"] / "train_summary.json").write_text(json.dumps(summ), encoding="utf-8")
    (tmp_path / "predictions").mkdir()
    for i, name in enumerate(MODELS[:4]):  # model #5 sengaja tanpa file prediksi
        _predictions(name, 0.1 * (i + 1)).to_csv(tmp_path / "predictions" / f"predictions_{name}.csv.gz",
                                                 index=False, compression="gzip")
    monkeypatch.setattr(dd, "ARTIFACTS_DIR", tmp_path)
    return tmp_path


@pytest.fixture()
def client(art):
    from api.routes.ai_forecast_dashboard import router
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_summary_has_five_models_and_baselines(art):
    s = dd.summary()
    assert s["n_models"] == 5
    rows = s["tables"]["dayahead"]["models"]
    assert {r["model_name"] for r in rows} == set(MODELS)
    mlp = next(r for r in rows if r["model_name"] == "model5_mlp")
    assert mlp["temp_mae"] == pytest.approx(0.449)
    assert s["tables"]["dayahead"]["baselines"]


def test_predictions_default_window_and_missing_model(art):
    p = dd.predictions("dayahead", "temp", 24)
    assert p["missing_models"] == ["model5_mlp"]
    assert len(p["series"]) == 4
    w0, w1 = pd.Timestamp(p["window"]["start"]), pd.Timestamp(p["window"]["end"])
    assert w1 - w0 == pd.Timedelta(days=dd.DEFAULT_WINDOW_DAYS)
    first = p["series"][0]
    assert first["mae_window"] == pytest.approx(0.1, abs=1e-4)
    assert len(first["predicted"]) == len(p["time"]) == len(p["actual"])


def test_predictions_parameter_validation(art):
    with pytest.raises(dd.DashboardDataError):
        dd.predictions("nowcast", "temp", 24)          # nowcast hanya H+1..H+6
    with pytest.raises(dd.DashboardDataError):
        dd.predictions("dayahead", "suhu", 24)         # variabel tidak dikenal
    with pytest.raises(dd.DashboardDataError):
        dd.predictions("dayahead", "temp", 24, models=["model9_x"])


def test_endpoint_summary_and_selection(client):
    r = client.get("/api/v1/ai-forecast/summary")
    assert r.status_code == 200 and r.json()["n_models"] == 5
    r = client.get("/api/v1/ai-forecast/selection", params={"strategy": "per_variable"})
    assert r.status_code == 200
    assert r.json()["models_for_mpc"] == {"temp": "model5_mlp", "load": "model4_prophet"}
    assert client.get("/api/v1/ai-forecast/selection", params={"strategy": "x"}).status_code == 400


def test_endpoint_per_horizon(client):
    r = client.get("/api/v1/ai-forecast/per-horizon", params={"task": "nowcast", "variable": "load", "metric": "rmse"})
    assert r.status_code == 200
    body = r.json()
    assert body["horizons"] == list(fs.HORIZONS["nowcast"])
    assert len(body["series"]) == 5
    assert client.get("/api/v1/ai-forecast/per-horizon", params={"metric": "mape"}).status_code == 400


def test_endpoint_predictions_with_window_and_models(client):
    r = client.get("/api/v1/ai-forecast/predictions",
                   params={"task": "dayahead", "variable": "load", "horizon": 1,
                           "models": "model1_xgboost,model2_lightgbm",
                           "start": "2024-12-10", "end": "2024-12-12"})
    assert r.status_code == 200
    body = r.json()
    assert [s["model_name"] for s in body["series"]] == ["model1_xgboost", "model2_lightgbm"]
    assert body["window"]["start"].startswith("2024-12-10")
    assert body["window"]["n_points"] == 49
    bad = client.get("/api/v1/ai-forecast/predictions", params={"start": "bukan-tanggal"})
    assert bad.status_code == 400


def test_endpoint_404_when_no_metrics(tmp_path, monkeypatch):
    from api.routes.ai_forecast_dashboard import router
    monkeypatch.setattr(dd, "ARTIFACTS_DIR", tmp_path)   # folder kosong
    app = FastAPI()
    app.include_router(router)
    c = TestClient(app)
    assert c.get("/api/v1/ai-forecast/summary").status_code == 404
    assert c.get("/api/v1/ai-forecast/selection").status_code == 404


def test_router_registered_in_create_app():
    from api.app_factory import create_app
    app = create_app()
    paths = set(app.openapi()["paths"])
    for p in ("/summary", "/selection", "/per-horizon", "/predictions"):
        assert f"/api/v1/ai-forecast{p}" in paths
