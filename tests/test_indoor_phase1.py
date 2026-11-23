from __future__ import annotations

from datetime import datetime, timezone, timedelta

import pytest
from fastapi.testclient import TestClient

from api.app_factory import create_app
from api.database import SessionLocal, engine
from api.models import IndoorReading


@pytest.fixture()
def client():
    app = create_app()
    return TestClient(app)


def test_health_deep_reports_wal(client):
    res = client.get("/health/deep")
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["db"]["ok"] is True
    assert str(data["db"]["journal_mode"]).lower() == "wal"


def test_indoor_tables_exist():
    with engine.connect() as conn:
        rows = conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'indoor_%';").fetchall()
    names = {r[0] for r in rows}
    assert "indoor_readings" in names
    assert "indoor_readings_rejected" in names
    assert "indoor_ingest_idempotency" in names


def test_indoor_sensor_disabled_returns_503(client, monkeypatch):
    monkeypatch.delenv("INDOOR_SENSOR_ENABLED", raising=False)
    res = client.post("/api/sensors/indoor-live", json={"records": []})
    assert res.status_code == 503


def test_indoor_sensor_happy_path_inserts_rows(client, monkeypatch):
    monkeypatch.setenv("INDOOR_SENSOR_ENABLED", "1")
    zone_id = "test_zone_indoor_phase1"
    now = datetime.now(timezone.utc).replace(microsecond=0)
    payload = {
        "records": [
            {"timestamp_utc": now.isoformat(), "zone_id": zone_id, "zone_temp_c": 25.0, "zone_rh_pct": 55.0, "co2_ppm": 800.0},
            {"timestamp_utc": (now + timedelta(minutes=5)).isoformat(), "zone_id": zone_id, "zone_temp_c": 25.2, "zone_rh_pct": 55.5, "co2_ppm": 820.0},
        ]
    }
    res = client.post("/api/sensors/indoor-live", json=payload)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["ok"] is True
    assert data["accepted"] == 2

    try:
        with SessionLocal() as db:
            n = db.query(IndoorReading).filter(IndoorReading.zone_id == zone_id).count()
            assert n >= 2
    finally:
        with SessionLocal() as db:
            db.query(IndoorReading).filter(IndoorReading.zone_id == zone_id).delete()
            db.commit()


def test_indoor_csv_disabled_returns_503(client, monkeypatch):
    monkeypatch.delenv("INDOOR_CSV_ENABLED", raising=False)
    res = client.post("/api/indoor/csv/upload", json={"csv_text": "timestamp_utc,zone_temp_c,zone_rh_pct,zone_id\n"})
    assert res.status_code == 503
