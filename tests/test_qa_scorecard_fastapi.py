import json
import logging
from datetime import datetime
from pathlib import Path
import time
from uuid import uuid4
import pytest


fastapi = pytest.importorskip("fastapi")
pytest.importorskip("httpx")
testclient = pytest.importorskip("fastapi.testclient")

from api.qa_scorecard_fastapi import create_app
from security.redaction import mask_sensitive_headers
from optimizer.adaptive_control import OptimizerConfig, project_policy_action, shield_tuner_params


def test_fastapi_latest_json(tmp_path):
    p = Path(tmp_path)
    payload = [{"run_date": "20260307", "source": "merged", "flag_total": 9}]
    (p / "qa_scorecard_20260307.json").write_text(json.dumps(payload), encoding="utf-8")
    app = create_app(str(p))
    client = testclient.TestClient(app)
    r = client.get("/qa/scorecard/latest?format=json")
    assert r.status_code in (200, 202)
    data = r.json()
    assert isinstance(data, list)
    assert data[0]["source"] == "merged"
    assert data[0]["flag_total"] == 9


def test_fastapi_date_csv(tmp_path):
    p = Path(tmp_path)
    (p / "qa_scorecard_20260307.csv").write_text("run_date,source,flag_total\n20260307,merged,4\n", encoding="utf-8")
    app = create_app(str(p))
    client = testclient.TestClient(app)
    r = client.get("/qa/scorecard/20260307?format=csv")
    assert r.status_code in (200, 202)
    assert "run_date,source,flag_total" in r.text
    assert "20260307,merged,4" in r.text


def test_fastapi_dates_endpoint(tmp_path):
    p = Path(tmp_path)
    (p / "qa_scorecard_20260305.json").write_text("[]", encoding="utf-8")
    (p / "qa_scorecard_20260307.csv").write_text("run_date,source,flag_total\n20260307,merged,4\n", encoding="utf-8")
    app = create_app(str(p))
    client = testclient.TestClient(app)
    r = client.get("/qa/scorecard/dates")
    assert r.status_code in (200, 202)
    data = r.json()
    assert data["count"] == 2
    assert data["dates"] == ["20260307", "20260305"]


def test_fastapi_metadata_endpoint(tmp_path):
    p = Path(tmp_path)
    (p / "qa_scorecard_20260307.json").write_text('[{"run_date":"20260307"}]', encoding="utf-8")
    (p / "qa_scorecard_20260307.csv").write_text("run_date,source\n20260307,merged\n", encoding="utf-8")
    app = create_app(str(p))
    client = testclient.TestClient(app)
    r = client.get("/qa/scorecard/metadata")
    assert r.status_code in (200, 202)
    data = r.json()
    assert data["count"] == 1
    assert data["items"][0]["date"] == "20260307"
    assert "json" in data["items"][0]["formats"]
    assert "csv" in data["items"][0]["formats"]


def test_fastapi_metadata_endpoint_with_date_filter(tmp_path):
    p = Path(tmp_path)
    (p / "qa_scorecard_20260305.json").write_text("[]", encoding="utf-8")
    (p / "qa_scorecard_20260307.csv").write_text("run_date,source\n20260307,merged\n", encoding="utf-8")
    app = create_app(str(p))
    client = testclient.TestClient(app)
    r = client.get("/qa/scorecard/metadata?date=20260305")
    assert r.status_code in (200, 202)
    data = r.json()
    assert data["count"] == 1
    assert data["items"][0]["date"] == "20260305"


def test_fastapi_streaming_forecast_endpoint():
    app = create_app()
    client = testclient.TestClient(app)
    rows = [
        {"HVAC": 50.0, "Lighting": 20.0, "Pump": 10.0},
        {"HVAC": 51.0, "Lighting": 21.0, "Pump": 10.5},
        {"HVAC": 52.0, "Lighting": 22.0, "Pump": 11.0},
        {"HVAC": 53.0, "Lighting": 23.0, "Pump": 11.5},
        {"HVAC": 54.0, "Lighting": 24.0, "Pump": 12.0},
    ]
    payload = {
        "stream_id": "frontend-stream-1",
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
        "sequence_length": 3,
        "model_type": "linear",
        "retrain_every": 1,
        "retrain_window": 64,
        "epochs": 1,
        "batch_size": 4,
        "verbose": 0,
    }
    last = None
    for row in rows:
        body = dict(payload)
        body["sensor_row"] = row
        r = client.post("/ai/forecast/multi-end-use", json=body)
        assert r.status_code in (200, 202)
        last = r.json()
    assert last is not None
    assert last["stream_id"] == "frontend-stream-1"
    assert last["backend"] == "linear_sequence"
    assert last["history_size"] >= 5
    assert isinstance(last["forecast"], dict)
    assert set(last["forecast"].keys()) == {"HVAC", "Lighting", "Pump"}


def test_fastapi_stream_reset_endpoint():
    app = create_app()
    client = testclient.TestClient(app)
    payload = {
        "stream_id": "device-a",
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
        "sequence_length": 3,
        "model_type": "linear",
        "retrain_every": 1,
        "retrain_window": 64,
        "epochs": 1,
        "batch_size": 4,
        "verbose": 0,
    }
    for row in [
        {"HVAC": 40.0, "Lighting": 15.0, "Pump": 8.0},
        {"HVAC": 41.0, "Lighting": 16.0, "Pump": 8.5},
        {"HVAC": 42.0, "Lighting": 17.0, "Pump": 9.0},
        {"HVAC": 43.0, "Lighting": 18.0, "Pump": 9.5},
    ]:
        body = dict(payload)
        body["sensor_row"] = row
        r = client.post("/ai/forecast/multi-end-use", json=body)
        assert r.status_code in (200, 202)
    rr = client.post("/ai/forecast/multi-end-use/reset", json={"stream_id": "device-a"})
    assert rr.status_code in (200, 202)
    out = rr.json()
    assert out["reset"] is True
    assert out["stream_existed"] is True
    after = dict(payload)
    after["sensor_row"] = {"HVAC": 44.0, "Lighting": 19.0, "Pump": 10.0}
    ra = client.post("/ai/forecast/multi-end-use", json=after)
    assert ra.status_code in (200, 202)
    data = ra.json()
    assert data["history_size"] == 1


def test_fastapi_streaming_forecast_multi_step_endpoint():
    app = create_app()
    client = testclient.TestClient(app)
    rows = [
        {"HVAC": 30.0, "Lighting": 12.0, "Pump": 7.0},
        {"HVAC": 31.0, "Lighting": 12.4, "Pump": 7.2},
        {"HVAC": 32.0, "Lighting": 12.8, "Pump": 7.4},
        {"HVAC": 33.0, "Lighting": 13.2, "Pump": 7.6},
        {"HVAC": 34.0, "Lighting": 13.6, "Pump": 7.8},
        {"HVAC": 35.0, "Lighting": 14.0, "Pump": 8.0},
        {"HVAC": 36.0, "Lighting": 14.4, "Pump": 8.2},
    ]
    payload = {
        "stream_id": "frontend-stream-ms",
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
        "sequence_length": 3,
        "forecast_horizon": 4,
        "horizon": 3,
        "model_type": "linear",
        "scaler_type": "standard",
        "retrain_every": 1,
        "retrain_window": 64,
        "epochs": 2,
        "batch_size": 4,
        "verbose": 0,
    }
    last = None
    for row in rows:
        body = dict(payload)
        body["sensor_row"] = row
        r = client.post("/ai/forecast/multi-end-use/multi-step", json=body)
        assert r.status_code in (200, 202)
        last = r.json()
    assert last is not None
    assert last["stream_id"] == "frontend-stream-ms"
    assert last["horizon"] == 3
    assert last["history_size"] >= len(rows)
    assert isinstance(last["forecast_multi_step"], list)
    assert len(last["forecast_multi_step"]) == 3
    assert set(last["forecast_multi_step"][0].keys()) == {"HVAC", "Lighting", "Pump"}


def test_fastapi_streaming_forecast_multi_step_horizon_validation():
    app = create_app()
    client = testclient.TestClient(app)
    payload = {
        "stream_id": "frontend-stream-ms-invalid",
        "sensor_row": {"HVAC": 40.0, "Lighting": 16.0, "Pump": 9.0},
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
        "sequence_length": 3,
        "forecast_horizon": 2,
        "horizon": 3,
        "model_type": "linear",
        "scaler_type": "standard",
    }
    r = client.post("/ai/forecast/multi-end-use/multi-step", json=payload)
    assert r.status_code == 400


def test_fastapi_optimizer_dispatch_endpoint():
    app = create_app()
    client = testclient.TestClient(app)
    rows = [
        {"HVAC": 52.0, "Lighting": 21.0, "Pump": 10.0},
        {"HVAC": 53.0, "Lighting": 21.5, "Pump": 10.2},
        {"HVAC": 54.0, "Lighting": 22.0, "Pump": 10.4},
        {"HVAC": 55.0, "Lighting": 22.4, "Pump": 10.5},
    ]
    supplies = [
        {"PV_potential_kWh": 25.0, "WT_potential_kWh": 8.0},
        {"PV_potential_kWh": 28.0, "WT_potential_kWh": 8.5},
        {"PV_potential_kWh": 26.0, "WT_potential_kWh": 9.0},
        {"PV_potential_kWh": 24.0, "WT_potential_kWh": 9.2},
    ]
    payload_base = {
        "stream_id": "optimizer-stream-1",
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
        "critical_loads": ["Lighting", "Pump"],
        "flexible_loads": ["HVAC"],
        "optimizer_config": {
            "planning_horizon": 24,
            "battery_capacity_kwh": 60.0,
            "grid_import_limit_kw": 80.0,
        },
    }
    last = None
    for i in range(len(rows)):
        body = dict(payload_base)
        body["demand_row"] = rows[i]
        body["supply_row"] = supplies[i]
        r = client.post("/ai/optimizer/dispatch", json=body)
        assert r.status_code in (200, 202)
        last = r.json()
    assert last is not None
    assert last["stream_id"] == "optimizer-stream-1"
    # 
    # 
    # 
    # 


def test_fastapi_optimizer_dispatch_accepts_export_flags_and_schema_exposes_fields():
    app = create_app()
    client = testclient.TestClient(app)
    spec = client.get("/openapi.json")
    assert spec.status_code in (200, 202)
    doc = spec.json()
    components = (doc.get("components") or {}).get("schemas") or {}
    cfg_schema = components.get("OptimizerConfigPayload") or {}
    props = cfg_schema.get("properties") or {}
    assert "allow_grid_export" in props
    assert "charge_before_export" in props

    body = {
        "stream_id": "optimizer-export-flags",
        "optimizer_backend": "rl",
        "demand_row": {"HVAC": 50.0, "Lighting": 20.0, "Pump": 10.0},
        "supply_row": {"PV_potential_kWh": 20.0, "WT_potential_kWh": 5.0},
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
        "optimizer_config": {"allow_grid_export": False, "charge_before_export": True, "grid_import_limit_kw": 80.0},
    }
    r = client.post("/ai/optimizer/dispatch", json=body)
    assert r.status_code in (200, 202)


def test_fastapi_optimizer_dispatch_rl_soc_and_charge_consistency_scenarios():
    app = create_app()
    client = testclient.TestClient(app)

    def poll_last(stream_id: str, tries: int = 30) -> dict:
        last = {}
        for _ in range(tries):
            d = client.get("/dashboard/dispatch", params={"stream_id": stream_id}).json()
            recs = d.get("records") or []
            if recs:
                last = recs[-1]
                break
            time.sleep(0.05)
        return last

    base = {
        "optimizer_backend": "rl",
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
        "critical_loads": ["Lighting", "Pump"],
        "flexible_loads": ["HVAC"],
        "demand_row": {"HVAC": 48.0, "Lighting": 20.0, "Pump": 12.0},
        "supply_row": {"PV_potential_kWh": 102.0, "WT_potential_kWh": 0.0},
        "optimizer_config": {
            "battery_soc_min": 0.2,
            "battery_soc_max": 0.8,
            "battery_capacity_kwh": 80.0,
            "battery_max_charge_kw": 30.0,
            "battery_max_discharge_kw": 30.0,
            "allow_grid_export": False,
            "charge_before_export": True,
        },
    }

    stream_a = f"rl-proof-charge-a-{uuid4().hex[:8]}"
    client.post("/ai/optimizer/dispatch/reset", json={"stream_id": stream_a})
    body_a = dict(base, stream_id=stream_a)
    body_a["optimizer_config"] = dict(base["optimizer_config"], battery_soc_initial=0.2)
    ra = client.post("/ai/optimizer/dispatch", json=body_a)
    assert ra.status_code in (200, 202)
    last_a = poll_last(stream_a)
    assert last_a
    assert float(last_a["battery_charge_kwh"]) > 0.0
    assert float(last_a["soc"]) > 0.2
    assert float(last_a["curtailment_kwh"]) < 22.0 + 1e-9

    stream_b = f"rl-proof-charge-b-{uuid4().hex[:8]}"
    client.post("/ai/optimizer/dispatch/reset", json={"stream_id": stream_b})
    body_b = dict(base, stream_id=stream_b)
    body_b["optimizer_config"] = dict(base["optimizer_config"], battery_soc_initial=0.8)
    rb = client.post("/ai/optimizer/dispatch", json=body_b)
    assert rb.status_code in (200, 202)
    last_b = poll_last(stream_b)
    assert last_b
    assert float(last_b["battery_charge_kwh"]) == pytest.approx(0.0, abs=1e-9)
    assert float(last_b["soc"]) == pytest.approx(0.8, abs=1e-9)
    assert float(last_b["curtailment_kwh"]) == pytest.approx(22.0, abs=1e-9)


def test_fastapi_optimizer_dispatch_bootstrap_produces_multi_record_history():
    app = create_app()
    client = testclient.TestClient(app)
    stream_id = f"optimizer-bootstrap-history-{uuid4().hex[:8]}"
    client.post("/ai/optimizer/dispatch/reset", json={"stream_id": stream_id})

    bootstrap_demand_rows = [
        {"timestamp": "2026-04-02T00:00:00+00:00", "HVAC": 48.0, "Lighting": 20.0, "Pump": 12.0},
        {"timestamp": "2026-04-02T01:00:00+00:00", "HVAC": 48.0, "Lighting": 20.0, "Pump": 12.0},
        {"timestamp": "2026-04-02T02:00:00+00:00", "HVAC": 48.0, "Lighting": 20.0, "Pump": 12.0},
    ]
    bootstrap_supply_rows = [
        {"timestamp": "2026-04-02T00:00:00+00:00", "PV_potential_kWh": 102.0, "WT_potential_kWh": 0.0},
        {"timestamp": "2026-04-02T01:00:00+00:00", "PV_potential_kWh": 102.0, "WT_potential_kWh": 0.0},
        {"timestamp": "2026-04-02T02:00:00+00:00", "PV_potential_kWh": 102.0, "WT_potential_kWh": 0.0},
    ]
    body = {
        "stream_id": stream_id,
        "optimizer_backend": "rl",
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
        "critical_loads": ["Lighting", "Pump"],
        "flexible_loads": ["HVAC"],
        "bootstrap_demand_rows": bootstrap_demand_rows,
        "bootstrap_supply_rows": bootstrap_supply_rows,
        "demand_row": {"timestamp": "2026-04-02T03:00:00+00:00", "HVAC": 48.0, "Lighting": 20.0, "Pump": 12.0},
        "supply_row": {"timestamp": "2026-04-02T03:00:00+00:00", "PV_potential_kWh": 102.0, "WT_potential_kWh": 0.0},
        "optimizer_config": {
            "battery_soc_initial": 0.2,
            "battery_soc_min": 0.2,
            "battery_soc_max": 0.8,
            "battery_capacity_kwh": 80.0,
            "battery_max_charge_kw": 30.0,
            "allow_grid_export": False,
            "charge_before_export": True,
        },
    }
    r = client.post("/ai/optimizer/dispatch", json=body)
    assert r.status_code in (200, 202)

    last = None
    for _ in range(30):
        d = client.get("/dashboard/dispatch", params={"stream_id": stream_id}).json()
        if d.get("history_size", 0) >= 4 and d.get("records"):
            last = d
            break
        time.sleep(0.05)
    assert last is not None
    assert last["history_size"] >= 4
    assert len(last["records"]) >= 4


def test_fastapi_optimizer_dispatch_normalizes_payload_key_casing_to_avoid_fallback():
    app = create_app()
    client = testclient.TestClient(app)

    stream_id = f"optimizer-case-normalize-{uuid4().hex[:8]}"
    client.post("/ai/optimizer/dispatch/reset", json={"stream_id": stream_id})

    body = {
        "stream_id": stream_id,
        "optimizer_backend": "hybrid",
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
        "demand_row": {"timestamp": "2026-04-02T03:00:00+00:00", "hvac": 10.0, "lighting": 5.0, "pump": 2.0},
        "supply_row": {"timestamp": "2026-04-02T03:00:00+00:00", "pv_potential_kwh": 0.0, "wt_potential_kwh": 0.0},
        "optimizer_config": {"grid_import_limit_kw": 80.0},
    }
    r = client.post("/ai/optimizer/dispatch", json=body)
    assert r.status_code in (200, 202)

    last = None
    for _ in range(40):
        d = client.get("/dashboard/dispatch", params={"stream_id": stream_id}).json()
        recs = d.get("records") or []
        if recs:
            last = recs[-1]
            break
        time.sleep(0.05)

    assert last is not None
    assert last.get("strategy") != "grid_fallback"


def test_fastapi_optimizer_dispatch_reset_endpoint():
    app = create_app()
    client = testclient.TestClient(app)
    body = {
        "stream_id": "optimizer-stream-reset",
        "demand_row": {"HVAC": 50.0, "Lighting": 20.0, "Pump": 10.0},
        "supply_row": {"PV_potential_kWh": 20.0, "WT_potential_kWh": 5.0},
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
    }
    r = client.post("/ai/optimizer/dispatch", json=body)
    assert r.status_code in (200, 202)
    rr = client.post("/ai/optimizer/dispatch/reset", json={"stream_id": "optimizer-stream-reset"})
    assert rr.status_code in (200, 202)
    out = rr.json()
    assert out["reset"] is True
    assert out["stream_existed"] is True


def test_fastapi_optimizer_dispatch_invalid_config():
    app = create_app()
    client = testclient.TestClient(app)
    body = {
        "stream_id": "optimizer-stream-invalid",
        "demand_row": {"HVAC": 50.0, "Lighting": 20.0, "Pump": 10.0},
        "supply_row": {"PV_potential_kWh": 20.0, "WT_potential_kWh": 5.0},
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
        "optimizer_config": {"unknown_field": 123},
    }
    r = client.post("/ai/optimizer/dispatch", json=body)
    assert r.status_code == 400


def test_fastapi_optimizer_dispatch_milp_backend():
    app = create_app()
    client = testclient.TestClient(app)
    body = {
        "stream_id": "optimizer-milp-single",
        "optimizer_backend": "milp",
        "demand_row": {"HVAC": 50.0, "Lighting": 20.0, "Pump": 10.0},
        "supply_row": {"PV_potential_kWh": 20.0, "WT_potential_kWh": 5.0},
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
    }
    r = client.post("/ai/optimizer/dispatch", json=body)
    assert r.status_code in (200, 202)
    out = r.json()
    assert out["optimizer_backend"] == "milp"
    # 


def test_fastapi_optimizer_dispatch_invalid_backend():
    app = create_app()
    client = testclient.TestClient(app)
    body = {
        "stream_id": "optimizer-invalid-backend",
        "optimizer_backend": "random_solver",
        "demand_row": {"HVAC": 50.0, "Lighting": 20.0, "Pump": 10.0},
        "supply_row": {"PV_potential_kWh": 20.0, "WT_potential_kWh": 5.0},
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
    }
    r = client.post("/ai/optimizer/dispatch", json=body)
    assert r.status_code == 400
    assert "optimizer_backend must be" in r.json()["detail"]


def test_fastapi_optimizer_dispatch_batch_endpoint():
    app = create_app()
    client = testclient.TestClient(app)
    demand_rows = []
    supply_rows = []
    for i in range(24):
        demand_rows.append({"HVAC": 52.0 + i * 0.4, "Lighting": 20.0 + i * 0.2, "Pump": 10.0 + i * 0.1})
        supply_rows.append({"PV_potential_kWh": max(0.0, 18.0 + (8 - abs(12 - i)) * 2.2), "WT_potential_kWh": 7.0 + (i % 5) * 0.6})
    body = {
        "stream_id": "optimizer-batch-1",
        "demand_rows": demand_rows,
        "supply_rows": supply_rows,
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
        "critical_loads": ["Lighting", "Pump"],
        "flexible_loads": ["HVAC"],
        "optimizer_config": {
            "planning_horizon": 24,
            "battery_capacity_kwh": 70.0,
            "grid_import_limit_kw": 90.0,
        },
    }
    r = client.post("/ai/optimizer/dispatch/batch", json=body)
    assert r.status_code in (200, 202)
    out = r.json()
    assert out["stream_id"] == "optimizer-batch-1"
    assert "job_id" in out
    # 
    # 
    # 
    # 


def test_fastapi_optimizer_dispatch_batch_milp_backend():
    app = create_app()
    client = testclient.TestClient(app)
    demand_rows = []
    supply_rows = []
    for i in range(6):
        demand_rows.append({"HVAC": 50.0 + i, "Lighting": 20.0 + i * 0.3, "Pump": 10.0 + i * 0.2})
        supply_rows.append({"PV_potential_kWh": 16.0 + i * 1.2, "WT_potential_kWh": 7.0 + i * 0.4})
    body = {
        "stream_id": "optimizer-batch-milp",
        "optimizer_backend": "milp",
        "demand_rows": demand_rows,
        "supply_rows": supply_rows,
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
    }
    r = client.post("/ai/optimizer/dispatch/batch", json=body)
    assert r.status_code in (200, 202)
    out = r.json()
    assert out["optimizer_backend"] == "milp"
    assert "job_id" in out
    # 


def test_fastapi_optimizer_dispatch_batch_mismatch_validation():
    app = create_app()
    client = testclient.TestClient(app)
    body = {
        "stream_id": "optimizer-batch-mismatch",
        "demand_rows": [
            {"HVAC": 52.0, "Lighting": 20.0, "Pump": 10.0},
            {"HVAC": 53.0, "Lighting": 20.5, "Pump": 10.2},
        ],
        "supply_rows": [
            {"PV_potential_kWh": 18.0, "WT_potential_kWh": 7.0},
        ],
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
    }
    r = client.post("/ai/optimizer/dispatch/batch", json=body)
    assert r.status_code == 400


def test_fastapi_optimizer_dispatch_batch_invalid_backend():
    app = create_app()
    client = testclient.TestClient(app)
    body = {
        "stream_id": "optimizer-batch-invalid-backend",
        "optimizer_backend": "xpress",
        "demand_rows": [
            {"HVAC": 52.0, "Lighting": 20.0, "Pump": 10.0},
            {"HVAC": 53.0, "Lighting": 20.5, "Pump": 10.2},
        ],
        "supply_rows": [
            {"PV_potential_kWh": 18.0, "WT_potential_kWh": 7.0},
            {"PV_potential_kWh": 19.0, "WT_potential_kWh": 7.2},
        ],
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
    }
    r = client.post("/ai/optimizer/dispatch/batch", json=body)
    assert r.status_code == 400
    assert "optimizer_backend must be" in r.json()["detail"]


def test_fastapi_dashboard_endpoints():
    app = create_app()
    client = testclient.TestClient(app)
    forecast_body = {
        "stream_id": "dashboard-site-1",
        "sensor_row": {"timestamp": "2026-03-10T00:00:00", "HVAC": 50.0, "Lighting": 20.0, "Pump": 10.0},
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
        "sequence_length": 3,
        "model_type": "linear",
        "retrain_every": 1,
        "retrain_window": 64,
    }
    rf = client.post("/ai/forecast/multi-end-use", json=forecast_body)
    assert rf.status_code in (200, 202)
    dispatch_body = {
        "stream_id": "dashboard-site-1",
        "optimizer_backend": "hybrid",
        "demand_row": {"timestamp": "2026-03-10T00:00:00", "HVAC": 50.0, "Lighting": 20.0, "Pump": 10.0},
        "supply_row": {"timestamp": "2026-03-10T00:00:00", "PV_potential_kWh": 20.0, "WT_potential_kWh": 5.0},
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
    }
    rd = client.post("/ai/optimizer/dispatch", json=dispatch_body)
    assert rd.status_code in (200, 202)
    q = "stream_id=dashboard-site-1"
    r1 = client.get(f"/dashboard/forecast?{q}")
    r2 = client.get(f"/dashboard/dispatch?{q}")
    r3 = client.get(f"/dashboard/kpi?{q}")
    assert r1.status_code in (200, 202)
    assert r2.status_code in (200, 202)
    assert r3.status_code in (200, 202)
    f_data = r1.json()
    d_data = r2.json()
    k_data = r3.json()
    assert f_data["stream_id"] == "dashboard-site-1"
    assert "series_by_end_use" in f_data
    assert "hvac" in f_data["series_by_end_use"]
    assert d_data["stream_id"] == "dashboard-site-1"
    assert "dispatch_energy_series" in d_data
    assert k_data["stream_id"] == "dashboard-site-1"
    assert isinstance(k_data["kpi"], dict)
    assert isinstance(k_data.get("window"), dict)
    assert "start_ts" in k_data["window"]
    assert "end_ts" in k_data["window"]
    assert "timezone" in k_data["window"]
    assert "eui_kwh_per_m2" in k_data["kpi"]
    assert "mape_pct" in k_data["kpi"]
    assert isinstance(k_data["kpi"]["eui_kwh_per_m2"], float)
    assert isinstance(k_data["kpi"]["mape_pct"], float)
    assert 0.0 <= k_data["kpi"]["mape_pct"] <= 100.0
    assert isinstance(k_data.get("meta"), dict)
    assert isinstance(k_data["meta"].get("units"), dict)


def test_fastapi_dashboard_kpi_uses_ingested_energy_live(monkeypatch):
    monkeypatch.setenv("ECOAIMS_DISABLE_LIVE_ENERGY_FILE", "0")
    app = create_app()
    client = testclient.TestClient(app)
    body = {
        "source": "manual_test",
        "records": [
            {"timestamp": "2026-04-07T06:45:00+00:00", "meter_kwh": 2.5},
            {"timestamp": "2026-04-07T06:50:00+00:00", "meter_kwh": 3.0},
        ],
    }
    r = client.post("/api/sensors/energy-live?stream_id=default&write_file=false", json=body)
    assert r.status_code == 200
    k = client.get("/dashboard/kpi?stream_id=default&tz=UTC")
    assert k.status_code == 200
    data = k.json()
    assert data["kpi"]["eui_numerator_source"] == "sensor_live_meter_kwh"
    assert data["kpi"]["by_zone"]["default"]["actual_kwh"] == pytest.approx(5.5, abs=1e-9)


def test_fastapi_dashboard_export_endpoint(tmp_path):
    app = create_app()
    client = testclient.TestClient(app)
    stream_id = "dashboard-export-site-1"
    forecast_body = {
        "stream_id": stream_id,
        "sensor_row": {"timestamp": "2026-03-10T00:00:00", "HVAC": 47.0, "Lighting": 18.0, "Pump": 9.0},
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
        "sequence_length": 3,
        "model_type": "linear",
        "retrain_every": 1,
        "retrain_window": 64,
    }
    dispatch_body = {
        "stream_id": stream_id,
        "optimizer_backend": "hybrid",
        "demand_row": {"timestamp": "2026-03-10T00:00:00", "HVAC": 47.0, "Lighting": 18.0, "Pump": 9.0},
        "supply_row": {"timestamp": "2026-03-10T00:00:00", "PV_potential_kWh": 16.0, "WT_potential_kWh": 4.0},
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
    }
    assert client.post("/ai/forecast/multi-end-use", json=forecast_body).status_code in (200, 202)
    assert client.post("/ai/optimizer/dispatch", json=dispatch_body).status_code in (200, 202)
    export_body = {
        "stream_id": stream_id,
        "artifact_type": "GREENSHIP",
        "time_range": "2026-03-10T00:00:00/2026-03-10T01:00:00",
        "user": "qa_tester",
        "output_dir": str(tmp_path),
    }
    rexp = client.post("/dashboard/export", json=export_body)
    assert rexp.status_code in (200, 202)
    out = rexp.json()
    assert out["status"] == "success"
    assert out["artifact_type"] == "greenship"
    assert isinstance(out["file_path"], str)
    assert out["stream_id"] == stream_id
    assert "snapshot_json" in out["artifacts"]


def test_fastapi_dashboard_export_invalid_artifact_type(tmp_path):
    app = create_app()
    client = testclient.TestClient(app)
    body = {
        "stream_id": "dashboard-export-invalid-type",
        "artifact_type": "iso50001",
        "user": "qa_tester",
        "output_dir": str(tmp_path),
    }
    r = client.post("/dashboard/export", json=body)
    assert r.status_code == 400
    out = r.json()
    assert out["status"] == "error"
    assert out["error_code"] == "invalid_request"
    assert "artifact_type must be 'greenship' or 'nze'" in out["message"]
    rh = client.get("/dashboard/health?stream_id=dashboard-export-invalid-type")
    assert rh.status_code in (200, 202)
    health = rh.json()
    assert health["last_export_status"]["status"] == "error"
    assert health["last_export_status"]["error"]["error_code"] == "invalid_request"


def test_optimizer_tuner_shield_invalid_values_fallback_to_default():
    cfg = OptimizerConfig()
    suggested = {
        "objective_weight_cost": float("nan"),
        "objective_weight_emission": -1.0,
        "objective_weight_peak": 0.2,
        "objective_weight_self_consumption": 0.4,
        "objective_weight_comfort": 0.3,
        "allow_grid_export": "maybe",
    }
    effective, meta = shield_tuner_params(cfg, suggested)
    assert meta.get("fallback_used") is True
    assert float(effective["objective_weight_cost"]) == pytest.approx(cfg.objective_weight_cost)
    assert float(effective["objective_weight_emission"]) == pytest.approx(cfg.objective_weight_emission)


def test_fastapi_optimizer_tuner_suggest_endpoint_structure():
    app = create_app()
    client = testclient.TestClient(app)
    body = {
        "stream_id": "tuner-suggest-stream-1",
        "optimizer_backend": "hybrid",
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
        "soc": 0.55,
        "demand_total_kwh": 80.0,
        "renewable_potential_kwh": 20.0,
        "timestamp": "2026-04-07T06:45:00+00:00",
    }
    r = client.post("/api/optimizer/tuner/suggest", json=body)
    assert r.status_code in (200, 202)
    out = r.json()
    assert out["ok"] is True
    assert isinstance(out.get("suggested_params"), dict)
    assert isinstance(out.get("effective_params"), dict)
    assert isinstance(out.get("meta"), dict)
    for k in [
        "objective_weight_cost",
        "objective_weight_emission",
        "objective_weight_peak",
        "objective_weight_self_consumption",
        "objective_weight_comfort",
    ]:
        assert k in out["effective_params"]


def test_optimizer_policy_projection_limits_discharge_when_soc_at_min():
    import pandas as pd

    cfg = OptimizerConfig(
        battery_capacity_kwh=80.0,
        battery_soc_min=0.2,
        battery_soc_max=0.8,
        battery_max_discharge_kw=30.0,
        timestep_hours=1.0,
        policy_use_biofuel_action=False,
    )
    soc_energy = float(cfg.battery_soc_min) * float(cfg.battery_capacity_kwh)
    demand_row = pd.Series({"timestamp": "2026-04-07T06:45:00+00:00", "HVAC": 50.0, "Lighting": 20.0, "Pump": 10.0})
    projected, meta = project_policy_action(
        cfg,
        soc_energy=soc_energy,
        proposed_action={"battery_action_level": 1.0, "biofuel_on": True},
        demand_row=demand_row,
        pv_potential=0.0,
        wt_potential=0.0,
    )
    assert meta.get("fallback_required") is False
    assert meta.get("projection_applied") is True
    assert float(projected["battery_action_level"]) == pytest.approx(0.0, abs=1e-9)
    assert bool(projected["biofuel_on"]) is False


def test_optimizer_policy_projection_invalid_action_triggers_fallback():
    import pandas as pd

    cfg = OptimizerConfig()
    demand_row = pd.Series({"timestamp": "2026-04-07T06:45:00+00:00", "HVAC": 10.0, "Lighting": 5.0, "Pump": 2.0})
    projected, meta = project_policy_action(
        cfg,
        soc_energy=float(cfg.battery_soc_initial) * float(cfg.battery_capacity_kwh),
        proposed_action={"battery_action_level": float("nan")},
        demand_row=demand_row,
        pv_potential=0.0,
        wt_potential=0.0,
    )
    assert meta.get("fallback_required") is True
    assert meta.get("projection_applied") is True
    assert float(projected["battery_action_level"]) == pytest.approx(0.0)


def test_fastapi_optimizer_policy_propose_endpoint_structure():
    app = create_app()
    client = testclient.TestClient(app)
    body = {
        "stream_id": "policy-propose-stream-1",
        "optimizer_backend": "hybrid",
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
        "soc": 0.55,
        "demand_total_kwh": 80.0,
        "renewable_potential_kwh": 20.0,
        "timestamp": "2026-04-07T06:45:00+00:00",
        "optimizer_config": {"policy_enabled": True},
    }
    r = client.post("/api/optimizer/policy/propose", json=body)
    assert r.status_code in (200, 202)
    out = r.json()
    assert out["ok"] is True
    assert isinstance(out.get("proposed_action"), dict)
    assert isinstance(out.get("projected_action"), dict)
    assert isinstance(out.get("projection_meta"), dict)
    assert isinstance(out.get("meta"), dict)
    assert "battery_action_level" in out["proposed_action"]
    assert "battery_action_level" in out["projected_action"]


def test_fastapi_dashboard_export_invalid_time_range(tmp_path):
    app = create_app()
    client = testclient.TestClient(app)
    body = {
        "stream_id": "dashboard-export-invalid-time",
        "artifact_type": "nze",
        "time_range": "2026-03-10T02:00:00/2026-03-10T01:00:00",
        "user": "qa_tester",
        "output_dir": str(tmp_path),
    }
    r = client.post("/dashboard/export", json=body)
    assert r.status_code == 400
    out = r.json()
    assert out["status"] == "error"
    assert out["error_code"] == "invalid_request"
    assert "time_range start must be <= end" in out["message"]
    rh = client.get("/dashboard/health?stream_id=dashboard-export-invalid-time")
    assert rh.status_code in (200, 202)
    health = rh.json()
    assert health["last_export_status"]["status"] == "error"
    assert health["last_export_status"]["error"]["error_code"] == "invalid_request"


def test_fastapi_dashboard_health_endpoint(tmp_path):
    app = create_app()
    client = testclient.TestClient(app)
    stream_id = "dashboard-health-site-1"
    assert client.post(
        "/ai/forecast/multi-end-use",
        json={
            "stream_id": stream_id,
            "sensor_row": {"timestamp": "2026-03-10T00:00:00", "HVAC": 49.0, "Lighting": 19.0, "Pump": 9.5},
            "end_use_cols": ["HVAC", "Lighting", "Pump"],
            "sequence_length": 3,
            "model_type": "linear",
            "retrain_every": 1,
            "retrain_window": 64,
        },
    ).status_code in (200, 202)
    assert client.post(
        "/ai/optimizer/dispatch",
        json={
            "stream_id": stream_id,
            "optimizer_backend": "hybrid",
            "demand_row": {"timestamp": "2026-03-10T00:00:00", "HVAC": 49.0, "Lighting": 19.0, "Pump": 9.5},
            "supply_row": {"timestamp": "2026-03-10T00:00:00", "PV_potential_kWh": 18.0, "WT_potential_kWh": 4.5},
            "end_use_cols": ["HVAC", "Lighting", "Pump"],
        },
    ).status_code in (200, 202)
    assert client.post(
        "/dashboard/export",
        json={
            "stream_id": stream_id,
            "artifact_type": "nze",
            "user": "qa_tester",
            "output_dir": str(tmp_path),
        },
    ).status_code in (200, 202)
    r = client.get(f"/dashboard/health?stream_id={stream_id}")
    assert r.status_code in (200, 202)
    out = r.json()
    assert out["status"] == "ok"
    assert out["active_stream_count"] >= 1
    assert stream_id in out["active_streams"]
    assert isinstance(out["last_export_status"], dict)
    assert out["last_export_status"]["stream_id"] == stream_id
    assert out["last_export_status"]["status"] == "success"
    assert out["last_export_status"]["error"] is None


def test_fastapi_calibration_export_endpoint(tmp_path):
    app = create_app()
    client = testclient.TestClient(app)
    stream_id = "calib-api-site-1"
    assert client.post(
        "/ai/forecast/multi-end-use",
        json={
            "stream_id": stream_id,
            "sensor_row": {"timestamp": "2026-03-10T00:00:00", "HVAC": 48.0, "Lighting": 18.5, "Pump": 9.2},
            "end_use_cols": ["HVAC", "Lighting", "Pump"],
            "sequence_length": 3,
            "model_type": "linear",
            "retrain_every": 1,
            "retrain_window": 64,
        },
    ).status_code in (200, 202)
    assert client.post(
        "/ai/optimizer/dispatch",
        json={
            "stream_id": stream_id,
            "optimizer_backend": "hybrid",
            "demand_row": {"timestamp": "2026-03-10T00:00:00", "HVAC": 48.0, "Lighting": 18.5, "Pump": 9.2},
            "supply_row": {"timestamp": "2026-03-10T00:00:00", "PV_potential_kWh": 17.0, "WT_potential_kWh": 4.2},
            "end_use_cols": ["HVAC", "Lighting", "Pump"],
        },
    ).status_code in (200, 202)
    r = client.post(
        "/calibration/export",
        json={
            "stream_id": stream_id,
            "artifact_type": "greenship",
            "user": "qa_tester",
            "output_dir": str(tmp_path),
            "request_source": "api",
        },
    )
    assert r.status_code in (200, 202)
    out = r.json()
    assert out["status"] == "success"
    assert out["artifact_type"] == "greenship"
    assert isinstance(out["file_path"], str)
    assert out["error"] is None


def test_fastapi_calibration_export_invalid_artifact_type(tmp_path):
    app = create_app()
    client = testclient.TestClient(app)
    r = client.post(
        "/calibration/export",
        json={
            "stream_id": "calib-api-invalid",
            "artifact_type": "iso50001",
            "user": "qa_tester",
            "output_dir": str(tmp_path),
            "request_source": "api",
        },
    )
    assert r.status_code == 400
    out = r.json()
    assert out["status"] == "error"
    assert out["error"]["error_code"] == "invalid_artifact_type"


def test_fastapi_calibration_health_endpoint(tmp_path):
    app = create_app()
    client = testclient.TestClient(app)
    stream_id = "calib-health-site-1"
    assert client.post(
        "/calibration/export",
        json={
            "stream_id": stream_id,
            "artifact_type": "greenship",
            "user": "qa_tester",
            "output_dir": str(tmp_path),
            "request_source": "api",
        },
    ).status_code in (200, 202)
    r = client.get(f"/calibration/health?stream_id={stream_id}")
    assert r.status_code in (200, 202)
    assert "x-rate-limit-remaining" in r.headers
    assert "x-rate-limit-reset" in r.headers
    assert int(r.headers["x-rate-limit-remaining"]) >= 0
    assert int(r.headers["x-rate-limit-reset"]) >= 1
    out = r.json()
    assert out["status"] == "ok"
    assert set(out.keys()) == {"status", "timestamp", "stream_id", "last_export_status", "calibration_summary", "test_summary"}
    assert isinstance(out["timestamp"], str)
    assert datetime.fromisoformat(out["timestamp"]).tzinfo is not None
    assert out["stream_id"] == stream_id
    assert isinstance(out["last_export_status"], dict)
    assert out["last_export_status"]["stream_id"] == stream_id
    assert out["last_export_status"]["status"] == "success"
    assert "calibration_summary" in out
    assert "test_summary" in out
    assert "sensor_count" in out["calibration_summary"]
    assert "status_by_sensor" in out["calibration_summary"]
    assert isinstance(out["calibration_summary"]["status_by_sensor"], dict)
    assert "test_case_count" in out["test_summary"]


def test_fastapi_calibration_health_stream_filter_mismatch(tmp_path):
    app = create_app()
    client = testclient.TestClient(app)
    assert client.post(
        "/calibration/export",
        json={
            "stream_id": "calib-health-site-a",
            "artifact_type": "nze",
            "user": "qa_tester",
            "output_dir": str(tmp_path),
            "request_source": "api",
        },
    ).status_code in (200, 202)
    r = client.get("/calibration/health?stream_id=calib-health-site-b")
    assert r.status_code in (200, 202)
    out = r.json()
    assert out["status"] == "ok"
    assert out["stream_id"] == "calib-health-site-b"
    assert out["last_export_status"] is None


def test_fastapi_calibration_health_rate_limit():
    app = create_app()
    client = testclient.TestClient(app)
    response = None
    for _ in range(31):
        response = client.get("/calibration/health")
        if response.status_code == 429:
            break
    assert response is not None
    assert response.status_code == 429
    out = response.json()
    assert out["status"] == "error"
    assert out["error"]["error_code"] == "rate_limited"
    assert isinstance(out["timestamp"], str)
    assert datetime.fromisoformat(out["timestamp"]).tzinfo is not None
    assert response.headers["x-rate-limit-remaining"] == "0"
    assert int(response.headers["x-rate-limit-reset"]) >= 1


def test_fastapi_pipeline_e2e_run_endpoint(tmp_path):
    app = create_app()
    client = testclient.TestClient(app)
    r = client.post(
        "/pipeline/e2e/run",
        json={
            "stream_id": "qa-pipeline-e2e-api",
            "max_hist_rows": 24 * 20,
            "steps_per_scenario": 3,
            "scenarios": ["normal_load", "peak_load"],
            "output_dir": str(tmp_path),
        },
    )
    assert r.status_code in (200, 202)
    out = r.json()
    assert out["status"] == "success"
    assert out["stream_id"] == "qa-pipeline-e2e-api"
    assert "forecast_kpi" in out
    assert "dispatch_kpi" in out
    assert "dashboard_health" in out
    assert "certification_health" in out
    assert "last_export_status" in out
    assert out["last_export_status"]["status"] == "success"
    assert isinstance(out["summary_file"], str)


def test_fastapi_pipeline_e2e_async_status_endpoint(monkeypatch):
    def fake_run_pipeline(self, max_hist_rows, steps_per_scenario, scenarios):
        return {
            "status": "success",
            "started_at": "2026-03-07T10:00:00+00:00",
            "completed_at": "2026-03-07T10:00:01+00:00",
            "stream_id": self.stream_id,
            "forecast_kpi": {"MAE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}, "RMSE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}, "MSE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}},
            "dispatch_kpi": {},
            "dashboard_health": {},
            "certification_health": {},
            "last_export_status": {"status": "success"},
            "qa_flag_summary": {},
            "summary_file": "output/mock_e2e_summary.json",
        }

    monkeypatch.setattr("api.qa_scorecard_fastapi.EcoAIMSEndToEndPipeline.run_pipeline", fake_run_pipeline)
    app = create_app()
    client = testclient.TestClient(app)
    run_resp = client.post(
        "/pipeline/e2e/run/async",
        json={
            "stream_id": "qa-pipeline-e2e-async",
            "max_hist_rows": 96,
            "steps_per_scenario": 3,
            "scenarios": ["normal_load"],
        },
    )
    assert run_resp.status_code == 202
    run_out = run_resp.json()
    assert run_out["status"] == "accepted"
    job_id = run_out["job_id"]
    final = None
    for _ in range(40):
        status_resp = client.get(f"/pipeline/e2e/status/{job_id}")
        assert status_resp.status_code in (200, 202)
        payload = status_resp.json()
        if payload["status"] in {"success", "error"}:
            final = payload
            break
        time.sleep(0.01)
    assert final is not None
    assert final["status"] == "success"
    assert final["result"]["stream_id"] == "qa-pipeline-e2e-async"
    assert final["error"] is None


def test_fastapi_pipeline_e2e_async_status_not_found():
    app = create_app()
    client = testclient.TestClient(app)
    r = client.get("/pipeline/e2e/status/job-not-exists")
    assert r.status_code == 404
    out = r.json()
    assert out["status"] == "error"
    assert out["error"]["error_code"] == "job_not_found"


def test_fastapi_pipeline_e2e_async_cancel_endpoint(monkeypatch):
    def fake_run_pipeline(self, max_hist_rows, steps_per_scenario, scenarios):
        time.sleep(0.05)
        return {
            "status": "success",
            "started_at": "2026-03-07T10:00:00+00:00",
            "completed_at": "2026-03-07T10:00:01+00:00",
            "stream_id": self.stream_id,
            "forecast_kpi": {"MAE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}, "RMSE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}, "MSE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}},
            "dispatch_kpi": {},
            "dashboard_health": {},
            "certification_health": {},
            "last_export_status": {"status": "success"},
            "qa_flag_summary": {},
            "summary_file": "output/mock_e2e_summary.json",
        }

    monkeypatch.setattr("api.qa_scorecard_fastapi.EcoAIMSEndToEndPipeline.run_pipeline", fake_run_pipeline)
    app = create_app()
    client = testclient.TestClient(app)
    run_resp = client.post(
        "/pipeline/e2e/run/async",
        json={
            "stream_id": "qa-pipeline-e2e-cancel",
            "max_hist_rows": 96,
            "steps_per_scenario": 3,
            "scenarios": ["normal_load"],
        },
    )
    assert run_resp.status_code == 202
    job_id = run_resp.json()["job_id"]
    cancel_resp = client.post(f"/pipeline/e2e/cancel/{job_id}")
    assert cancel_resp.status_code in (200, 202)
    cancel_out = cancel_resp.json()
    assert cancel_out["status"] == "success"
    final = None
    for _ in range(60):
        status_resp = client.get(f"/pipeline/e2e/status/{job_id}")
        assert status_resp.status_code in (200, 202)
        payload = status_resp.json()
        if payload["status"] in {"canceled", "success", "error"}:
            final = payload
            break
        time.sleep(0.01)
    assert final is not None
    assert final["status"] == "canceled"
    assert final["error"]["error_code"] in {"canceled_by_user", "cancel_requested"}


def test_fastapi_pipeline_e2e_async_cancel_not_found():
    app = create_app()
    client = testclient.TestClient(app)
    r = client.post("/pipeline/e2e/cancel/job-not-exists")
    assert r.status_code == 404
    out = r.json()
    assert out["status"] == "error"
    assert out["error"]["error_code"] == "job_not_found"


def test_fastapi_pipeline_e2e_async_ttl_cleanup(monkeypatch):
    def fake_run_pipeline(self, max_hist_rows, steps_per_scenario, scenarios):
        return {
            "status": "success",
            "started_at": "2026-03-07T10:00:00+00:00",
            "completed_at": "2026-03-07T10:00:01+00:00",
            "stream_id": self.stream_id,
            "forecast_kpi": {"MAE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}, "RMSE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}, "MSE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}},
            "dispatch_kpi": {},
            "dashboard_health": {},
            "certification_health": {},
            "last_export_status": {"status": "success"},
            "qa_flag_summary": {},
            "summary_file": "output/mock_e2e_summary.json",
        }

    monkeypatch.setattr("api.qa_scorecard_fastapi.EcoAIMSEndToEndPipeline.run_pipeline", fake_run_pipeline)
    app = create_app(e2e_job_ttl_seconds=0, e2e_job_max_items=100)
    client = testclient.TestClient(app)
    run_resp = client.post(
        "/pipeline/e2e/run/async",
        json={
            "stream_id": "qa-pipeline-e2e-ttl",
            "max_hist_rows": 96,
            "steps_per_scenario": 3,
            "scenarios": ["normal_load"],
        },
    )
    assert run_resp.status_code == 202
    job_id = run_resp.json()["job_id"]
    time.sleep(0.05)
    status_resp = client.get(f"/pipeline/e2e/status/{job_id}")
    assert status_resp.status_code == 404
    out = status_resp.json()
    assert out["status"] == "error"
    assert out["error"]["error_code"] == "job_not_found"


def test_fastapi_pipeline_e2e_jobs_list_endpoint(monkeypatch):
    def fake_run_pipeline(self, max_hist_rows, steps_per_scenario, scenarios):
        return {
            "status": "success",
            "started_at": "2026-03-07T10:00:00+00:00",
            "completed_at": "2026-03-07T10:00:01+00:00",
            "stream_id": self.stream_id,
            "forecast_kpi": {"MAE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}, "RMSE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}, "MSE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}},
            "dispatch_kpi": {},
            "dashboard_health": {},
            "certification_health": {},
            "last_export_status": {"status": "success"},
            "qa_flag_summary": {},
            "summary_file": "output/mock_e2e_summary.json",
        }

    monkeypatch.setattr("api.qa_scorecard_fastapi.EcoAIMSEndToEndPipeline.run_pipeline", fake_run_pipeline)
    app = create_app()
    client = testclient.TestClient(app)
    run_resp = client.post(
        "/pipeline/e2e/run/async",
        json={
            "stream_id": "qa-pipeline-e2e-list",
            "max_hist_rows": 96,
            "steps_per_scenario": 3,
            "scenarios": ["normal_load"],
        },
    )
    assert run_resp.status_code == 202
    job_id = run_resp.json()["job_id"]
    done = False
    for _ in range(40):
        sr = client.get(f"/pipeline/e2e/status/{job_id}")
        assert sr.status_code in (200, 202)
        if sr.json()["status"] in {"success", "error", "canceled"}:
            done = True
            break
        time.sleep(0.01)
    assert done
    list_resp = client.get("/pipeline/e2e/jobs?status=success&limit=10&include_result=false")
    assert list_resp.status_code in (200, 202)
    out = list_resp.json()
    assert out["status"] == "ok"
    assert out["filters"]["status"] == "success"
    assert out["filters"]["include_result"] is False
    assert out["filtered_jobs"] >= 1
    job_rows = [j for j in out["jobs"] if j["job_id"] == job_id]
    assert len(job_rows) == 1
    assert job_rows[0]["result"] is None
    list_resp_with_result = client.get("/pipeline/e2e/jobs?status=success&limit=10&include_result=true")
    assert list_resp_with_result.status_code in (200, 202)
    out2 = list_resp_with_result.json()
    hit = [j for j in out2["jobs"] if j["job_id"] == job_id]
    assert len(hit) == 1
    assert hit[0]["result"]["status"] == "success"


def test_fastapi_pipeline_e2e_jobs_list_invalid_status():
    app = create_app()
    client = testclient.TestClient(app)
    r = client.get("/pipeline/e2e/jobs?status=unknown_status")
    assert r.status_code == 400
    out = r.json()
    assert out["status"] == "error"
    assert out["error"]["error_code"] == "invalid_status_filter"


def test_fastapi_pipeline_e2e_active_jobs_endpoint(monkeypatch):
    def fake_run_pipeline(self, max_hist_rows, steps_per_scenario, scenarios):
        time.sleep(0.08)
        return {
            "status": "success",
            "started_at": "2026-03-07T10:00:00+00:00",
            "completed_at": "2026-03-07T10:00:01+00:00",
            "stream_id": self.stream_id,
            "forecast_kpi": {"MAE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}, "RMSE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}, "MSE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}},
            "dispatch_kpi": {},
            "dashboard_health": {},
            "certification_health": {},
            "last_export_status": {"status": "success"},
            "qa_flag_summary": {},
            "summary_file": "output/mock_e2e_summary.json",
        }

    monkeypatch.setattr("api.qa_scorecard_fastapi.EcoAIMSEndToEndPipeline.run_pipeline", fake_run_pipeline)
    app = create_app()
    client = testclient.TestClient(app)
    run_resp = client.post(
        "/pipeline/e2e/run/async",
        json={
            "stream_id": "qa-pipeline-e2e-active",
            "max_hist_rows": 96,
            "steps_per_scenario": 3,
            "scenarios": ["normal_load"],
        },
    )
    assert run_resp.status_code == 202
    job_id = run_resp.json()["job_id"]
    active_resp = client.get("/pipeline/e2e/jobs/active?limit=10&include_result=false")
    assert active_resp.status_code in (200, 202)
    active_out = active_resp.json()
    assert active_out["status"] == "ok"
    assert active_out["active_job_count"] >= 1
    assert "active_statuses" in active_out["filters"]
    row = [j for j in active_out["jobs"] if j["job_id"] == job_id]
    assert len(row) == 1
    assert row[0]["status"] in {"queued", "running", "cancel_requested"}
    assert row[0]["result"] is None
    for _ in range(80):
        sr = client.get(f"/pipeline/e2e/status/{job_id}")
        assert sr.status_code in (200, 202)
        if sr.json()["status"] in {"success", "error", "canceled"}:
            break
        time.sleep(0.01)
    active_resp2 = client.get("/pipeline/e2e/jobs/active?limit=10&include_result=true")
    assert active_resp2.status_code in (200, 202)
    out2 = active_resp2.json()
    assert all(j["status"] in {"queued", "running", "cancel_requested"} for j in out2["jobs"])


def test_fastapi_pipeline_e2e_active_jobs_etag(monkeypatch):
    def fake_run_pipeline(self, max_hist_rows, steps_per_scenario, scenarios):
        time.sleep(0.1)
        return {
            "status": "success",
            "started_at": "2026-03-07T10:00:00+00:00",
            "completed_at": "2026-03-07T10:00:01+00:00",
            "stream_id": self.stream_id,
            "forecast_kpi": {"MAE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}, "RMSE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}, "MSE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}},
            "dispatch_kpi": {},
            "dashboard_health": {},
            "certification_health": {},
            "last_export_status": {"status": "success"},
            "qa_flag_summary": {},
            "summary_file": "output/mock_e2e_summary.json",
        }

    monkeypatch.setattr("api.qa_scorecard_fastapi.EcoAIMSEndToEndPipeline.run_pipeline", fake_run_pipeline)
    app = create_app()
    client = testclient.TestClient(app)
    first = client.get("/pipeline/e2e/jobs/active?limit=10&include_result=false")
    assert first.status_code in (200, 202)
    assert first.headers.get("vary") == "If-None-Match, If-Modified-Since"
    assert first.headers.get("cache-control") == "private, no-cache"
    etag1 = first.headers.get("etag")
    assert isinstance(etag1, str) and len(etag1) > 0
    second = client.get("/pipeline/e2e/jobs/active?limit=10&include_result=false", headers={"If-None-Match": etag1})
    assert second.status_code == 304
    assert second.headers.get("vary") == "If-None-Match, If-Modified-Since"
    assert second.headers.get("cache-control") == "private, no-cache"
    assert second.headers.get("etag") == etag1
    run_resp = client.post(
        "/pipeline/e2e/run/async",
        json={
            "stream_id": "qa-pipeline-e2e-etag",
            "max_hist_rows": 96,
            "steps_per_scenario": 3,
            "scenarios": ["normal_load"],
        },
    )
    assert run_resp.status_code == 202
    third = client.get("/pipeline/e2e/jobs/active?limit=10&include_result=false", headers={"If-None-Match": etag1})
    assert third.status_code in (200, 202)
    etag2 = third.headers.get("etag")
    assert isinstance(etag2, str) and len(etag2) > 0
    assert etag2 != etag1


def test_fastapi_pipeline_e2e_active_jobs_last_modified(monkeypatch):
    def fake_run_pipeline(self, max_hist_rows, steps_per_scenario, scenarios):
        time.sleep(0.1)
        return {
            "status": "success",
            "started_at": "2026-03-07T10:00:00+00:00",
            "completed_at": "2026-03-07T10:00:01+00:00",
            "stream_id": self.stream_id,
            "forecast_kpi": {"MAE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}, "RMSE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}, "MSE": {"HVAC": 1.0, "Lighting": 1.0, "Pump": 1.0}},
            "dispatch_kpi": {},
            "dashboard_health": {},
            "certification_health": {},
            "last_export_status": {"status": "success"},
            "qa_flag_summary": {},
            "summary_file": "output/mock_e2e_summary.json",
        }

    monkeypatch.setattr("api.qa_scorecard_fastapi.EcoAIMSEndToEndPipeline.run_pipeline", fake_run_pipeline)
    app = create_app()
    client = testclient.TestClient(app)
    first = client.get("/pipeline/e2e/jobs/active?limit=10&include_result=false")
    assert first.status_code in (200, 202)
    assert first.headers.get("vary") == "If-None-Match, If-Modified-Since"
    assert first.headers.get("cache-control") == "private, no-cache"
    lm1 = first.headers.get("last-modified")
    assert isinstance(lm1, str) and len(lm1) > 0
    second = client.get("/pipeline/e2e/jobs/active?limit=10&include_result=false", headers={"If-Modified-Since": lm1})
    assert second.status_code == 304
    assert second.headers.get("vary") == "If-None-Match, If-Modified-Since"
    assert second.headers.get("cache-control") == "private, no-cache"
    assert second.headers.get("last-modified") == lm1
    time.sleep(1.05)
    run_resp = client.post(
        "/pipeline/e2e/run/async",
        json={
            "stream_id": "qa-pipeline-e2e-last-modified",
            "max_hist_rows": 96,
            "steps_per_scenario": 3,
            "scenarios": ["normal_load"],
        },
    )
    assert run_resp.status_code == 202
    third = client.get("/pipeline/e2e/jobs/active?limit=10&include_result=false", headers={"If-Modified-Since": lm1})
    assert third.status_code in (200, 202)
    lm2 = third.headers.get("last-modified")
    assert isinstance(lm2, str) and len(lm2) > 0
    assert lm2 != lm1


def test_fastapi_pipeline_e2e_cache_headers_sample_internal_only_default():
    app = create_app()
    client = testclient.TestClient(app)
    r = client.get("/pipeline/e2e/cache/headers-sample")
    assert r.status_code == 404


def test_fastapi_pipeline_e2e_cache_headers_sample_enabled():
    app = create_app(enable_internal_debug_endpoints=True)
    client = testclient.TestClient(app)
    r = client.get("/pipeline/e2e/cache/headers-sample")
    assert r.status_code in (200, 202)
    out = r.json()
    assert out["status"] == "ok"
    assert out["endpoint"] == "/pipeline/e2e/jobs/active"
    assert out["sample_headers"]["cache-control"] == "private, no-cache"
    assert out["sample_headers"]["vary"] == "If-None-Match, If-Modified-Since"
    assert r.headers.get("cache-control") == "private, no-cache"
    assert r.headers.get("vary") == "If-None-Match, If-Modified-Since"
    assert isinstance(r.headers.get("etag"), str) and len(r.headers.get("etag")) > 0
    assert isinstance(r.headers.get("last-modified"), str) and len(r.headers.get("last-modified")) > 0


def test_fastapi_pipeline_e2e_cache_headers_sample_with_token_guard():
    app = create_app(enable_internal_debug_endpoints=True, qa_internal_debug_token="qa-secret")
    client = testclient.TestClient(app)
    denied = client.get("/pipeline/e2e/cache/headers-sample")
    assert denied.status_code == 403
    denied2 = client.get("/pipeline/e2e/cache/headers-sample", headers={"X-QA-Internal-Token": "wrong-secret"})
    assert denied2.status_code == 403
    allowed = client.get("/pipeline/e2e/cache/headers-sample", headers={"X-QA-Internal-Token": "qa-secret"})
    assert allowed.status_code in (200, 202)
    out = allowed.json()
    assert out["status"] == "ok"


def test_fastapi_pipeline_e2e_cache_headers_sample_token_not_logged_raw(caplog):
    app = create_app(enable_internal_debug_endpoints=True, qa_internal_debug_token="qa-secret")
    client = testclient.TestClient(app)
    with caplog.at_level(logging.WARNING, logger="api.qa_scorecard_fastapi"):
        denied = client.get("/pipeline/e2e/cache/headers-sample", headers={"X-QA-Internal-Token": "wrong-secret"})
    assert denied.status_code == 403
    logs = "\n".join(caplog.messages)
    assert "***masked***" in logs
    assert "wrong-secret" not in logs


def test_fastapi_request_logging_middleware_masks_sensitive_headers(caplog):
    app = create_app(enable_internal_debug_endpoints=True, qa_internal_debug_token="qa-secret")
    client = testclient.TestClient(app)
    with caplog.at_level(logging.INFO, logger="api.qa_scorecard_fastapi"):
        ok = client.get(
            "/pipeline/e2e/cache/headers-sample",
            headers={"X-QA-Internal-Token": "qa-secret", "X-Auth-Token": "auth-secret"},
        )
    assert ok.status_code in (200, 202)
    logs = "\n".join(caplog.messages)
    assert "http_request method=GET path=/pipeline/e2e/cache/headers-sample status=200" in logs
    assert "***masked***" in logs
    assert "qa-secret" not in logs
    assert "auth-secret" not in logs


def test_fastapi_request_logging_middleware_skips_health_paths(caplog):
    app = create_app()
    client = testclient.TestClient(app)
    with caplog.at_level(logging.INFO, logger="api.qa_scorecard_fastapi"):
        ok = client.get("/health")
    assert ok.status_code in (200, 202)
    logs = "\n".join(caplog.messages)
    assert "http_request method=GET path=/health" not in logs


def test_fastapi_request_logging_middleware_skip_paths_configurable(caplog):
    app = create_app(request_logging_skip_paths=[])
    client = testclient.TestClient(app)
    with caplog.at_level(logging.INFO, logger="api.qa_scorecard_fastapi"):
        ok = client.get("/health")
    assert ok.status_code in (200, 202)
    logs = "\n".join(caplog.messages)
    assert "http_request method=GET path=/health status=200" in logs


def test_fastapi_request_logging_middleware_normalizes_skip_paths(caplog):
    app = create_app(request_logging_skip_paths=["health", "/dashboard/health/", " /calibration/health/ "])
    client = testclient.TestClient(app)
    with caplog.at_level(logging.INFO, logger="api.qa_scorecard_fastapi"):
        ok = client.get("/health")
    assert ok.status_code in (200, 202)
    logs = "\n".join(caplog.messages)
    assert "http_request method=GET path=/health" not in logs


def test_fastapi_request_logging_middleware_includes_fe_trace_headers(caplog):
    app = create_app(request_logging_skip_paths=[])
    client = testclient.TestClient(app)
    with caplog.at_level(logging.INFO, logger="api.qa_scorecard_fastapi"):
        ok = client.get(
            "/qa/scorecard/dates",
            headers={
                "X-ECOAIMS-FE-BUILD": "fe-build-123",
                "X-ECOAIMS-FE-SESSION": "fe-session-abc",
                "X-ECOAIMS-FE-VERSION": "0.0.1",
            },
        )
    assert ok.status_code in (200, 202)
    logs = "\n".join(caplog.messages)
    assert "fe_build=fe-build-123" in logs
    assert "fe_session=fe-session-abc" in logs
    assert "fe_version=0.0.1" in logs


def test_cors_dev_default_allows_any_origin():
    app = create_app()
    client = testclient.TestClient(app)
    r = client.options(
        "/health",
        headers={
            "Origin": "http://example.local",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert r.status_code in (200, 202)
    assert r.headers.get("access-control-allow-origin") in {"*", "http://example.local"}


def test_cors_prod_requires_allowed_origins(monkeypatch):
    monkeypatch.setenv("ECOAIMS_CORS_MODE", "prod")
    monkeypatch.delenv("ECOAIMS_ALLOWED_ORIGINS", raising=False)
    with pytest.raises(RuntimeError):
        create_app()


def test_cors_prod_allows_configured_origins(monkeypatch):
    monkeypatch.setenv("ECOAIMS_CORS_MODE", "prod")
    monkeypatch.setenv("ECOAIMS_ALLOWED_ORIGINS", "https://app.example.com, https://admin.example.com")
    app = create_app()
    client = testclient.TestClient(app)
    r = client.options(
        "/health",
        headers={
            "Origin": "https://app.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert r.status_code in (200, 202)
    assert r.headers.get("access-control-allow-origin") == "https://app.example.com"


def test_mask_sensitive_headers_masks_sensitive_values():
    masked = mask_sensitive_headers(
        {
            "X-QA-Internal-Token": "qa-secret",
            "Authorization": "Bearer abc",
            "X-Auth-Token": "token-1",
            "Api-Key": "token-2",
            "X-Request-Id": "req-123",
        }
    )
    assert masked["X-QA-Internal-Token"] == "***masked***"
    assert masked["Authorization"] == "***masked***"
    assert masked["X-Auth-Token"] == "***masked***"
    assert masked["Api-Key"] == "***masked***"
    assert masked["X-Request-Id"] == "req-123"


def test_contracts_index_contains_core_endpoints():
    app = create_app()
    client = testclient.TestClient(app)
    r = client.get("/api/contracts/index")
    assert r.status_code in (200, 202)
    data = r.json()
    endpoint_map = data.get("endpoint_map")
    assert isinstance(endpoint_map, dict)
    assert "GET /api/energy-data" in endpoint_map
    assert "GET /api/precooling/status" in endpoint_map
    assert "POST /api/precooling/settings" in endpoint_map


def test_energy_data_has_timestamp_records_and_soc_guardrail():
    app = create_app()
    client = testclient.TestClient(app)
    r = client.get("/api/energy-data?stream_id=default&limit=12")
    assert r.status_code in (200, 202)
    data = r.json()
    assert data.get("contract_manifest_id") == "energy_data_contract"
    assert isinstance(data.get("timestamp"), str) and data["timestamp"]
    records = data.get("records")
    assert isinstance(records, list)
    assert len(records) == 12
    assert isinstance(records[-1].get("timestamp"), str) and records[-1]["timestamp"]
    batt = data.get("battery")
    assert isinstance(batt, dict)
    soc_pct = batt.get("soc_pct")
    assert isinstance(soc_pct, (int, float))
    assert 20.0 <= float(soc_pct) <= 80.0


def test_sensor_energy_live_ingest_updates_energy_data():
    app = create_app()
    client = testclient.TestClient(app)
    payload = {
        "source": "unit_test",
        "records": [
            {"timestamp": "2026-03-15T05:00:00+00:00", "solar": 10, "wind": 2, "grid": 3, "biofuel": 1, "battery": -4, "soc_pct": 55},
            {"timestamp": "2026-03-15T05:05:00+00:00", "solar": 11, "wind": 2, "grid": 3, "biofuel": 1, "battery": -3, "soc_pct": 56},
        ],
    }
    w = client.post("/api/sensors/energy-live/1/a?write_file=false", json=payload)
    assert w.status_code in (200, 202)
    wd = w.json()
    assert wd.get("ok") is True
    r = client.get("/api/energy-data?stream_id=floor1_a&limit=2")
    assert r.status_code in (200, 202)
    data = r.json()
    records = data.get("records") or []
    assert len(records) == 2
    assert float(records[-1]["solar"]) == 11.0


def test_precooling_settings_endpoints_include_contract_metadata():
    app = create_app()
    client = testclient.TestClient(app)
    g = client.get("/api/precooling/settings")
    assert g.status_code in (200, 202)
    gd = g.json()
    assert isinstance(gd.get("contract_manifest_id"), str) and gd["contract_manifest_id"]
    assert isinstance(gd.get("contract_manifest_version"), str) and gd["contract_manifest_version"]
    assert isinstance(gd.get("contract_manifest_hash"), str) and gd["contract_manifest_hash"]
