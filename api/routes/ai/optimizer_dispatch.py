from __future__ import annotations

from datetime import datetime, timezone, timedelta
from dataclasses import asdict
from typing import Any
import uuid

from fastapi import FastAPI, HTTPException, BackgroundTasks, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ConfigDict

from api.rate_limit import limiter
from utils.contract_meta import CONTRACT_HASH, CONTRACT_VERSION


class OptimizerConfigPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    timestep_hours: float | None = None
    planning_horizon: int | None = None

    battery_capacity_kwh: float | None = None
    battery_soc_initial: float | None = None
    battery_soc_min: float | None = None
    battery_soc_max: float | None = None
    battery_max_charge_kw: float | None = None
    battery_max_discharge_kw: float | None = None
    battery_charge_efficiency: float | None = None
    battery_discharge_efficiency: float | None = None

    biofuel_capacity_kw: float | None = None
    grid_import_limit_kw: float | None = None
    grid_export_limit_kw: float | None = None

    charge_before_export: bool = True
    allow_grid_export: bool = True

    grid_cost_per_kwh: float | None = None
    biofuel_cost_per_kwh: float | None = None
    battery_cycle_cost_per_kwh: float | None = None
    unmet_cost_per_kwh: float | None = None
    grid_emission_kg_per_kwh: float | None = None
    biofuel_emission_kg_per_kwh: float | None = None

    objective_weight_cost: float | None = None
    objective_weight_emission: float | None = None
    objective_weight_peak: float | None = None
    objective_weight_self_consumption: float | None = None
    objective_weight_comfort: float | None = None

    rl_enabled: bool | None = None
    rl_random_seed: int | None = None
    rl_train_episodes: int | None = None
    rl_alpha: float | None = None
    rl_gamma: float | None = None
    rl_epsilon_start: float | None = None
    rl_epsilon_min: float | None = None
    rl_epsilon_decay: float | None = None
    rl_n_soc_bins: int | None = None
    rl_n_net_demand_bins: int | None = None
    rl_net_demand_max_kwh: float | None = None
    rl_w_cost: float | None = None
    rl_w_emission: float | None = None
    rl_w_unmet: float | None = None
    rl_action_levels: list[float] | None = None
    rl_use_biofuel_action: bool | None = None

    tuner_enabled: bool | None = None
    tuner_mode: str | None = None
    tuner_random_seed: int | None = None
    tuner_epsilon: float | None = None
    tuner_weight_clip_max: float | None = None
    tuner_weight_sum_target: float | None = None

    policy_enabled: bool | None = None
    policy_mode: str | None = None
    policy_random_seed: int | None = None
    policy_epsilon: float | None = None
    policy_projection_penalty: float | None = None
    policy_use_biofuel_action: bool | None = None


def _optimizer_config_dict(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, dict):
        raw = dict(value)
        return {k: v for k, v in raw.items() if v is not None}
    if isinstance(value, BaseModel):
        raw = dict(value.model_dump())
        return {k: v for k, v in raw.items() if v is not None}
    try:
        raw = dict(value)
        return {k: v for k, v in raw.items() if v is not None}
    except Exception:
        return {}



class OptimizerDispatchPayload(BaseModel):
    stream_id: str = Field(default="default")
    demand_row: dict[str, Any]
    supply_row: dict[str, Any]
    optimizer_backend: str = "hybrid"
    end_use_cols: list[str] = Field(default_factory=lambda: ["HVAC", "Lighting", "Pump"])
    critical_loads: list[str] | None = None
    flexible_loads: list[str] | None = None
    optimizer_config: OptimizerConfigPayload = Field(default_factory=OptimizerConfigPayload)
    bootstrap_demand_rows: list[dict[str, Any]] | None = None
    bootstrap_supply_rows: list[dict[str, Any]] | None = None


class OptimizerDispatchBatchPayload(BaseModel):
    stream_id: str = Field(default="default")
    demand_rows: list[dict[str, Any]]
    supply_rows: list[dict[str, Any]]
    optimizer_backend: str = "hybrid"
    end_use_cols: list[str] = Field(default_factory=lambda: ["HVAC", "Lighting", "Pump"])
    critical_loads: list[str] | None = None
    flexible_loads: list[str] | None = None
    optimizer_config: OptimizerConfigPayload = Field(default_factory=OptimizerConfigPayload)
    bootstrap_demand_rows: list[dict[str, Any]] | None = None
    bootstrap_supply_rows: list[dict[str, Any]] | None = None


class OptimizerResetPayload(BaseModel):
    stream_id: str = Field(default="default")


class OptimizerTunerSuggestPayload(BaseModel):
    stream_id: str = Field(default="default")
    optimizer_backend: str = "hybrid"
    end_use_cols: list[str] = Field(default_factory=lambda: ["HVAC", "Lighting", "Pump"])
    critical_loads: list[str] | None = None
    flexible_loads: list[str] | None = None
    optimizer_config: OptimizerConfigPayload = Field(default_factory=OptimizerConfigPayload)

    soc: float = Field(..., ge=0.0, le=1.0)
    demand_total_kwh: float = Field(..., ge=0.0)
    renewable_potential_kwh: float = Field(..., ge=0.0)
    timestamp: str | None = None
    hour: int | None = Field(default=None, ge=0, le=23)
    grid_cost_per_kwh: float | None = None
    grid_emission_kg_per_kwh: float | None = None


class OptimizerPolicyProposePayload(BaseModel):
    stream_id: str = Field(default="default")
    optimizer_backend: str = "hybrid"
    end_use_cols: list[str] = Field(default_factory=lambda: ["HVAC", "Lighting", "Pump"])
    critical_loads: list[str] | None = None
    flexible_loads: list[str] | None = None
    optimizer_config: OptimizerConfigPayload = Field(default_factory=OptimizerConfigPayload)

    soc: float = Field(..., ge=0.0, le=1.0)
    demand_total_kwh: float = Field(..., ge=0.0)
    renewable_potential_kwh: float = Field(..., ge=0.0)
    timestamp: str | None = None
    hour: int | None = Field(default=None, ge=0, le=23)
    grid_cost_per_kwh: float | None = None
    grid_emission_kg_per_kwh: float | None = None


try:
    OptimizerConfigPayload.model_rebuild()
    OptimizerDispatchPayload.model_rebuild()
    OptimizerDispatchBatchPayload.model_rebuild()
    OptimizerResetPayload.model_rebuild()
    OptimizerTunerSuggestPayload.model_rebuild()
    OptimizerPolicyProposePayload.model_rebuild()
except Exception:
    pass


def normalize_optimizer_backend(value: str) -> str:
    backend = str(value).strip().lower()
    if backend not in {"hybrid", "milp", "rl"}:
        raise HTTPException(status_code=400, detail="optimizer_backend must be 'hybrid', 'milp', or 'rl'")
    return backend


def register_optimizer_dispatch_routes(
    app: FastAPI,
    *,
    optimizer_registry: Any,
    dashboard_service: Any,
    optimizer_job_lock: Any,
    optimizer_jobs: dict[str, dict[str, Any]],
    optimizer_job_ttl_seconds: int,
    optimizer_job_max_items: int,
) -> None:

    def now_iso_utc() -> str:
        return datetime.now(timezone.utc).isoformat()

    def parse_iso_dt(value: str | None) -> datetime:
        if value is None:
            return datetime.now(timezone.utc)
        text = str(value).strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(text)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except Exception:
            return datetime.now(timezone.utc)

    def normalize_event_ts(value: Any) -> str | None:
        if value is None:
            return None
        if isinstance(value, datetime):
            dt = value
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).isoformat()
        if isinstance(value, (int, float)):
            try:
                dt = datetime.fromtimestamp(float(value), tz=timezone.utc)
                return dt.isoformat()
            except Exception:
                return None
        text = str(value).strip()
        if text == "":
            return None
        dt = parse_iso_dt(text)
        return dt.astimezone(timezone.utc).isoformat()

    def extract_dispatch_timestamp(dispatch_row: dict[str, Any] | None) -> str | None:
        if not isinstance(dispatch_row, dict):
            return None
        for key in ("timestamp", "ts", "time", "datetime"):
            if key not in dispatch_row:
                continue
            ts = normalize_event_ts(dispatch_row.get(key))
            if ts is not None:
                return ts
        return None
    
    def normalize_row_case_insensitive(row: Any, desired_keys: list[str], *, section: str) -> list[dict[str, Any]]:
        if not isinstance(row, dict) or not desired_keys:
            return []
        lower_to_keys: dict[str, list[str]] = {}
        for k in row.keys():
            lk = str(k).strip().lower()
            if lk == "":
                continue
            lower_to_keys.setdefault(lk, []).append(str(k))
        ambiguous = {lk for lk, ks in lower_to_keys.items() if len(ks) > 1}
        if ambiguous:
            return []
        changes: list[dict[str, Any]] = []
        for desired in desired_keys:
            if desired in row:
                continue
            lk = str(desired).strip().lower()
            if lk == "":
                continue
            ks = lower_to_keys.get(lk)
            if not ks or len(ks) != 1:
                continue
            src = ks[0]
            if src in row:
                row[desired] = row[src]
                changes.append({"section": section, "from": src, "to": desired})
        return changes

    def normalize_payload_case_insensitive_single(payload: OptimizerDispatchPayload) -> list[dict[str, Any]]:
        changes: list[dict[str, Any]] = []
        changes.extend(
            normalize_row_case_insensitive(payload.demand_row, list(payload.end_use_cols or []), section="demand_row")
        )
        changes.extend(
            normalize_row_case_insensitive(
                payload.supply_row, ["PV_potential_kWh", "WT_potential_kWh"], section="supply_row"
            )
        )
        if isinstance(payload.bootstrap_demand_rows, list):
            for row in payload.bootstrap_demand_rows:
                changes.extend(
                    normalize_row_case_insensitive(row, list(payload.end_use_cols or []), section="bootstrap_demand_rows")
                )
        if isinstance(payload.bootstrap_supply_rows, list):
            for row in payload.bootstrap_supply_rows:
                changes.extend(
                    normalize_row_case_insensitive(
                        row, ["PV_potential_kWh", "WT_potential_kWh"], section="bootstrap_supply_rows"
                    )
                )
        uniq: dict[tuple[str, str, str], dict[str, Any]] = {}
        for c in changes:
            key = (str(c.get("section")), str(c.get("from")), str(c.get("to")))
            uniq[key] = c
        return list(uniq.values())

    def normalize_payload_case_insensitive_batch(payload: OptimizerDispatchBatchPayload) -> list[dict[str, Any]]:
        changes: list[dict[str, Any]] = []
        if isinstance(payload.demand_rows, list):
            for row in payload.demand_rows:
                changes.extend(
                    normalize_row_case_insensitive(row, list(payload.end_use_cols or []), section="demand_rows")
                )
        if isinstance(payload.supply_rows, list):
            for row in payload.supply_rows:
                changes.extend(
                    normalize_row_case_insensitive(
                        row, ["PV_potential_kWh", "WT_potential_kWh"], section="supply_rows"
                    )
                )
        if isinstance(payload.bootstrap_demand_rows, list):
            for row in payload.bootstrap_demand_rows:
                changes.extend(
                    normalize_row_case_insensitive(row, list(payload.end_use_cols or []), section="bootstrap_demand_rows")
                )
        if isinstance(payload.bootstrap_supply_rows, list):
            for row in payload.bootstrap_supply_rows:
                changes.extend(
                    normalize_row_case_insensitive(
                        row, ["PV_potential_kWh", "WT_potential_kWh"], section="bootstrap_supply_rows"
                    )
                )
        uniq: dict[tuple[str, str, str], dict[str, Any]] = {}
        for c in changes:
            key = (str(c.get("section")), str(c.get("from")), str(c.get("to")))
            uniq[key] = c
        return list(uniq.values())

    def _payload_normalization_warning(changes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not changes:
            return []
        changes_sorted = sorted(changes, key=lambda x: (str(x.get("section")), str(x.get("from")), str(x.get("to"))))
        return [
            {
                "code": "PAYLOAD_CASE_NORMALIZED",
                "message": "Beberapa key payload dinormalisasi (case-insensitive) agar sesuai dengan skema backend.",
                "changes": changes_sorted,
            }
        ]

    def cleanup_optimizer_jobs() -> int:
        now_dt = datetime.now(timezone.utc)
        removed = 0
        ttl_s = int(optimizer_job_ttl_seconds)
        with optimizer_job_lock:
            if ttl_s <= 0:
                terminal = {"success", "error", "canceled"}
                to_remove = [jid for jid, job in optimizer_jobs.items() if str(job.get("status")) in terminal]
                for jid in to_remove:
                    del optimizer_jobs[jid]
                return len(to_remove)
            terminal = {"success", "error", "canceled"}
            to_remove: list[str] = []
            for jid, job in optimizer_jobs.items():
                if str(job.get("status")) not in terminal:
                    continue
                ref_ts = parse_iso_dt(job.get("completed_at") or job.get("updated_at") or job.get("requested_at"))
                age_sec = (now_dt - ref_ts).total_seconds()
                if age_sec >= float(max(0, ttl_s)):
                    to_remove.append(jid)
            for jid in to_remove:
                del optimizer_jobs[jid]
            removed += len(to_remove)
            if len(optimizer_jobs) > int(max(1, optimizer_job_max_items)):
                items = sorted(
                    optimizer_jobs.items(),
                    key=lambda kv: parse_iso_dt(kv[1].get("updated_at") or kv[1].get("requested_at")).timestamp(),
                    reverse=True,
                )
                keep_ids = {jid for jid, _ in items[: int(max(1, optimizer_job_max_items))]}
                overflow = [jid for jid in list(optimizer_jobs.keys()) if jid not in keep_ids]
                for jid in overflow:
                    del optimizer_jobs[jid]
                removed += len(overflow)
        return removed

    def get_job_snapshot(job_id: str) -> dict[str, Any] | None:
        with optimizer_job_lock:
            job = optimizer_jobs.get(job_id)
            if job is None:
                return None
            return dict(job)

    def create_job_snapshot(*, job_id: str, stream_id: str, optimizer_backend: str, mode: str, endpoint_key: str) -> None:
        ts = now_iso_utc()
        with optimizer_job_lock:
            optimizer_jobs[job_id] = {
                "job_id": job_id,
                "status": "queued",
                "reason_code": "JOB_QUEUED",
                "requested_at": ts,
                "updated_at": ts,
                "started_at": None,
                "completed_at": None,
                "stream_id": stream_id,
                "optimizer_backend": optimizer_backend,
                "mode": mode,
                "endpoint_key": endpoint_key,
                "warnings": [],
                "error": None,
                "last_dashboard_timestamp": None,
            }

    def update_job(job_id: str, **fields: Any) -> None:
        with optimizer_job_lock:
            if job_id not in optimizer_jobs:
                return
            optimizer_jobs[job_id].update(fields)
            optimizer_jobs[job_id]["updated_at"] = now_iso_utc()

    def _effective_optimizer_config(optimizer: Any) -> dict[str, Any]:
        cfg = getattr(optimizer, "config", None)
        if cfg is None:
            return {
                "optimizer_backend": str(getattr(optimizer, "optimizer_backend", "")).strip().lower(),
                "end_use_cols": list(getattr(optimizer, "end_use_cols", []) or []),
                "critical_loads": list(getattr(optimizer, "critical_loads", []) or []),
                "flexible_loads": list(getattr(optimizer, "flexible_loads", []) or []),
            }
        try:
            cfg_dict = asdict(cfg)
        except Exception:
            cfg_dict = dict(getattr(cfg, "__dict__", {}) or {})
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
            "rl_n_soc_bins",
            "rl_n_net_demand_bins",
            "rl_net_demand_max_kwh",
            "rl_w_cost",
            "rl_w_emission",
            "rl_w_unmet",
            "rl_action_levels",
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
        out = {k: cfg_dict.get(k) for k in keys if k in cfg_dict}
        out["optimizer_backend"] = str(getattr(optimizer, "optimizer_backend", "")).strip().lower()
        out["end_use_cols"] = list(getattr(optimizer, "end_use_cols", []) or [])
        out["critical_loads"] = list(getattr(optimizer, "critical_loads", []) or [])
        out["flexible_loads"] = list(getattr(optimizer, "flexible_loads", []) or [])
        try:
            policy_snapshot = optimizer.get_last_policy_snapshot()
        except Exception:
            policy_snapshot = None
        if policy_snapshot is not None:
            out["policy_snapshot"] = policy_snapshot
        try:
            tuner_snapshot = optimizer.get_last_tuner_snapshot()
        except Exception:
            tuner_snapshot = None
        if tuner_snapshot is not None:
            out["tuner_snapshot"] = tuner_snapshot
        return out

    def _config_warnings(input_cfg: dict[str, Any], effective_cfg: dict[str, Any]) -> list[dict[str, Any]]:
        warnings: list[dict[str, Any]] = []

        def _f(v: Any) -> float | None:
            try:
                return float(v)
            except Exception:
                return None

        def _i(v: Any) -> int | None:
            try:
                return int(v)
            except Exception:
                return None

        in_min = _f(input_cfg.get("battery_soc_min"))
        in_max = _f(input_cfg.get("battery_soc_max"))
        in_init = _f(input_cfg.get("battery_soc_initial"))
        eff_min = _f(effective_cfg.get("battery_soc_min"))
        eff_max = _f(effective_cfg.get("battery_soc_max"))
        eff_init = _f(effective_cfg.get("battery_soc_initial"))
        changed_fields: list[str] = []
        changes: list[dict[str, Any]] = []
        if in_min is not None and eff_min is not None and abs(in_min - eff_min) > 1e-12:
            changed_fields.append("optimizer_config.battery_soc_min")
            changes.append(
                {
                    "field": "optimizer_config.battery_soc_min",
                    "before": float(in_min),
                    "after": float(eff_min),
                    "rule": "clamp_to_backend_policy_0.2_0.8",
                }
            )
        if in_max is not None and eff_max is not None and abs(in_max - eff_max) > 1e-12:
            changed_fields.append("optimizer_config.battery_soc_max")
            changes.append(
                {
                    "field": "optimizer_config.battery_soc_max",
                    "before": float(in_max),
                    "after": float(eff_max),
                    "rule": "clamp_to_backend_policy_0.2_0.8",
                }
            )
        if in_init is not None and eff_init is not None and abs(in_init - eff_init) > 1e-12:
            changed_fields.append("optimizer_config.battery_soc_initial")
            changes.append(
                {
                    "field": "optimizer_config.battery_soc_initial",
                    "before": float(in_init),
                    "after": float(eff_init),
                    "rule": "clamp_to_effective_soc_min_max",
                }
            )
        if changed_fields:
            warnings.append(
                {
                    "code": "CONFIG_CLAMPED",
                    "message": "Beberapa parameter SOC di-clamp untuk menjaga kesehatan baterai (kebijakan backend).",
                    "fields": changed_fields,
                    "changes": changes,
                }
            )

        negative_limit_fields = [
            ("battery_max_charge_kw", "optimizer_config.battery_max_charge_kw"),
            ("battery_max_discharge_kw", "optimizer_config.battery_max_discharge_kw"),
            ("biofuel_capacity_kw", "optimizer_config.biofuel_capacity_kw"),
            ("grid_import_limit_kw", "optimizer_config.grid_import_limit_kw"),
            ("grid_export_limit_kw", "optimizer_config.grid_export_limit_kw"),
            ("max_precool_kw", "optimizer_config.max_precool_kw"),
        ]
        neg_fields: list[str] = []
        for in_key, path in negative_limit_fields:
            if in_key not in input_cfg:
                continue
            v = _f(input_cfg.get(in_key))
            if v is None:
                continue
            if v < 0:
                neg_fields.append(path)
        if neg_fields:
            warnings.append(
                {
                    "code": "CONFIG_NEGATIVE_CLAMPED_TO_ZERO",
                    "message": "Nilai limit negatif di-clamp ke 0 untuk safety.",
                    "fields": neg_fields,
                }
            )
        return warnings
    
    def _run_optimizer_task(job_id: str, payload: OptimizerDispatchPayload, backend: str):
        try:
            update_job(job_id, status="running", reason_code="JOB_RUNNING", started_at=now_iso_utc())
            optimizer = optimizer_registry.get_or_create(
                stream_id=payload.stream_id,
                optimizer_backend=backend,
                end_use_cols=payload.end_use_cols,
                critical_loads=payload.critical_loads,
                flexible_loads=payload.flexible_loads,
                optimizer_config=_optimizer_config_dict(payload.optimizer_config),
            )
            import pandas as pd
            if payload.bootstrap_demand_rows and payload.bootstrap_supply_rows and len(optimizer._stream_demand_history) == 0:
                boot_demand = pd.DataFrame(payload.bootstrap_demand_rows)
                boot_supply = pd.DataFrame(payload.bootstrap_supply_rows)
                boot_result = optimizer.rolling_update(boot_demand, boot_supply)
                boot_rows = boot_result.schedule.to_dict(orient="records") if len(boot_result.schedule) > 0 else []
                if boot_rows:
                    dashboard_service.update_dispatch(stream_id=payload.stream_id, dispatch_rows=boot_rows, kpi=None)
            demand_df = pd.DataFrame([payload.demand_row])
            supply_df = pd.DataFrame([payload.supply_row])
            result = optimizer.rolling_update(demand_df, supply_df)
            latest_dispatch = result.schedule.tail(1).to_dict(orient="records")[0] if len(result.schedule) > 0 else None
            
            dashboard_service.update_dispatch(
                stream_id=payload.stream_id,
                dispatch_rows=[latest_dispatch] if latest_dispatch is not None else [],
                kpi=result.kpi,
            )
            dispatch_ts = extract_dispatch_timestamp(latest_dispatch)
            tuner_snapshot = None
            try:
                tuner_snapshot = optimizer.get_last_tuner_snapshot()
            except Exception:
                tuner_snapshot = None
            policy_snapshot = None
            try:
                policy_snapshot = optimizer.get_last_policy_snapshot()
            except Exception:
                policy_snapshot = None
            update_job(
                job_id,
                status="success",
                reason_code="JOB_SUCCESS",
                completed_at=now_iso_utc(),
                last_dashboard_timestamp=dispatch_ts or now_iso_utc(),
                tuner_snapshot=tuner_snapshot,
                policy_snapshot=policy_snapshot,
                error=None,
            )
        except Exception as e:
            update_job(
                job_id,
                status="error",
                reason_code="JOB_FAILED",
                completed_at=now_iso_utc(),
                error={"error_code": "optimizer_dispatch_failed", "message": str(e)},
            )
            import logging
            logging.getLogger(__name__).exception("Background task optimizer failed job_id=%s error=%s", job_id, e)

    def _run_optimizer_batch_task(job_id: str, payload: OptimizerDispatchBatchPayload, backend: str):
        try:
            update_job(job_id, status="running", reason_code="JOB_RUNNING", started_at=now_iso_utc())
            optimizer = optimizer_registry.get_or_create(
                stream_id=payload.stream_id,
                optimizer_backend=backend,
                end_use_cols=payload.end_use_cols,
                critical_loads=payload.critical_loads,
                flexible_loads=payload.flexible_loads,
                optimizer_config=_optimizer_config_dict(payload.optimizer_config),
            )
            import pandas as pd
            if payload.bootstrap_demand_rows and payload.bootstrap_supply_rows and len(optimizer._stream_demand_history) == 0:
                boot_demand = pd.DataFrame(payload.bootstrap_demand_rows)
                boot_supply = pd.DataFrame(payload.bootstrap_supply_rows)
                boot_result = optimizer.rolling_update(boot_demand, boot_supply)
                boot_rows = boot_result.schedule.to_dict(orient="records") if len(boot_result.schedule) > 0 else []
                if boot_rows:
                    dashboard_service.update_dispatch(stream_id=payload.stream_id, dispatch_rows=boot_rows, kpi=None)
            demand_df = pd.DataFrame(payload.demand_rows)
            supply_df = pd.DataFrame(payload.supply_rows)
            result = optimizer.rolling_update(demand_df, supply_df)
            batch_size = len(demand_df)
            dispatch_batch = result.schedule.tail(batch_size).to_dict(orient="records")
            
            dashboard_service.update_dispatch(
                stream_id=payload.stream_id,
                dispatch_rows=dispatch_batch,
                kpi=result.kpi,
            )
            last_row = dispatch_batch[-1] if dispatch_batch else None
            dispatch_ts = extract_dispatch_timestamp(last_row)
            tuner_snapshot = None
            try:
                tuner_snapshot = optimizer.get_last_tuner_snapshot()
            except Exception:
                tuner_snapshot = None
            policy_snapshot = None
            try:
                policy_snapshot = optimizer.get_last_policy_snapshot()
            except Exception:
                policy_snapshot = None
            update_job(
                job_id,
                status="success",
                reason_code="JOB_SUCCESS",
                completed_at=now_iso_utc(),
                last_dashboard_timestamp=dispatch_ts or now_iso_utc(),
                tuner_snapshot=tuner_snapshot,
                policy_snapshot=policy_snapshot,
                error=None,
            )
        except Exception as e:
            update_job(
                job_id,
                status="error",
                reason_code="JOB_FAILED",
                completed_at=now_iso_utc(),
                error={"error_code": "optimizer_dispatch_batch_failed", "message": str(e)},
            )
            import logging
            logging.getLogger(__name__).exception("Background batch task optimizer failed job_id=%s error=%s", job_id, e)

    @app.post("/api/optimizer/tuner/suggest")
    @limiter.limit("60/minute")
    def optimizer_tuner_suggest(payload: OptimizerTunerSuggestPayload, request: Request):
        backend = normalize_optimizer_backend(payload.optimizer_backend)
        cfg_in = _optimizer_config_dict(payload.optimizer_config)
        cfg_in["tuner_enabled"] = True
        try:
            optimizer = optimizer_registry.get_or_create(
                stream_id=payload.stream_id,
                optimizer_backend=backend,
                end_use_cols=payload.end_use_cols,
                critical_loads=payload.critical_loads,
                flexible_loads=payload.flexible_loads,
                optimizer_config=cfg_in,
            )
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"invalid optimizer configuration: {e}")

        ts = parse_iso_dt(payload.timestamp) if payload.timestamp else datetime.now(timezone.utc)
        hour = int(payload.hour) if payload.hour is not None else int(ts.hour)
        grid_cost = payload.grid_cost_per_kwh if payload.grid_cost_per_kwh is not None else float(getattr(optimizer.config, "grid_cost_per_kwh", 0.16))
        grid_emission = (
            payload.grid_emission_kg_per_kwh
            if payload.grid_emission_kg_per_kwh is not None
            else float(getattr(optimizer.config, "grid_emission_kg_per_kwh", 0.82))
        )
        context = {
            "timestamp": ts.astimezone(timezone.utc).isoformat(),
            "hour": int(hour),
            "soc": float(payload.soc),
            "demand_total_kwh": float(payload.demand_total_kwh),
            "renewable_potential_kwh": float(payload.renewable_potential_kwh),
            "net_demand_kwh": float(payload.demand_total_kwh - payload.renewable_potential_kwh),
            "grid_cost_per_kwh": float(grid_cost),
            "grid_emission_kg_per_kwh": float(grid_emission),
        }
        suggested, effective, meta = optimizer.tuner_suggest(context)
        return {
            "contract_manifest_id": "optimizer_tuner_suggest_contract",
            "contract_manifest_version": CONTRACT_VERSION,
            "contract_manifest_hash": CONTRACT_HASH,
            "ok": True,
            "suggested_params": suggested,
            "effective_params": effective,
            "meta": meta,
        }

    @app.post("/api/optimizer/policy/propose")
    @limiter.limit("60/minute")
    def optimizer_policy_propose(payload: OptimizerPolicyProposePayload, request: Request):
        backend = normalize_optimizer_backend(payload.optimizer_backend)
        cfg_in = _optimizer_config_dict(payload.optimizer_config)
        cfg_in["policy_enabled"] = True
        try:
            optimizer = optimizer_registry.get_or_create(
                stream_id=payload.stream_id,
                optimizer_backend=backend,
                end_use_cols=payload.end_use_cols,
                critical_loads=payload.critical_loads,
                flexible_loads=payload.flexible_loads,
                optimizer_config=cfg_in,
            )
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"invalid optimizer configuration: {e}")

        import pandas as pd

        ts = parse_iso_dt(payload.timestamp) if payload.timestamp else datetime.now(timezone.utc)
        hour = int(payload.hour) if payload.hour is not None else int(ts.hour)
        grid_cost = payload.grid_cost_per_kwh if payload.grid_cost_per_kwh is not None else float(getattr(optimizer.config, "grid_cost_per_kwh", 0.16))
        grid_emission = (
            payload.grid_emission_kg_per_kwh
            if payload.grid_emission_kg_per_kwh is not None
            else float(getattr(optimizer.config, "grid_emission_kg_per_kwh", 0.82))
        )
        context = {
            "timestamp": ts.astimezone(timezone.utc).isoformat(),
            "hour": int(hour),
            "soc": float(payload.soc),
            "demand_total_kwh": float(payload.demand_total_kwh),
            "renewable_potential_kwh": float(payload.renewable_potential_kwh),
            "net_demand_kwh": float(payload.demand_total_kwh - payload.renewable_potential_kwh),
            "grid_cost_per_kwh": float(grid_cost),
            "grid_emission_kg_per_kwh": float(grid_emission),
        }

        end_use_cols = list(payload.end_use_cols or [])
        d_row: dict[str, Any] = {"timestamp": context["timestamp"]}
        if end_use_cols:
            d_row[end_use_cols[0]] = float(payload.demand_total_kwh)
            for c in end_use_cols[1:]:
                d_row[c] = 0.0
        demand_row = pd.Series(d_row)
        soc_energy = float(payload.soc) * float(getattr(optimizer.config, "battery_capacity_kwh", 80.0))
        proposed_action, projected_action, projection_meta, meta = optimizer.policy_propose(
            context,
            demand_row=demand_row,
            pv_potential=float(payload.renewable_potential_kwh),
            wt_potential=0.0,
            soc_energy=soc_energy,
        )
        return {
            "contract_manifest_id": "optimizer_policy_propose_contract",
            "contract_manifest_version": CONTRACT_VERSION,
            "contract_manifest_hash": CONTRACT_HASH,
            "ok": True,
            "proposed_action": proposed_action,
            "projected_action": projected_action,
            "projection_meta": projection_meta,
            "meta": meta,
        }

    @app.get("/ai/optimizer/jobs/{job_id}")
    @limiter.limit("60/minute")
    def optimizer_job_status(job_id: str, request: Request):
        cleanup_optimizer_jobs()
        snapshot = get_job_snapshot(job_id)
        if snapshot is None:
            return JSONResponse(
                status_code=404,
                content={
                    "contract_manifest_id": "optimizer_job_status_contract",
                    "contract_manifest_version": CONTRACT_VERSION,
                    "contract_manifest_hash": CONTRACT_HASH,
                    "status": "error",
                    "error_code": "job_not_found_or_expired",
                    "job_id": str(job_id),
                },
            )
        return {
            "contract_manifest_id": "optimizer_job_status_contract",
            "contract_manifest_version": CONTRACT_VERSION,
            "contract_manifest_hash": CONTRACT_HASH,
            "job": snapshot,
        }

    @app.post("/ai/optimizer/dispatch", status_code=202)
    @limiter.limit("30/minute")
    def optimizer_dispatch(payload: OptimizerDispatchPayload, background_tasks: BackgroundTasks, request: Request):
        if not payload.end_use_cols:
            raise HTTPException(status_code=400, detail="end_use_cols cannot be empty")
        backend = normalize_optimizer_backend(payload.optimizer_backend)
        payload_changes = normalize_payload_case_insensitive_single(payload)
        cfg_in = _optimizer_config_dict(payload.optimizer_config)
        try:
            optimizer = optimizer_registry.get_or_create(
                stream_id=payload.stream_id,
                optimizer_backend=backend,
                end_use_cols=payload.end_use_cols,
                critical_loads=payload.critical_loads,
                flexible_loads=payload.flexible_loads,
                optimizer_config=cfg_in,
            )
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"invalid optimizer configuration: {e}")
            
        cleanup_optimizer_jobs()
        job_id = str(uuid.uuid4())
        create_job_snapshot(
            job_id=job_id,
            stream_id=payload.stream_id,
            optimizer_backend=backend,
            mode="single",
            endpoint_key="POST /ai/optimizer/dispatch",
        )
        background_tasks.add_task(_run_optimizer_task, job_id, payload, backend)
        effective_cfg = _effective_optimizer_config(optimizer)
        warnings = _config_warnings(cfg_in, effective_cfg)
        warnings.extend(_payload_normalization_warning(payload_changes))
        
        return {
            "contract_manifest_id": "optimizer_dispatch_contract",
            "contract_manifest_version": CONTRACT_VERSION,
            "contract_manifest_hash": CONTRACT_HASH,
            "stream_id": payload.stream_id,
            "optimizer_backend": backend,
            "job_id": job_id,
            "status": "processing",
            "submitted_at": datetime.now(timezone.utc).isoformat(),
            "effective_optimizer_config": effective_cfg,
            "warnings": warnings,
        }

    @app.post("/ai/optimizer/dispatch/batch", status_code=202)
    @limiter.limit("10/minute")
    def optimizer_dispatch_batch(payload: OptimizerDispatchBatchPayload, background_tasks: BackgroundTasks, request: Request):
        if not payload.end_use_cols:
            raise HTTPException(status_code=400, detail="end_use_cols cannot be empty")
        backend = normalize_optimizer_backend(payload.optimizer_backend)
        payload_changes = normalize_payload_case_insensitive_batch(payload)
        cfg_in = _optimizer_config_dict(payload.optimizer_config)
        if payload.demand_rows is None or payload.supply_rows is None:
            raise HTTPException(status_code=400, detail="demand_rows and supply_rows are required")
        if len(payload.demand_rows) < 1:
            raise HTTPException(status_code=400, detail="demand_rows must contain at least 1 row")
        if len(payload.demand_rows) != len(payload.supply_rows):
            raise HTTPException(status_code=400, detail="demand_rows and supply_rows must have the same length")
        try:
            optimizer = optimizer_registry.get_or_create(
                stream_id=payload.stream_id,
                optimizer_backend=backend,
                end_use_cols=payload.end_use_cols,
                critical_loads=payload.critical_loads,
                flexible_loads=payload.flexible_loads,
                optimizer_config=cfg_in,
            )
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"invalid optimizer configuration: {e}")
            
        cleanup_optimizer_jobs()
        job_id = str(uuid.uuid4())
        create_job_snapshot(
            job_id=job_id,
            stream_id=payload.stream_id,
            optimizer_backend=backend,
            mode="batch",
            endpoint_key="POST /ai/optimizer/dispatch/batch",
        )
        background_tasks.add_task(_run_optimizer_batch_task, job_id, payload, backend)
        effective_cfg = _effective_optimizer_config(optimizer)
        warnings = _config_warnings(cfg_in, effective_cfg)
        warnings.extend(_payload_normalization_warning(payload_changes))
        
        return {
            "contract_manifest_id": "optimizer_dispatch_batch_contract",
            "contract_manifest_version": CONTRACT_VERSION,
            "contract_manifest_hash": CONTRACT_HASH,
            "stream_id": payload.stream_id,
            "optimizer_backend": backend,
            "job_id": job_id,
            "status": "processing",
            "submitted_at": datetime.now(timezone.utc).isoformat(),
            "effective_optimizer_config": effective_cfg,
            "warnings": warnings,
        }

    @app.post("/ai/optimizer/dispatch/reset")
    @limiter.limit("30/minute")
    def optimizer_dispatch_reset(payload: OptimizerResetPayload, request: Request):
        existed = optimizer_registry.reset(payload.stream_id)
        return {
            "contract_manifest_id": "optimizer_dispatch_reset_contract",
            "contract_manifest_version": CONTRACT_VERSION,
            "contract_manifest_hash": CONTRACT_HASH,
            "stream_id": payload.stream_id,
            "reset": True,
            "stream_existed": existed,
        }
