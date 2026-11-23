from __future__ import annotations

from datetime import datetime, timezone, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from api.app_factory import create_app
from api.database import SessionLocal
from api.models import IndoorReading


@pytest.fixture()
def client():
    app = create_app()
    return TestClient(app)


def test_v1_requires_request_id(client, monkeypatch):
    monkeypatch.setenv("INDOOR_SENSOR_ENABLED", "1")
    res = client.post("/api/v1/data/indoor/raw", json={"records": []})
    assert res.status_code == 400


def test_v1_idempotency_replay(client, monkeypatch):
    monkeypatch.setenv("INDOOR_SENSOR_ENABLED", "1")
    now = datetime.now(timezone.utc).replace(microsecond=0)
    req_id = f"req-indoor-v1-{uuid4().hex}"
    headers = {"X-Request-ID": req_id}
    payload = {
        "records": [
            {"zone_id": "floor1_a", "timestamp_utc": now.isoformat(), "zone_temp_c": 24.0, "zone_rh_pct": 55.0, "co2_ppm": 650.0}
        ]
    }
    res1 = client.post("/api/v1/data/indoor/raw", json=payload, headers=headers)
    assert res1.status_code == 200, res1.text
    out1 = res1.json()
    assert out1["ok"] is True
    assert out1["replayed"] is False

    res2 = client.post("/api/v1/data/indoor/raw", json=payload, headers=headers)
    assert res2.status_code == 200, res2.text
    out2 = res2.json()
    assert out2["ok"] is True
    assert out2["replayed"] is True
    assert out2["request_id"] == req_id


def test_v1_drift_rejects_without_admin_bypass(client, monkeypatch):
    monkeypatch.setenv("INDOOR_SENSOR_ENABLED", "1")
    monkeypatch.setenv("INDOOR_V1_DRIFT_MINUTES", "15")
    old = (datetime.now(timezone.utc) - timedelta(hours=1)).replace(microsecond=0)
    headers = {"X-Request-ID": f"req-indoor-v1-drift-{uuid4().hex}"}
    payload = {"records": [{"zone_id": "floor1_a", "timestamp_utc": old.isoformat(), "zone_temp_c": 24.0, "zone_rh_pct": 55.0}]}
    res = client.post("/api/v1/data/indoor/raw", json=payload, headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["rejected"] == 1
    assert data["accepted"] == 0


def test_v1_drift_admin_bypass_allows_accept(client, monkeypatch):
    monkeypatch.setenv("INDOOR_SENSOR_ENABLED", "1")
    monkeypatch.setenv("INDOOR_ADMIN_API_KEY", "secret-admin-key")
    monkeypatch.setenv("INDOOR_V1_DRIFT_MINUTES", "15")
    old = (datetime.now(timezone.utc) - timedelta(hours=1)).replace(microsecond=0)
    headers = {"X-Request-ID": f"req-indoor-v1-drift-admin-{uuid4().hex}", "X-Indoor-Admin-Key": "secret-admin-key"}
    payload = {"records": [{"zone_id": "floor1_a", "timestamp_utc": old.isoformat(), "zone_temp_c": 24.0, "zone_rh_pct": 55.0}]}
    res = client.post("/api/v1/data/indoor/raw", json=payload, headers=headers)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["accepted"] == 1


def test_v1_rate_limit_429_with_retry_after(client, monkeypatch):
    monkeypatch.setenv("INDOOR_SENSOR_ENABLED", "1")
    monkeypatch.setenv("INDOOR_V1_ZONE_RATE_LIMIT_PER_MIN", "1")
    now = datetime.now(timezone.utc).replace(microsecond=0)
    payload = {"records": [{"zone_id": "rate_zone", "timestamp_utc": now.isoformat(), "zone_temp_c": 24.0, "zone_rh_pct": 55.0}]}
    res1 = client.post("/api/v1/data/indoor/raw", json=payload, headers={"X-Request-ID": f"req-rate-1-{uuid4().hex}"})
    assert res1.status_code == 200
    res2 = client.post("/api/v1/data/indoor/raw", json=payload, headers={"X-Request-ID": f"req-rate-2-{uuid4().hex}"})
    assert res2.status_code == 429
    assert "Retry-After" in res2.headers


def test_v1_latest_returns_row(client, monkeypatch):
    monkeypatch.setenv("INDOOR_SENSOR_ENABLED", "1")
    zone_id = "latest_zone"
    now = datetime.now(timezone.utc).replace(microsecond=0)
    payload = {"records": [{"zone_id": zone_id, "timestamp_utc": now.isoformat(), "zone_temp_c": 24.5, "zone_rh_pct": 54.0}]}
    res = client.post("/api/v1/data/indoor/raw", json=payload, headers={"X-Request-ID": f"req-latest-1-{uuid4().hex}"})
    assert res.status_code == 200
    got = client.get("/api/v1/data/indoor/latest", params={"zone_id": zone_id})
    assert got.status_code == 200
    data = got.json()
    assert data["ok"] is True
    assert data["latest"]["zone_temp_c"] == pytest.approx(24.5)

    with SessionLocal() as db:
        db.query(IndoorReading).filter(IndoorReading.zone_id == zone_id).delete()
        db.commit()
