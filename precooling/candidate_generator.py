from __future__ import annotations

from datetime import datetime, timedelta

from precooling.contracts import HVACParams, PrecoolingCandidate, PrecoolingEngineInput
from precooling.config_service import get_precooling_config_service


def generate_candidates(payload: PrecoolingEngineInput) -> list[PrecoolingCandidate]:
    ts = [p.timestamp for p in payload.weather]
    if not ts:
        return []
    horizon_start = ts[0]
    horizon_end = ts[-1]

    cfg = get_precooling_config_service().get_active(payload.zone_id)
    window = get_precooling_config_service().candidate_time_window(horizon_start, payload.zone_id)
    if window is None:
        earliest = horizon_start.replace(hour=4, minute=0, second=0, microsecond=0)
        latest = horizon_start.replace(hour=9, minute=0, second=0, microsecond=0)
    else:
        earliest, latest = window
    if earliest < horizon_start:
        earliest = horizon_start
    if latest > horizon_end:
        latest = horizon_end

    min_d = int(cfg.time_window.minimum_precooling_duration_min)
    max_d = int(cfg.time_window.maximum_precooling_duration_min)
    step = int(cfg.time_window.candidate_step_min)
    duration_options = sorted({min_d, min(max_d, min_d + 30), min(max_d, min_d + 60), max_d})
    temp_targets = [payload.comfort_temp_min_c, payload.comfort_temp_min_c + 1.0, payload.comfort_temp_min_c + 2.0]
    rh_targets = [payload.comfort_rh_max_pct - 10.0, payload.comfort_rh_max_pct - 5.0, payload.comfort_rh_max_pct]

    candidates: list[PrecoolingCandidate] = []

    candidates.append(PrecoolingCandidate(scenario="baseline"))
    candidates.append(
        PrecoolingCandidate(
            scenario="rule_based",
            start_time=horizon_start.replace(hour=6, minute=0, second=0, microsecond=0),
            duration_min=int(cfg.fallback.fallback_duration_min),
            temp_setpoint_c=float(cfg.fallback.fallback_temperature_c),
            rh_setpoint_pct=float(cfg.fallback.fallback_rh_pct),
        )
    )

    start = earliest
    while start <= latest:
        for dur in duration_options:
            end = start + timedelta(minutes=dur)
            if end > horizon_end:
                continue
            for t_sp in temp_targets:
                for rh_sp in rh_targets:
                    candidates.append(
                        PrecoolingCandidate(
                            scenario="optimized",
                            start_time=start,
                            duration_min=dur,
                            temp_setpoint_c=float(t_sp),
                            rh_setpoint_pct=float(rh_sp),
                        )
                    )
        start = start + timedelta(minutes=step)

    return candidates
