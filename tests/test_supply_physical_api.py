"""
Smoke Test — Physical Supply Estimate Endpoint

Tests POST /api/v1/forecast/supply/physical/estimate
using FastAPI TestClient with NO database dependency
(since the endpoint is pure computation).

Run:  python -m pytest tests/test_supply_physical_api.py -v
"""

from __future__ import annotations

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient

from api.app_factory import create_app

# ── Build the FastAPI app (no DB override needed) ──────────────────────
app = create_app()
client = TestClient(app)

# ═══════════════════════════════════════════════════════════════════════
# Tests
# ═══════════════════════════════════════════════════════════════════════

ENDPOINT = "/api/v1/forecast/supply/physical/estimate"


class TestSupplyPhysicalEstimate:
    """Smoke tests for POST /api/v1/forecast/supply/physical/estimate."""

    def test_estimate_success(self):
        """Nominal case: valid GHI & wind speed returns 200 + expected keys."""
        payload = {
            "ghi_daily_kWh_m2": 5.0,
            "wind_speed_mean": 6.0,
        }
        resp = client.post(ENDPOINT, json=payload)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"

        data = resp.json()
        # All expected keys present
        assert "estimated_pv_kWh_day" in data
        assert "estimated_wt_kWh_day" in data
        assert "estimated_total_supply_kWh_day" in data
        assert "confidence" in data

        # Types are float/str
        assert isinstance(data["estimated_pv_kWh_day"], float)
        assert isinstance(data["estimated_wt_kWh_day"], float)
        assert isinstance(data["estimated_total_supply_kWh_day"], float)
        assert isinstance(data["confidence"], str)

        # Sanity: total = pv + wt (within rounding tolerance)
        total = round(data["estimated_pv_kWh_day"] + data["estimated_wt_kWh_day"], 4)
        assert abs(total - data["estimated_total_supply_kWh_day"]) < 1e-4

    def test_estimate_with_day_status(self):
        """With day_status='complete_day' → confidence='normal'."""
        payload = {
            "ghi_daily_kWh_m2": 4.0,
            "wind_speed_mean": 5.0,
            "day_status": "complete_day",
        }
        resp = client.post(ENDPOINT, json=payload)
        assert resp.status_code == 200
        assert resp.json()["confidence"] == "normal"

    def test_estimate_with_partial_day(self):
        """With day_status='partial_day' → confidence='low'."""
        payload = {
            "ghi_daily_kWh_m2": 3.0,
            "wind_speed_mean": 4.0,
            "day_status": "partial_day",
        }
        resp = client.post(ENDPOINT, json=payload)
        assert resp.status_code == 200
        assert resp.json()["confidence"] == "low"

    def test_estimate_with_no_data_status(self):
        """With day_status='no_data' → confidence='none'."""
        payload = {
            "ghi_daily_kWh_m2": 2.0,
            "wind_speed_mean": 3.0,
            "day_status": "no_data",
        }
        resp = client.post(ENDPOINT, json=payload)
        assert resp.status_code == 200
        assert resp.json()["confidence"] == "none"

    def test_estimate_unknown_status(self):
        """With unrecognised day_status → confidence='unknown'."""
        payload = {
            "ghi_daily_kWh_m2": 2.5,
            "wind_speed_mean": 3.5,
            "day_status": "foobar_status",
        }
        resp = client.post(ENDPOINT, json=payload)
        assert resp.status_code == 200
        assert resp.json()["confidence"] == "unknown"

    def test_estimate_missing_field(self):
        """Missing required field 'ghi_daily_kWh_m2' → 422."""
        payload = {"wind_speed_mean": 6.0}
        resp = client.post(ENDPOINT, json=payload)
        assert resp.status_code == 422

    def test_estimate_negative_ghi(self):
        """Negative GHI → 422 (field validation ge=0)."""
        payload = {"ghi_daily_kWh_m2": -1.0, "wind_speed_mean": 5.0}
        resp = client.post(ENDPOINT, json=payload)
        assert resp.status_code == 422

    def test_estimate_negative_wind(self):
        """Negative wind speed → 422 (field validation ge=0)."""
        payload = {"ghi_daily_kWh_m2": 3.0, "wind_speed_mean": -0.5}
        resp = client.post(ENDPOINT, json=payload)
        assert resp.status_code == 422

    def test_estimate_zero_inputs(self):
        """Zero GHI and wind → PV=0, WT=0, total=0, confidence=unknown."""
        payload = {"ghi_daily_kWh_m2": 0.0, "wind_speed_mean": 0.0}
        resp = client.post(ENDPOINT, json=payload)
        assert resp.status_code == 200
        data = resp.json()
        assert data["estimated_pv_kWh_day"] == 0.0
        assert data["estimated_wt_kWh_day"] == 0.0
        assert data["estimated_total_supply_kWh_day"] == 0.0
        assert data["confidence"] == "unknown"

    def test_estimate_high_wind(self):
        """Wind above cut-out → WT=0."""
        payload = {"ghi_daily_kWh_m2": 4.0, "wind_speed_mean": 30.0}
        resp = client.post(ENDPOINT, json=payload)
        assert resp.status_code == 200
        assert resp.json()["estimated_wt_kWh_day"] == 0.0