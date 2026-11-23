import pytest


fastapi = pytest.importorskip("fastapi")
pytest.importorskip("httpx")
testclient = pytest.importorskip("fastapi.testclient")

from api.qa_scorecard_fastapi import create_app
from optimizer.adaptive_control import OptimizerConfig


def test_optimizer_config_soc_is_clamped_to_20_80():
    cfg = OptimizerConfig(battery_soc_min=0.0, battery_soc_max=1.0, battery_soc_initial=0.0)
    assert cfg.battery_soc_min == 0.2
    assert cfg.battery_soc_max == 0.8
    assert cfg.battery_soc_initial == 0.2


def test_energy_data_soc_pct_guardrail_clamps_sensor_payload():
    app = create_app()
    client = testclient.TestClient(app)
    w0 = client.post(
        "/api/sensors/energy-live/2/b?write_file=false",
        json={
            "source": "unit_test",
            "records": [
                {"timestamp": "2026-03-15T05:00:00+00:00", "solar": 0, "wind": 0, "grid": 0, "biofuel": 0, "battery": 0, "soc_pct": 0},
            ],
        },
    )
    assert w0.status_code in (200, 202)
    r0 = client.get("/api/energy-data?stream_id=floor2_b&limit=1")
    assert r0.status_code in (200, 202)
    d0 = r0.json()
    assert float((d0.get("battery") or {}).get("soc_pct")) == 20.0

    w1 = client.post(
        "/api/sensors/energy-live/2/b?write_file=false",
        json={
            "source": "unit_test",
            "records": [
                {"timestamp": "2026-03-15T05:05:00+00:00", "solar": 0, "wind": 0, "grid": 0, "biofuel": 0, "battery": 0, "soc_pct": 99},
            ],
        },
    )
    assert w1.status_code in (200, 202)
    r1 = client.get("/api/energy-data?stream_id=floor2_b&limit=1")
    assert r1.status_code in (200, 202)
    d1 = r1.json()
    assert float((d1.get("battery") or {}).get("soc_pct")) == 80.0
