from __future__ import annotations

from datetime import datetime, timedelta, timezone
import io
import logging
import os
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse

logger = logging.getLogger(__name__)


def _safe_filename(name: str) -> str:
    raw = str(name or "").strip()
    if not raw:
        raise HTTPException(status_code=400, detail="invalid_filename")
    if "/" in raw or "\\" in raw or ".." in raw:
        raise HTTPException(status_code=400, detail="invalid_filename")
    return raw


# ── Dummy CSV generators ─────────────────────────────────────────────────
# Column schemas match scripts/generate_reports_bundle.py output.


def _generate_weather_timeseries() -> str:
    """Synthetic weather data — columns match NASA POWER / synthetic output."""
    now = datetime.now(timezone.utc)
    ts = pd.date_range(end=now, periods=7 * 24, freq="h", tz="UTC")
    n = len(ts)
    df = pd.DataFrame({
        "timestamp": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "temperature_c": 25 + 5 * np.sin(np.linspace(0, 4 * np.pi, n)),
        "humidity_pct": 60 + 10 * np.cos(np.linspace(0, 4 * np.pi, n)),
        "wind_speed_m_s": 3 + 2 * np.abs(np.sin(np.linspace(0, 6 * np.pi, n))),
        "ghi_w_m2": np.maximum(0, 500 + 400 * np.sin(np.linspace(0, 2 * np.pi, n))),
        "source": "synthetic",
    })
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue()


def _generate_demand_simulated() -> str:
    """Simulated end-use demand — columns: timestamp, HVAC, Lighting, Pump."""
    now = datetime.now(timezone.utc)
    ts = pd.date_range(end=now, periods=7 * 24, freq="h", tz="UTC")
    n = len(ts)
    rng = np.random.default_rng(42)
    df = pd.DataFrame({
        "timestamp": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "HVAC": 60 + 20 * np.sin(np.linspace(0, 4 * np.pi, n)) + rng.normal(0, 3, n),
        "Lighting": 25 + 10 * np.cos(np.linspace(0, 4 * np.pi, n)) + rng.normal(0, 2, n),
        "Pump": 15 + 8 * np.sin(np.linspace(0, 3 * np.pi, n)) + rng.normal(0, 1, n),
    })
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue()


def _generate_forecast_output() -> str:
    """Forecast output — columns: timestamp, {end_use}_actual, {end_use}_predicted, model_backend."""
    now = datetime.now(timezone.utc)
    ts = pd.date_range(end=now, periods=48, freq="h", tz="UTC")
    n = len(ts)
    rng = np.random.default_rng(42)
    base_hvac = 60 + 20 * np.sin(np.linspace(0, 2 * np.pi, n))
    base_light = 25 + 10 * np.cos(np.linspace(0, 2 * np.pi, n))
    base_pump = 15 + 8 * np.sin(np.linspace(0, 1.5 * np.pi, n))
    df = pd.DataFrame({
        "timestamp": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "HVAC_actual": base_hvac + rng.normal(0, 2, n),
        "HVAC_predicted": base_hvac + rng.normal(0, 4, n),
        "Lighting_actual": base_light + rng.normal(0, 1, n),
        "Lighting_predicted": base_light + rng.normal(0, 3, n),
        "Pump_actual": base_pump + rng.normal(0, 1, n),
        "Pump_predicted": base_pump + rng.normal(0, 2, n),
        "model_backend": "linear_sequence",
    })
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue()


def _generate_baseline_dispatch() -> str:
    """Baseline dispatch (grid-only) — columns match _baseline_dispatch()."""
    now = datetime.now(timezone.utc)
    ts = pd.date_range(end=now, periods=7 * 24, freq="h", tz="UTC")
    n = len(ts)
    hvac = 60 + 20 * np.sin(np.linspace(0, 4 * np.pi, n))
    lighting = 25 + 10 * np.cos(np.linspace(0, 4 * np.pi, n))
    pump = 15 + 8 * np.sin(np.linspace(0, 3 * np.pi, n))
    demand_total = hvac + lighting + pump
    df = pd.DataFrame({
        "timestamp": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "strategy": "baseline_grid_only",
        "demand_total_kwh": demand_total,
        "grid_import_kwh": demand_total,
        "pv_used_kwh": 0.0,
        "wt_used_kwh": 0.0,
        "battery_charge_kwh": 0.0,
        "battery_discharge_kwh": 0.0,
        "grid_export_kwh": 0.0,
        "curtailment_kwh": 0.0,
        "unmet_load_kwh": 0.0,
    })
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue()


def _generate_ecoaims_dispatch() -> str:
    """Optimised dispatch — columns match AdaptiveDispatchOptimizer output."""
    now = datetime.now(timezone.utc)
    ts = pd.date_range(end=now, periods=7 * 24, freq="h", tz="UTC")
    n = len(ts)
    rng = np.random.default_rng(42)
    hvac = 60 + 20 * np.sin(np.linspace(0, 4 * np.pi, n))
    lighting = 25 + 10 * np.cos(np.linspace(0, 4 * np.pi, n))
    pump = 15 + 8 * np.sin(np.linspace(0, 3 * np.pi, n))
    demand_total = hvac + lighting + pump
    pv = np.maximum(0, 40 + 40 * np.sin(np.linspace(0, 2 * np.pi, n)))
    wind = 20 + 10 * np.cos(np.linspace(0, 3 * np.pi, n))
    renewable = pv + wind
    battery = np.where(renewable > demand_total, -(renewable - demand_total) * 0.6, (demand_total - renewable) * 0.4)
    grid = np.maximum(0, demand_total - renewable - np.maximum(0, battery))
    soc = 0.5 + 0.3 * np.sin(np.linspace(0, 2 * np.pi, n))
    renewable_fraction = np.where(demand_total > 0, renewable / demand_total, 0)
    cost = grid * 1500 + np.maximum(0, battery) * 200
    emission = grid * 0.0005
    peak = np.full(n, demand_total.max())
    comfort = np.abs(hvac - (60 + 20 * np.sin(np.linspace(0, 4 * np.pi, n)))) * 0.1
    df = pd.DataFrame({
        "timestamp": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "strategy": "hybrid_mpc",
        "demand_total_kwh": demand_total,
        "demand_after_control_kwh": demand_total * 0.9,
        "demand_critical_kwh": lighting + pump,
        "demand_flexible_kwh": hvac,
        "shifted_in_kwh": 0.0,
        "shifted_out_kwh": demand_total * 0.1,
        "precooled_kwh": 0.0,
        "cooling_credit_kwh": 0.0,
        "pv_used_kwh": pv,
        "wt_used_kwh": wind,
        "renewable_used_kwh": renewable,
        "battery_charge_kwh": np.maximum(0, -battery),
        "battery_discharge_kwh": np.maximum(0, battery),
        "biofuel_kwh": 25.0,
        "grid_import_kwh": grid,
        "grid_export_kwh": 0.0,
        "curtailment_kwh": 0.0,
        "unmet_load_kwh": 0.0,
        "soc": soc,
        "renewable_fraction": renewable_fraction,
        "cost": cost,
        "emission": emission,
        "peak_load_kw": peak,
        "comfort_penalty": comfort + rng.normal(0, 1, n),
        "objective_score": 100 - (cost / 500) - (emission * 1000) + (renewable_fraction * 50),
        "dispatch_end_use_HVAC_kwh": hvac,
        "dispatch_end_use_Lighting_kwh": lighting,
        "dispatch_end_use_Pump_kwh": pump,
    })
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue()


def _generate_scenario_summary() -> str:
    """Scenario comparison — columns match _scenario_summary()."""
    scenarios = [
        {"scenario": "normal", "demand_multiplier": 1.0, "hvac_multiplier": 1.0, "ghi_multiplier": 1.0, "wind_multiplier": 1.0},
        {"scenario": "high_load", "demand_multiplier": 1.25, "hvac_multiplier": 1.25, "ghi_multiplier": 1.0, "wind_multiplier": 1.0},
        {"scenario": "extreme_weather", "demand_multiplier": 1.1, "hvac_multiplier": 1.45, "ghi_multiplier": 0.85, "wind_multiplier": 1.1},
    ]
    rows = []
    rng = np.random.default_rng(42)
    for sc in scenarios:
        mult = sc["demand_multiplier"] * sc["hvac_multiplier"]
        total_cost = round(15000 * mult + rng.normal(0, 500), 2)
        total_emission = round(12000 * mult + rng.normal(0, 200), 3)
        renewable_fraction = round(min(0.15 * sc["ghi_multiplier"] / sc["demand_multiplier"], 0.5), 4)
        peak_load = round(160 * sc["demand_multiplier"] + rng.normal(0, 5), 2)
        unmet = round(max(0, 5000 * (sc["demand_multiplier"] - 1) + rng.normal(0, 100)), 2)
        rows.append({
            "scenario": sc["scenario"],
            "ok": True,
            "demand_multiplier": sc["demand_multiplier"],
            "hvac_multiplier": sc["hvac_multiplier"],
            "ghi_multiplier": sc["ghi_multiplier"],
            "wind_multiplier": sc["wind_multiplier"],
            "total_cost": total_cost,
            "total_emission": total_emission,
            "renewable_fraction_avg": renewable_fraction,
            "peak_load_kw": peak_load,
            "total_unmet_load_kwh": unmet,
        })
    df = pd.DataFrame(rows)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue()


# ── Generator dispatch ───────────────────────────────────────────────────

_GENERATORS: dict[str, callable] = {
    "weather_timeseries.csv": _generate_weather_timeseries,
    "demand_simulated.csv": _generate_demand_simulated,
    "forecast_output.csv": _generate_forecast_output,
    "baseline_dispatch.csv": _generate_baseline_dispatch,
    "ecoaims_dispatch.csv": _generate_ecoaims_dispatch,
    "scenario_summary.csv": _generate_scenario_summary,
}


# ── Route registration ───────────────────────────────────────────────────


def register_reports_files_routes(app: FastAPI, *, reports_dir: str = "output/reports") -> None:
    reports_dir = os.getenv("ECOAIMS_REPORTS_DIR", reports_dir)
    base = Path(reports_dir).expanduser().resolve()

    @app.get("/api/reports/list")
    def list_reports():
        if not base.exists():
            return {"reports": [], "count": 0}
        items = []
        for p in base.glob("*"):
            if not p.is_file():
                continue
            st = p.stat()
            items.append(
                {
                    "filename": p.name,
                    "size": int(st.st_size),
                    "created": datetime.fromtimestamp(st.st_ctime, tz=timezone.utc).isoformat(),
                    "modified": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
                }
            )
        items = sorted(items, key=lambda x: x["modified"], reverse=True)
        return {"reports": items, "count": len(items)}

    @app.get("/api/reports/download/{filename}")
    def download_report(filename: str):
        fn = _safe_filename(filename)
        path = base / fn

        # ── Priority 1: file exists on disk ──────────────────────────────
        if path.exists():
            media_type = "application/octet-stream"
            if fn.endswith(".csv"):
                media_type = "text/csv"
            elif fn.endswith(".json"):
                media_type = "application/json"
            logger.info("Serving existing file '%s' from disk", fn)
            return FileResponse(path=path, media_type=media_type, filename=fn)

        # ── Priority 2: known report — generate on-the-fly ───────────────
        if fn in _GENERATORS:
            logger.info("Generating dynamic CSV for '%s' (file not found on disk)", fn)
            csv_content = _GENERATORS[fn]()
            return StreamingResponse(
                io.BytesIO(csv_content.encode("utf-8")),
                media_type="text/csv",
                headers={"Content-Disposition": f'attachment; filename="{fn}"'},
            )

        # ── Not found ────────────────────────────────────────────────────
        raise HTTPException(status_code=404, detail="report_file_not_found")

    @app.get("/api/reports/{filename}")
    def download_report_short(filename: str):
        """Alias: /api/reports/{filename} → delegates to /api/reports/download/{filename}"""
        return download_report(filename)
