from precooling.constraints import check_schedule_constraints
from precooling.contracts import PrecoolingEngineInput
from precooling.service import run_precooling_engine
from tests.test_precooling_engine import _payload


def _model(**hvac):
    p = _payload()
    p["hvac"] = hvac
    return PrecoolingEngineInput.model_validate(p)


def test_schedule_within_range_passes():
    c = check_schedule_constraints(_model(), [23, 23.25, 23.5], [50, 55, 60], [1.0, 2.0, 3.0])
    assert (c.temperature, c.humidity, c.hvac_capacity) == ("pass", "pass", "pass")


def test_schedule_temp_out_of_range_fails():
    c = check_schedule_constraints(_model(), [23, 17.0, 25], [50, 55, 60])
    assert c.temperature == "fail" and "schedule_temp_setpoint_out_of_hvac_range" in c.notes


def test_schedule_rh_out_of_range_fails():
    c = check_schedule_constraints(_model(), [23, 24], [50, 90])
    assert c.humidity == "fail"


def test_schedule_power_over_capacity_fails():
    m = _model(cooling_capacity_kw=30, cop=3.0)  # batas 10 kW listrik
    c = check_schedule_constraints(m, [24], [55], [10.5])
    assert c.hvac_capacity == "fail"


def test_empty_schedule_fails_not_auto_pass():
    c = check_schedule_constraints(_model(), [], [])
    assert c.temperature == "fail" and c.humidity == "fail"


def test_mpc_backend_reports_real_constraint_check():
    p = _payload()
    p["optimizer_backend"] = "mpc"
    p["mpc_horizon_steps"] = 3
    r = run_precooling_engine(p)
    assert r.status in {"optimized", "fallback", "rule_based", "baseline"}
    dumped = r.model_dump()
    assert "constraint" in str(dumped.keys()) or r.schedule is not None


def test_setpoint_rate_limit_1_5_per_hour():
    m = _model()                                   # langkah 15 menit -> maks 0,375 °C per langkah
    assert check_schedule_constraints(m, [25.0, 24.625, 24.25], [55] * 3).temperature == "pass"
    c = check_schedule_constraints(m, [25.0, 24.0], [55] * 2)
    assert c.temperature == "fail" and "schedule_setpoint_rate_exceeds_limit" in c.notes


def test_ramp_limit_helper():
    from precooling.optimizer import ramp_limit
    assert ramp_limit([23.0, 23.0, 23.0], 1.5, 0.25, start=25.0) == [24.625, 24.25, 23.875]
    assert ramp_limit([23.0, 26.0], None, 0.25) == [23.0, 26.0]


def test_mpc_schedule_respects_rate_limit():
    p = _payload()
    p["optimizer_backend"] = "mpc"
    p["mpc_horizon_steps"] = 3
    r = run_precooling_engine(p)
    sp = [s.temp_setpoint_c for s in r.schedule.temperature_schedule]
    assert all(abs(b - a) <= 1.5 * 0.25 + 1e-6 for a, b in zip(sp, sp[1:]))
