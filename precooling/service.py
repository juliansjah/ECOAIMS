from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from precooling.contracts import PrecoolingEngineInput, PrecoolingResult, ScenarioType
from precooling.config_service import get_precooling_config_service
from precooling.fallback import fallback_candidate, should_fallback
from precooling.forecast_context import apply_ai_forecast
from precooling.objective import score_kpi
from precooling.optimizer import preview_selector, run_precooling_modes
from precooling.simulator import simulate_candidate
from precooling.validator import ValidationIssue, is_valid, validate_input
from precooling.psychrometrics import dew_point_c


class PrecoolingEngineService:
    def __init__(self, output_dir: str = "output/precooling") -> None:
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)
        self._state_file = self._output_dir / "state.json"
        self._audit_file = self._output_dir / "audit.json"
        self._last_result: dict[str, PrecoolingResult] = {}
        self._last_payload: dict[str, dict[str, Any]] = {}
        self._last_insight: dict[str, dict[str, Any]] = {}
        self._audit: list[dict[str, Any]] = []
        self._forced_fallback_zones: set[str] = set()
        self._load_state()

    def _load_state(self) -> None:
        if self._state_file.exists():
            try:
                state = json.loads(self._state_file.read_text(encoding="utf-8"))
                zones = state.get("forced_fallback_zones") or []
                self._forced_fallback_zones = {str(z) for z in zones if str(z).strip() != ""}
            except Exception:
                self._forced_fallback_zones = set()
        if self._audit_file.exists():
            try:
                self._audit = json.loads(self._audit_file.read_text(encoding="utf-8"))
            except Exception:
                self._audit = []

    def _save_state(self) -> None:
        payload = {
            "forced_fallback_zones": sorted(self._forced_fallback_zones),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        self._state_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _append_audit(self, item: dict[str, Any]) -> None:
        self._audit.append(item)
        self._audit_file.write_text(json.dumps(self._audit, indent=2), encoding="utf-8")

    def run(self, payload: PrecoolingEngineInput) -> PrecoolingResult:
        cfg = get_precooling_config_service().get_active(payload.zone_id)
        if not cfg.general.enable_precooling:
            baseline = run_precooling_modes(payload, issues=[{"code": "precooling_disabled", "message": "precooling disabled by settings", "severity": "warning"}], fallback_used=True)
            baseline.status = "baseline"
            baseline.explainability.fallback_used = True
            self._last_result[payload.zone_id] = baseline
            self._last_payload[payload.zone_id] = payload.model_dump(mode="json")
            self._last_insight[payload.zone_id] = self._build_insight(payload, baseline)
            self._append_audit(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "action": "run",
                    "zone_id": payload.zone_id,
                    "status": baseline.status,
                    "fallback": True,
                }
            )
            return baseline

        payload = get_precooling_config_service().apply_to_payload(payload)
        # Item 3.2: jam sesudah issue_time memakai ramalan AI; titik terukur tidak pernah ditimpa.
        payload, ai_info = apply_ai_forecast(payload)
        issues = validate_input(payload)
        issues_dict = [i.to_dict() for i in issues]

        forced_fallback = payload.zone_id in self._forced_fallback_zones
        use_fallback = should_fallback(issues, payload.scenario)
        if use_fallback or forced_fallback:
            result = run_precooling_modes(payload, issues=issues_dict, fallback_used=True)
            if forced_fallback and "rule_based" in result.comparison:
                rb = result.comparison["rule_based"]
                result.schedule = rb.schedule
                result.status = "fallback"
                result.explainability.fallback_used = True
                if "forced fallback active" not in result.explainability.warnings:
                    result.explainability.warnings.append("forced fallback active")
        else:
            result = run_precooling_modes(payload, issues=issues_dict, fallback_used=False)

        if ai_info.get("reason") != "no_ai_forecast":
            result.audit_trail.append({"timestamp": datetime.now(timezone.utc).isoformat(),
                                       "action": "apply_ai_forecast", **ai_info})
            if ai_info.get("applied"):
                result.explainability.reason.append(
                    f"ramalan AI dipakai untuk {ai_info['n_forecast_temp_used']} jam sesudah "
                    f"{ai_info['issue_time']} (data terukur tidak ditimpa)")

        self._last_result[payload.zone_id] = result
        self._last_payload[payload.zone_id] = payload.model_dump(mode="json")
        self._last_insight[payload.zone_id] = self._build_insight(payload, result)
        self._append_audit(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "action": "run",
                "zone_id": payload.zone_id,
                "status": result.status,
                "fallback": result.explainability.fallback_used,
                "ai_forecast_applied": bool(ai_info.get("applied")),
            }
        )
        return result

    def selector_preview(self, payload: PrecoolingEngineInput, *, return_candidates: bool = False) -> dict[str, Any]:
        cfg = get_precooling_config_service().get_active(payload.zone_id)
        if not cfg.general.enable_precooling:
            return {
                "ok": False,
                "zone_id": payload.zone_id,
                "reason": "precooling_disabled_by_settings",
                "details": {"enable_precooling": False},
            }

        payload = get_precooling_config_service().apply_to_payload(payload)
        payload, ai_info = apply_ai_forecast(payload)  # item 3.2
        issues = validate_input(payload)
        issues_dict = [i.to_dict() for i in issues]

        forced_fallback = payload.zone_id in self._forced_fallback_zones
        use_fallback = should_fallback(issues, payload.scenario)

        base = preview_selector(payload, return_candidates=return_candidates)
        base["ai_forecast"] = ai_info
        base["issues"] = issues_dict
        base["forced_fallback"] = bool(forced_fallback)
        base["fallback_recommended"] = bool(use_fallback)
        return base

    def _build_insight(self, payload: PrecoolingEngineInput, result: PrecoolingResult) -> dict[str, Any]:
        try:
            weights = payload.weights
            objective = {
                "cost": float(weights.cost),
                "co2": float(weights.co2),
                "comfort": float(weights.comfort),
                "battery_health": float(weights.battery_health),
                "peak": float(weights.peak),
                "exergy": float(weights.exergy),
            }
        except Exception:
            objective = {"cost": 0.35, "co2": 0.25, "comfort": 0.25, "battery_health": 0.15, "peak": 0.0, "exergy": 0.0}

        try:
            cc = result.constraint_check
            constraints = [
                {"constraint": "temperature", "status": cc.temperature, "note": ""},
                {"constraint": "humidity", "status": cc.humidity, "note": ""},
                {"constraint": "hvac_capacity", "status": cc.hvac_capacity, "note": ""},
                {"constraint": "battery_soc", "status": cc.battery_soc, "note": ""},
            ]
            for n in (cc.notes or []):
                constraints.append({"constraint": "note", "status": "info", "note": str(n)})
            feasible = all(r.get("status") == "pass" for r in constraints[:4])
        except Exception:
            constraints = []
            feasible = True

        candidates: list[dict[str, Any]] = []
        try:
            comparison = result.comparison or {}
            items = [("baseline", "Baseline"), ("rule_based", "Rule-Based"), ("optimized", "LAEOPF")]
            rows: list[dict[str, Any]] = []
            for key, label in items:
                block = comparison.get(key)
                if block is None:
                    continue
                schedule = block.schedule
                kpi = block.kpi
                try:
                    score = score_kpi(kpi, payload.weights)
                    score_total = float(score.total)
                    risk = float(max(0.0, 100.0 - float(kpi.comfort_compliance_pct)))
                except Exception:
                    score_total = 0.0
                    risk = 0.0

                def _range(vals: list[float]) -> str:
                    if not vals:
                        return "-"
                    return f"{min(vals):g}-{max(vals):g}"

                t_vals = [float(p.temp_setpoint_c) for p in (schedule.temperature_schedule or []) if p.temp_setpoint_c is not None]
                rh_vals = [float(p.rh_setpoint_pct) for p in (schedule.rh_schedule or []) if p.rh_setpoint_pct is not None]
                rows.append(
                    {
                        "candidate_id": key,
                        "start_time": schedule.start_time.isoformat() if schedule.start_time else "",
                        "duration": int(schedule.duration_min),
                        "target_t": _range(t_vals),
                        "target_rh": _range(rh_vals),
                        "score": score_total,
                        "feasible": bool(feasible),
                        "risk": risk,
                        "rank": 0,
                        "_label": label,
                    }
                )
            rows.sort(key=lambda r: float(r.get("score") or 0.0), reverse=True)
            for i, r in enumerate(rows, start=1):
                r["rank"] = i
                candidates.append({k: v for k, v in r.items() if not k.startswith("_")})
        except Exception:
            candidates = []

        selected_candidate_id = str(result.status or "optimized")
        return {
            "objective": objective,
            "constraints": constraints,
            "candidates": candidates,
            "selected_candidate_id": selected_candidate_id,
        }

    def get_status(self, zone_id: str = "floor1_a") -> dict[str, Any]:
        last = self._last_result.get(zone_id)
        forced_fallback = zone_id in self._forced_fallback_zones
        cfg = get_precooling_config_service().get_active(zone_id)
        return {
            "active": bool(last),
            "mode": ("fallback" if forced_fallback else (last.status if last else "idle")),
            "zone_id": zone_id,
            "last_update": (last.audit_trail[0]["timestamp"] if last and last.audit_trail else None),
            "data_health": "idle" if not last else ("ok" if not last.explainability.fallback_used and not forced_fallback else "idle"),
            "fallback_active": (True if forced_fallback else (bool(last.explainability.fallback_used) if last else False)),
            "forced_fallback": forced_fallback,
            "settings": {
                "enabled": bool(cfg.general.enable_precooling),
                "laeopf_mode": bool(cfg.general.enable_laeopf_mode),
                "default_operation_mode": cfg.general.default_operation_mode,
                "default_scenario": cfg.general.default_scenario,
                "updated_at": (cfg.updated_at.isoformat() if cfg.updated_at else None),
            },
        }


    def get_status_v2(self, zone_id: str = "floor1_a") -> dict[str, Any]:
        base = self.get_status(zone_id=zone_id)
        last = self._last_result.get(zone_id)
        payload = self._last_payload.get(zone_id) or {}
        comfort_risk_pct: float | None = None
        constraint_status: str | None = None
        thermal_state: dict[str, Any] = {"status": "no_data"}
        latent_state: dict[str, Any] = {"status": "no_data"}
        exergy: dict[str, Any] = {"status": "no_data"}
        if last is not None:
            try:
                comfort_risk_pct = float(max(0.0, 100.0 - float(last.kpi.comfort_compliance_pct)))
            except Exception:
                comfort_risk_pct = None
            try:
                cc = last.constraint_check
                constraint_status = "pass" if (cc.temperature == "pass" and cc.humidity == "pass" and cc.hvac_capacity == "pass" and cc.battery_soc == "pass") else "fail"
            except Exception:
                constraint_status = None
            try:
                block = last.comparison.get("optimized") or last.comparison.get("rule_based") or last.comparison.get("baseline")
                series = block.series if block is not None else {}
                temps = series.get("zone_temp_c") or []
                rhs = series.get("zone_rh_pct") or []
                latent_kw = series.get("latent_kw") or []
                if isinstance(temps, list) and temps:
                    current_t = float(temps[0])
                    thermal_state = {
                        "current_t": current_t,
                        "thermal_mass_t": float(current_t),
                        "predicted_rebound": float(temps[-1] - temps[0]) if len(temps) > 1 else 0.0,
                        "delta_t": float(0.0),
                    }
                if isinstance(rhs, list) and rhs:
                    rh_actual = float(rhs[0])
                    rh_target = None
                    try:
                        rh_target = float(payload.get("comfort_rh_max_pct")) if payload.get("comfort_rh_max_pct") is not None else None
                    except Exception:
                        rh_target = None
                    if rh_target is None:
                        rh_target = float(60.0)
                    dp = None
                    try:
                        dp = dew_point_c(float(temps[0]) if temps else 24.0, rh_actual)
                    except Exception:
                        dp = None
                    latent_state = {
                        "rh_actual": rh_actual,
                        "rh_target": float(rh_target),
                        "dew_point": float(dp) if dp is not None else 0.0,
                        "latent_load": float(sum(latent_kw) / max(1, len(latent_kw))) if isinstance(latent_kw, list) and latent_kw else 0.0,
                        "sensible_load": 0.0,
                        "shr": float(last.kpi.shr_avg) if last else 0.75,
                    }
                eff = float(last.kpi.exergy_efficiency) if last else 0.0
                exergy = {"input": 1.0, "output": eff, "loss": max(0.0, 1.0 - eff), "efficiency": eff}
            except Exception:
                thermal_state = {"status": "no_data"}
                latent_state = {"status": "no_data"}
                exergy = {"status": "no_data"}
        return {
            **base,
            "comfort_risk_pct": comfort_risk_pct,
            "constraint_status": (constraint_status or ("pass" if last is not None else None)),
            "battery_throughput_kwh": None,
            "battery_discharge_kwh": None,
            "battery_charge_kwh": None,
            "exergy_efficiency_avg": None,
            "thermal_state": thermal_state,
            "latent_state": latent_state,
            "exergy": exergy,
            "optimization_insight": self._last_insight.get(zone_id) or {},
        }


    def get_zones(self) -> dict[str, Any]:
        zones: list[dict[str, str]] = []
        for floor in range(1, 4):
            zones.extend(
                [
                    {"zone_id": f"floor{floor}_a", "label": f"Lantai {floor} - Zone A"},
                    {"zone_id": f"floor{floor}_b", "label": f"Lantai {floor} - Zone B"},
                    {"zone_id": f"floor{floor}_c", "label": f"Lantai {floor} - Zone C"},
                ]
            )
        return {"zones": zones, "count": len(zones)}

    def get_schedule(self, zone_id: str = "floor1_a") -> dict[str, Any]:
        last = self._last_result.get(zone_id)
        if not last:
            return {"zone_id": zone_id, "schedule": None}

        forced_fallback = zone_id in self._forced_fallback_zones
        if forced_fallback and "rule_based" in last.comparison:
            schedule_data = last.comparison["rule_based"].schedule.model_dump()
            if schedule_data is None:
                return {"zone_id": zone_id, "schedule": None}
            return {"zone_id": zone_id, "schedule": schedule_data}
        schedule_data = last.schedule.model_dump() if last.schedule else None
        if schedule_data is None:
            return {"zone_id": zone_id, "schedule": None}
        # Ensure schedule is always an object (not list/array) per contract spec
        if isinstance(schedule_data, dict):
            return {"zone_id": zone_id, "schedule": schedule_data}
        return {"zone_id": zone_id, "schedule": schedule_data}

    def get_scenarios(self, zone_id: str = "floor1_a") -> dict[str, Any]:
        last = self._last_result.get(zone_id)
        if not last:
            return {"zone_id": zone_id, "comparison": {}}
        scenarios: list[dict[str, Any]] = []
        for key, label in [("baseline", "Baseline"), ("rule_based", "Rule-Based Precooling"), ("optimized", "LAEOPF Optimized")]:
            block = last.comparison.get(key)
            if block is None:
                continue
            kpi = block.kpi
            scenarios.append(
                {
                    "name": label,
                    "peak_kw": float(kpi.peak_reduction_kw),
                    "cost_rp": float(kpi.cost_saving_rp),
                    "co2_kg": float(kpi.co2_reduction_kg),
                    "comfort_compliance": float(kpi.comfort_compliance_pct),
                    "shr": float(kpi.shr_avg),
                    "exergy_efficiency": float(kpi.exergy_efficiency),
                    "ipei": float(kpi.ipei),
                }
            )
        comparison_rows: list[dict[str, Any]] = []
        try:
            def _k(key: str) -> Any:
                blk = last.comparison.get(key)
                return blk.kpi if blk is not None else None

            b = _k("baseline")
            r = _k("rule_based")
            o = _k("optimized")
            if b and r and o:
                comparison_rows = [
                    {"metric": "peak_kw", "baseline": float(b.peak_reduction_kw), "rule_based": float(r.peak_reduction_kw), "laeopf": float(o.peak_reduction_kw)},
                    {"metric": "energy_kwh", "baseline": float(b.energy_saving_kwh), "rule_based": float(r.energy_saving_kwh), "laeopf": float(o.energy_saving_kwh)},
                    {"metric": "cost_rp", "baseline": float(b.cost_saving_rp), "rule_based": float(r.cost_saving_rp), "laeopf": float(o.cost_saving_rp)},
                    {"metric": "co2_kg", "baseline": float(b.co2_reduction_kg), "rule_based": float(r.co2_reduction_kg), "laeopf": float(o.co2_reduction_kg)},
                    {"metric": "comfort_pct", "baseline": float(b.comfort_compliance_pct), "rule_based": float(r.comfort_compliance_pct), "laeopf": float(o.comfort_compliance_pct)},
                ]
        except Exception:
            comparison_rows = []
        return {
            "zone_id": zone_id,
            "scenarios": scenarios,
            "compare_table": comparison_rows,
            "candidates": (self._last_insight.get(zone_id) or {}).get("candidates", []),
            "comparison": {k: v.model_dump() for k, v in last.comparison.items()},
        }

    def get_kpi(self, zone_id: str = "floor1_a") -> dict[str, Any]:
        last = self._last_result.get(zone_id)
        if not last:
            return {"zone_id": zone_id, "kpi": None}
        flat = last.kpi.model_dump()
        out = {"zone_id": zone_id, **flat}
        if "battery_impact" not in out:
            out["battery_impact"] = 0.0
        if "uncertainty" not in out:
            out["uncertainty"] = {"forecast_confidence": float(max(0.0, min(1.0, 1.0 - (float(out.get("comfort_compliance_pct") or 0.0) / 100.0))))}
        if "model_status" not in out:
            out["model_status"] = {"status": "mpc", "retraining": "-"}
        out["kpi"] = dict(out)
        return out

    def get_alerts(self, zone_id: str = "floor1_a") -> dict[str, Any]:
        last = self._last_result.get(zone_id)
        if not last:
            return {"zone_id": zone_id, "alerts": []}
        alerts = []
        if zone_id in self._forced_fallback_zones:
            alerts.append({"type": "forced_fallback", "severity": "warning", "message": "forced fallback active"})
        if last.explainability.fallback_used:
            alerts.append({"type": "fallback_activated", "severity": "warning", "message": "fallback activated"})
        if last.constraint_check.temperature == "fail" or last.constraint_check.humidity == "fail":
            alerts.append({"type": "optimizer_infeasible", "severity": "warning", "message": "constraint violation detected"})
        return {"zone_id": zone_id, "alerts": alerts}

    def get_audit(self, limit: int = 200) -> dict[str, Any]:
        return {"items": list(reversed(self._audit))[: max(1, int(limit))], "count": len(self._audit)}

    def apply(self, zone_id: str, user: str = "system", note: str = "") -> dict[str, Any]:
        last = self._last_result.get(zone_id)
        if not last:
            return {"status": "error", "message": "no recommendation available", "zone_id": zone_id}
        self._append_audit(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "action": "apply",
                "zone_id": zone_id,
                "user": user,
                "note": note,
                "status": last.status,
            }
        )
        return {"status": "success", "zone_id": zone_id, "applied": True}

    def force_fallback(self, zone_id: str, active: bool = True, user: str = "system", note: str = "") -> dict[str, Any]:
        zone = str(zone_id).strip() or "floor1_a"
        if active:
            self._forced_fallback_zones.add(zone)
        else:
            if zone in self._forced_fallback_zones:
                self._forced_fallback_zones.remove(zone)
        self._save_state()
        self._append_audit(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "action": "force_fallback",
                "zone_id": zone,
                "active": bool(active),
                "user": user,
                "note": note,
            }
        )
        last = self._last_result.get(zone)
        if active and last and "rule_based" in last.comparison:
            last.schedule = last.comparison["rule_based"].schedule
            last.status = "fallback"
            last.explainability.fallback_used = True
            if "forced fallback active" not in last.explainability.warnings:
                last.explainability.warnings.append("forced fallback active")
            self._last_result[zone] = last
        return {"status": "success", "zone_id": zone, "forced_fallback": (zone in self._forced_fallback_zones)}


_SERVICE = PrecoolingEngineService()


def get_precooling_service() -> PrecoolingEngineService:
    return _SERVICE


def run_precooling_engine(payload_dict: dict[str, Any]) -> PrecoolingResult:
    payload = PrecoolingEngineInput.model_validate(payload_dict)
    return _SERVICE.run(payload)
