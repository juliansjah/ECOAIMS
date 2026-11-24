from __future__ import annotations

from precooling.contracts import ConstraintCheck, HVACParams, PrecoolingCandidate, PrecoolingEngineInput


def check_candidate_constraints(payload: PrecoolingEngineInput, candidate: PrecoolingCandidate) -> ConstraintCheck:
    check = ConstraintCheck()
    hvac: HVACParams = payload.hvac

    if candidate.scenario in {"rule_based", "optimized"}:
        if candidate.temp_setpoint_c is None or candidate.rh_setpoint_pct is None or candidate.start_time is None:
            check.notes.append("candidate_missing_fields")
            check.temperature = "fail"
            return check
        if candidate.temp_setpoint_c < hvac.temp_setpoint_min_c or candidate.temp_setpoint_c > hvac.temp_setpoint_max_c:
            check.temperature = "fail"
            check.notes.append("temp_setpoint_out_of_hvac_range")
        if candidate.rh_setpoint_pct < hvac.rh_min_pct or candidate.rh_setpoint_pct > hvac.rh_max_pct:
            check.humidity = "fail"
            check.notes.append("rh_setpoint_out_of_hvac_range")
        if candidate.duration_min < hvac.min_runtime_min and candidate.duration_min != 0:
            check.notes.append("duration_below_min_runtime")
            check.temperature = "fail"

    return check



def _step_hours(payload) -> float:
    w = payload.weather
    if len(w) > 1:
        return max(1e-6, (w[1].timestamp - w[0].timestamp).total_seconds() / 3600.0)
    return 0.25


def check_schedule_constraints(
    payload: PrecoolingEngineInput,
    temp_setpoints: list[float],
    rh_setpoints: list[float],
    hvac_electrical_kw: list[float] | None = None,
    tol: float = 1e-6,
    max_rate_c_per_h: float | None = None,
    step_h: float | None = None,
) -> ConstraintCheck:
    """Periksa jadwal setpoint per langkah (dipakai backend MPC).

    - setpoint suhu/RH harus dalam rentang HVAC;
    - daya listrik HVAC puncak <= kapasitas pendinginan / COP;
    - jadwal kosong dianggap gagal (bukan lolos otomatis).
    battery_soc dijepit di loop MPC sehingga dianggap lolos.
    """
    check = ConstraintCheck()
    hvac: HVACParams = payload.hvac
    if not temp_setpoints or not rh_setpoints:
        check.temperature = "fail"
        check.humidity = "fail"
        check.notes.append("empty_schedule")
        return check
    if any(t < hvac.temp_setpoint_min_c - tol or t > hvac.temp_setpoint_max_c + tol for t in temp_setpoints):
        check.temperature = "fail"
        check.notes.append("schedule_temp_setpoint_out_of_hvac_range")
    if any(r < hvac.rh_min_pct - tol or r > hvac.rh_max_pct + tol for r in rh_setpoints):
        check.humidity = "fail"
        check.notes.append("schedule_rh_setpoint_out_of_hvac_range")
    rate = max_rate_c_per_h if max_rate_c_per_h is not None else getattr(hvac, "max_setpoint_rate_c_per_h", None)
    if rate is not None and len(temp_setpoints) > 1:
        dt = step_h or _step_hours(payload)
        if any(abs(b - a) / dt > rate + tol for a, b in zip(temp_setpoints, temp_setpoints[1:])):
            check.temperature = "fail"
            check.notes.append("schedule_setpoint_rate_exceeds_limit")
    if hvac_electrical_kw:
        cap = float(hvac.cooling_capacity_kw) / float(hvac.cop)
        if max(float(x) for x in hvac_electrical_kw) > cap + 1e-6:
            check.hvac_capacity = "fail"
            check.notes.append("hvac_electrical_power_exceeds_capacity")
    return check
