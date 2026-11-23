"""
End-to-end Route Registration Smoke Test.

Verifies that the key supply and AWS weather endpoints are properly
registered in the FastAPI application and respond with correct HTTP
status codes and JSON structure.

This is a lightweight integration test — no heavy model loading,
no external database dependencies.  AWS endpoints use an isolated
temporary SQLite database.

Run:
    python -m pytest tests/test_ecoaims_route_registration.py -v
"""

from __future__ import annotations

import os
import sys
import json
from datetime import datetime, timezone

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from api.app_factory import create_app
from api.database import Base, get_db

# ═══════════════════════════════════════════════════════════════════
# Isolated test database for AWS weather endpoints
# ═══════════════════════════════════════════════════════════════════

_TEST_DB_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", ".run")
)
os.makedirs(_TEST_DB_DIR, exist_ok=True)
_TEST_DB_PATH = os.path.join(_TEST_DB_DIR, "test_ecoaims_route_registration.db")
_TEST_DB_URL = f"sqlite:///{_TEST_DB_PATH}"

_test_engine = create_engine(
    _TEST_DB_URL,
    connect_args={"check_same_thread": False, "timeout": 10},
)
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_test_engine)


def override_get_db():
    """Yield a session on the isolated test database."""
    db = TestSessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


# ── Create all tables ────────────────────────────────────────────
Base.metadata.create_all(bind=_test_engine)

# ── Build app with DB override ───────────────────────────────────
app = create_app()
app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)

# ═══════════════════════════════════════════════════════════════════
# Expected endpoint paths
# ═══════════════════════════════════════════════════════════════════

EXPECTED_PATHS = {
    "supply_physical_estimate": "/api/v1/forecast/supply/physical/estimate",
    "weather_aws_ingest": "/api/v1/weather/aws/ingest",
    "weather_aws_latest": "/api/v1/weather/aws/latest",
    "weather_aws_range": "/api/v1/weather/aws/range",
    "weather_aws_daily": "/api/v1/weather/aws/daily",
}


def _get_registered_paths() -> set[str]:
    """Return set of path strings registered in the FastAPI app."""
    registered: set[str] = set()
    for route in app.routes:
        if hasattr(route, "path"):
            registered.add(route.path)
    return registered


# ═══════════════════════════════════════════════════════════════════
# Tests
# ═══════════════════════════════════════════════════════════════════


class TestRouteRegistration:
    """Verify that every expected endpoint path is in FastAPI's route table."""

    def test_all_expected_paths_registered(self):
        registered = _get_registered_paths()
        for name, path in EXPECTED_PATHS.items():
            assert path in registered, (
                f"Expected route '{name}' at '{path}' is NOT registered in the app.\n"
                f"Registered paths: {sorted(registered)}"
            )

    def test_methods_are_correct(self):
        """Verify that each route uses the correct HTTP method."""
        route_map: dict[str, str] = {}
        for route in app.routes:
            if hasattr(route, "path") and hasattr(route, "methods"):
                for method in route.methods:
                    route_map.setdefault(route.path, set()).add(method)

        # Supply physical estimate
        methods = route_map.get(EXPECTED_PATHS["supply_physical_estimate"], set())
        assert "POST" in methods, f"Expected POST for supply physical estimate, got {methods}"

        # AWS ingest
        methods = route_map.get(EXPECTED_PATHS["weather_aws_ingest"], set())
        assert "POST" in methods, f"Expected POST for AWS ingest, got {methods}"

        # AWS latest, range, daily
        for name in ["weather_aws_latest", "weather_aws_range", "weather_aws_daily"]:
            methods = route_map.get(EXPECTED_PATHS[name], set())
            assert "GET" in methods, f"Expected GET for {name}, got {methods}"


class TestSupplyPhysicalEndpoint:
    """Lightweight integration test for POST /physical/estimate."""

    ENDPOINT = EXPECTED_PATHS["supply_physical_estimate"]

    def test_200_ok_structure(self):
        """Nominal payload returns 200 with all expected keys."""
        payload = {"ghi_daily_kWh_m2": 5.0, "wind_speed_mean": 6.0}
        resp = client.post(self.ENDPOINT, json=payload)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        data = resp.json()
        assert "estimated_pv_kWh_day" in data
        assert "estimated_wt_kWh_day" in data
        assert "estimated_total_supply_kWh_day" in data
        assert "confidence" in data
        # total = pv + wt
        assert abs(data["estimated_total_supply_kWh_day"] - (data["estimated_pv_kWh_day"] + data["estimated_wt_kWh_day"])) < 1e-4

    def test_422_on_missing_field(self):
        """Missing required field returns 422."""
        resp = client.post(self.ENDPOINT, json={"wind_speed_mean": 5.0})
        assert resp.status_code == 422

    def test_422_on_negative_ghi(self):
        """Negative GHI returns 422."""
        resp = client.post(self.ENDPOINT, json={"ghi_daily_kWh_m2": -1.0, "wind_speed_mean": 5.0})
        assert resp.status_code == 422

    def test_json_structure_stable(self):
        """Response keys are exactly the expected set (no extra keys)."""
        payload = {"ghi_daily_kWh_m2": 3.0, "wind_speed_mean": 4.0}
        resp = client.post(self.ENDPOINT, json=payload)
        assert resp.status_code == 200
        data = resp.json()
        expected_keys = {"estimated_pv_kWh_day", "estimated_wt_kWh_day", "estimated_total_supply_kWh_day", "confidence"}
        assert set(data.keys()) == expected_keys, f"Keys mismatch: {set(data.keys())} != {expected_keys}"


class TestAwsIngestEndpoint:
    """Integration test for POST /api/v1/weather/aws/ingest."""

    ENDPOINT = EXPECTED_PATHS["weather_aws_ingest"]
    VALID_PAYLOAD = {
        "station_id": "AWS001",
        "timestamp": "2026-05-14T06:00:00+07:00",
        "temperature": 28.5,
        "humidity": 78.0,
        "pressure": 1009.3,
        "solar_radiation": 650.0,
        "wind_speed": 3.2,
        "wind_direction": 180.0,
        "rainfall": 0.0,
        "battery_voltage": 12.5,
    }

    def _clean_table(self):
        from api.models import WeatherObservation
        db = TestSessionLocal()
        db.query(WeatherObservation).delete()
        db.commit()
        db.close()

    def test_200_ok_structure(self):
        """Valid payload → 200 + correct response structure."""
        self._clean_table()
        resp = client.post(self.ENDPOINT, json=self.VALID_PAYLOAD)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text[:300]}"
        data = resp.json()
        # Verify stable response structure
        assert data.get("ok") is True
        assert isinstance(data.get("id"), int)
        assert data.get("id", 0) > 0
        assert data.get("station_id") == "AWS001"
        assert data.get("quality_flag") == "good"
        assert isinstance(data.get("quality_messages"), list)

    def test_422_empty_station_id(self):
        """Empty station_id → 422."""
        payload = dict(self.VALID_PAYLOAD, station_id="")
        resp = client.post(self.ENDPOINT, json=payload)
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text[:200]}"

    def test_ok_structure_stable(self):
        """Response keys are stable."""
        self._clean_table()
        resp = client.post(self.ENDPOINT, json=self.VALID_PAYLOAD)
        assert resp.status_code == 200
        data = resp.json()
        expected_keys = {"ok", "id", "station_id", "timestamp", "quality_flag", "quality_messages"}
        assert set(data.keys()) == expected_keys, f"Keys mismatch: {set(data.keys())} != {expected_keys}"


class TestAwsLatestEndpoint:
    """Integration test for GET /api/v1/weather/aws/latest."""

    INGEST_ENDPOINT = EXPECTED_PATHS["weather_aws_ingest"]
    ENDPOINT = EXPECTED_PATHS["weather_aws_latest"]
    VALID_PAYLOAD = {
        "station_id": "AWS001",
        "timestamp": "2026-05-14T06:00:00+07:00",
        "temperature": 28.5,
        "humidity": 78.0,
        "pressure": 1009.3,
        "solar_radiation": 650.0,
        "wind_speed": 3.2,
        "wind_direction": 180.0,
        "rainfall": 0.0,
        "battery_voltage": 12.5,
    }

    def _ingest_two_records(self):
        """Insert 2 records with different timestamps."""
        from api.models import WeatherObservation
        db = TestSessionLocal()
        db.query(WeatherObservation).delete()
        db.commit()
        db.close()

        ts1 = "2026-05-14T05:00:00+07:00"
        ts2 = "2026-05-14T06:00:00+07:00"
        p1 = dict(self.VALID_PAYLOAD, timestamp=ts1, temperature=27.0)
        p2 = dict(self.VALID_PAYLOAD, timestamp=ts2, temperature=28.0)
        client.post(self.INGEST_ENDPOINT, json=p1)
        client.post(self.INGEST_ENDPOINT, json=p2)

    def test_200_ok_structure(self):
        """GET /latest with valid station_id returns 200 + stable structure."""
        self._ingest_two_records()
        resp = client.get(self.ENDPOINT, params={"station_id": "AWS001", "limit": 1})
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text[:300]}"
        data = resp.json()
        assert data.get("ok") is True
        assert data.get("station_id") == "AWS001"
        assert isinstance(data.get("count"), int)
        assert isinstance(data.get("data"), list)
        # Latest record should be temperature=28.0
        if data["count"] > 0:
            assert data["data"][0]["temperature"] == 28.0

    def test_422_missing_station_id(self):
        """Missing station_id → 422."""
        resp = client.get(self.ENDPOINT)
        assert resp.status_code == 422

    def test_ok_structure_stable(self):
        """Response keys are stable for successful call."""
        self._ingest_two_records()
        resp = client.get(self.ENDPOINT, params={"station_id": "AWS001", "limit": 1})
        assert resp.status_code == 200
        data = resp.json()
        expected_keys = {"ok", "station_id", "count", "data"}
        assert set(data.keys()) == expected_keys, f"Keys mismatch: {set(data.keys())} != {expected_keys}"


class TestAwsRangeEndpoint:
    """Integration test for GET /api/v1/weather/aws/range."""

    INGEST_ENDPOINT = EXPECTED_PATHS["weather_aws_ingest"]
    ENDPOINT = EXPECTED_PATHS["weather_aws_range"]
    VALID_PAYLOAD = {
        "station_id": "AWS001",
        "timestamp": "2026-05-14T06:00:00+07:00",
        "temperature": 28.5,
        "humidity": 78.0,
        "pressure": 1009.3,
        "solar_radiation": 650.0,
        "wind_speed": 3.2,
        "wind_direction": 180.0,
        "rainfall": 0.0,
        "battery_voltage": 12.5,
    }

    def _ingest_three_records(self):
        """Insert 3 records with different timestamps."""
        from api.models import WeatherObservation
        db = TestSessionLocal()
        db.query(WeatherObservation).delete()
        db.commit()
        db.close()

        ts_list = [
            "2026-05-14T05:00:00+07:00",
            "2026-05-14T06:00:00+07:00",
            "2026-05-14T07:00:00+07:00",
        ]
        for i, ts in enumerate(ts_list):
            p = dict(self.VALID_PAYLOAD, timestamp=ts, temperature=25.0 + i)
            client.post(self.INGEST_ENDPOINT, json=p)

    def test_200_ok_structure(self):
        """GET /range with valid params returns 200 + stable structure."""
        self._ingest_three_records()
        resp = client.get(
            self.ENDPOINT,
            params={
                "station_id": "AWS001",
                "start": "2026-05-14T05:30:00+07:00",
                "end": "2026-05-14T07:30:00+07:00",
            },
        )
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text[:300]}"
        data = resp.json()
        assert data.get("ok") is True
        assert data.get("station_id") == "AWS001"
        assert isinstance(data.get("count"), int)
        assert isinstance(data.get("data"), list)
        # Should return 2 records (06:00 and 07:00)
        assert data["count"] == 2, f"Expected 2 records in range, got {data['count']}"

    def test_422_start_after_end(self):
        """start > end returns 422."""
        resp = client.get(
            self.ENDPOINT,
            params={
                "station_id": "AWS001",
                "start": "2026-05-14T07:00:00+07:00",
                "end": "2026-05-14T05:00:00+07:00",
            },
        )
        assert resp.status_code == 422

    def test_ok_structure_stable(self):
        """Response keys are stable for successful call."""
        self._ingest_three_records()
        resp = client.get(
            self.ENDPOINT,
            params={
                "station_id": "AWS001",
                "start": "2026-05-14T04:00:00+07:00",
                "end": "2026-05-14T08:00:00+07:00",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        expected_keys = {"ok", "station_id", "start", "end", "count", "data"}
        assert set(data.keys()) == expected_keys, f"Keys mismatch: {set(data.keys())} != {expected_keys}"


class TestAwsDailyEndpoint:
    """Lightweight integration test for GET /api/v1/weather/aws/daily."""

    INGEST_ENDPOINT = EXPECTED_PATHS["weather_aws_ingest"]
    ENDPOINT = EXPECTED_PATHS["weather_aws_daily"]
    VALID_PAYLOAD = {
        "station_id": "AWS001",
        "timestamp": "2026-05-14T06:00:00+07:00",
        "temperature": 28.5,
        "humidity": 78.0,
        "pressure": 1009.3,
        "solar_radiation": 650.0,
        "wind_speed": 3.2,
        "wind_direction": 180.0,
        "rainfall": 0.0,
        "battery_voltage": 12.5,
    }

    def _ingest_single(self):
        from api.models import WeatherObservation
        db = TestSessionLocal()
        db.query(WeatherObservation).delete()
        db.commit()
        db.close()
        client.post(self.INGEST_ENDPOINT, json=self.VALID_PAYLOAD)

    def test_200_ok_structure(self):
        """GET /daily returns 200 with data for the ingested date."""
        self._ingest_single()
        resp = client.get(
            self.ENDPOINT,
            params={"date": "2026-05-14", "station_id": "AWS001"},
        )
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text[:300]}"
        data = resp.json()
        assert data.get("station_id") == "AWS001"
        assert data.get("date") == "2026-05-14"
        # Single observation should yield partial_day
        assert data.get("day_status") == "partial_day"

    def test_422_invalid_date_format(self):
        """Invalid date format returns 422."""
        resp = client.get(
            self.ENDPOINT,
            params={"date": "14-05-2026", "station_id": "AWS001"},
        )
        assert resp.status_code == 422

    def test_ok_structure_stable(self):
        """Response keys are stable for successful call."""
        self._ingest_single()
        resp = client.get(
            self.ENDPOINT,
            params={"date": "2026-05-14", "station_id": "AWS001"},
        )
        assert resp.status_code == 200
        data = resp.json()
        # At minimum must contain these keys
        assert "station_id" in data
        assert "date" in data
        assert "day_status" in data


# ═══════════════════════════════════════════════════════════════════
# Cleanup test database after all tests
# ═══════════════════════════════════════════════════════════════════

def teardown_module(module):
    """Remove the isolated test database after the module runs."""
    try:
        import time
        Base.metadata.drop_all(bind=_test_engine)
        _test_engine.dispose()
        time.sleep(0.1)
        if os.path.exists(_TEST_DB_PATH):
            os.remove(_TEST_DB_PATH)
    except Exception:
        pass  # Best-effort cleanup