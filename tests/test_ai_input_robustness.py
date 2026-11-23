"""Ketahanan: ramalan AI yang ngaco tidak boleh membuat setpoint keluar batas keras (tracker 3.7)."""
import math
import pytest

from precooling.service import run_precooling_engine
from tests.test_precooling_engine import _payload

BAD = [
    {"outdoor_temp_c": 500.0, "load_kw": 1e9},
    {"outdoor_temp_c": -300.0, "load_kw": -50.0},
    {"outdoor_temp_c": 0.0, "load_kw": 0.0},
]


def _with_ai(vals):
    p = _payload()
    p["optimizer_backend"] = "mpc"
    p["mpc_horizon_steps"] = 3
    p["ai_forecast"] = {
        "issue_time": "2026-03-15T04:00:00+00:00",
        "models": {"temp": "x", "load": "y"},
        "task": "dayahead",
        "points": [dict(timestamp=w["timestamp"], **vals) for w in p["weather"]],
    }
    return p


@pytest.mark.parametrize("vals", BAD)
def test_garbage_ai_forecast_keeps_setpoints_in_hard_limits(vals):
    try:
        r = run_precooling_engine(_with_ai(vals))
    except ValueError:
        return  # ditolak validasi = aman
    sim = r.comparison["optimized"]
    for t in sim.series.get("temp_setpoint_c", []):
        assert 18.0 <= t <= 28.0
    assert all(math.isfinite(x) for x in sim.series.get("hvac_electrical_kw", []))
    assert r.status in {"optimized", "fallback", "rule_based", "baseline"}


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_nonfinite_ai_values_do_not_crash_or_leak(bad):
    try:
        r = run_precooling_engine(_with_ai({"outdoor_temp_c": bad, "load_kw": bad}))
    except ValueError:
        return
    sim = r.comparison["optimized"]
    assert all(math.isfinite(x) for x in sim.series.get("hvac_electrical_kw", []))
