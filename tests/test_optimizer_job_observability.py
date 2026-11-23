from __future__ import annotations

import time
from uuid import uuid4

import pytest

pytest.importorskip("httpx")
testclient = pytest.importorskip("fastapi.testclient")

from api.app_factory import create_app


def test_optimizer_dispatch_job_status_endpoint_tracks_lifecycle():
    app = create_app()
    client = testclient.TestClient(app)

    stream_id = f"optimizer-job-{uuid4().hex[:8]}"
    client.post("/ai/optimizer/dispatch/reset", json={"stream_id": stream_id})
    ts = "2026-04-02T03:00:00+00:00"

    body = {
        "stream_id": stream_id,
        "optimizer_backend": "hybrid",
        "demand_row": {"timestamp": ts, "HVAC": 10.0, "Lighting": 5.0, "Pump": 2.0},
        "supply_row": {"timestamp": ts, "PV_potential_kWh": 0.0, "WT_potential_kWh": 0.0},
        "end_use_cols": ["HVAC", "Lighting", "Pump"],
        "optimizer_config": {"grid_import_limit_kw": 80.0},
    }
    r = client.post("/ai/optimizer/dispatch", json=body)
    assert r.status_code in (200, 202)
    job_id = r.json().get("job_id")
    assert isinstance(job_id, str) and job_id

    snapshot = None
    for _ in range(60):
        s = client.get(f"/ai/optimizer/jobs/{job_id}")
        assert s.status_code in (200, 404)
        if s.status_code == 200:
            payload = s.json()
            snapshot = payload.get("job")
            if snapshot and snapshot.get("status") in {"success", "error"}:
                break
        time.sleep(0.05)

    assert snapshot is not None
    assert snapshot.get("job_id") == job_id
    assert snapshot.get("stream_id") == stream_id
    assert snapshot.get("endpoint_key") == "POST /ai/optimizer/dispatch"
    assert snapshot.get("mode") == "single"
    assert snapshot.get("optimizer_backend") == "hybrid"
    assert snapshot.get("status") in {"success", "error"}
    assert snapshot.get("completed_at") is not None
    if snapshot.get("status") == "success":
        assert snapshot.get("last_dashboard_timestamp") == ts
