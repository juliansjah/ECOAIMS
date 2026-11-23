from __future__ import annotations

from dataclasses import asdict, dataclass
import logging
import math
from threading import RLock
from typing import Any, Dict, Optional
import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class OptimizerConfig:
    """Konfigurasi utama optimizer adaptive control untuk ECO-AIMS."""
    timestep_hours: float = 1.0
    planning_horizon: int = 24
    battery_capacity_kwh: float = 80.0
    battery_soc_initial: float = 0.5
    battery_soc_min: float = 0.2
    battery_soc_max: float = 0.8
    battery_max_charge_kw: float = 30.0
    battery_max_discharge_kw: float = 30.0
    battery_charge_efficiency: float = 0.95
    battery_discharge_efficiency: float = 0.95
    biofuel_capacity_kw: float = 25.0
    grid_import_limit_kw: float = 80.0
    grid_export_limit_kw: float = 80.0
    allow_grid_export: bool = True
    charge_before_export: bool = True
    max_load_shift_ratio: float = 0.25
    load_shift_window: int = 6
    max_precool_kw: float = 8.0
    precooling_capture_ratio: float = 0.6
    thermal_comfort_penalty: float = 1.0
    grid_cost_per_kwh: float = 0.16
    biofuel_cost_per_kwh: float = 0.18
    battery_cycle_cost_per_kwh: float = 0.03
    unmet_cost_per_kwh: float = 2.5
    grid_emission_kg_per_kwh: float = 0.82
    biofuel_emission_kg_per_kwh: float = 0.36
    objective_weight_cost: float = 1.0
    objective_weight_emission: float = 0.8
    objective_weight_peak: float = 0.3
    objective_weight_self_consumption: float = 0.6
    objective_weight_comfort: float = 0.5
    rl_enabled: bool = False
    rl_random_seed: int = 42
    rl_train_episodes: int = 60
    rl_alpha: float = 0.15
    rl_gamma: float = 0.95
    rl_epsilon_start: float = 0.8
    rl_epsilon_min: float = 0.05
    rl_epsilon_decay: float = 0.985
    rl_n_soc_bins: int = 9
    rl_n_net_demand_bins: int = 11
    rl_net_demand_max_kwh: float = 120.0
    rl_w_cost: float = 1.0
    rl_w_emission: float = 0.5
    rl_w_unmet: float = 2.0
    rl_action_levels: tuple[float, ...] = (1.0, 0.5, 0.0, -0.5, -1.0)
    rl_use_biofuel_action: bool = False

    tuner_enabled: bool = False
    tuner_mode: str = "drl_meta"
    tuner_random_seed: int = 42
    tuner_epsilon: float = 0.12
    tuner_weight_clip_max: float = 5.0
    tuner_weight_sum_target: float = 1.0
    tuner_profiles: tuple[tuple[float, float, float, float, float], ...] = (
        (1.0, 0.8, 0.3, 0.6, 0.5),
        (1.6, 0.3, 0.2, 0.3, 0.2),
        (0.6, 1.6, 0.2, 0.3, 0.2),
        (0.9, 0.6, 0.2, 1.4, 0.3),
        (0.9, 0.7, 0.2, 0.3, 1.4),
    )
    policy_enabled: bool = False
    policy_mode: str = "drl_policy"
    policy_random_seed: int = 42
    policy_epsilon: float = 0.12
    policy_projection_penalty: float = 0.01
    policy_use_biofuel_action: bool = False

    def __post_init__(self) -> None:
        soc_min_raw = float(self.battery_soc_min)
        soc_max_raw = float(self.battery_soc_max)
        soc_min = float(np.clip(soc_min_raw, 0.2, 0.8))
        soc_max = float(np.clip(soc_max_raw, 0.2, 0.8))
        if soc_min >= soc_max:
            soc_min, soc_max = 0.2, 0.8
        self.battery_soc_min = soc_min
        self.battery_soc_max = soc_max
        self.battery_soc_initial = float(np.clip(float(self.battery_soc_initial), self.battery_soc_min, self.battery_soc_max))
        self.battery_max_charge_kw = float(max(0.0, float(self.battery_max_charge_kw)))
        self.battery_max_discharge_kw = float(max(0.0, float(self.battery_max_discharge_kw)))
        self.biofuel_capacity_kw = float(max(0.0, float(self.biofuel_capacity_kw)))
        self.grid_import_limit_kw = float(max(0.0, float(self.grid_import_limit_kw)))
        self.grid_export_limit_kw = float(max(0.0, float(self.grid_export_limit_kw)))
        self.max_precool_kw = float(max(0.0, float(self.max_precool_kw)))
        self.allow_grid_export = bool(self.allow_grid_export)
        self.charge_before_export = bool(self.charge_before_export)
        self.tuner_enabled = bool(self.tuner_enabled)
        self.tuner_mode = str(self.tuner_mode or "drl_meta").strip().lower() or "drl_meta"
        self.tuner_random_seed = int(self.tuner_random_seed)
        self.tuner_epsilon = float(np.clip(float(self.tuner_epsilon), 0.0, 1.0))
        self.tuner_weight_clip_max = float(max(0.1, float(self.tuner_weight_clip_max)))
        self.tuner_weight_sum_target = float(max(0.0, float(self.tuner_weight_sum_target)))
        profiles: list[tuple[float, float, float, float, float]] = []
        try:
            for p in tuple(self.tuner_profiles):
                if p is None:
                    continue
                if len(p) != 5:
                    continue
                profiles.append(tuple(float(x) for x in p))  # type: ignore[arg-type]
        except Exception:
            profiles = []
        if not profiles:
            profiles = [
                (1.0, 0.8, 0.3, 0.6, 0.5),
                (1.6, 0.3, 0.2, 0.3, 0.2),
                (0.6, 1.6, 0.2, 0.3, 0.2),
                (0.9, 0.6, 0.2, 1.4, 0.3),
                (0.9, 0.7, 0.2, 0.3, 1.4),
            ]
        self.tuner_profiles = tuple(profiles)
        self.policy_enabled = bool(self.policy_enabled)
        self.policy_mode = str(self.policy_mode or "drl_policy").strip().lower() or "drl_policy"
        self.policy_random_seed = int(self.policy_random_seed)
        self.policy_epsilon = float(np.clip(float(self.policy_epsilon), 0.0, 1.0))
        self.policy_projection_penalty = float(max(0.0, float(self.policy_projection_penalty)))
        self.policy_use_biofuel_action = bool(self.policy_use_biofuel_action)


@dataclass
class DispatchRunResult:
    """Hasil satu run optimizer untuk schedule dan KPI agregat."""
    schedule: pd.DataFrame
    kpi: Dict[str, float]
    dashboard_payload: Dict[str, Any]


class TabularQAgent:
    def __init__(self, n_states: int, action_levels: tuple[float, ...], use_biofuel_action: bool, random_seed: int):
        self.action_levels = tuple(float(x) for x in action_levels)
        self.use_biofuel_action = bool(use_biofuel_action)
        self.n_states = int(n_states)
        self.n_battery_actions = len(self.action_levels)
        self.n_actions = self.n_battery_actions * (2 if self.use_biofuel_action else 1)
        self.q = np.zeros((self.n_states, self.n_actions), dtype=float)
        self.rng = np.random.default_rng(int(random_seed))

    def act(self, state_idx: int, epsilon: float) -> int:
        if float(epsilon) > 0 and float(self.rng.random()) < float(epsilon):
            return int(self.rng.integers(0, self.n_actions))
        return int(np.argmax(self.q[int(state_idx)]))

    def update(self, s: int, a: int, reward: float, s_next: int, done: bool, alpha: float, gamma: float) -> None:
        s_i = int(s)
        a_i = int(a)
        target = float(reward)
        if not bool(done):
            target += float(gamma) * float(np.max(self.q[int(s_next)]))
        self.q[s_i, a_i] = (1.0 - float(alpha)) * self.q[s_i, a_i] + float(alpha) * target

    def decode_action(self, action_idx: int) -> tuple[float, bool]:
        idx = int(action_idx)
        battery_idx = idx % self.n_battery_actions
        biofuel_on = True
        if self.use_biofuel_action:
            biofuel_on = bool(idx // self.n_battery_actions)
        return float(self.action_levels[battery_idx]), biofuel_on


def simulate_optimizer_forecasts(
    periods: int = 24,
    freq: str = "h",
    seed: int = 17,
    end_use_cols: Optional[list[str]] = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Membuat simulasi forecast demand multi-end-use dan supply RE untuk demo."""
    cols = end_use_cols or ["HVAC", "Lighting", "Pump"]
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2026-03-01", periods=periods, freq=freq)
    t = np.arange(periods, dtype=float)
    hour = (t % 24.0) / 24.0
    hvac = 55 + 17 * np.sin(2 * np.pi * hour) + 4 * rng.normal(size=periods)
    lighting = 18 + 13 * (1 - np.cos(2 * np.pi * hour)) + 2 * rng.normal(size=periods)
    pump = 11 + 4 * np.sin(2 * np.pi * (hour + 0.2)) + 1.2 * rng.normal(size=periods)
    demand_map = {
        "HVAC": np.clip(hvac, 2, None),
        "Lighting": np.clip(lighting, 1, None),
        "Pump": np.clip(pump, 1, None),
    }
    for c in cols:
        if c not in demand_map:
            demand_map[c] = np.clip(8 + 3 * np.sin(2 * np.pi * (hour + 0.1)) + 1.4 * rng.normal(size=periods), 0.5, None)
    demand_df = pd.DataFrame({"timestamp": idx, **{c: demand_map[c] for c in cols}})
    pv = np.clip(46 * np.sin(np.pi * hour), 0, None) + rng.normal(0, 1.8, size=periods)
    wt = np.clip(14 + 6 * np.sin(2 * np.pi * (hour + 0.35)) + rng.normal(0, 2.5, size=periods), 0, None)
    supply_df = pd.DataFrame(
        {
            "timestamp": idx,
            "PV_potential_kWh": np.clip(pv, 0, None),
            "WT_potential_kWh": np.clip(wt, 0, None),
        }
    )
    return demand_df, supply_df


def shield_tuner_params(base_cfg: OptimizerConfig, suggested_params: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    clip_max = float(max(0.1, float(getattr(base_cfg, "tuner_weight_clip_max", 5.0) or 5.0)))
    sum_target = float(max(0.0, float(getattr(base_cfg, "tuner_weight_sum_target", 1.0) or 1.0)))

    def _f(v: Any) -> float | None:
        try:
            x = float(v)
        except Exception:
            return None
        if not math.isfinite(x):
            return None
        return x

    def _b(v: Any) -> bool | None:
        if v is None:
            return None
        if isinstance(v, bool):
            return bool(v)
        s = str(v).strip().lower()
        if s in {"true", "1", "yes", "y", "on"}:
            return True
        if s in {"false", "0", "no", "n", "off"}:
            return False
        return None

    raw = dict(suggested_params or {})
    base_defaults = {
        "objective_weight_cost": float(base_cfg.objective_weight_cost),
        "objective_weight_emission": float(base_cfg.objective_weight_emission),
        "objective_weight_peak": float(base_cfg.objective_weight_peak),
        "objective_weight_self_consumption": float(base_cfg.objective_weight_self_consumption),
        "objective_weight_comfort": float(base_cfg.objective_weight_comfort),
        "allow_grid_export": bool(base_cfg.allow_grid_export),
        "charge_before_export": bool(base_cfg.charge_before_export),
    }

    weight_keys = [
        "objective_weight_cost",
        "objective_weight_emission",
        "objective_weight_peak",
        "objective_weight_self_consumption",
        "objective_weight_comfort",
    ]
    weights_in = {k: _f(raw.get(k)) for k in weight_keys}
    invalid_weight_keys = [k for k, v in weights_in.items() if v is None]
    if invalid_weight_keys:
        return dict(base_defaults), {"fallback_used": True, "reason": "invalid_weight_values", "invalid_fields": invalid_weight_keys}

    weights = {k: float(np.clip(float(weights_in[k]), 0.0, clip_max)) for k in weight_keys}
    total = float(sum(weights.values()))
    if total <= 0.0:
        return dict(base_defaults), {"fallback_used": True, "reason": "all_weights_zero_or_negative"}

    if sum_target > 0.0:
        scale = float(sum_target / max(total, 1e-12))
        weights = {k: float(v * scale) for k, v in weights.items()}

    policy: dict[str, Any] = {}
    allow = _b(raw.get("allow_grid_export"))
    if allow is not None:
        policy["allow_grid_export"] = bool(allow)
    charge = _b(raw.get("charge_before_export"))
    if charge is not None:
        policy["charge_before_export"] = bool(charge)
    if "allow_grid_export" in policy and not bool(policy["allow_grid_export"]):
        policy["charge_before_export"] = bool(base_cfg.charge_before_export)

    effective = dict(base_defaults)
    effective.update(weights)
    effective.update(policy)
    return effective, {"fallback_used": False, "reason": None}


class _DispatchMetaTuner:
    def __init__(self, cfg: OptimizerConfig) -> None:
        self.mode = str(getattr(cfg, "tuner_mode", "drl_meta") or "drl_meta").strip().lower() or "drl_meta"
        self.profiles = tuple(getattr(cfg, "tuner_profiles", ()) or ())
        if not self.profiles:
            self.profiles = (
                (1.0, 0.8, 0.3, 0.6, 0.5),
                (1.6, 0.3, 0.2, 0.3, 0.2),
                (0.6, 1.6, 0.2, 0.3, 0.2),
                (0.9, 0.6, 0.2, 1.4, 0.3),
                (0.9, 0.7, 0.2, 0.3, 1.4),
            )
        self.epsilon = float(np.clip(float(getattr(cfg, "tuner_epsilon", 0.1) or 0.1), 0.0, 1.0))
        self.rng = np.random.default_rng(int(getattr(cfg, "tuner_random_seed", 42) or 42))
        n = int(len(self.profiles))
        self._value = np.zeros(n, dtype=float)
        self._count = np.zeros(n, dtype=int)

    @staticmethod
    def _heuristic_profile_idx(context: dict[str, Any]) -> int:
        def _f(v: Any) -> float | None:
            try:
                x = float(v)
            except Exception:
                return None
            if not math.isfinite(x):
                return None
            return x

        demand = _f(context.get("demand_total_kwh")) or 0.0
        renewable = _f(context.get("renewable_potential_kwh")) or 0.0
        grid_cost = _f(context.get("grid_cost_per_kwh"))
        grid_emission = _f(context.get("grid_emission_kg_per_kwh"))
        net = demand - renewable
        if grid_emission is not None and grid_emission >= 0.75:
            return 2
        if grid_cost is not None and grid_cost >= 0.22:
            return 1
        if net < 0:
            return 3
        return 0

    def suggest(self, cfg: OptimizerConfig, context: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        n = int(len(self.profiles))
        if n <= 0:
            suggested = {
                "objective_weight_cost": float(cfg.objective_weight_cost),
                "objective_weight_emission": float(cfg.objective_weight_emission),
                "objective_weight_peak": float(cfg.objective_weight_peak),
                "objective_weight_self_consumption": float(cfg.objective_weight_self_consumption),
                "objective_weight_comfort": float(cfg.objective_weight_comfort),
            }
            return suggested, {"tuner_backend": self.mode, "profile": None, "strategy": "none", "fallback_used": True, "reason": "no_profiles"}

        explore = bool(self.epsilon > 0 and float(self.rng.random()) < float(self.epsilon))
        if explore:
            idx = int(self.rng.integers(0, n))
            strategy = "epsilon_random"
        else:
            if int(self._count.sum()) == 0:
                idx = int(min(max(self._heuristic_profile_idx(context), 0), n - 1))
                strategy = "heuristic_bootstrap"
            else:
                idx = int(np.argmax(self._value))
                strategy = "greedy_value"

        w = self.profiles[idx]
        suggested: dict[str, Any] = {
            "objective_weight_cost": float(w[0]),
            "objective_weight_emission": float(w[1]),
            "objective_weight_peak": float(w[2]),
            "objective_weight_self_consumption": float(w[3]),
            "objective_weight_comfort": float(w[4]),
        }
        try:
            demand = float(context.get("demand_total_kwh") or 0.0)
            renewable = float(context.get("renewable_potential_kwh") or 0.0)
            if renewable > max(demand, 0.0) * 1.02:
                suggested["allow_grid_export"] = True
                suggested["charge_before_export"] = bool(cfg.charge_before_export)
        except Exception:
            pass

        meta = {
            "tuner_backend": self.mode,
            "profile": int(idx),
            "strategy": str(strategy),
            "epsilon": float(self.epsilon),
            "fallback_used": False,
            "reason": None,
        }
        return suggested, meta

    def update(self, profile_idx: int, reward: float) -> None:
        idx = int(profile_idx)
        if idx < 0 or idx >= len(self.profiles):
            return
        r = float(reward)
        if not math.isfinite(r):
            return
        c = int(self._count[idx]) + 1
        self._count[idx] = c
        prev = float(self._value[idx])
        self._value[idx] = prev + (r - prev) / float(c)


def project_policy_action(
    cfg: OptimizerConfig,
    *,
    soc_energy: float,
    proposed_action: dict[str, Any],
    demand_row: pd.Series,
    pv_potential: float,
    wt_potential: float,
) -> tuple[dict[str, Any], dict[str, Any]]:
    violations: list[str] = []

    def _f(v: Any) -> float | None:
        try:
            x = float(v)
        except Exception:
            return None
        if not math.isfinite(x):
            return None
        return x

    def _b(v: Any) -> bool | None:
        if v is None:
            return None
        if isinstance(v, bool):
            return bool(v)
        s = str(v).strip().lower()
        if s in {"true", "1", "yes", "y", "on"}:
            return True
        if s in {"false", "0", "no", "n", "off"}:
            return False
        return None

    raw = dict(proposed_action or {})
    action_level_raw = _f(raw.get("battery_action_level"))
    if action_level_raw is None:
        return (
            {"battery_action_level": 0.0, "biofuel_on": False},
            {"fallback_required": True, "reason": "invalid_battery_action_level", "projection_applied": True, "violations": ["invalid_action_level"]},
        )

    action_level = float(action_level_raw)
    if action_level > 1.0:
        violations.append("battery_action_level_clipped_high")
        action_level = 1.0
    if action_level < -1.0:
        violations.append("battery_action_level_clipped_low")
        action_level = -1.0

    biofuel_on = bool(_b(raw.get("biofuel_on")) or False)
    if not bool(cfg.policy_use_biofuel_action):
        if biofuel_on:
            violations.append("biofuel_action_disabled")
        biofuel_on = False

    demand_total = 0.0
    for c in list(demand_row.index):
        if str(c) == "timestamp":
            continue
        v = _f(demand_row.get(c, 0.0))
        if v is None:
            continue
        demand_total += max(0.0, float(v))
    renewable_potential = float(max(0.0, pv_potential) + max(0.0, wt_potential))
    renewable_used = float(min(renewable_potential, demand_total))
    residual = float(demand_total - renewable_used)
    surplus_after_load = float(max(0.0, renewable_potential - renewable_used))

    max_discharge_kwh = float(cfg.battery_max_discharge_kw) * float(cfg.timestep_hours)
    max_charge_kwh = float(cfg.battery_max_charge_kw) * float(cfg.timestep_hours)
    available_discharge_kwh = (
        max(0.0, float(soc_energy) - (float(cfg.battery_soc_min) * float(cfg.battery_capacity_kwh))) * float(cfg.battery_discharge_efficiency)
    )
    available_charge_kwh = max(
        0.0, (float(cfg.battery_soc_max) * float(cfg.battery_capacity_kwh)) - float(soc_energy)
    ) / max(float(cfg.battery_charge_efficiency), 1e-9)

    projection_applied = False
    if action_level > 0 and max_discharge_kwh > 0:
        desired = float(action_level) * float(max_discharge_kwh)
        possible = float(min(max(0.0, residual), max_discharge_kwh, available_discharge_kwh))
        if desired > possible + 1e-9:
            projection_applied = True
            violations.append("battery_discharge_limited")
            action_level = float(possible / max(max_discharge_kwh, 1e-9))
    if action_level < 0 and max_charge_kwh > 0:
        desired = float(abs(action_level)) * float(max_charge_kwh)
        possible = float(min(max(0.0, surplus_after_load), max_charge_kwh, available_charge_kwh))
        if desired > possible + 1e-9:
            projection_applied = True
            violations.append("battery_charge_limited")
            action_level = -float(possible / max(max_charge_kwh, 1e-9))

    action_level = float(np.clip(float(action_level), -1.0, 1.0))
    projection_applied = bool(projection_applied or len(violations) > 0)
    return (
        {"battery_action_level": float(action_level), "biofuel_on": bool(biofuel_on)},
        {"fallback_required": False, "reason": None, "projection_applied": bool(projection_applied), "violations": violations},
    )


class _PolicyProposer:
    def __init__(self, cfg: OptimizerConfig, *, action_levels: tuple[float, ...], use_biofuel_action: bool) -> None:
        self.mode = str(getattr(cfg, "policy_mode", "drl_policy") or "drl_policy").strip().lower() or "drl_policy"
        self.action_levels = tuple(float(x) for x in action_levels)
        self.use_biofuel_action = bool(use_biofuel_action)
        self.epsilon = float(np.clip(float(getattr(cfg, "policy_epsilon", 0.1) or 0.1), 0.0, 1.0))
        self.rng = np.random.default_rng(int(getattr(cfg, "policy_random_seed", 42) or 42))
        self.n_battery_actions = len(self.action_levels)
        self.n_actions = self.n_battery_actions * (2 if self.use_biofuel_action else 1)
        self._value = np.zeros(self.n_actions, dtype=float)
        self._count = np.zeros(self.n_actions, dtype=int)

    def _decode(self, a: int) -> dict[str, Any]:
        idx = int(a)
        batt_idx = idx % max(1, self.n_battery_actions)
        biofuel_on = False
        if self.use_biofuel_action:
            biofuel_on = bool(idx // max(1, self.n_battery_actions))
        return {"battery_action_level": float(self.action_levels[batt_idx]), "biofuel_on": bool(biofuel_on)}

    def _heuristic_action_index(self, context: dict[str, Any]) -> int:
        def _f(v: Any) -> float | None:
            try:
                x = float(v)
            except Exception:
                return None
            if not math.isfinite(x):
                return None
            return x

        soc = _f(context.get("soc"))
        net = _f(context.get("net_demand_kwh"))
        if soc is None or net is None or self.n_battery_actions <= 0:
            return int(self.n_battery_actions // 2)
        if net > 0 and soc >= 0.6:
            return int(0)
        if net < 0 and soc <= 0.45:
            return int(self.n_battery_actions - 1)
        return int(min(range(self.n_battery_actions), key=lambda i: abs(self.action_levels[i])))

    def propose(self, context: dict[str, Any]) -> tuple[int, dict[str, Any], dict[str, Any]]:
        explore = bool(self.epsilon > 0 and float(self.rng.random()) < float(self.epsilon))
        if explore:
            a = int(self.rng.integers(0, max(1, self.n_actions)))
            strategy = "epsilon_random"
        else:
            if int(self._count.sum()) == 0:
                batt_idx = self._heuristic_action_index(context)
                a = int(batt_idx)
                strategy = "heuristic_bootstrap"
            else:
                a = int(np.argmax(self._value))
                strategy = "greedy_value"
        action = self._decode(a)
        meta = {"policy_backend": self.mode, "epsilon": float(self.epsilon), "strategy": str(strategy), "action_idx": int(a)}
        return int(a), action, meta

    def update(self, action_idx: int, reward: float) -> None:
        a = int(action_idx)
        if a < 0 or a >= self.n_actions:
            return
        r = float(reward)
        if not math.isfinite(r):
            return
        c = int(self._count[a]) + 1
        self._count[a] = c
        prev = float(self._value[a])
        self._value[a] = prev + (r - prev) / float(c)


class AdaptiveDispatchOptimizer:
    """Optimizer hybrid MPC-heuristic untuk dispatch energi multi-objektif."""

    def __init__(
        self,
        config: Optional[OptimizerConfig] = None,
        end_use_cols: Optional[list[str]] = None,
        critical_loads: Optional[list[str]] = None,
        flexible_loads: Optional[list[str]] = None,
        optimizer_backend: str = "hybrid",
    ):
        """Inisialisasi optimizer dengan constraint sistem dan profil beban."""
        self.config = config or OptimizerConfig()
        self.end_use_cols = end_use_cols or ["HVAC", "Lighting", "Pump"]
        self.critical_loads = critical_loads or ["Lighting"]
        self.flexible_loads = flexible_loads or [c for c in self.end_use_cols if c not in self.critical_loads]
        self.optimizer_backend = str(optimizer_backend).strip().lower()
        if self.optimizer_backend not in {"hybrid", "milp", "rl"}:
            raise ValueError("optimizer_backend must be 'hybrid', 'milp', or 'rl'")
        self._soc = float(np.clip(self.config.battery_soc_initial, self.config.battery_soc_min, self.config.battery_soc_max))
        self._cooling_credit_kwh = 0.0
        self._stream_demand_history = pd.DataFrame(columns=["timestamp", *self.end_use_cols])
        self._stream_supply_history = pd.DataFrame(columns=["timestamp", "PV_potential_kWh", "WT_potential_kWh"])
        self._rl_agent: Optional[TabularQAgent] = None
        self._run_lock = RLock()
        self._tuner: _DispatchMetaTuner | None = None
        self._last_tuner_context: dict[str, Any] | None = None
        self._last_tuner_suggested_params: dict[str, Any] | None = None
        self._last_tuner_effective_params: dict[str, Any] | None = None
        self._last_tuner_meta: dict[str, Any] | None = None
        self._policy_proposer: _PolicyProposer | None = None
        self._last_policy_snapshot: dict[str, Any] | None = None

    def get_last_tuner_snapshot(self) -> dict[str, Any] | None:
        if self._last_tuner_meta is None and self._last_tuner_effective_params is None and self._last_tuner_suggested_params is None:
            return None
        return {
            "context": dict(self._last_tuner_context or {}),
            "suggested_params": dict(self._last_tuner_suggested_params or {}),
            "effective_params": dict(self._last_tuner_effective_params or {}),
            "meta": dict(self._last_tuner_meta or {}),
        }

    def get_last_policy_snapshot(self) -> dict[str, Any] | None:
        if self._last_policy_snapshot is None:
            return None
        return dict(self._last_policy_snapshot)

    def policy_propose(
        self,
        context: dict[str, Any],
        *,
        demand_row: pd.Series,
        pv_potential: float,
        wt_potential: float,
        soc_energy: float,
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
        cfg = self.config
        if self._policy_proposer is None:
            self._policy_proposer = _PolicyProposer(
                cfg,
                action_levels=tuple(cfg.rl_action_levels),
                use_biofuel_action=bool(cfg.policy_use_biofuel_action),
            )
        action_idx, proposed_action, meta = self._policy_proposer.propose(context)
        projected_action, projection_meta = project_policy_action(
            cfg,
            soc_energy=float(soc_energy),
            proposed_action=proposed_action,
            demand_row=demand_row,
            pv_potential=float(pv_potential),
            wt_potential=float(wt_potential),
        )
        out_meta = dict(meta)
        out_meta["action_idx"] = int(action_idx)
        return dict(proposed_action), dict(projected_action), dict(projection_meta), out_meta

    def tuner_suggest(self, context: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        cfg = self.config
        if self._tuner is None:
            self._tuner = _DispatchMetaTuner(cfg)
        suggested, meta = self._tuner.suggest(cfg, context)
        effective, shield_meta = shield_tuner_params(cfg, suggested)
        out_meta = dict(meta)
        if bool(shield_meta.get("fallback_used")):
            out_meta["fallback_used"] = True
            out_meta["reason"] = str(shield_meta.get("reason") or "shield_fallback")
            if shield_meta.get("invalid_fields") is not None:
                out_meta["invalid_fields"] = shield_meta.get("invalid_fields")
        return dict(suggested), dict(effective), out_meta

    def _apply_tuned_config(self, effective: dict[str, Any]) -> dict[str, Any]:
        cfg = self.config
        prev = {
            "objective_weight_cost": float(cfg.objective_weight_cost),
            "objective_weight_emission": float(cfg.objective_weight_emission),
            "objective_weight_peak": float(cfg.objective_weight_peak),
            "objective_weight_self_consumption": float(cfg.objective_weight_self_consumption),
            "objective_weight_comfort": float(cfg.objective_weight_comfort),
            "allow_grid_export": bool(cfg.allow_grid_export),
            "charge_before_export": bool(cfg.charge_before_export),
        }
        cfg.objective_weight_cost = float(effective.get("objective_weight_cost", cfg.objective_weight_cost))
        cfg.objective_weight_emission = float(effective.get("objective_weight_emission", cfg.objective_weight_emission))
        cfg.objective_weight_peak = float(effective.get("objective_weight_peak", cfg.objective_weight_peak))
        cfg.objective_weight_self_consumption = float(effective.get("objective_weight_self_consumption", cfg.objective_weight_self_consumption))
        cfg.objective_weight_comfort = float(effective.get("objective_weight_comfort", cfg.objective_weight_comfort))
        if "allow_grid_export" in effective:
            cfg.allow_grid_export = bool(effective.get("allow_grid_export"))
        if "charge_before_export" in effective:
            cfg.charge_before_export = bool(effective.get("charge_before_export"))
        return prev

    def _restore_tuned_config(self, prev: dict[str, Any]) -> None:
        cfg = self.config
        cfg.objective_weight_cost = float(prev.get("objective_weight_cost", cfg.objective_weight_cost))
        cfg.objective_weight_emission = float(prev.get("objective_weight_emission", cfg.objective_weight_emission))
        cfg.objective_weight_peak = float(prev.get("objective_weight_peak", cfg.objective_weight_peak))
        cfg.objective_weight_self_consumption = float(prev.get("objective_weight_self_consumption", cfg.objective_weight_self_consumption))
        cfg.objective_weight_comfort = float(prev.get("objective_weight_comfort", cfg.objective_weight_comfort))
        cfg.allow_grid_export = bool(prev.get("allow_grid_export", cfg.allow_grid_export))
        cfg.charge_before_export = bool(prev.get("charge_before_export", cfg.charge_before_export))

    def _tuner_context_from_latest(self) -> dict[str, Any] | None:
        if self._stream_demand_history is None or len(self._stream_demand_history) == 0:
            return None
        i = int(len(self._stream_demand_history) - 1)
        row = self._stream_demand_history.iloc[i]
        supply_row = self._stream_supply_history.iloc[i] if len(self._stream_supply_history) > i else None
        ts = row.get("timestamp", pd.NaT)
        hour = int(pd.to_datetime(ts).hour) if pd.notna(ts) else int(i % 24)
        demand_total = float(sum(float(row.get(c, 0.0)) for c in self.end_use_cols))
        pv = float(max(0.0, float(supply_row.get("PV_potential_kWh", 0.0)) if supply_row is not None else 0.0))
        wt = float(max(0.0, float(supply_row.get("WT_potential_kWh", 0.0)) if supply_row is not None else 0.0))
        renewable = float(pv + wt)
        return {
            "timestamp": pd.to_datetime(ts).astimezone(None).isoformat() if pd.notna(ts) else None,
            "hour": int(hour),
            "soc": float(self._soc),
            "demand_total_kwh": float(demand_total),
            "renewable_potential_kwh": float(renewable),
            "net_demand_kwh": float(demand_total - renewable),
            "grid_cost_per_kwh": float(self.config.grid_cost_per_kwh),
            "grid_emission_kg_per_kwh": float(self.config.grid_emission_kg_per_kwh),
        }

    def _sanitize_demand(self, demand_forecast_df: pd.DataFrame) -> pd.DataFrame:
        """Membersihkan demand forecast agar aman dipakai optimizer."""
        if demand_forecast_df is None or len(demand_forecast_df) == 0:
            raise ValueError("demand_forecast_df is empty")
        demand = demand_forecast_df.copy()
        if "timestamp" in demand.columns:
            demand["timestamp"] = pd.to_datetime(demand["timestamp"], errors="coerce")
        for col in self.end_use_cols:
            if col not in demand.columns:
                raise ValueError(f"Missing demand column: {col}")
            demand[col] = pd.to_numeric(demand[col], errors="coerce")
        demand = demand.replace([np.inf, -np.inf], np.nan).ffill().bfill()
        demand[self.end_use_cols] = demand[self.end_use_cols].fillna(0.0).clip(lower=0.0)
        return demand.reset_index(drop=True)

    def _sanitize_supply(self, supply_forecast_df: pd.DataFrame, target_len: int) -> pd.DataFrame:
        """Membersihkan supply forecast dan menyiapkan kolom PV/WT."""
        if supply_forecast_df is None or len(supply_forecast_df) == 0:
            raise ValueError("supply_forecast_df is empty")
        supply = supply_forecast_df.copy()
        if "timestamp" in supply.columns:
            supply["timestamp"] = pd.to_datetime(supply["timestamp"], errors="coerce")
        for col in ["PV_potential_kWh", "WT_potential_kWh"]:
            if col not in supply.columns:
                supply[col] = 0.0
            supply[col] = pd.to_numeric(supply[col], errors="coerce")
        supply = supply.replace([np.inf, -np.inf], np.nan).ffill().bfill()
        supply[["PV_potential_kWh", "WT_potential_kWh"]] = supply[["PV_potential_kWh", "WT_potential_kWh"]].fillna(0.0).clip(lower=0.0)
        if len(supply) < target_len:
            pad = pd.DataFrame(
                {
                    "timestamp": [supply["timestamp"].iloc[-1] + pd.Timedelta(hours=i + 1) for i in range(target_len - len(supply))]
                    if "timestamp" in supply.columns and len(supply["timestamp"]) > 0
                    else [pd.NaT] * (target_len - len(supply)),
                    "PV_potential_kWh": 0.0,
                    "WT_potential_kWh": 0.0,
                }
            )
            supply = pd.concat([supply, pad], ignore_index=True)
        return supply.head(target_len).reset_index(drop=True)

    def _split_critical_flexible(self, row: pd.Series) -> tuple[float, float]:
        """Menghitung total beban kritis dan fleksibel pada satu timestep."""
        critical = float(sum(float(row.get(c, 0.0)) for c in self.critical_loads if c in self.end_use_cols))
        flexible = float(sum(float(row.get(c, 0.0)) for c in self.flexible_loads if c in self.end_use_cols))
        return critical, flexible

    def _allocate_flexible_shift(
        self,
        flexible_map: Dict[str, float],
        shift_out_kwh: float,
    ) -> Dict[str, float]:
        """Mendistribusikan load shifting keluar secara proporsional antar beban fleksibel."""
        total_flexible = float(sum(max(0.0, v) for v in flexible_map.values()))
        if total_flexible <= 0 or shift_out_kwh <= 0:
            return {k: 0.0 for k in flexible_map}
        shifted = {}
        for k, v in flexible_map.items():
            part = max(0.0, float(v)) / total_flexible
            shifted[k] = min(float(v), shift_out_kwh * part)
        return shifted

    def _pick_shift_target(
        self,
        t_idx: int,
        demand_total: np.ndarray,
        renewable_total: np.ndarray,
    ) -> int:
        """Memilih timestep target terbaik untuk menempatkan beban yang di-shift."""
        end = min(len(demand_total), t_idx + 1 + max(1, self.config.load_shift_window))
        if end <= t_idx + 1:
            return t_idx
        window_idx = np.arange(t_idx + 1, end)
        surplus_score = renewable_total[window_idx] - demand_total[window_idx]
        return int(window_idx[np.argmax(surplus_score)])

    def _compute_objective(
        self,
        cost: float,
        emission: float,
        peak_load_kw: float,
        renewable_fraction: float,
        comfort_penalty: float,
    ) -> float:
        """Menghitung objective score multi-objektif pada satu timestep."""
        cfg = self.config
        return (
            cfg.objective_weight_cost * cost
            + cfg.objective_weight_emission * emission
            + cfg.objective_weight_peak * peak_load_kw
            - cfg.objective_weight_self_consumption * renewable_fraction
            + cfg.objective_weight_comfort * comfort_penalty
        )

    def optimize_dispatch(
        self,
        demand_forecast_df: pd.DataFrame,
        supply_forecast_df: pd.DataFrame,
        battery_soc_initial: Optional[float] = None,
    ) -> DispatchRunResult:
        """Menjalankan optimasi dispatch energi per timestep berbasis horizon forecast."""
        if bool(self.config.policy_enabled):
            return self._optimize_dispatch_policy(
                demand_forecast_df=demand_forecast_df,
                supply_forecast_df=supply_forecast_df,
                battery_soc_initial=battery_soc_initial,
            )
        if self.optimizer_backend == "milp":
            return self._optimize_dispatch_milp(
                demand_forecast_df=demand_forecast_df,
                supply_forecast_df=supply_forecast_df,
                battery_soc_initial=battery_soc_initial,
            )
        if self.optimizer_backend == "rl":
            return self._optimize_dispatch_rl(
                demand_forecast_df=demand_forecast_df,
                supply_forecast_df=supply_forecast_df,
                battery_soc_initial=battery_soc_initial,
            )
        demand = self._sanitize_demand(demand_forecast_df)
        supply = self._sanitize_supply(supply_forecast_df, target_len=len(demand))
        cfg = self.config
        if battery_soc_initial is not None:
            self._soc = float(np.clip(battery_soc_initial, cfg.battery_soc_min, cfg.battery_soc_max))
        soc_energy = self._soc * cfg.battery_capacity_kwh
        demand_total = demand[self.end_use_cols].sum(axis=1).values.astype(float)
        renewable_total = (supply["PV_potential_kWh"] + supply["WT_potential_kWh"]).values.astype(float)
        shift_buffer_total = np.zeros(len(demand), dtype=float)
        enduse_shift_buffer = {c: np.zeros(len(demand), dtype=float) for c in self.end_use_cols}
        rows: list[Dict[str, Any]] = []

        for i in range(len(demand)):
            timestamp = demand["timestamp"].iloc[i] if "timestamp" in demand.columns else pd.NaT
            row = demand.iloc[i].copy()
            for c in self.end_use_cols:
                row[c] = float(max(0.0, row[c] + enduse_shift_buffer[c][i]))
            critical_load, flexible_load = self._split_critical_flexible(row)
            hvac_load = float(row["HVAC"]) if "HVAC" in row else 0.0
            cooldown_release = min(self._cooling_credit_kwh, hvac_load * 0.35)
            if "HVAC" in row:
                row["HVAC"] = max(0.0, hvac_load - cooldown_release)
            self._cooling_credit_kwh -= cooldown_release
            current_total_demand = float(sum(float(row[c]) for c in self.end_use_cols))
            pv_potential = float(max(0.0, supply["PV_potential_kWh"].iloc[i]))
            wt_potential = float(max(0.0, supply["WT_potential_kWh"].iloc[i]))
            renewable_potential = pv_potential + wt_potential
            raw_surplus = renewable_potential - current_total_demand
            precooled_kwh = 0.0
            if raw_surplus > 0.0 and "HVAC" in self.end_use_cols:
                precooled_kwh = min(cfg.max_precool_kw * cfg.timestep_hours, raw_surplus * cfg.precooling_capture_ratio)
                self._cooling_credit_kwh += precooled_kwh
            deficit = max(0.0, current_total_demand - renewable_potential)
            shift_limit = max(0.0, flexible_load * cfg.max_load_shift_ratio)
            shift_out = min(shift_limit, deficit * 0.5)
            flexible_map = {c: float(row[c]) for c in self.flexible_loads if c in row}
            shifted_by_enduse = self._allocate_flexible_shift(flexible_map, shift_out)
            for c, shifted_val in shifted_by_enduse.items():
                row[c] = max(0.0, float(row[c]) - shifted_val)
            target_idx = self._pick_shift_target(i, demand_total + shift_buffer_total, renewable_total)
            if target_idx > i:
                for c, shifted_val in shifted_by_enduse.items():
                    enduse_shift_buffer[c][target_idx] += shifted_val
                shift_buffer_total[target_idx] += float(sum(shifted_by_enduse.values()))
            current_total_demand = float(sum(float(row[c]) for c in self.end_use_cols))
            demand_after_control = current_total_demand
            renewable_used = min(renewable_potential, demand_after_control)
            pv_ratio = (pv_potential / renewable_potential) if renewable_potential > 0 else 0.0
            pv_used = renewable_used * pv_ratio
            wt_used = renewable_used - pv_used
            residual = demand_after_control - renewable_used
            max_discharge_kwh = cfg.battery_max_discharge_kw * cfg.timestep_hours
            max_charge_kwh = cfg.battery_max_charge_kw * cfg.timestep_hours
            available_discharge_kwh = max(0.0, soc_energy - (cfg.battery_soc_min * cfg.battery_capacity_kwh)) * cfg.battery_discharge_efficiency
            battery_discharge = min(max(0.0, residual), max_discharge_kwh, available_discharge_kwh)
            if battery_discharge > 0:
                soc_energy -= battery_discharge / max(cfg.battery_discharge_efficiency, 1e-9)
            residual -= battery_discharge
            biofuel_kwh = min(max(0.0, residual), cfg.biofuel_capacity_kw * cfg.timestep_hours)
            residual -= biofuel_kwh
            grid_import = min(max(0.0, residual), cfg.grid_import_limit_kw * cfg.timestep_hours)
            residual -= grid_import
            unmet = max(0.0, residual)
            surplus_after_load = max(0.0, renewable_potential - renewable_used)
            available_charge_kwh = max(0.0, (cfg.battery_soc_max * cfg.battery_capacity_kwh) - soc_energy) / max(cfg.battery_charge_efficiency, 1e-9)
            battery_charge = min(surplus_after_load, max_charge_kwh, available_charge_kwh)
            if battery_charge > 0:
                soc_energy += battery_charge * cfg.battery_charge_efficiency
            surplus_after_load -= battery_charge
            if not bool(cfg.allow_grid_export):
                grid_export = 0.0
                curtailment = float(max(0.0, surplus_after_load))
            else:
                grid_export = min(surplus_after_load, cfg.grid_export_limit_kw * cfg.timestep_hours)
                curtailment = max(0.0, surplus_after_load - grid_export)
            soc_value = float(np.clip(soc_energy / cfg.battery_capacity_kwh, cfg.battery_soc_min, cfg.battery_soc_max))
            soc_energy = soc_value * cfg.battery_capacity_kwh
            renewable_fraction = float(renewable_used / demand_after_control) if demand_after_control > 0 else 1.0
            peak_load_kw = float(demand_after_control / max(cfg.timestep_hours, 1e-9))
            comfort_penalty = float(cooldown_release * cfg.thermal_comfort_penalty + unmet * 2.0)
            cost = (
                grid_import * cfg.grid_cost_per_kwh
                + biofuel_kwh * cfg.biofuel_cost_per_kwh
                + (battery_charge + battery_discharge) * cfg.battery_cycle_cost_per_kwh
                + unmet * cfg.unmet_cost_per_kwh
            )
            emission = (
                grid_import * cfg.grid_emission_kg_per_kwh
                + biofuel_kwh * cfg.biofuel_emission_kg_per_kwh
            )
            objective = self._compute_objective(
                cost=cost,
                emission=emission,
                peak_load_kw=peak_load_kw,
                renewable_fraction=renewable_fraction,
                comfort_penalty=comfort_penalty,
            )
            step_result = {
                "timestamp": timestamp,
                "strategy": "hybrid_mpc",
                "demand_total_kwh": float(demand_total[i]),
                "demand_after_control_kwh": demand_after_control,
                "demand_critical_kwh": critical_load,
                "demand_flexible_kwh": max(0.0, demand_after_control - critical_load),
                "shifted_in_kwh": float(max(0.0, shift_buffer_total[i])),
                "shifted_out_kwh": float(sum(shifted_by_enduse.values())),
                "precooled_kwh": float(precooled_kwh),
                "cooling_credit_kwh": float(self._cooling_credit_kwh),
                "pv_used_kwh": float(pv_used),
                "wt_used_kwh": float(wt_used),
                "renewable_used_kwh": float(renewable_used),
                "battery_charge_kwh": float(battery_charge),
                "battery_discharge_kwh": float(battery_discharge),
                "biofuel_kwh": float(biofuel_kwh),
                "grid_import_kwh": float(grid_import),
                "grid_export_kwh": float(grid_export),
                "curtailment_kwh": float(curtailment),
                "unmet_load_kwh": float(unmet),
                "soc": soc_value,
                "renewable_fraction": renewable_fraction,
                "cost": float(cost),
                "emission": float(emission),
                "peak_load_kw": peak_load_kw,
                "comfort_penalty": comfort_penalty,
                "objective_score": float(objective),
            }
            for c in self.end_use_cols:
                step_result[f"dispatch_end_use_{c}_kwh"] = float(row[c])
            rows.append(step_result)
            logger.info("optimizer_step ts=%s demand=%.3f re=%.3f grid=%.3f soc=%.3f unmet=%.3f", timestamp, demand_after_control, renewable_used, grid_import, soc_value, unmet)

        schedule = pd.DataFrame(rows)
        self._soc = float(schedule["soc"].iloc[-1]) if len(schedule) > 0 else self._soc
        kpi = {
            "total_unmet_load_kwh": float(schedule["unmet_load_kwh"].sum()),
            "average_soc": float(schedule["soc"].mean()) if len(schedule) > 0 else self._soc,
            "final_soc": float(schedule["soc"].iloc[-1]) if len(schedule) > 0 else self._soc,
            "renewable_fraction": float(schedule["renewable_used_kwh"].sum() / max(schedule["demand_after_control_kwh"].sum(), 1e-9))
            if len(schedule) > 0
            else 0.0,
            "total_cost": float(schedule["cost"].sum()),
            "total_emission": float(schedule["emission"].sum()),
            "peak_load_kw": float(schedule["peak_load_kw"].max()) if len(schedule) > 0 else 0.0,
        }
        dashboard_payload = self.to_dashboard_payload(schedule=schedule, kpi=kpi)
        logger.info("optimizer_run kpi=%s", kpi)
        return DispatchRunResult(schedule=schedule, kpi=kpi, dashboard_payload=dashboard_payload)

    def _optimize_dispatch_milp(
        self,
        demand_forecast_df: pd.DataFrame,
        supply_forecast_df: pd.DataFrame,
        battery_soc_initial: Optional[float] = None,
    ) -> DispatchRunResult:
        demand = self._sanitize_demand(demand_forecast_df)
        supply = self._sanitize_supply(supply_forecast_df, target_len=len(demand))
        cfg = self.config
        if battery_soc_initial is not None:
            self._soc = float(np.clip(battery_soc_initial, cfg.battery_soc_min, cfg.battery_soc_max))
        soc_energy = self._soc * cfg.battery_capacity_kwh
        rows: list[Dict[str, Any]] = []
        try:
            from scipy.optimize import Bounds, LinearConstraint, milp
        except Exception as e:
            raise RuntimeError(f"MILP backend unavailable: {e}")
        for i in range(len(demand)):
            row = demand.iloc[i]
            timestamp = row["timestamp"] if "timestamp" in demand.columns else pd.NaT
            demand_total = float(sum(float(row[c]) for c in self.end_use_cols))
            critical_load, _ = self._split_critical_flexible(row)
            pv_potential = float(max(0.0, supply["PV_potential_kWh"].iloc[i]))
            wt_potential = float(max(0.0, supply["WT_potential_kWh"].iloc[i]))
            renewable_potential = pv_potential + wt_potential
            renewable_used = min(demand_total, renewable_potential)
            residual = demand_total - renewable_potential
            max_discharge_kwh = cfg.battery_max_discharge_kw * cfg.timestep_hours
            max_charge_kwh = cfg.battery_max_charge_kw * cfg.timestep_hours
            available_discharge_kwh = max(0.0, soc_energy - (cfg.battery_soc_min * cfg.battery_capacity_kwh)) * cfg.battery_discharge_efficiency
            available_charge_kwh = max(0.0, (cfg.battery_soc_max * cfg.battery_capacity_kwh) - soc_energy) / max(cfg.battery_charge_efficiency, 1e-9)
            dis_cap = min(max_discharge_kwh, available_discharge_kwh)
            chg_cap = min(max_charge_kwh, available_charge_kwh)
            bio_cap = cfg.biofuel_capacity_kw * cfg.timestep_hours
            grid_cap = cfg.grid_import_limit_kw * cfg.timestep_hours
            export_cap = cfg.grid_export_limit_kw * cfg.timestep_hours
            if not bool(cfg.allow_grid_export):
                export_cap = 0.0
            M = max(dis_cap, chg_cap, 1.0)
            c = np.array(
                [
                    cfg.objective_weight_cost * cfg.battery_cycle_cost_per_kwh,
                    cfg.objective_weight_cost * cfg.battery_cycle_cost_per_kwh,
                    cfg.objective_weight_cost * cfg.biofuel_cost_per_kwh + cfg.objective_weight_emission * cfg.biofuel_emission_kg_per_kwh,
                    cfg.objective_weight_cost * cfg.grid_cost_per_kwh + cfg.objective_weight_emission * cfg.grid_emission_kg_per_kwh,
                    cfg.objective_weight_cost * cfg.unmet_cost_per_kwh + cfg.objective_weight_comfort * 2.0,
                    0.0,
                    0.0,
                    0.0,
                    0.0,
                ],
                dtype=float,
            )
            if residual >= 0:
                lb = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], dtype=float)
                ub = np.array([dis_cap, 0.0, bio_cap, grid_cap, residual, 0.0, 0.0, 0.0, 1.0], dtype=float)
                A = np.array(
                    [
                        [1.0, 0.0, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0],
                        [1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -M],
                    ],
                    dtype=float,
                )
                constraints = LinearConstraint(A, lb=np.array([residual, -np.inf]), ub=np.array([residual, 0.0]))
                integrality = np.array([0, 0, 0, 0, 0, 0, 0, 1, 1], dtype=int)
            else:
                surplus = -residual
                if bool(cfg.charge_before_export):
                    req_charge = float(min(chg_cap, surplus))
                else:
                    req_charge = 0.0
                lb = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], dtype=float)
                ub = np.array([0.0, chg_cap, 0.0, 0.0, 0.0, export_cap, surplus, 1.0, 0.0], dtype=float)
                if bool(cfg.charge_before_export):
                    lb[1] = req_charge
                    ub[1] = req_charge
                A = np.array(
                    [
                        [0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0],
                        [0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, -M, 0.0],
                    ],
                    dtype=float,
                )
                constraints = LinearConstraint(A, lb=np.array([surplus, -np.inf]), ub=np.array([surplus, 0.0]))
                integrality = np.array([0, 0, 0, 0, 0, 0, 0, 1, 1], dtype=int)
            result = milp(c=c, constraints=constraints, integrality=integrality, bounds=Bounds(lb=lb, ub=ub))
            if result.x is None:
                raise RuntimeError("MILP solver returned no solution")
            x = result.x.astype(float)
            battery_discharge = float(x[0])
            battery_charge = float(x[1])
            biofuel_kwh = float(x[2])
            grid_import = float(x[3])
            unmet = float(x[4])
            grid_export = float(x[5])
            curtailment = float(x[6])
            if battery_discharge > 0:
                soc_energy -= battery_discharge / max(cfg.battery_discharge_efficiency, 1e-9)
            if battery_charge > 0:
                soc_energy += battery_charge * cfg.battery_charge_efficiency
            soc_value = float(np.clip(soc_energy / cfg.battery_capacity_kwh, cfg.battery_soc_min, cfg.battery_soc_max))
            soc_energy = soc_value * cfg.battery_capacity_kwh
            pv_ratio = (pv_potential / renewable_potential) if renewable_potential > 0 else 0.0
            pv_used = renewable_used * pv_ratio
            wt_used = renewable_used - pv_used
            cost = (
                grid_import * cfg.grid_cost_per_kwh
                + biofuel_kwh * cfg.biofuel_cost_per_kwh
                + (battery_charge + battery_discharge) * cfg.battery_cycle_cost_per_kwh
                + unmet * cfg.unmet_cost_per_kwh
            )
            emission = (
                grid_import * cfg.grid_emission_kg_per_kwh
                + biofuel_kwh * cfg.biofuel_emission_kg_per_kwh
            )
            renewable_fraction = float(renewable_used / demand_total) if demand_total > 0 else 1.0
            peak_load_kw = float(demand_total / max(cfg.timestep_hours, 1e-9))
            objective = float(result.fun) if result.fun is not None else 0.0
            step_result = {
                "timestamp": timestamp,
                "strategy": "milp",
                "demand_total_kwh": demand_total,
                "demand_after_control_kwh": demand_total,
                "demand_critical_kwh": critical_load,
                "demand_flexible_kwh": max(0.0, demand_total - critical_load),
                "shifted_in_kwh": 0.0,
                "shifted_out_kwh": 0.0,
                "precooled_kwh": 0.0,
                "cooling_credit_kwh": 0.0,
                "pv_used_kwh": float(pv_used),
                "wt_used_kwh": float(wt_used),
                "renewable_used_kwh": float(renewable_used),
                "battery_charge_kwh": battery_charge,
                "battery_discharge_kwh": battery_discharge,
                "biofuel_kwh": biofuel_kwh,
                "grid_import_kwh": grid_import,
                "grid_export_kwh": grid_export,
                "curtailment_kwh": curtailment,
                "unmet_load_kwh": unmet,
                "soc": soc_value,
                "renewable_fraction": renewable_fraction,
                "cost": float(cost),
                "emission": float(emission),
                "peak_load_kw": peak_load_kw,
                "comfort_penalty": float(unmet * 2.0),
                "objective_score": objective,
            }
            for c_col in self.end_use_cols:
                step_result[f"dispatch_end_use_{c_col}_kwh"] = float(row[c_col])
            rows.append(step_result)
            logger.info("optimizer_step ts=%s demand=%.3f re=%.3f grid=%.3f soc=%.3f unmet=%.3f", timestamp, demand_total, renewable_used, grid_import, soc_value, unmet)
        schedule = pd.DataFrame(rows)
        self._soc = float(schedule["soc"].iloc[-1]) if len(schedule) > 0 else self._soc
        kpi = {
            "total_unmet_load_kwh": float(schedule["unmet_load_kwh"].sum()),
            "average_soc": float(schedule["soc"].mean()) if len(schedule) > 0 else self._soc,
            "final_soc": float(schedule["soc"].iloc[-1]) if len(schedule) > 0 else self._soc,
            "renewable_fraction": float(schedule["renewable_used_kwh"].sum() / max(schedule["demand_after_control_kwh"].sum(), 1e-9))
            if len(schedule) > 0
            else 0.0,
            "total_cost": float(schedule["cost"].sum()),
            "total_emission": float(schedule["emission"].sum()),
            "peak_load_kw": float(schedule["peak_load_kw"].max()) if len(schedule) > 0 else 0.0,
        }
        dashboard_payload = self.to_dashboard_payload(schedule=schedule, kpi=kpi)
        logger.info("optimizer_run kpi=%s", kpi)
        return DispatchRunResult(schedule=schedule, kpi=kpi, dashboard_payload=dashboard_payload)

    def _rl_state_index(self, soc: float, net_demand_kwh: float, hour: int) -> int:
        cfg = self.config
        n_soc = max(1, int(cfg.rl_n_soc_bins))
        n_net = max(1, int(cfg.rl_n_net_demand_bins))
        soc_min = float(cfg.battery_soc_min)
        soc_max = float(cfg.battery_soc_max)
        net_max = float(max(1e-9, cfg.rl_net_demand_max_kwh))
        soc_c = float(np.clip(soc, soc_min, soc_max))
        net_c = float(np.clip(net_demand_kwh, -net_max, net_max))
        soc_ratio = (soc_c - soc_min) / max(soc_max - soc_min, 1e-9)
        net_ratio = (net_c + net_max) / max(2.0 * net_max, 1e-9)
        soc_bin = int(min(n_soc - 1, max(0, int(np.floor(soc_ratio * n_soc)))))
        net_bin = int(min(n_net - 1, max(0, int(np.floor(net_ratio * n_net)))))
        hour_bin = int(min(23, max(0, int(hour) % 24)))
        return int((soc_bin * n_net + net_bin) * 24 + hour_bin)

    def _ensure_rl_agent(self) -> TabularQAgent:
        if self._rl_agent is not None:
            return self._rl_agent
        cfg = self.config
        n_states = max(1, int(cfg.rl_n_soc_bins)) * max(1, int(cfg.rl_n_net_demand_bins)) * 24
        self._rl_agent = TabularQAgent(
            n_states=n_states,
            action_levels=tuple(cfg.rl_action_levels),
            use_biofuel_action=bool(cfg.rl_use_biofuel_action),
            random_seed=int(cfg.rl_random_seed),
        )
        return self._rl_agent

    def train_rl_agent(
        self,
        demand_forecast_df: pd.DataFrame,
        supply_forecast_df: pd.DataFrame,
        *,
        episodes: Optional[int] = None,
        battery_soc_initial: Optional[float] = None,
    ) -> Dict[str, Any]:
        demand = self._sanitize_demand(demand_forecast_df)
        supply = self._sanitize_supply(supply_forecast_df, target_len=len(demand))
        cfg = self.config
        agent = self._ensure_rl_agent()
        use_episodes = int(cfg.rl_train_episodes if episodes is None else episodes)
        if use_episodes <= 0:
            return {"trained": False, "reason": "episodes<=0", "n_states": agent.n_states, "n_actions": agent.n_actions}
        eps = float(cfg.rl_epsilon_start)
        eps_min = float(cfg.rl_epsilon_min)
        eps_decay = float(cfg.rl_epsilon_decay)
        alpha = float(cfg.rl_alpha)
        gamma = float(cfg.rl_gamma)
        initial_soc = float(self._soc if battery_soc_initial is None else battery_soc_initial)
        initial_soc = float(np.clip(initial_soc, cfg.battery_soc_min, cfg.battery_soc_max))
        total_rewards: list[float] = []
        for _ in range(use_episodes):
            soc_energy = initial_soc * cfg.battery_capacity_kwh
            ep_reward = 0.0
            for i in range(len(demand)):
                ts = demand["timestamp"].iloc[i] if "timestamp" in demand.columns else pd.NaT
                hour = int(pd.to_datetime(ts).hour) if pd.notna(ts) else int(i % 24)
                demand_total = float(demand[self.end_use_cols].iloc[i].sum())
                pv_potential = float(max(0.0, supply["PV_potential_kWh"].iloc[i]))
                wt_potential = float(max(0.0, supply["WT_potential_kWh"].iloc[i]))
                renewable_potential = pv_potential + wt_potential
                net_demand = demand_total - renewable_potential
                soc_val = float(np.clip(soc_energy / cfg.battery_capacity_kwh, cfg.battery_soc_min, cfg.battery_soc_max))
                s = self._rl_state_index(soc=soc_val, net_demand_kwh=net_demand, hour=hour)
                a = agent.act(s, epsilon=eps)
                action_level, biofuel_on = agent.decode_action(a)
                _, soc_energy_next, reward = self._rl_step(
                    t_idx=i,
                    demand_row=demand.iloc[i],
                    pv_potential=pv_potential,
                    wt_potential=wt_potential,
                    soc_energy=soc_energy,
                    battery_action_level=action_level,
                    biofuel_on=biofuel_on,
                )
                done = bool(i == len(demand) - 1)
                if done:
                    s_next = s
                else:
                    ts_next = demand["timestamp"].iloc[i + 1] if "timestamp" in demand.columns else pd.NaT
                    hour_next = int(pd.to_datetime(ts_next).hour) if pd.notna(ts_next) else int((i + 1) % 24)
                    demand_next = float(demand[self.end_use_cols].iloc[i + 1].sum())
                    pv_next = float(max(0.0, supply["PV_potential_kWh"].iloc[i + 1]))
                    wt_next = float(max(0.0, supply["WT_potential_kWh"].iloc[i + 1]))
                    net_next = demand_next - (pv_next + wt_next)
                    soc_next_val = float(np.clip(soc_energy_next / cfg.battery_capacity_kwh, cfg.battery_soc_min, cfg.battery_soc_max))
                    s_next = self._rl_state_index(soc=soc_next_val, net_demand_kwh=net_next, hour=hour_next)
                agent.update(s=s, a=a, reward=reward, s_next=s_next, done=done, alpha=alpha, gamma=gamma)
                soc_energy = soc_energy_next
                ep_reward += float(reward)
            total_rewards.append(float(ep_reward))
            eps = max(eps_min, eps * eps_decay)
        return {
            "trained": True,
            "episodes": use_episodes,
            "avg_episode_reward": float(np.mean(total_rewards)) if total_rewards else 0.0,
            "final_epsilon": float(eps),
            "n_states": agent.n_states,
            "n_actions": agent.n_actions,
        }

    def _rl_step(
        self,
        *,
        t_idx: int,
        demand_row: pd.Series,
        pv_potential: float,
        wt_potential: float,
        soc_energy: float,
        battery_action_level: float,
        biofuel_on: bool,
    ) -> tuple[Dict[str, Any], float, float]:
        cfg = self.config
        timestamp = demand_row.get("timestamp", pd.NaT)
        demand_total = float(sum(float(demand_row.get(c, 0.0)) for c in self.end_use_cols))
        critical_load, _ = self._split_critical_flexible(demand_row)
        renewable_potential = float(max(0.0, pv_potential) + max(0.0, wt_potential))
        renewable_used = min(renewable_potential, demand_total)
        pv_ratio = (pv_potential / renewable_potential) if renewable_potential > 0 else 0.0
        pv_used = renewable_used * pv_ratio
        wt_used = renewable_used - pv_used
        residual = demand_total - renewable_used
        max_discharge_kwh = cfg.battery_max_discharge_kw * cfg.timestep_hours
        max_charge_kwh = cfg.battery_max_charge_kw * cfg.timestep_hours
        available_discharge_kwh = max(0.0, soc_energy - (cfg.battery_soc_min * cfg.battery_capacity_kwh)) * cfg.battery_discharge_efficiency
        available_charge_kwh = max(0.0, (cfg.battery_soc_max * cfg.battery_capacity_kwh) - soc_energy) / max(cfg.battery_charge_efficiency, 1e-9)
        battery_discharge = 0.0
        battery_charge = 0.0
        action_level = float(battery_action_level)
        if action_level > 0:
            target = min(max_discharge_kwh, action_level * max_discharge_kwh)
            battery_discharge = min(max(0.0, residual), target, available_discharge_kwh)
            if battery_discharge > 0:
                soc_energy -= battery_discharge / max(cfg.battery_discharge_efficiency, 1e-9)
            residual -= battery_discharge
        surplus_after_load = max(0.0, renewable_potential - renewable_used)
        if action_level < 0:
            target = min(max_charge_kwh, abs(action_level) * max_charge_kwh)
            battery_charge = min(surplus_after_load, target, available_charge_kwh)
            if battery_charge > 0:
                soc_energy += battery_charge * cfg.battery_charge_efficiency
            surplus_after_load -= battery_charge
        if bool(cfg.charge_before_export) and surplus_after_load > 0 and available_charge_kwh > 0:
            forced_charge = min(surplus_after_load, max_charge_kwh, available_charge_kwh)
            if forced_charge > battery_charge:
                soc_energy += (forced_charge - battery_charge) * cfg.battery_charge_efficiency
                surplus_after_load -= forced_charge - battery_charge
                battery_charge = forced_charge
        biofuel_kwh = 0.0
        if residual > 0 and bool(biofuel_on):
            biofuel_kwh = min(residual, cfg.biofuel_capacity_kw * cfg.timestep_hours)
            residual -= biofuel_kwh
        grid_import = 0.0
        if residual > 0:
            grid_import = min(residual, cfg.grid_import_limit_kw * cfg.timestep_hours)
            residual -= grid_import
        unmet = max(0.0, residual)
        grid_export = min(surplus_after_load, cfg.grid_export_limit_kw * cfg.timestep_hours)
        if not bool(cfg.allow_grid_export):
            grid_export = 0.0
            curtailment = float(max(0.0, surplus_after_load))
        else:
            curtailment = max(0.0, surplus_after_load - grid_export)
        soc_value = float(np.clip(soc_energy / cfg.battery_capacity_kwh, cfg.battery_soc_min, cfg.battery_soc_max))
        soc_energy = soc_value * cfg.battery_capacity_kwh
        renewable_fraction = float(renewable_used / demand_total) if demand_total > 0 else 1.0
        peak_load_kw = float(demand_total / max(cfg.timestep_hours, 1e-9))
        comfort_penalty = float(unmet * 2.0)
        cost = (
            grid_import * cfg.grid_cost_per_kwh
            + biofuel_kwh * cfg.biofuel_cost_per_kwh
            + (battery_charge + battery_discharge) * cfg.battery_cycle_cost_per_kwh
            + unmet * cfg.unmet_cost_per_kwh
        )
        emission = (grid_import * cfg.grid_emission_kg_per_kwh) + (biofuel_kwh * cfg.biofuel_emission_kg_per_kwh)
        reward = -(
            float(cfg.rl_w_cost) * float(cost)
            + float(cfg.rl_w_emission) * float(emission)
            + float(cfg.rl_w_unmet) * float(unmet)
        )
        objective = self._compute_objective(
            cost=float(cost),
            emission=float(emission),
            peak_load_kw=float(peak_load_kw),
            renewable_fraction=float(renewable_fraction),
            comfort_penalty=float(comfort_penalty),
        )
        step_result = {
            "timestamp": timestamp,
            "strategy": "rl_q",
            "demand_total_kwh": float(demand_total),
            "demand_after_control_kwh": float(demand_total),
            "demand_critical_kwh": float(critical_load),
            "demand_flexible_kwh": float(max(0.0, demand_total - critical_load)),
            "shifted_in_kwh": 0.0,
            "shifted_out_kwh": 0.0,
            "precooled_kwh": 0.0,
            "cooling_credit_kwh": 0.0,
            "pv_used_kwh": float(pv_used),
            "wt_used_kwh": float(wt_used),
            "renewable_used_kwh": float(renewable_used),
            "battery_charge_kwh": float(battery_charge),
            "battery_discharge_kwh": float(battery_discharge),
            "biofuel_kwh": float(biofuel_kwh),
            "grid_import_kwh": float(grid_import),
            "grid_export_kwh": float(grid_export),
            "curtailment_kwh": float(curtailment),
            "unmet_load_kwh": float(unmet),
            "soc": float(soc_value),
            "renewable_fraction": float(renewable_fraction),
            "cost": float(cost),
            "emission": float(emission),
            "peak_load_kw": float(peak_load_kw),
            "comfort_penalty": float(comfort_penalty),
            "objective_score": float(objective),
            "reward": float(reward),
            "rl_action_level": float(action_level),
            "rl_biofuel_on": bool(biofuel_on),
        }
        for c_col in self.end_use_cols:
            step_result[f"dispatch_end_use_{c_col}_kwh"] = float(max(0.0, float(demand_row.get(c_col, 0.0))))
        return step_result, soc_energy, float(reward)

    def _optimize_dispatch_rl(
        self,
        demand_forecast_df: pd.DataFrame,
        supply_forecast_df: pd.DataFrame,
        battery_soc_initial: Optional[float] = None,
    ) -> DispatchRunResult:
        demand = self._sanitize_demand(demand_forecast_df)
        supply = self._sanitize_supply(supply_forecast_df, target_len=len(demand))
        cfg = self.config
        if battery_soc_initial is not None:
            self._soc = float(np.clip(battery_soc_initial, cfg.battery_soc_min, cfg.battery_soc_max))
        if self._rl_agent is None and (cfg.rl_enabled or int(cfg.rl_train_episodes) > 0):
            _ = self.train_rl_agent(demand, supply, episodes=int(cfg.rl_train_episodes), battery_soc_initial=self._soc)
        agent = self._ensure_rl_agent()
        soc_energy = float(self._soc) * cfg.battery_capacity_kwh
        rows: list[Dict[str, Any]] = []
        for i in range(len(demand)):
            ts = demand["timestamp"].iloc[i] if "timestamp" in demand.columns else pd.NaT
            hour = int(pd.to_datetime(ts).hour) if pd.notna(ts) else int(i % 24)
            demand_total = float(demand[self.end_use_cols].iloc[i].sum())
            pv_potential = float(max(0.0, supply["PV_potential_kWh"].iloc[i]))
            wt_potential = float(max(0.0, supply["WT_potential_kWh"].iloc[i]))
            renewable_potential = pv_potential + wt_potential
            net_demand = demand_total - renewable_potential
            soc_val = float(np.clip(soc_energy / cfg.battery_capacity_kwh, cfg.battery_soc_min, cfg.battery_soc_max))
            s = self._rl_state_index(soc=soc_val, net_demand_kwh=net_demand, hour=hour)
            a = agent.act(s, epsilon=0.0)
            action_level, biofuel_on = agent.decode_action(a)
            step_result, soc_energy, _ = self._rl_step(
                t_idx=i,
                demand_row=demand.iloc[i],
                pv_potential=pv_potential,
                wt_potential=wt_potential,
                soc_energy=soc_energy,
                battery_action_level=action_level,
                biofuel_on=biofuel_on,
            )
            rows.append(step_result)
        schedule = pd.DataFrame(rows)
        self._soc = float(schedule["soc"].iloc[-1]) if len(schedule) > 0 else self._soc
        kpi = {
            "total_unmet_load_kwh": float(schedule["unmet_load_kwh"].sum()) if len(schedule) > 0 else 0.0,
            "average_soc": float(schedule["soc"].mean()) if len(schedule) > 0 else self._soc,
            "final_soc": float(schedule["soc"].iloc[-1]) if len(schedule) > 0 else self._soc,
            "renewable_fraction": float(schedule["renewable_used_kwh"].sum() / max(schedule["demand_after_control_kwh"].sum(), 1e-9))
            if len(schedule) > 0
            else 0.0,
            "total_cost": float(schedule["cost"].sum()) if len(schedule) > 0 else 0.0,
            "total_emission": float(schedule["emission"].sum()) if len(schedule) > 0 else 0.0,
            "peak_load_kw": float(schedule["peak_load_kw"].max()) if len(schedule) > 0 else 0.0,
        }
        dashboard_payload = self.to_dashboard_payload(schedule=schedule, kpi=kpi)
        return DispatchRunResult(schedule=schedule, kpi=kpi, dashboard_payload=dashboard_payload)

    def _optimize_dispatch_policy(
        self,
        demand_forecast_df: pd.DataFrame,
        supply_forecast_df: pd.DataFrame,
        battery_soc_initial: Optional[float] = None,
    ) -> DispatchRunResult:
        demand = self._sanitize_demand(demand_forecast_df)
        supply = self._sanitize_supply(supply_forecast_df, target_len=len(demand))
        cfg = self.config
        if battery_soc_initial is not None:
            self._soc = float(np.clip(battery_soc_initial, cfg.battery_soc_min, cfg.battery_soc_max))
        soc_energy = float(self._soc) * float(cfg.battery_capacity_kwh)
        rows: list[Dict[str, Any]] = []
        schedule: pd.DataFrame | None = None

        for i in range(len(demand)):
            ts = demand["timestamp"].iloc[i] if "timestamp" in demand.columns else pd.NaT
            hour = int(pd.to_datetime(ts).hour) if pd.notna(ts) else int(i % 24)
            demand_total = float(demand[self.end_use_cols].iloc[i].sum())
            pv_potential = float(max(0.0, supply["PV_potential_kWh"].iloc[i]))
            wt_potential = float(max(0.0, supply["WT_potential_kWh"].iloc[i]))
            renewable_potential = pv_potential + wt_potential
            net_demand = demand_total - renewable_potential
            soc_val = float(np.clip(soc_energy / max(float(cfg.battery_capacity_kwh), 1e-9), cfg.battery_soc_min, cfg.battery_soc_max))

            context = {
                "timestamp": pd.to_datetime(ts).astimezone(None).isoformat() if pd.notna(ts) else None,
                "hour": int(hour),
                "soc": float(soc_val),
                "demand_total_kwh": float(demand_total),
                "renewable_potential_kwh": float(renewable_potential),
                "net_demand_kwh": float(net_demand),
                "grid_cost_per_kwh": float(cfg.grid_cost_per_kwh),
                "grid_emission_kg_per_kwh": float(cfg.grid_emission_kg_per_kwh),
            }

            proposed_action, projected_action, projection_meta, meta = self.policy_propose(
                context,
                demand_row=demand.iloc[i],
                pv_potential=pv_potential,
                wt_potential=wt_potential,
                soc_energy=soc_energy,
            )
            policy_snapshot = {
                "context": dict(context),
                "proposed_action": dict(proposed_action),
                "projected_action": dict(projected_action),
                "projection_meta": dict(projection_meta),
                "meta": dict(meta),
                "fallback_used": False,
                "fallback_reason": None,
            }

            if bool(projection_meta.get("fallback_required")):
                policy_snapshot["fallback_used"] = True
                policy_snapshot["fallback_reason"] = str(projection_meta.get("reason") or "fallback_required")
                self._last_policy_snapshot = dict(policy_snapshot)
                remaining_demand = demand.iloc[i:].reset_index(drop=True)
                remaining_supply = supply.iloc[i:].reset_index(drop=True)
                soc_init = float(np.clip(soc_val, cfg.battery_soc_min, cfg.battery_soc_max))
                milp_res = self._optimize_dispatch_milp(
                    demand_forecast_df=remaining_demand,
                    supply_forecast_df=remaining_supply,
                    battery_soc_initial=soc_init,
                )
                if rows:
                    schedule = pd.concat([pd.DataFrame(rows), milp_res.schedule], ignore_index=True)
                else:
                    schedule = milp_res.schedule.copy()
                break

            step_result, soc_energy_next, reward = self._rl_step(
                t_idx=i,
                demand_row=demand.iloc[i],
                pv_potential=pv_potential,
                wt_potential=wt_potential,
                soc_energy=soc_energy,
                battery_action_level=float(projected_action.get("battery_action_level", 0.0)),
                biofuel_on=bool(projected_action.get("biofuel_on", False)),
            )
            step_result["strategy"] = "drl_policy"
            step_result["policy_action_idx"] = int(meta.get("action_idx", -1))
            step_result["policy_proposed_action_level"] = float(proposed_action.get("battery_action_level", 0.0))
            step_result["policy_projected_action_level"] = float(projected_action.get("battery_action_level", 0.0))
            step_result["policy_projected_biofuel_on"] = bool(projected_action.get("biofuel_on", False))
            step_result["policy_projection_applied"] = bool(projection_meta.get("projection_applied"))
            penalty = float(cfg.policy_projection_penalty) if bool(projection_meta.get("projection_applied")) else 0.0
            reward_adj = float(reward) - float(penalty)
            step_result["policy_reward_adjusted"] = float(reward_adj)

            if self._policy_proposer is not None:
                try:
                    self._policy_proposer.update(int(meta.get("action_idx", -1)), float(reward_adj))
                except Exception:
                    pass

            soc_energy = float(soc_energy_next)
            rows.append(step_result)
            self._last_policy_snapshot = dict(policy_snapshot)

        if schedule is None:
            schedule = pd.DataFrame(rows)
        self._soc = float(schedule["soc"].iloc[-1]) if len(schedule) > 0 and "soc" in schedule.columns else self._soc
        kpi = {
            "total_unmet_load_kwh": float(schedule["unmet_load_kwh"].sum()) if len(schedule) > 0 and "unmet_load_kwh" in schedule.columns else 0.0,
            "average_soc": float(schedule["soc"].mean()) if len(schedule) > 0 and "soc" in schedule.columns else self._soc,
            "final_soc": float(schedule["soc"].iloc[-1]) if len(schedule) > 0 and "soc" in schedule.columns else self._soc,
            "renewable_fraction": float(schedule["renewable_used_kwh"].sum() / max(schedule["demand_after_control_kwh"].sum(), 1e-9))
            if len(schedule) > 0 and "renewable_used_kwh" in schedule.columns and "demand_after_control_kwh" in schedule.columns
            else 0.0,
            "total_cost": float(schedule["cost"].sum()) if len(schedule) > 0 and "cost" in schedule.columns else 0.0,
            "total_emission": float(schedule["emission"].sum()) if len(schedule) > 0 and "emission" in schedule.columns else 0.0,
            "peak_load_kw": float(schedule["peak_load_kw"].max()) if len(schedule) > 0 and "peak_load_kw" in schedule.columns else 0.0,
        }
        dashboard_payload = self.to_dashboard_payload(schedule=schedule, kpi=kpi)
        return DispatchRunResult(schedule=schedule, kpi=kpi, dashboard_payload=dashboard_payload)

    def rolling_update(
        self,
        demand_update_df: pd.DataFrame,
        supply_update_df: pd.DataFrame,
    ) -> DispatchRunResult:
        """Melakukan rolling re-optimization saat forecast baru dari stream masuk."""
        with self._run_lock:
            try:
                safe_demand = self._sanitize_demand(demand_update_df)
                safe_supply = self._sanitize_supply(supply_update_df, target_len=len(safe_demand))
                if not safe_demand.empty:
                    safe_demand = safe_demand.reindex(columns=self._stream_demand_history.columns)
                    non_na_cols = [c for c in self._stream_demand_history.columns]
                    safe_demand = safe_demand.dropna(how="all", subset=non_na_cols)
                    if not safe_demand.empty:
                        na_only_cols = [c for c in self._stream_demand_history.columns if self._stream_demand_history[c].isna().all()]
                        if na_only_cols:
                            self._stream_demand_history = self._stream_demand_history.astype({c: "object" for c in na_only_cols}, errors="ignore")
                            safe_demand = safe_demand.astype({c: "object" for c in na_only_cols}, errors="ignore")
                        self._stream_demand_history = pd.concat([self._stream_demand_history, safe_demand], ignore_index=True)
                if not safe_supply.empty:
                    safe_supply = safe_supply.reindex(columns=self._stream_supply_history.columns)
                    non_na_cols_s = [c for c in self._stream_supply_history.columns]
                    safe_supply = safe_supply.dropna(how="all", subset=non_na_cols_s)
                    if not safe_supply.empty:
                        na_only_cols_s = [c for c in self._stream_supply_history.columns if self._stream_supply_history[c].isna().all()]
                        if na_only_cols_s:
                            self._stream_supply_history = self._stream_supply_history.astype({c: "object" for c in na_only_cols_s}, errors="ignore")
                            safe_supply = safe_supply.astype({c: "object" for c in na_only_cols_s}, errors="ignore")
                        self._stream_supply_history = pd.concat([self._stream_supply_history, safe_supply], ignore_index=True)
                if len(self._stream_demand_history) > self.config.planning_horizon:
                    self._stream_demand_history = self._stream_demand_history.tail(self.config.planning_horizon).reset_index(drop=True)
                    self._stream_supply_history = self._stream_supply_history.tail(self.config.planning_horizon).reset_index(drop=True)

                context = self._tuner_context_from_latest()
                prev_cfg: dict[str, Any] | None = None
                if not bool(self.config.policy_enabled) and bool(self.config.tuner_enabled) and context is not None:
                    suggested, effective, meta = self.tuner_suggest(context)
                    self._last_tuner_context = dict(context)
                    self._last_tuner_suggested_params = dict(suggested)
                    self._last_tuner_effective_params = dict(effective)
                    self._last_tuner_meta = dict(meta)
                    prev_cfg = self._apply_tuned_config(effective)
                else:
                    self._last_tuner_context = dict(context or {})
                    self._last_tuner_suggested_params = None
                    self._last_tuner_effective_params = None
                    self._last_tuner_meta = None

                try:
                    result = self.optimize_dispatch(
                        demand_forecast_df=self._stream_demand_history,
                        supply_forecast_df=self._stream_supply_history,
                    )
                    if (not bool(self.config.policy_enabled)) and bool(self.config.tuner_enabled) and self._tuner is not None and self._last_tuner_meta is not None:
                        profile_idx = self._last_tuner_meta.get("profile")
                        if profile_idx is not None:
                            reward = -(
                                float(result.kpi.get("total_cost", 0.0))
                                + float(result.kpi.get("total_emission", 0.0))
                                + 4.0 * float(result.kpi.get("total_unmet_load_kwh", 0.0))
                            )
                            self._tuner.update(int(profile_idx), float(reward))
                    return result
                finally:
                    if prev_cfg is not None:
                        self._restore_tuned_config(prev_cfg)
            except Exception as e:
                logger.exception("rolling_update_failed err=%s", e)
                fallback_demand = self._stream_demand_history if len(self._stream_demand_history) > 0 else self._coerce_fallback_demand_input(demand_update_df)
                fallback = self._fallback_schedule(fallback_demand)
                return DispatchRunResult(
                    schedule=fallback,
                    kpi={
                        "total_unmet_load_kwh": float(fallback["unmet_load_kwh"].sum()),
                        "average_soc": float(fallback["soc"].mean()) if len(fallback) > 0 else self._soc,
                        "final_soc": float(fallback["soc"].iloc[-1]) if len(fallback) > 0 else self._soc,
                        "renewable_fraction": 0.0,
                        "total_cost": float(fallback["cost"].sum()),
                        "total_emission": float(fallback["emission"].sum()),
                        "peak_load_kw": float(fallback["peak_load_kw"].max()) if len(fallback) > 0 else 0.0,
                    },
                    dashboard_payload=self.to_dashboard_payload(
                        schedule=fallback,
                        kpi={"status": "fallback"},
                    ),
                )

    def _coerce_fallback_demand_input(self, demand_df: pd.DataFrame) -> pd.DataFrame:
        """Menyusun dataframe demand minimal untuk fallback saat input tidak valid."""
        if demand_df is None or len(demand_df) == 0:
            return pd.DataFrame({"timestamp": [pd.NaT], **{c: 0.0 for c in self.end_use_cols}})
        out = demand_df.copy()
        if "timestamp" not in out.columns:
            out["timestamp"] = pd.NaT
        out["timestamp"] = pd.to_datetime(out["timestamp"], errors="coerce")
        for c in self.end_use_cols:
            if c not in out.columns:
                out[c] = 0.0
            out[c] = pd.to_numeric(out[c], errors="coerce").fillna(0.0).clip(lower=0.0)
        return out[["timestamp", *self.end_use_cols]].reset_index(drop=True)

    def _fallback_schedule(self, demand_df: pd.DataFrame) -> pd.DataFrame:
        """Menyusun fallback schedule berbasis grid ketika input/solver gagal."""
        rows: list[Dict[str, Any]] = []
        cfg = self.config
        for _, row in demand_df.iterrows():
            total = float(sum(float(row.get(c, 0.0)) for c in self.end_use_cols))
            grid_cap = cfg.grid_import_limit_kw * cfg.timestep_hours
            grid_import = min(total, grid_cap)
            unmet = max(0.0, total - grid_import)
            cost = grid_import * cfg.grid_cost_per_kwh + unmet * cfg.unmet_cost_per_kwh
            emission = grid_import * cfg.grid_emission_kg_per_kwh
            rows.append(
                {
                    "timestamp": row.get("timestamp", pd.NaT),
                    "strategy": "grid_fallback",
                    "demand_total_kwh": total,
                    "demand_after_control_kwh": total,
                    "demand_critical_kwh": total,
                    "demand_flexible_kwh": 0.0,
                    "shifted_in_kwh": 0.0,
                    "shifted_out_kwh": 0.0,
                    "precooled_kwh": 0.0,
                    "cooling_credit_kwh": 0.0,
                    "pv_used_kwh": 0.0,
                    "wt_used_kwh": 0.0,
                    "renewable_used_kwh": 0.0,
                    "battery_charge_kwh": 0.0,
                    "battery_discharge_kwh": 0.0,
                    "biofuel_kwh": 0.0,
                    "grid_import_kwh": grid_import,
                    "grid_export_kwh": 0.0,
                    "curtailment_kwh": 0.0,
                    "unmet_load_kwh": unmet,
                    "soc": self._soc,
                    "renewable_fraction": 0.0,
                    "cost": cost,
                    "emission": emission,
                    "peak_load_kw": total / max(cfg.timestep_hours, 1e-9),
                    "comfort_penalty": unmet * 2.0,
                    "objective_score": cost + emission,
                }
            )
        return pd.DataFrame(rows)

    def to_dashboard_payload(self, schedule: pd.DataFrame, kpi: Dict[str, Any]) -> Dict[str, Any]:
        """Mengubah output optimizer ke payload siap pakai untuk dashboard monitoring."""
        effective_optimizer_config = self._effective_optimizer_config()
        if schedule is None or len(schedule) == 0:
            return {"kpi": kpi, "series": {}, "records": [], "schema_version": "optimizer_dispatch_v1", "effective_optimizer_config": effective_optimizer_config}
        series_cols = [
            "demand_after_control_kwh",
            "renewable_used_kwh",
            "battery_charge_kwh",
            "battery_discharge_kwh",
            "biofuel_kwh",
            "grid_import_kwh",
            "grid_export_kwh",
            "unmet_load_kwh",
            "soc",
            "cost",
            "emission",
        ]
        series = {col: schedule[col].astype(float).tolist() for col in series_cols if col in schedule.columns}
        return {
            "kpi": kpi,
            "series": series,
            "records": schedule.to_dict(orient="records"),
            "schema_version": "optimizer_dispatch_v1",
            "effective_optimizer_config": effective_optimizer_config,
        }

    def _effective_optimizer_config(self) -> Dict[str, Any]:
        cfg = asdict(self.config)
        keys = [
            "timestep_hours",
            "planning_horizon",
            "battery_capacity_kwh",
            "battery_soc_initial",
            "battery_soc_min",
            "battery_soc_max",
            "battery_max_charge_kw",
            "battery_max_discharge_kw",
            "battery_charge_efficiency",
            "battery_discharge_efficiency",
            "biofuel_capacity_kw",
            "grid_import_limit_kw",
            "grid_export_limit_kw",
            "allow_grid_export",
            "charge_before_export",
            "grid_cost_per_kwh",
            "biofuel_cost_per_kwh",
            "battery_cycle_cost_per_kwh",
            "unmet_cost_per_kwh",
            "grid_emission_kg_per_kwh",
            "biofuel_emission_kg_per_kwh",
            "objective_weight_cost",
            "objective_weight_emission",
            "objective_weight_peak",
            "objective_weight_self_consumption",
            "objective_weight_comfort",
            "rl_enabled",
            "rl_random_seed",
            "rl_train_episodes",
            "rl_alpha",
            "rl_gamma",
            "rl_epsilon_start",
            "rl_epsilon_min",
            "rl_epsilon_decay",
            "rl_w_cost",
            "rl_w_emission",
            "rl_w_unmet",
            "rl_use_biofuel_action",
            "tuner_enabled",
            "tuner_mode",
            "tuner_random_seed",
            "tuner_epsilon",
            "tuner_weight_clip_max",
            "tuner_weight_sum_target",
            "policy_enabled",
            "policy_mode",
            "policy_random_seed",
            "policy_epsilon",
            "policy_projection_penalty",
            "policy_use_biofuel_action",
        ]
        out = {k: cfg.get(k) for k in keys if k in cfg}
        out["optimizer_backend"] = str(self.optimizer_backend)
        out["end_use_cols"] = list(self.end_use_cols)
        out["critical_loads"] = list(self.critical_loads)
        out["flexible_loads"] = list(self.flexible_loads)
        snapshot = self.get_last_tuner_snapshot()
        if snapshot is not None:
            out["tuner_snapshot"] = snapshot
        policy_snapshot = self.get_last_policy_snapshot()
        if policy_snapshot is not None:
            out["policy_snapshot"] = policy_snapshot
        return out


def run_optimizer_demo(
    periods: int = 24,
    seed: int = 17,
) -> DispatchRunResult:
    """Menjalankan demo 24 jam optimizer untuk validasi cepat integrasi pipeline."""
    demand_df, supply_df = simulate_optimizer_forecasts(periods=periods, seed=seed)
    optimizer = AdaptiveDispatchOptimizer(
        end_use_cols=["HVAC", "Lighting", "Pump"],
        critical_loads=["Lighting", "Pump"],
        flexible_loads=["HVAC"],
    )
    result = optimizer.optimize_dispatch(demand_df, supply_df)
    logger.info("optimizer_demo completed total_cost=%.3f renewable_fraction=%.3f", result.kpi["total_cost"], result.kpi["renewable_fraction"])
    return result
