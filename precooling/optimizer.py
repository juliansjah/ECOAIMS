from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
import math
from threading import RLock

import numpy as np

from precooling.candidate_generator import generate_candidates
from precooling.config_service import get_precooling_config_service
from precooling.constraints import check_candidate_constraints, check_schedule_constraints
from precooling.contracts import (
    ConstraintCheck,
    Explainability,
    PrecoolingCandidate,
    PrecoolingEngineInput,
    PrecoolingResult,
    ScenarioResult,
)
from precooling.evaluator import attach_absolute_kpi, compute_delta_kpi
from precooling.fallback import default_rule_based_candidate
from precooling.objective import score_kpi
from precooling.simulator import simulate_candidate, simulate_setpoint_schedule


_BANDIT_LOCK = RLock()
_BANDIT_REGISTRY: dict[tuple[str, str], "_ContextualBanditSelector"] = {}


def _candidate_key(c: PrecoolingCandidate) -> str:
    st = c.start_time.isoformat() if c.start_time is not None else ""
    t = "" if c.temp_setpoint_c is None else f"{float(c.temp_setpoint_c):.3f}"
    rh = "" if c.rh_setpoint_pct is None else f"{float(c.rh_setpoint_pct):.3f}"
    return f"{c.scenario}|{st}|{int(c.duration_min)}|{t}|{rh}"


def _selector_context(payload: PrecoolingEngineInput) -> dict[str, Any]:
    hour = int(payload.weather[0].timestamp.hour) if payload.weather else 0
    tariff = payload.energy[0].grid_tariff_rp_per_kwh if payload.energy else 1600.0
    ef = payload.energy[0].grid_emission_factor_kg_per_kwh if payload.energy else 0.68
    soc = payload.energy[0].battery_soc if payload.energy else 0.5
    occ = payload.occupancy[0].occupancy_level if payload.occupancy else 0.0
    t_out = payload.weather[0].outdoor_temp_c if payload.weather else None
    return {
        "hour": int(hour),
        "zone_id": str(payload.zone_id),
        "stream_id": str(getattr(payload, "stream_id", "default")),
        "grid_cost_per_kwh": float(tariff) / 1000.0,
        "grid_tariff_rp_per_kwh": float(tariff),
        "grid_emission_kg_per_kwh": float(ef),
        "battery_soc": float(soc),
        "occupancy_level": float(occ),
        "outdoor_temp_c": float(t_out) if isinstance(t_out, (int, float)) else None,
    }


def _selector_bucket(ctx: dict[str, Any]) -> str:
    hour = int(ctx.get("hour") or 0)
    soc = float(ctx.get("battery_soc") or 0.5)
    occ = float(ctx.get("occupancy_level") or 0.0)
    t_out = ctx.get("outdoor_temp_c")
    t_bin = "u"
    if isinstance(t_out, (int, float)) and math.isfinite(float(t_out)):
        v = float(t_out)
        if v < 28:
            t_bin = "t0"
        elif v < 32:
            t_bin = "t1"
        else:
            t_bin = "t2"
    soc_bin = "s0" if soc < 0.35 else ("s1" if soc < 0.65 else "s2")
    occ_bin = "o0" if occ < 0.25 else ("o1" if occ < 0.7 else "o2")
    h_bin = f"h{hour // 3}"
    return f"{h_bin}|{t_bin}|{soc_bin}|{occ_bin}"


class _ContextualBanditSelector:
    def __init__(self, *, seed: int) -> None:
        self._rng = np.random.default_rng(int(seed))
        self._value: dict[tuple[str, str], float] = {}
        self._count: dict[tuple[str, str], int] = {}

    def choose(
        self,
        *,
        bucket: str,
        candidate_keys: list[str],
        epsilon: float,
        bootstrap_idx: int,
    ) -> tuple[int, str]:
        n = len(candidate_keys)
        if n <= 0:
            return 0, "empty"
        eps = float(np.clip(float(epsilon), 0.0, 1.0))
        explore = bool(eps > 0 and float(self._rng.random()) < eps)
        if explore:
            return int(self._rng.integers(0, n)), "epsilon_random"

        any_seen = any((bucket, k) in self._count for k in candidate_keys)
        if not any_seen:
            return int(min(max(bootstrap_idx, 0), n - 1)), "heuristic_bootstrap"

        best_i = 0
        best_v = None
        for i, k in enumerate(candidate_keys):
            v = float(self._value.get((bucket, k), 0.0))
            if best_v is None or v > best_v:
                best_v = v
                best_i = i
        return int(best_i), "greedy_value"

    def update(self, *, bucket: str, candidate_key: str, reward: float) -> None:
        r = float(reward)
        if not math.isfinite(r):
            return
        key = (str(bucket), str(candidate_key))
        c = int(self._count.get(key, 0)) + 1
        self._count[key] = c
        prev = float(self._value.get(key, 0.0))
        self._value[key] = prev + (r - prev) / float(c)

def _dominant_reasons(payload: PrecoolingEngineInput) -> list[str]:
    reasons: list[str] = []
    if payload.weather:
        max_t = max(p.outdoor_temp_c for p in payload.weather)
        max_rh = max(p.outdoor_rh_pct for p in payload.weather)
        if max_t >= 32:
            reasons.append("high outdoor temperature forecast")
        if max_rh >= 80:
            reasons.append("high RH forecast")
    if payload.energy:
        pv_sum = sum(p.pv_forecast_kw for p in payload.energy)
        wt_sum = sum(p.wt_forecast_kw for p in payload.energy)
        if pv_sum + wt_sum > 0:
            reasons.append("renewable surplus available")
        if payload.energy[0].battery_soc >= 0.4:
            reasons.append("battery SOC healthy")
    return reasons


def _confidence(payload: PrecoolingEngineInput, used_fallback: bool, issues: list[dict[str, Any]]) -> float:
    score = 0.85
    if used_fallback:
        score -= 0.35
    if not payload.energy:
        score -= 0.15
    if not payload.occupancy:
        score -= 0.05
    if any(i.get("severity") == "error" for i in issues):
        score -= 0.25
    return max(0.0, min(1.0, score))


def _mpc_score(
    payload: PrecoolingEngineInput,
    sim: ScenarioResult,
    dt_h: float,
) -> float:
    hvac_kw = sim.series.get("hvac_electrical_kw") or []
    grid_kw = sim.series.get("grid_import_kw") or []
    ex = sim.series.get("exergy_eff") or []

    energy_kwh = float(sum(hvac_kw) * dt_h)
    peak_kw = float(max(hvac_kw) if hvac_kw else 0.0)
    grid_kwh = float(sum(grid_kw) * dt_h)
    tariff = payload.energy[0].grid_tariff_rp_per_kwh if payload.energy else 1600.0
    ef = payload.energy[0].grid_emission_factor_kg_per_kwh if payload.energy else 0.68
    cost_rp = float(grid_kwh * tariff)
    co2_kg = float(grid_kwh * ef)
    comfort = float(sim.kpi.comfort_compliance_pct) / 100.0
    ex_avg = float(np.mean(ex) if ex else 0.0)

    soc_min = payload.battery_soc_min
    soc0 = payload.energy[0].battery_soc if payload.energy else 0.5
    discharge_kw = sim.series.get("battery_discharge_kw") or []
    discharge_kwh = float(sum(discharge_kw) * dt_h)
    batt_pen = max(0.0, (soc_min - soc0)) + 0.05 * discharge_kwh

    w = payload.weights
    score = 0.0
    score += w.cost * (-cost_rp / 20000.0)
    score += w.co2 * (-co2_kg / 10.0)
    score += w.peak * (-peak_kw / 10.0)
    score += w.comfort * comfort
    score += w.exergy * ex_avg
    score += w.battery_health * (-batt_pen)
    score += 0.1 * (-energy_kwh / 10.0)
    return float(score)



def _payload_step_h(payload) -> float:
    w = payload.weather
    return max(1e-6, (w[1].timestamp - w[0].timestamp).total_seconds() / 3600.0) if len(w) > 1 else 0.25


def ramp_limit(values: list[float], rate_c_per_h: float | None, dt_h: float, start: float | None = None) -> list[float]:
    """Batasi laju perubahan setpoint (cegah thermal shock; pembimbing: 1,0-1,5 °C/jam)."""
    if not rate_c_per_h or not values:
        return list(values)
    step = float(rate_c_per_h) * float(dt_h)
    out, prev = [], (values[0] if start is None else start)
    for v in values:
        v = min(prev + step, max(prev - step, float(v)))
        out.append(v)
        prev = v
    return out


def _rate_limited_options(options, prev: float, rate_c_per_h: float | None, dt_h: float) -> list[float]:
    if not rate_c_per_h:
        return list(options)
    step = float(rate_c_per_h) * float(dt_h)
    ok = [float(t) for t in options if abs(float(t) - prev) <= step + 1e-9]
    if ok:
        return ok
    nearest = min(options, key=lambda t: abs(float(t) - prev))
    return [min(prev + step, max(prev - step, float(nearest)))]

def _mpc_select(payload: PrecoolingEngineInput) -> tuple[PrecoolingCandidate, ScenarioResult, list[dict[str, Any]], ConstraintCheck]:
    ts = [p.timestamp for p in payload.weather]
    if len(ts) < 2:
        rb = default_rule_based_candidate(payload.weather[0].timestamp, payload.zone_id)
        rb_sim = attach_absolute_kpi(simulate_candidate(payload, rb))
        return rb, rb_sim, [{"status": "backend_note", "backend": "mpc", "note": "insufficient_timestamps_fallback_grid"}], ConstraintCheck()

    dt_h = float((ts[1] - ts[0]).total_seconds() / 3600.0)
    n = len(ts)
    baseline_temp = float(payload.comfort_temp_max_c)
    baseline_rh = float(payload.comfort_rh_max_pct)

    temp_options = [payload.comfort_temp_min_c, payload.comfort_temp_min_c + 1.0, payload.comfort_temp_min_c + 2.0, payload.comfort_temp_max_c]
    rh_options = [payload.comfort_rh_max_pct - 10.0, payload.comfort_rh_max_pct - 5.0, payload.comfort_rh_max_pct]

    temp_options = [t for t in temp_options if payload.hvac.temp_setpoint_min_c <= t <= payload.hvac.temp_setpoint_max_c]
    rh_options = [r for r in rh_options if payload.hvac.rh_min_pct <= r <= payload.hvac.rh_max_pct]

    if not temp_options or not rh_options:
        rb = default_rule_based_candidate(payload.weather[0].timestamp, payload.zone_id)
        rb_sim = attach_absolute_kpi(simulate_candidate(payload, rb))
        return rb, rb_sim, [{"status": "backend_note", "backend": "mpc", "note": "no_feasible_setpoints_fallback_grid"}], ConstraintCheck()

    zone_temp = float(payload.indoor[0].zone_temp_c)
    zone_rh = float(payload.indoor[0].zone_rh_pct)
    soc = float(payload.energy[0].battery_soc) if payload.energy else 0.5

    full_temp: list[float] = []
    full_rh: list[float] = []

    warm_temp: list[float] | None = None
    warm_rh: list[float] | None = None
    audit: list[dict[str, Any]] = [{"status": "backend_used", "backend": "mpc", "mpc_horizon_steps": int(payload.mpc_horizon_steps)}]
    constraint = ConstraintCheck()

    for k in range(n):
        h = int(min(payload.mpc_horizon_steps, n - k))

        if payload.mpc_warm_start and warm_temp is not None and warm_rh is not None:
            base_temp = warm_temp[1:h] + [baseline_temp] * max(0, h - 1 - len(warm_temp[1:h]))
            base_rh = warm_rh[1:h] + [baseline_rh] * max(0, h - 1 - len(warm_rh[1:h]))
        else:
            base_temp = [baseline_temp] * (h - 1)
            base_rh = [baseline_rh] * (h - 1)

        best_score = None
        best_action = None
        best_plan_temp = None
        best_plan_rh = None
        best_sim = None

        prev_sp = full_temp[-1] if full_temp else float(baseline_temp)
        step_opts = _rate_limited_options(temp_options, prev_sp, payload.hvac.max_setpoint_rate_c_per_h, dt_h)
        for t0 in step_opts:
            for r0 in rh_options:
                plan_temp = [float(t0)] + list(base_temp)
                plan_rh = [float(r0)] + list(base_rh)

                sliced_weather = payload.weather[k : k + h]
                sliced_energy = payload.energy[k : k + h] if payload.energy else []
                if sliced_energy:
                    sliced_energy = [p.model_copy() for p in sliced_energy]
                    sliced_energy[0].battery_soc = soc

                indoor_point = payload.indoor[0].model_copy()
                indoor_point.timestamp = sliced_weather[0].timestamp
                indoor_point.zone_temp_c = zone_temp
                indoor_point.zone_rh_pct = zone_rh

                sliced = payload.model_copy()
                sliced.weather = sliced_weather
                sliced.energy = sliced_energy
                sliced.indoor = [indoor_point]

                sim = simulate_setpoint_schedule(sliced, plan_temp, plan_rh)
                score = _mpc_score(sliced, sim, dt_h=dt_h)

                if best_score is None or score > best_score:
                    best_score = score
                    best_action = (float(t0), float(r0))
                    best_plan_temp = plan_temp
                    best_plan_rh = plan_rh
                    best_sim = sim

        assert best_action is not None and best_plan_temp is not None and best_plan_rh is not None and best_sim is not None
        warm_temp = best_plan_temp
        warm_rh = best_plan_rh
        full_temp.append(best_action[0])
        full_rh.append(best_action[1])

        zt_next = best_sim.series.get("zone_temp_c", [zone_temp])[0]
        zr_next = best_sim.series.get("zone_rh_pct", [zone_rh])[0]
        d_kw = best_sim.series.get("battery_discharge_kw", [0.0])[0]
        c_kw = best_sim.series.get("battery_charge_kw", [0.0])[0]
        soc = float(max(payload.battery_soc_min, min(payload.battery_soc_max, soc - (d_kw * dt_h) / 100.0 + (c_kw * dt_h) / 100.0)))
        zone_temp = float(zt_next)
        zone_rh = float(zr_next)

    sim_full = attach_absolute_kpi(simulate_setpoint_schedule(payload, full_temp, full_rh))
    constraint = check_schedule_constraints(payload, full_temp, full_rh, sim_full.series.get("hvac_electrical_kw"))
    cand = PrecoolingCandidate(
        scenario="optimized",
        start_time=payload.weather[0].timestamp,
        duration_min=int((n - 1) * dt_h * 60),
    )
    audit.append({"status": "mpc_completed", "steps": n, "warm_start": bool(payload.mpc_warm_start)})
    return cand, sim_full, audit, constraint


def _cem_select(payload: PrecoolingEngineInput) -> tuple[PrecoolingCandidate, ScenarioResult, list[dict[str, Any]], ConstraintCheck]:
    candidates = generate_candidates(payload)
    opt_candidates = [c for c in candidates if c.scenario == "optimized" and c.start_time is not None and c.duration_min > 0]

    if not opt_candidates:
        audit = [{"status": "backend_note", "backend": "cem", "note": "no_optimized_candidates_fallback_grid"}]
        feasible, sims, scores, audit_notes, last_check = _evaluate_candidates(payload, candidates)
        if not feasible:
            rb = default_rule_based_candidate(payload.weather[0].timestamp, payload.zone_id)
            rb_sim = attach_absolute_kpi(simulate_candidate(payload, rb))
            audit.extend(audit_notes)
            audit.append({"status": "fallback", "reason": "no_feasible_candidates"})
            return rb, rb_sim, audit, last_check
        idx = _select_index_grid(scores)
        audit.extend(audit_notes)
        audit.append({"status": "backend_used", "backend": "cem", "fallback": "grid", "selected_index": int(idx)})
        return feasible[idx], sims[idx], audit, last_check

    start_times = sorted({c.start_time for c in opt_candidates if c.start_time is not None})
    durations = sorted({int(c.duration_min) for c in opt_candidates})
    temps = sorted({float(c.temp_setpoint_c) for c in opt_candidates if c.temp_setpoint_c is not None})
    rhs = sorted({float(c.rh_setpoint_pct) for c in opt_candidates if c.rh_setpoint_pct is not None})

    rng = np.random.default_rng(int(payload.optimizer_seed))

    p_start = np.ones(len(start_times), dtype=float) / max(1, len(start_times))
    p_dur = np.ones(len(durations), dtype=float) / max(1, len(durations))
    p_temp = np.ones(len(temps), dtype=float) / max(1, len(temps))
    p_rh = np.ones(len(rhs), dtype=float) / max(1, len(rhs))

    best_candidate: PrecoolingCandidate | None = None
    best_result: ScenarioResult | None = None
    best_score: float | None = None

    audit: list[dict[str, Any]] = [
        {
            "status": "backend_used",
            "backend": "cem",
            "cem_iterations": int(payload.cem_iterations),
            "cem_population": int(payload.cem_population),
            "cem_elite_frac": float(payload.cem_elite_frac),
            "cem_smoothing": float(payload.cem_smoothing),
        }
    ]
    last_check = ConstraintCheck()

    for it in range(int(payload.cem_iterations)):
        eval_candidates: list[PrecoolingCandidate] = []
        eval_results: list[ScenarioResult] = []
        eval_scores: list[float] = []
        screened: int = 0

        for _ in range(int(payload.cem_population)):
            s_idx = int(rng.choice(len(start_times), p=p_start))
            d_idx = int(rng.choice(len(durations), p=p_dur))
            t_idx = int(rng.choice(len(temps), p=p_temp))
            r_idx = int(rng.choice(len(rhs), p=p_rh))

            cand = PrecoolingCandidate(
                scenario="optimized",
                start_time=start_times[s_idx],
                duration_min=int(durations[d_idx]),
                temp_setpoint_c=float(temps[t_idx]),
                rh_setpoint_pct=float(rhs[r_idx]),
            )

            check = check_candidate_constraints(payload, cand)
            last_check = check
            if check.temperature == "fail" or check.humidity == "fail":
                screened += 1
                continue

            try:
                sim = attach_absolute_kpi(simulate_candidate(payload, cand))
                score = float(score_kpi(sim.kpi, payload.weights).total)
            except Exception:
                screened += 1
                continue

            eval_candidates.append(cand)
            eval_results.append(sim)
            eval_scores.append(score)

            if best_score is None or score > best_score:
                best_score = score
                best_candidate = cand
                best_result = sim

        if not eval_candidates or best_candidate is None or best_result is None:
            audit.append({"status": "cem_iteration", "iter": it, "evaluated": 0, "screened": int(screened), "note": "no_valid_samples"})
            break

        elite_n = max(1, int(round(float(payload.cem_elite_frac) * len(eval_candidates))))
        elite_idx = np.argsort(np.array(eval_scores, dtype=float))[::-1][:elite_n]

        elite_s = np.zeros(len(start_times), dtype=float)
        elite_d = np.zeros(len(durations), dtype=float)
        elite_t = np.zeros(len(temps), dtype=float)
        elite_r = np.zeros(len(rhs), dtype=float)

        for j in elite_idx:
            c = eval_candidates[int(j)]
            elite_s[start_times.index(c.start_time)] += 1.0
            elite_d[durations.index(int(c.duration_min))] += 1.0
            elite_t[temps.index(float(c.temp_setpoint_c))] += 1.0
            elite_r[rhs.index(float(c.rh_setpoint_pct))] += 1.0

        elite_s = elite_s / max(1.0, elite_s.sum())
        elite_d = elite_d / max(1.0, elite_d.sum())
        elite_t = elite_t / max(1.0, elite_t.sum())
        elite_r = elite_r / max(1.0, elite_r.sum())

        alpha = float(payload.cem_smoothing)
        p_start = (1 - alpha) * p_start + alpha * elite_s
        p_dur = (1 - alpha) * p_dur + alpha * elite_d
        p_temp = (1 - alpha) * p_temp + alpha * elite_t
        p_rh = (1 - alpha) * p_rh + alpha * elite_r

        eps = 1e-3
        p_start = np.maximum(p_start, eps)
        p_start = p_start / p_start.sum()
        p_dur = np.maximum(p_dur, eps)
        p_dur = p_dur / p_dur.sum()
        p_temp = np.maximum(p_temp, eps)
        p_temp = p_temp / p_temp.sum()
        p_rh = np.maximum(p_rh, eps)
        p_rh = p_rh / p_rh.sum()

        audit.append({"status": "cem_iteration", "iter": it, "evaluated": int(len(eval_candidates)), "screened": int(screened), "elite_n": int(elite_n)})

    if best_candidate is None or best_result is None:
        rb = default_rule_based_candidate(payload.weather[0].timestamp, payload.zone_id)
        rb_sim = attach_absolute_kpi(simulate_candidate(payload, rb))
        audit.append({"status": "fallback", "reason": "cem_no_solution"})
        return rb, rb_sim, audit, last_check

    audit.append({"status": "cem_selected", "start_time": best_candidate.start_time.isoformat() if best_candidate.start_time else None, "duration_min": int(best_candidate.duration_min)})
    return best_candidate, best_result, audit, last_check


def _ga_select(payload: PrecoolingEngineInput) -> tuple[PrecoolingCandidate, ScenarioResult, list[dict[str, Any]], ConstraintCheck]:
    ts = [p.timestamp for p in payload.weather]
    if len(ts) < 2:
        rb = default_rule_based_candidate(payload.weather[0].timestamp, payload.zone_id)
        rb_sim = attach_absolute_kpi(simulate_candidate(payload, rb))
        return rb, rb_sim, [{"status": "backend_note", "backend": "ga", "note": "insufficient_timestamps_fallback_rbc"}], ConstraintCheck()

    dt_h = float((ts[1] - ts[0]).total_seconds() / 3600.0)
    n = len(ts)
    baseline_temp = float(payload.comfort_temp_max_c)
    baseline_rh = float(payload.comfort_rh_max_pct)

    temp_options = [payload.comfort_temp_min_c, payload.comfort_temp_min_c + 1.0, payload.comfort_temp_min_c + 2.0, payload.comfort_temp_max_c]
    rh_options = [payload.comfort_rh_max_pct - 10.0, payload.comfort_rh_max_pct - 5.0, payload.comfort_rh_max_pct]
    temp_options = [float(t) for t in temp_options if payload.hvac.temp_setpoint_min_c <= t <= payload.hvac.temp_setpoint_max_c]
    rh_options = [float(r) for r in rh_options if payload.hvac.rh_min_pct <= r <= payload.hvac.rh_max_pct]

    if not temp_options or not rh_options:
        rb = default_rule_based_candidate(payload.weather[0].timestamp, payload.zone_id)
        rb_sim = attach_absolute_kpi(simulate_candidate(payload, rb))
        return rb, rb_sim, [{"status": "backend_note", "backend": "ga", "note": "no_feasible_setpoints_fallback_rbc"}], ConstraintCheck()

    block_steps = int(payload.ga_block_steps)
    blocks = int(payload.ga_blocks)
    feasible_max_blocks = max(1, n // max(1, block_steps))
    min_blocks_by_runtime = max(1, int(np.ceil((payload.hvac.min_runtime_min / 60.0) / max(1e-6, dt_h) / max(1, block_steps))))
    if min_blocks_by_runtime > feasible_max_blocks:
        rb = default_rule_based_candidate(payload.weather[0].timestamp, payload.zone_id)
        rb_sim = attach_absolute_kpi(simulate_candidate(payload, rb))
        return rb, rb_sim, [{"status": "backend_note", "backend": "ga", "note": "min_runtime_infeasible_for_horizon_fallback_rbc"}], ConstraintCheck()
    max_dur_blocks = min(blocks, feasible_max_blocks)

    rng = np.random.default_rng(int(payload.optimizer_seed))
    last_check = ConstraintCheck()

    audit: list[dict[str, Any]] = [
        {
            "status": "backend_used",
            "backend": "ga",
            "ga_generations": int(payload.ga_generations),
            "ga_population": int(payload.ga_population),
            "ga_elite_count": int(payload.ga_elite_count),
            "ga_mutation_rate": float(payload.ga_mutation_rate),
            "ga_crossover_rate": float(payload.ga_crossover_rate),
            "ga_tournament_k": int(payload.ga_tournament_k),
            "ga_blocks": int(payload.ga_blocks),
            "ga_block_steps": int(payload.ga_block_steps),
            "ga_change_penalty": float(payload.ga_change_penalty),
            "ga_ramp": bool(payload.ga_ramp),
            "ga_ramp_slope_penalty": float(payload.ga_ramp_slope_penalty),
            "ga_knots_per_block": int(payload.ga_knots_per_block),
        }
    ]

    Genome = tuple[int, ...]
    knots = int(payload.ga_knots_per_block)
    fields_set = getattr(payload, "model_fields_set", set())
    placement = payload.ga_knot_placement
    mid_pos = float(payload.ga_knot_mid_pos)

    placement_is_user_set = "ga_knot_placement" in fields_set
    mid_is_user_set = "ga_knot_mid_pos" in fields_set

    if not placement_is_user_set:
        max_t = max((p.outdoor_temp_c for p in payload.weather), default=0.0)
        max_rh = max((p.outdoor_rh_pct for p in payload.weather), default=0.0)
        severity = 0
        if max_t >= 34.0:
            severity += 2
        elif max_t >= 32.0:
            severity += 1
        if max_rh >= 85.0:
            severity += 2
        elif max_rh >= 80.0:
            severity += 1

        if severity >= 3:
            placement = "front_loaded"
            if not mid_is_user_set:
                mid_pos = 0.2
        elif severity >= 1:
            placement = "front_loaded"
            if not mid_is_user_set:
                mid_pos = 0.3
        else:
            placement = "uniform"
            if not mid_is_user_set:
                mid_pos = 0.5

        audit.append(
            {
                "status": "ga_knot_placement",
                "mode": "adaptive",
                "placement": placement,
                "mid_pos": float(mid_pos),
                "max_outdoor_temp_c": float(max_t),
                "max_outdoor_rh_pct": float(max_rh),
            }
        )

    if knots == 2:
        knot_positions = [0.0, 1.0]
    else:
        if placement == "uniform":
            mid = 0.5
        elif placement == "back_loaded":
            mid = 1.0 - float(mid_pos)
        else:
            mid = float(mid_pos)
        mid = float(max(0.05, min(0.95, mid)))
        knot_positions = [0.0, mid, 1.0]
    gene_len = 2 + 2 * blocks * knots

    def _clamp_start(start_idx: int, dur_blocks: int) -> int:
        dur_steps = int(dur_blocks) * block_steps
        max_start = max(0, n - dur_steps)
        return int(max(0, min(max_start, start_idx)))

    def random_gene() -> Genome:
        dur_blocks = int(rng.integers(min_blocks_by_runtime, max_dur_blocks + 1))
        start_idx = _clamp_start(int(rng.integers(0, n)), dur_blocks)
        t_knots = [int(rng.integers(0, len(temp_options))) for _ in range(blocks * knots)]
        r_knots = [int(rng.integers(0, len(rh_options))) for _ in range(blocks * knots)]
        return tuple([start_idx, dur_blocks] + t_knots + r_knots)

    dt_h_ga = _payload_step_h(payload)

    def decode_gene(g: Genome) -> tuple[list[float], list[float], int, int]:
        start_idx = _clamp_start(int(g[0]), int(g[1]))
        dur_blocks = int(max(min_blocks_by_runtime, min(max_dur_blocks, int(g[1]))))
        dur_steps = dur_blocks * block_steps
        t_knots = list(g[2 : 2 + blocks * knots])
        r_knots = list(g[2 + blocks * knots : 2 + 2 * blocks * knots])

        full_temp = [baseline_temp] * n
        full_rh = [baseline_rh] * n

        for t in range(start_idx, min(n, start_idx + dur_steps)):
            b = int((t - start_idx) // block_steps)
            step_in_block = int((t - start_idx) % block_steps)
            frac = 0.0 if block_steps <= 1 else float(step_in_block) / float(block_steps - 1)

            t_idxs = t_knots[b * knots : (b + 1) * knots]
            r_idxs = r_knots[b * knots : (b + 1) * knots]
            t_vals = [float(temp_options[int(max(0, min(len(temp_options) - 1, ii)))]) for ii in t_idxs]
            r_vals = [float(rh_options[int(max(0, min(len(rh_options) - 1, ii)))]) for ii in r_idxs]

            if not payload.ga_ramp:
                full_temp[t] = t_vals[0]
                full_rh[t] = r_vals[0]
                continue

            seg = 0
            while seg + 1 < knots and frac > knot_positions[seg + 1]:
                seg += 1
            if seg >= knots - 1:
                full_temp[t] = t_vals[-1]
                full_rh[t] = r_vals[-1]
            else:
                x0 = float(knot_positions[seg])
                x1 = float(knot_positions[seg + 1])
                w = 0.0 if x1 <= x0 else (frac - x0) / (x1 - x0)
                full_temp[t] = (1.0 - w) * t_vals[seg] + w * t_vals[seg + 1]
                full_rh[t] = (1.0 - w) * r_vals[seg] + w * r_vals[seg + 1]

        full_temp = ramp_limit(full_temp, payload.hvac.max_setpoint_rate_c_per_h, dt_h_ga, start=float(baseline_temp))
        return full_temp, full_rh, start_idx, dur_steps

    def smoothness_penalty(full_temp: list[float], full_rh: list[float], start_idx: int, dur_steps: int) -> float:
        if dur_steps <= 1:
            return 0.0
        disc_changes = 0
        slope_sum = 0.0
        for i in range(start_idx + 1, min(n, start_idx + dur_steps)):
            dt = abs(full_temp[i] - full_temp[i - 1])
            dr = abs(full_rh[i] - full_rh[i - 1])
            if dt > 1e-6:
                disc_changes += 1
            if dr > 1e-6:
                disc_changes += 1
            slope_sum += dt + 0.1 * dr
        return float(payload.ga_change_penalty) * float(disc_changes) + float(payload.ga_ramp_slope_penalty) * float(slope_sum)

    def fitness(g: Genome) -> tuple[float, ScenarioResult | None, tuple[int, int] | None]:
        full_temp, full_rh, start_idx, dur_steps = decode_gene(g)
        start_time = ts[start_idx]
        duration_min = int(round(dur_steps * dt_h * 60.0))
        cand = PrecoolingCandidate(
            scenario="optimized",
            start_time=start_time,
            duration_min=duration_min,
            temp_setpoint_c=float(min(full_temp[start_idx : start_idx + dur_steps] or [baseline_temp])),
            rh_setpoint_pct=float(min(full_rh[start_idx : start_idx + dur_steps] or [baseline_rh])),
        )
        check = check_candidate_constraints(payload, cand)
        nonlocal last_check
        last_check = check
        if check.temperature == "fail" or check.humidity == "fail":
            return -1e9, None, None
        try:
            sim = attach_absolute_kpi(simulate_setpoint_schedule(payload, full_temp, full_rh))
            base = float(score_kpi(sim.kpi, payload.weights).total)
            penalty = smoothness_penalty(full_temp, full_rh, start_idx, dur_steps)
            return base - penalty, sim, (start_idx, dur_steps)
        except Exception:
            return -1e9, None, None

    def tournament_select(pop: list[Genome], fit: list[float]) -> Genome:
        k = min(len(pop), int(payload.ga_tournament_k))
        idx = rng.choice(np.arange(len(pop)), size=k, replace=False).tolist()
        best_i = int(max(idx, key=lambda i: fit[i]))
        return pop[best_i]

    def crossover(a: Genome, b: Genome) -> tuple[Genome, Genome]:
        if rng.random() > float(payload.ga_crossover_rate):
            return a, b
        point = int(rng.integers(1, gene_len))
        a_list = list(a)
        b_list = list(b)
        c1 = tuple(a_list[:point] + b_list[point:])
        c2 = tuple(b_list[:point] + a_list[point:])
        return c1, c2

    def mutate(g: Genome) -> Genome:
        if rng.random() > float(payload.ga_mutation_rate):
            return g
        gene = list(g)
        which = int(rng.integers(0, gene_len))
        if which == 0:
            gene[0] = int(rng.integers(0, n))
        elif which == 1:
            gene[1] = int(rng.integers(min_blocks_by_runtime, max_dur_blocks + 1))
        else:
            if 2 <= which < 2 + blocks * knots:
                gene[which] = int(rng.integers(0, len(temp_options)))
            else:
                gene[which] = int(rng.integers(0, len(rh_options)))
        gene[1] = int(max(min_blocks_by_runtime, min(max_dur_blocks, int(gene[1]))))
        gene[0] = _clamp_start(int(gene[0]), int(gene[1]))
        return tuple(gene)

    pop_size = int(payload.ga_population)
    pop: list[Genome] = [random_gene() for _ in range(pop_size)]
    best_gene: Genome | None = None
    best_score: float | None = None
    best_sim: ScenarioResult | None = None
    best_meta: tuple[int, int] | None = None

    for gen in range(int(payload.ga_generations)):
        fits: list[float] = []
        sims: list[ScenarioResult | None] = []
        metas: list[tuple[int, int] | None] = []
        for g in pop:
            s, sim, meta = fitness(g)
            fits.append(float(s))
            sims.append(sim)
            metas.append(meta)
            if best_score is None or s > best_score:
                best_score = float(s)
                best_gene = g
                best_sim = sim
                best_meta = meta

        elite_n = int(min(max(0, int(payload.ga_elite_count)), len(pop)))
        elite_idx = list(np.argsort(np.array(fits, dtype=float))[::-1][:elite_n]) if elite_n > 0 else []
        new_pop: list[Genome] = [pop[i] for i in elite_idx]

        while len(new_pop) < pop_size:
            p1 = tournament_select(pop, fits)
            p2 = tournament_select(pop, fits)
            c1, c2 = crossover(p1, p2)
            c1 = mutate(c1)
            c2 = mutate(c2)
            new_pop.append(c1)
            if len(new_pop) < pop_size:
                new_pop.append(c2)

        pop = new_pop
        audit.append({"status": "ga_generation", "gen": gen, "best_score": float(best_score or -1e9), "elite_n": int(elite_n)})

    if best_gene is None or best_sim is None or best_meta is None:
        rb = default_rule_based_candidate(payload.weather[0].timestamp, payload.zone_id)
        rb_sim = attach_absolute_kpi(simulate_candidate(payload, rb))
        audit.append({"status": "fallback", "reason": "ga_no_solution"})
        return rb, rb_sim, audit, last_check

    start_idx, dur_steps = best_meta
    best_candidate = PrecoolingCandidate(
        scenario="optimized",
        start_time=ts[start_idx],
        duration_min=int(round(dur_steps * dt_h * 60.0)),
    )
    audit.append({"status": "ga_selected", "start_time": ts[start_idx].isoformat(), "duration_min": int(best_candidate.duration_min), "blocks": int(best_gene[1]), "ramp": bool(payload.ga_ramp)})
    return best_candidate, best_sim, audit, last_check


def _evaluate_candidates(
    payload: PrecoolingEngineInput,
    candidates: list[PrecoolingCandidate],
) -> tuple[list[PrecoolingCandidate], list[ScenarioResult], list[float], list[dict[str, Any]], ConstraintCheck]:
    feasible: list[PrecoolingCandidate] = []
    sims: list[ScenarioResult] = []
    scores: list[float] = []
    last_check: ConstraintCheck = ConstraintCheck()
    audit_notes: list[dict[str, Any]] = []

    for c in candidates:
        check = check_candidate_constraints(payload, c)
        last_check = check
        if check.temperature == "fail" or check.humidity == "fail":
            audit_notes.append({"candidate": c.model_dump(), "status": "infeasible", "notes": check.notes})
            continue
        try:
            sim = attach_absolute_kpi(simulate_candidate(payload, c))
            score = float(score_kpi(sim.kpi, payload.weights).total)
        except Exception as e:
            audit_notes.append({"candidate": c.model_dump(), "status": "error", "error": str(e)})
            continue
        feasible.append(c)
        sims.append(sim)
        scores.append(score)

    return feasible, sims, scores, audit_notes, last_check


def _select_index_grid(scores: list[float]) -> int:
    return int(max(range(len(scores)), key=lambda i: scores[i]))


def _select_index_random(scores: list[float], seed: int) -> int:
    rng = np.random.default_rng(int(seed))
    n = len(scores)
    if n <= 1:
        return 0
    sample_n = min(n, max(5, int(np.sqrt(n)) * 3))
    idx = rng.choice(np.arange(n), size=sample_n, replace=False).tolist()
    return int(max(idx, key=lambda i: scores[i]))


def _select_index_milp(scores: list[float]) -> tuple[int, str | None]:
    try:
        from scipy.optimize import LinearConstraint, milp
    except Exception as e:
        return _select_index_grid(scores), f"milp_unavailable: {e}"

    n = len(scores)
    if n <= 1:
        return 0, None

    c = -np.array(scores, dtype=float)
    A = np.ones((1, n), dtype=float)
    lc = LinearConstraint(A, lb=np.array([1.0]), ub=np.array([1.0]))
    bounds = [(0.0, 1.0)] * n
    integrality = np.ones(n, dtype=int)

    try:
        res = milp(c=c, constraints=lc, bounds=bounds, integrality=integrality)
        if res.x is None:
            return _select_index_grid(scores), "milp_no_solution"
        x = np.array(res.x, dtype=float)
        if np.allclose(x, 0):
            return _select_index_grid(scores), "milp_zero_solution"
        return int(np.argmax(x)), None
    except Exception as e:
        return _select_index_grid(scores), f"milp_failed: {e}"


def select_best(
    payload: PrecoolingEngineInput,
    *,
    baseline_result: ScenarioResult | None = None,
) -> tuple[PrecoolingCandidate, ScenarioResult, list[dict[str, Any]], ConstraintCheck]:
    if payload.optimizer_backend == "mpc":
        return _mpc_select(payload)
    if payload.optimizer_backend == "cem":
        return _cem_select(payload)
    if payload.optimizer_backend == "ga":
        return _ga_select(payload)

    candidates = generate_candidates(payload)
    feasible, sims, scores, audit_notes, last_check = _evaluate_candidates(payload, candidates)

    if not feasible:
        rb = default_rule_based_candidate(payload.weather[0].timestamp, payload.zone_id)
        rb_sim = attach_absolute_kpi(simulate_candidate(payload, rb))
        audit_notes.append({"status": "fallback", "reason": "no_feasible_candidates"})
        return rb, rb_sim, audit_notes, last_check

    backend = payload.optimizer_backend
    idx = 0
    backend_note: str | None = None
    selector_snapshot: dict[str, Any] | None = None
    if bool(getattr(payload, "selector_enabled", False)) and str(getattr(payload, "selector_backend", "grid")) == "bandit":
        ctx = _selector_context(payload)
        bucket = _selector_bucket(ctx)
        min_candidates = int(getattr(payload, "selector_min_candidates", 3) or 3)
        epsilon = float(getattr(payload, "selector_epsilon", 0.12) or 0.12)
        selector_seed = int(getattr(payload, "selector_random_seed", payload.optimizer_seed) or payload.optimizer_seed)
        stream_id = str(getattr(payload, "stream_id", "default"))
        key = (stream_id, str(payload.zone_id))

        fallback_used = False
        fallback_reason = None
        if len(feasible) < max(1, min_candidates):
            fallback_used = True
            fallback_reason = "insufficient_candidates"
            idx = _select_index_grid(scores)
            strategy = "fallback_grid"
        else:
            bootstrap_idx = _select_index_grid(scores)
            cand_keys = [_candidate_key(c) for c in feasible]
            with _BANDIT_LOCK:
                bandit = _BANDIT_REGISTRY.get(key)
                if bandit is None:
                    bandit = _ContextualBanditSelector(seed=selector_seed)
                    _BANDIT_REGISTRY[key] = bandit
                chosen_i, strategy = bandit.choose(bucket=bucket, candidate_keys=cand_keys, epsilon=epsilon, bootstrap_idx=bootstrap_idx)
            if chosen_i < 0 or chosen_i >= len(feasible):
                fallback_used = True
                fallback_reason = "invalid_selected_index"
                idx = int(bootstrap_idx)
            else:
                idx = int(chosen_i)

        reward_components: dict[str, float] = {"cost": 0.0, "co2": 0.0, "peak": 0.0, "comfort_violation": 0.0, "reward": 0.0}
        if baseline_result is not None and 0 <= idx < len(sims):
            try:
                delta = compute_delta_kpi(baseline_result, sims[idx])
                w = payload.weights
                cost_score = float(delta.cost_saving_rp) / 20000.0
                co2_score = float(delta.co2_reduction_kg) / 10.0
                peak_score = float(delta.peak_reduction_kw) / 10.0
                comfort = float(delta.comfort_compliance_pct) / 100.0
                comfort_violation = float(max(0.0, 1.0 - comfort))
                reward = float(w.cost * cost_score + w.co2 * co2_score + w.peak * peak_score + w.comfort * comfort - 0.01 * float(fallback_used))
                reward_components = {
                    "cost": float(cost_score),
                    "co2": float(co2_score),
                    "peak": float(peak_score),
                    "comfort_violation": float(comfort_violation),
                    "reward": float(reward),
                }
                if not fallback_used:
                    with _BANDIT_LOCK:
                        bandit2 = _BANDIT_REGISTRY.get(key)
                        if bandit2 is not None:
                            bandit2.update(bucket=bucket, candidate_key=_candidate_key(feasible[idx]), reward=float(reward))
            except Exception:
                pass

        selector_snapshot = {
            "backend": "bandit",
            "context": ctx,
            "bucket": str(bucket),
            "candidates_count": int(len(feasible)),
            "feasible_count": int(len(feasible)),
            "selected_index": int(idx),
            "selected_candidate_key": _candidate_key(feasible[idx]) if 0 <= idx < len(feasible) else None,
            "selected_candidate_score": float(scores[idx]) if 0 <= idx < len(scores) else None,
            "strategy": str(strategy),
            "fallback_used": bool(fallback_used),
            "fallback_reason": fallback_reason,
            "reward_components": reward_components,
        }
        backend = "bandit"
    elif backend == "grid":
        idx = _select_index_grid(scores)
    elif backend == "random":
        idx = _select_index_random(scores, seed=payload.optimizer_seed)
    elif backend == "milp":
        idx, backend_note = _select_index_milp(scores)
    else:
        idx = _select_index_grid(scores)
        backend_note = f"backend_not_implemented: {backend}"

    if backend_note is not None:
        audit_notes.append({"status": "backend_note", "backend": backend, "note": backend_note})
    audit_notes.append({"status": "backend_used", "backend": backend, "selected_index": int(idx), "candidate_count": len(feasible)})
    if selector_snapshot is not None:
        audit_notes.append({"status": "selector_snapshot", "selector_snapshot": selector_snapshot})

    return feasible[idx], sims[idx], audit_notes, last_check


def preview_selector(payload: PrecoolingEngineInput, *, return_candidates: bool = False) -> dict[str, Any]:
    candidates = generate_candidates(payload)
    feasible, sims, scores, audit_notes, last_check = _evaluate_candidates(payload, candidates)
    ctx = _selector_context(payload)
    bucket = _selector_bucket(ctx)

    out: dict[str, Any] = {
        "ok": True,
        "zone_id": str(payload.zone_id),
        "stream_id": str(getattr(payload, "stream_id", "default")),
        "candidates_count": int(len(candidates)),
        "feasible_count": int(len(feasible)),
        "backend": str(getattr(payload, "selector_backend", "grid")),
        "audit_notes": list(audit_notes),
        "constraint_check": last_check.model_dump(mode="json"),
    }

    has_optimized = any(getattr(c, "scenario", "") == "optimized" for c in candidates)
    if (not has_optimized) and payload.weather:
        horizon_start = payload.weather[0].timestamp
        horizon_end = payload.weather[-1].timestamp
        window_source = "unknown"
        window_earliest = horizon_start
        window_latest = horizon_start
        effective_earliest = horizon_start
        effective_latest = horizon_start
        overlap_ok = False

        try:
            window = get_precooling_config_service().candidate_time_window(horizon_start, payload.zone_id)
            if window is None:
                window_source = "default_04_09"
                window_earliest = horizon_start.replace(hour=4, minute=0, second=0, microsecond=0)
                window_latest = horizon_start.replace(hour=9, minute=0, second=0, microsecond=0)
            else:
                window_source = "settings"
                window_earliest, window_latest = window

            effective_earliest = window_earliest if window_earliest >= horizon_start else horizon_start
            effective_latest = window_latest if window_latest <= horizon_end else horizon_end
            overlap_ok = bool(effective_earliest <= effective_latest)
        except Exception:
            window_source = "unavailable"

        out["selector_note"] = {
            "code": "no_optimized_candidates_window_outside_horizon",
            "message": "Tidak ada kandidat optimized karena time window kandidat precooling tidak overlap dengan forecast horizon payload. Hanya baseline + rule_based yang tersedia.",
            "horizon_start": horizon_start.isoformat(),
            "horizon_end": horizon_end.isoformat(),
            "window_source": window_source,
            "window_earliest": window_earliest.isoformat(),
            "window_latest": window_latest.isoformat(),
            "effective_earliest": effective_earliest.isoformat(),
            "effective_latest": effective_latest.isoformat(),
            "overlap_ok": bool(overlap_ok),
            "suggestion": "Pastikan payload.weather mencakup jam precooling (mis. 04:00–09:00) atau sesuaikan Settings > Precooling time window agar sesuai kebutuhan operasional.",
        }
        out["audit_notes"].append(
            {
                "status": "backend_note",
                "backend": "selector_preview",
                "note": "no_optimized_candidates_window_outside_horizon",
            }
        )

    if not feasible:
        out["ok"] = False
        out["reason"] = "no_feasible_candidates"
        return out

    baseline_candidate = PrecoolingCandidate(scenario="baseline")
    baseline_result = attach_absolute_kpi(simulate_candidate(payload, baseline_candidate))

    selector_backend = str(getattr(payload, "selector_backend", "grid"))
    idx = 0
    strategy = "grid"
    fallback_used = False
    fallback_reason = None

    if selector_backend == "bandit" and bool(getattr(payload, "selector_enabled", True)):
        min_candidates = int(getattr(payload, "selector_min_candidates", 3) or 3)
        epsilon = float(getattr(payload, "selector_epsilon", 0.12) or 0.12)
        selector_seed = int(getattr(payload, "selector_random_seed", payload.optimizer_seed) or payload.optimizer_seed)
        stream_id = str(getattr(payload, "stream_id", "default"))
        key = (stream_id, str(payload.zone_id))

        if len(feasible) < max(1, min_candidates):
            fallback_used = True
            fallback_reason = "insufficient_candidates"
            idx = _select_index_grid(scores)
            strategy = "fallback_grid"
        else:
            bootstrap_idx = _select_index_grid(scores)
            cand_keys = [_candidate_key(c) for c in feasible]
            with _BANDIT_LOCK:
                bandit = _BANDIT_REGISTRY.get(key)
                if bandit is None:
                    bandit = _ContextualBanditSelector(seed=selector_seed)
                    _BANDIT_REGISTRY[key] = bandit
                chosen_i, strategy = bandit.choose(bucket=bucket, candidate_keys=cand_keys, epsilon=epsilon, bootstrap_idx=bootstrap_idx)
            if chosen_i < 0 or chosen_i >= len(feasible):
                fallback_used = True
                fallback_reason = "invalid_selected_index"
                idx = int(bootstrap_idx)
            else:
                idx = int(chosen_i)
    elif selector_backend == "milp":
        idx, note = _select_index_milp(scores)
        if note is not None:
            out["backend_note"] = note
    else:
        idx = _select_index_grid(scores)

    delta = compute_delta_kpi(baseline_result, sims[idx])
    w = payload.weights
    cost_score = float(delta.cost_saving_rp) / 20000.0
    co2_score = float(delta.co2_reduction_kg) / 10.0
    peak_score = float(delta.peak_reduction_kw) / 10.0
    comfort = float(delta.comfort_compliance_pct) / 100.0
    comfort_violation = float(max(0.0, 1.0 - comfort))
    reward = float(w.cost * cost_score + w.co2 * co2_score + w.peak * peak_score + w.comfort * comfort - 0.01 * float(fallback_used))

    selector_snapshot = {
        "backend": selector_backend,
        "context": ctx,
        "bucket": str(bucket),
        "candidates_count": int(len(feasible)),
        "feasible_count": int(len(feasible)),
        "selected_index": int(idx),
        "selected_candidate_key": _candidate_key(feasible[idx]),
        "selected_candidate_score": float(scores[idx]),
        "strategy": str(strategy),
        "fallback_used": bool(fallback_used),
        "fallback_reason": fallback_reason,
        "reward_components": {
            "cost": float(cost_score),
            "co2": float(co2_score),
            "peak": float(peak_score),
            "comfort_violation": float(comfort_violation),
            "reward": float(reward),
        },
        "preview_only": True,
    }

    out["selector_snapshot"] = selector_snapshot
    out["selected_index"] = int(idx)
    out["selected_candidate"] = feasible[idx].model_dump(mode="json")
    out["selected_kpi"] = sims[idx].kpi.model_dump(mode="json")

    if return_candidates:
        summary: list[dict[str, Any]] = []
        for i, c in enumerate(feasible):
            summary.append(
                {
                    "index": int(i),
                    "candidate": c.model_dump(mode="json"),
                    "score": float(scores[i]),
                }
            )
        summary.sort(key=lambda r: float(r.get("score") or 0.0), reverse=True)
        out["candidates_summary"] = summary

    return out


def run_precooling_modes(
    payload: PrecoolingEngineInput,
    issues: list[dict[str, Any]],
    fallback_used: bool,
) -> PrecoolingResult:
    baseline_candidate = PrecoolingCandidate(scenario="baseline")
    rb_candidate = default_rule_based_candidate(payload.weather[0].timestamp, payload.zone_id)

    baseline_result = attach_absolute_kpi(simulate_candidate(payload, baseline_candidate))
    rb_result = attach_absolute_kpi(simulate_candidate(payload, rb_candidate))

    best_candidate, best_result, audit_notes, constraint_check = select_best(payload, baseline_result=baseline_result)

    kpi = compute_delta_kpi(baseline_result, best_result)

    explain = Explainability(
        reason=_dominant_reasons(payload),
        confidence_score=_confidence(payload, used_fallback=fallback_used, issues=issues),
        fallback_used=fallback_used,
        warnings=[i["message"] for i in issues if i.get("severity") == "warning"],
    )

    status = "fallback" if fallback_used else ("optimized" if best_candidate.scenario == "optimized" else best_candidate.scenario)

    result = PrecoolingResult(
        status=status,
        zone_id=payload.zone_id,
        schedule=best_result.schedule,
        comparison={
            "baseline": baseline_result,
            "rule_based": rb_result,
            "optimized": best_result,
        },
        kpi=kpi,
        explainability=explain,
        constraint_check=constraint_check,
        alerts=[],
        audit_trail=[
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "action": "run_precooling_engine",
                "scenario": payload.scenario,
                "result": status,
                "note": "candidate selection + simulation completed",
            },
            *audit_notes,
        ],
    )
    return result
