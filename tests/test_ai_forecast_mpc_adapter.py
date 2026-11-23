"""Test item 3.2/3.3 -- adaptor AI -> MPC (ai_forecast/mpc_adapter.py), penggabungan ramalan di engine
(precooling/forecast_context.py), KPI kenyamanan jam operasional (precooling/simulator.py), dan
hook di PrecoolingEngineService.

Semua memakai data sintetis + artefak sementara, jadi tidak bergantung pada file prediksi besar.
"""

from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from ai_forecast import mpc_adapter as ad
from precooling.contracts import (
    AIForecastContext,
    ForecastPoint,
    IndoorPoint,
    OccupancyPoint,
    PrecoolingEngineInput,
    WeatherPoint,
)
from precooling.forecast_context import apply_ai_forecast
from precooling.simulator import comfort_compliance_pct, working_hour_mask

WIB = timezone(timedelta(hours=7))
DAY = date(2024, 10, 15)          # Selasa
ISSUE = pd.Timestamp("2024-10-14 20:00")


def _measured(start="2024-10-01", end="2024-10-20 23:00"):
    idx = pd.date_range(start, end, freq="1h")
    h = idx.hour.to_numpy()
    return pd.DataFrame({
        "outdoor_temp_c": 27 + 4 * np.sin((h - 9) / 24 * 2 * np.pi) + idx.day.to_numpy() * 0.01,
        "outdoor_rh_pct": 75 - 10 * np.sin((h - 9) / 24 * 2 * np.pi),
        "ghi_w_m2": np.clip(800 * np.sin((h - 6) / 12 * np.pi), 0, None),
        "wind_speed_m_s": 2.0,
    }, index=pd.DatetimeIndex(idx, name="timestamp"))


@pytest.fixture()
def artifacts(tmp_path):
    (tmp_path / "predictions").mkdir()
    rows = []
    for t0, offset in ((ISSUE, 0.5), (ISSUE - pd.Timedelta(hours=1), 9.0), (ISSUE + pd.Timedelta(hours=1), 9.0)):
        for h in range(1, 25):
            tt = t0 + pd.Timedelta(hours=h)
            rows.append({"model_name": "m_temp", "task": "dayahead", "variable": "temp", "unit": "°C",
                         "t0": t0, "target_time": tt, "horizon": h, "actual": 0.0, "predicted": 30.0 + offset})
            rows.append({"model_name": "m_load", "task": "dayahead", "variable": "load", "unit": "kW",
                         "t0": t0, "target_time": tt, "horizon": h, "actual": 0.0, "predicted": -1.0 if h % 2 else 4.0})
    df = pd.DataFrame(rows)
    for name in ("m_temp", "m_load"):
        df[df["model_name"] == name].to_csv(tmp_path / "predictions" / f"predictions_{name}.csv.gz",
                                            index=False, compression="gzip")
    return tmp_path


def _cfg(artifacts, **kw):
    return ad.AdapterConfig(temp_model="m_temp", load_model="m_load", artifacts_dir=artifacts, **kw)


# --- adaptor ---------------------------------------------------------------
def test_timestamps_issue_time_and_steps(artifacts):
    p, prov = ad.build_payload(DAY, _cfg(artifacts), _measured())
    assert prov["issue_time"] == "2024-10-14T20:00:00+07:00"
    assert len(p.weather) == 13
    assert p.weather[0].timestamp.isoformat() == "2024-10-15T04:00:00+07:00"
    assert p.weather[-1].timestamp.isoformat() == "2024-10-15T16:00:00+07:00"
    assert all(w.timestamp.utcoffset() == timedelta(hours=7) for w in p.weather)
    assert p.ai_forecast.issue_time.isoformat() == "2024-10-14T20:00:00+07:00"


def test_measured_data_after_issue_time_is_never_used(artifacts):
    m = _measured()
    p1, _ = ad.build_payload(DAY, _cfg(artifacts), m)
    m2 = m.copy()
    m2.loc[m2.index > ISSUE, ["outdoor_temp_c", "outdoor_rh_pct", "ghi_w_m2"]] = [55.0, 5.0, 1.0]
    p2, prov = ad.build_payload(DAY, _cfg(artifacts), m2)
    assert [w.model_dump() for w in p1.weather] == [w.model_dump() for w in p2.weather]
    assert prov["measured_last_used"] == "2024-10-14T20:00:00"


def test_placeholder_is_persistence_24h(artifacts):
    m = _measured()
    p, prov = ad.build_payload(DAY, _cfg(artifacts), m)
    expected = [m.at[pd.Timestamp(f"2024-10-14 {h:02d}:00"), "outdoor_temp_c"] for h in range(4, 17)]
    assert [w.outdoor_temp_c for w in p.weather] == pytest.approx(expected)
    assert prov["weather_temp"] == "persistence_24h_placeholder"
    assert prov["weather_rh"] == "persistence_24h"


def test_only_forecast_issued_at_t0_is_used(artifacts):
    p, prov = ad.build_payload(DAY, _cfg(artifacts), _measured())
    temps = [pt.outdoor_temp_c for pt in p.ai_forecast.points]
    assert temps and all(t == pytest.approx(30.5) for t in temps)   # bukan 39.0 dari t0 lain
    assert prov["n_ai_temp_points"] == 13


def test_load_forecast_clipped_non_negative_and_rh_empty(artifacts):
    p, _ = ad.build_payload(DAY, _cfg(artifacts), _measured())
    loads = [pt.load_kw for pt in p.ai_forecast.points]
    assert min(loads) == 0.0 and max(loads) == 4.0
    assert all(pt.outdoor_rh_pct is None for pt in p.ai_forecast.points)
    with pytest.raises(ValidationError):
        ForecastPoint(timestamp=datetime(2024, 1, 1, tzinfo=WIB), load_kw=-0.1)


def test_working_hours_weekday_weekend_holiday(artifacts):
    p, prov = ad.build_payload(DAY, _cfg(artifacts), _measured())
    wh = {o.timestamp.hour: o.working_hour for o in p.occupancy}
    assert [h for h, v in wh.items() if v] == list(range(7, 16))      # 07 (50 %) s.d. 15
    assert prov["working_steps"] == 9
    assert {o.occupancy_level for o in p.occupancy if o.working_hour} == {25.0}
    sat, _ = ad.build_payload(date(2024, 10, 19), _cfg(artifacts), _measured())
    assert not any(o.working_hour for o in sat.occupancy)
    hol, _ = ad.build_payload(DAY, _cfg(artifacts, holidays=(DAY,)), _measured())
    assert not any(o.working_hour for o in hol.occupancy)


def test_without_ai_has_no_forecast_block(artifacts):
    p, prov = ad.build_payload(DAY, _cfg(artifacts), _measured(), use_ai=False)
    assert p.ai_forecast is None and prov["ai_models"] == {}


# --- penggabungan di engine ----------------------------------------------------
def _payload_around_issue(forecast_temp=40.0):
    base = datetime(2024, 10, 15, 0, tzinfo=WIB)
    weather = [WeatherPoint(timestamp=base + timedelta(hours=i), outdoor_temp_c=28.0, outdoor_rh_pct=70.0) for i in range(6)]
    issue = base + timedelta(hours=2)
    pts = [ForecastPoint(timestamp=base + timedelta(hours=i), outdoor_temp_c=forecast_temp) for i in range(6)]
    ctx = AIForecastContext(issue_time=issue, models={"temp": "x"}, points=pts)
    return PrecoolingEngineInput(weather=weather, indoor=[IndoorPoint(timestamp=base, zone_temp_c=27, zone_rh_pct=60)],
                                 ai_forecast=ctx)


def test_measured_points_not_after_issue_are_never_overwritten():
    out, info = apply_ai_forecast(_payload_around_issue())
    temps = [w.outdoor_temp_c for w in out.weather]
    assert temps[:3] == [28.0, 28.0, 28.0]        # jam 00, 01, 02 (= issue) tetap terukur
    assert temps[3:] == [40.0, 40.0, 40.0]
    assert info["n_measured_kept"] == 3 and info["n_forecast_temp_used"] == 3
    assert info["n_forecast_points_ignored_not_after_issue"] == 3
    assert info["load_kw_used_by_simulator"] is False


def test_no_forecast_block_leaves_payload_unchanged():
    p = _payload_around_issue().model_copy(update={"ai_forecast": None})
    out, info = apply_ai_forecast(p)
    assert out is p and info == {"applied": False, "reason": "no_ai_forecast"}


def test_naive_timestamps_are_treated_as_wib():
    p = _payload_around_issue()
    naive_issue = p.ai_forecast.issue_time.replace(tzinfo=None)
    p.ai_forecast.issue_time = naive_issue
    _, info = apply_ai_forecast(p)
    assert info["n_measured_kept"] == 3


# --- KPI kenyamanan jam operasional --------------------------------------------
def test_comfort_counts_only_working_hours():
    p = _payload_around_issue().model_copy(update={
        "comfort_temp_min_c": 23.0, "comfort_temp_max_c": 26.0,
        "occupancy": [OccupancyPoint(timestamp=datetime(2024, 10, 15, i, tzinfo=WIB), working_hour=i >= 4) for i in range(6)],
    })
    temps = [30.0, 30.0, 30.0, 30.0, 25.0, 25.0]    # malam panas, jam kerja nyaman
    rhs = [50.0] * 6
    assert working_hour_mask(p) == [False] * 4 + [True] * 2
    assert comfort_compliance_pct(p, temps, rhs) == pytest.approx(100.0)
    no_occ = p.model_copy(update={"occupancy": []})
    assert working_hour_mask(no_occ) is None                 # perilaku lama: semua langkah
    assert comfort_compliance_pct(no_occ, temps, rhs) == pytest.approx(100 * 2 / 6)


def test_comfort_defaults_follow_permenkes():
    from precooling.config_models import ComfortLimitsSettings
    c = ComfortLimitsSettings()
    assert (c.minimum_indoor_temperature_c, c.maximum_indoor_temperature_c) == (23.0, 26.0)
    assert (c.minimum_rh_pct, c.maximum_rh_pct) == (40.0, 60.0)


# --- engine end-to-end (konfigurasi terisolasi) ---------------------------------
@pytest.mark.parametrize("backend", ["grid", "mpc", "cem", "ga"])
def test_service_uses_forecast_and_keeps_hard_constraints(artifacts, tmp_path, backend):
    from precooling.scripts.backtest_common import hard_constraints
    from precooling.service import PrecoolingEngineService

    p, _ = ad.build_payload(DAY, _cfg(artifacts, optimizer_backend=backend), _measured())
    extreme = p.model_copy(update={"ai_forecast": p.ai_forecast.model_copy(update={
        "points": [pt.model_copy(update={"outdoor_temp_c": 45.0}) for pt in p.ai_forecast.points]})})
    with ad.isolated_precooling_config(tmp_path / "cfg"):
        svc = PrecoolingEngineService(output_dir=str(tmp_path / "out"))
        for payload in (p, extreme):                     # ramalan wajar dan ramalan ngaco 45 °C
            r = svc.run(payload)
            audit = [a for a in r.audit_trail if a.get("action") == "apply_ai_forecast"]
            assert audit and audit[0]["n_forecast_temp_used"] == 13
            used = PrecoolingEngineInput.model_validate(svc._last_payload[payload.zone_id])
            assert used.comfort_temp_min_c == 23.0 and used.comfort_temp_max_c == 26.0
            assert hard_constraints(used, r)["all_pass"]
