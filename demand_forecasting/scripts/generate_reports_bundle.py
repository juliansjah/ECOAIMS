import argparse
import json
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests

from ai_models.forecasting import MultiEndUseForecaster, simulate_multi_end_use_dataset
from ingestion.weather import estimate_pv_wt_potential
from optimizer.adaptive_control import AdaptiveDispatchOptimizer


@dataclass(frozen=True)
class BundlePaths:
    weather_timeseries_csv: str
    demand_simulated_csv: str
    forecast_output_csv: str
    baseline_dispatch_csv: str
    ecoaims_dispatch_csv: str
    scenario_summary_csv: str


def _safe_mkdir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def _iso(ts: Any) -> str:
    try:
        if isinstance(ts, str):
            return ts
        return pd.to_datetime(ts).to_pydatetime().replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
    except Exception:
        return str(ts)


def _nasa_power_hourly(lat: float, lon: float, start_utc: datetime, end_utc: datetime, timeout_s: float) -> pd.DataFrame | None:
    start_str = start_utc.strftime("%Y%m%d")
    end_str = end_utc.strftime("%Y%m%d")
    url = "https://power.larc.nasa.gov/api/temporal/hourly/point"
    params = {
        "parameters": "T2M,RH2M,WS2M,ALLSKY_SFC_SW_DWN",
        "community": "RE",
        "longitude": str(float(lon)),
        "latitude": str(float(lat)),
        "start": start_str,
        "end": end_str,
        "format": "JSON",
    }
    try:
        r = requests.get(url, params=params, timeout=float(timeout_s))
        if r.status_code >= 400:
            return None
        js = r.json()
        props = js.get("properties") if isinstance(js, dict) else None
        params_js = (props or {}).get("parameter") if isinstance(props, dict) else None
        if not isinstance(params_js, dict):
            return None
        t2m = params_js.get("T2M")
        rh2m = params_js.get("RH2M")
        ws2m = params_js.get("WS2M")
        ghi = params_js.get("ALLSKY_SFC_SW_DWN")
        if not all(isinstance(x, dict) for x in [t2m, rh2m, ws2m, ghi]):
            return None
        keys = sorted(set(t2m.keys()) & set(rh2m.keys()) & set(ws2m.keys()) & set(ghi.keys()))
        rows = []
        for k in keys:
            try:
                ts = datetime.strptime(k, "%Y%m%d%H")
            except Exception:
                continue
            ts = ts.replace(tzinfo=timezone.utc)
            rows.append(
                {
                    "timestamp": ts.isoformat().replace("+00:00", "Z"),
                    "temperature_c": float(t2m.get(k) or 0.0),
                    "humidity_pct": float(rh2m.get(k) or 0.0),
                    "wind_speed_m_s": float(ws2m.get(k) or 0.0),
                    "ghi_w_m2": float(ghi.get(k) or 0.0),
                    "source": "nasa_power",
                }
            )
        df = pd.DataFrame(rows)
        if len(df) == 0:
            return None
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
        df = df.dropna(subset=["timestamp"]).sort_values("timestamp").reset_index(drop=True)
        mask = (df["timestamp"] >= pd.Timestamp(start_utc, tz="UTC")) & (df["timestamp"] <= pd.Timestamp(end_utc, tz="UTC"))
        df = df.loc[mask].reset_index(drop=True)
        return df
    except Exception:
        return None


def _synthetic_weather(periods: int, start_utc: datetime, seed: int) -> pd.DataFrame:
    df = simulate_multi_end_use_dataset(periods=periods, seed=seed)
    df = df[["timestamp", "temperature", "humidity", "wind_speed", "ghi"]].copy()
    df["timestamp"] = pd.date_range(start=start_utc, periods=periods, freq="h", tz="UTC")
    df = df.rename(
        columns={
            "temperature": "temperature_c",
            "humidity": "humidity_pct",
            "wind_speed": "wind_speed_m_s",
            "ghi": "ghi_w_m2",
        }
    )
    df["source"] = "synthetic"
    return df


def _build_simulated_demand(periods: int, start_utc: datetime, seed: int) -> pd.DataFrame:
    df = simulate_multi_end_use_dataset(periods=periods, seed=seed)
    df["timestamp"] = pd.date_range(start=start_utc, periods=periods, freq="h", tz="UTC")
    return df[["timestamp", "HVAC", "Lighting", "Pump"]].copy()


def _build_forecast_output(demand_df: pd.DataFrame, seed: int) -> tuple[pd.DataFrame, dict[str, Any]]:
    df = demand_df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
    df = df.dropna(subset=["timestamp"]).sort_values("timestamp").reset_index(drop=True)
    cols = ["HVAC", "Lighting", "Pump"]
    for c in cols:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    n = len(df)
    if n < 80:
        raise ValueError("insufficient_rows_for_forecast_output")
    train_n = int(n * 0.7)
    model = MultiEndUseForecaster(end_use_cols=cols, sequence_length=24, forecast_horizon=1, model_type="auto", scaler_type="standard", random_seed=seed)
    train_info = model.train(df.iloc[:train_n].copy(), epochs=6, batch_size=16, verbose=0, validation_split=0.15, patience=3)
    preds = {c: [] for c in cols}
    actuals = {c: [] for c in cols}
    ts_list = []
    for i in range(train_n, n):
        if i < model.sequence_length:
            continue
        recent = df.iloc[:i].copy()
        try:
            pred = model.forecast_next(recent).values
        except Exception:
            continue
        ts_list.append(df["timestamp"].iloc[i])
        for c in cols:
            actuals[c].append(float(df[c].iloc[i]))
            preds[c].append(float(pred.get(c, 0.0) if isinstance(pred, dict) else 0.0))
    out = pd.DataFrame({"timestamp": ts_list})
    for c in cols:
        out[f"{c}_actual"] = actuals[c]
        out[f"{c}_predicted"] = preds[c]
    out["model_backend"] = str(train_info.get("backend") or "")
    return out, train_info


def _build_supply_from_weather(weather_df: pd.DataFrame) -> pd.DataFrame:
    w = weather_df.copy()
    w["timestamp"] = pd.to_datetime(w["timestamp"], utc=True, errors="coerce")
    w = w.dropna(subset=["timestamp"]).sort_values("timestamp").reset_index(drop=True)
    w["GHI"] = pd.to_numeric(w["ghi_w_m2"], errors="coerce").fillna(0.0)
    w["wind_speed"] = pd.to_numeric(w["wind_speed_m_s"], errors="coerce").fillna(0.0)
    supply = estimate_pv_wt_potential(w[["timestamp", "GHI", "wind_speed"]].copy(), config={"pv_params": {"ghi_col": "GHI", "unit_factor": 0.001}})
    out = supply.rename(columns={"PV_potential_kWh": "PV_potential_kWh", "WT_potential_kWh": "WT_potential_kWh"}).copy()
    out["PV_potential_kWh"] = pd.to_numeric(out.get("PV_potential_kWh"), errors="coerce").fillna(0.0)
    out["WT_potential_kWh"] = pd.to_numeric(out.get("WT_potential_kWh"), errors="coerce").fillna(0.0)
    return out[["timestamp", "PV_potential_kWh", "WT_potential_kWh"]].copy()


def _baseline_dispatch(demand_df: pd.DataFrame) -> pd.DataFrame:
    df = demand_df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
    df = df.dropna(subset=["timestamp"]).sort_values("timestamp").reset_index(drop=True)
    df["demand_total_kwh"] = df[["HVAC", "Lighting", "Pump"]].sum(axis=1).astype(float)
    out = pd.DataFrame(
        {
            "timestamp": df["timestamp"],
            "strategy": "baseline_grid_only",
            "demand_total_kwh": df["demand_total_kwh"],
            "grid_import_kwh": df["demand_total_kwh"],
            "pv_used_kwh": 0.0,
            "wt_used_kwh": 0.0,
            "battery_charge_kwh": 0.0,
            "battery_discharge_kwh": 0.0,
            "grid_export_kwh": 0.0,
            "curtailment_kwh": 0.0,
            "unmet_load_kwh": 0.0,
        }
    )
    return out


def _ecoaims_dispatch(demand_df: pd.DataFrame, supply_df: pd.DataFrame) -> pd.DataFrame:
    optimizer = AdaptiveDispatchOptimizer(
        optimizer_backend="hybrid",
        end_use_cols=["HVAC", "Lighting", "Pump"],
        critical_loads=["Lighting", "Pump"],
        flexible_loads=["HVAC"],
    )
    result = optimizer.optimize_dispatch(demand_df.copy(), supply_df.copy())
    schedule = result.schedule.copy()
    if "timestamp" in schedule.columns:
        schedule["timestamp"] = pd.to_datetime(schedule["timestamp"], utc=True, errors="coerce")
    return schedule


def _scenario_summary(base_demand: pd.DataFrame, base_supply: pd.DataFrame) -> pd.DataFrame:
    scenarios = [
        {"scenario": "normal", "demand_multiplier": 1.0, "hvac_multiplier": 1.0, "ghi_multiplier": 1.0, "wind_multiplier": 1.0},
        {"scenario": "high_load", "demand_multiplier": 1.25, "hvac_multiplier": 1.25, "ghi_multiplier": 1.0, "wind_multiplier": 1.0},
        {"scenario": "extreme_weather", "demand_multiplier": 1.1, "hvac_multiplier": 1.45, "ghi_multiplier": 0.85, "wind_multiplier": 1.1},
    ]
    rows = []
    for sc in scenarios:
        d = base_demand.copy()
        for c in ["HVAC", "Lighting", "Pump"]:
            mult = float(sc["demand_multiplier"])
            if c == "HVAC":
                mult *= float(sc["hvac_multiplier"])
            d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0.0) * mult
        s = base_supply.copy()
        s["PV_potential_kWh"] = pd.to_numeric(s["PV_potential_kWh"], errors="coerce").fillna(0.0) * float(sc["ghi_multiplier"])
        s["WT_potential_kWh"] = pd.to_numeric(s["WT_potential_kWh"], errors="coerce").fillna(0.0) * float(sc["wind_multiplier"])
        try:
            schedule = _ecoaims_dispatch(d, s)
            total_cost = float(pd.to_numeric(schedule.get("cost"), errors="coerce").fillna(0.0).sum())
            total_emission = float(pd.to_numeric(schedule.get("emission"), errors="coerce").fillna(0.0).sum())
            renewable_fraction = float(pd.to_numeric(schedule.get("renewable_fraction"), errors="coerce").fillna(0.0).mean()) if len(schedule) else 0.0
            peak_load_kw = float(pd.to_numeric(schedule.get("peak_load_kw"), errors="coerce").fillna(0.0).max()) if len(schedule) else 0.0
            unmet = float(pd.to_numeric(schedule.get("unmet_load_kwh"), errors="coerce").fillna(0.0).sum())
        except Exception as e:
            total_cost = 0.0
            total_emission = 0.0
            renewable_fraction = 0.0
            peak_load_kw = 0.0
            unmet = 0.0
            rows.append({**sc, "ok": False, "error": str(e)})
            continue
        rows.append(
            {
                "scenario": sc["scenario"],
                "ok": True,
                "demand_multiplier": float(sc["demand_multiplier"]),
                "hvac_multiplier": float(sc["hvac_multiplier"]),
                "ghi_multiplier": float(sc["ghi_multiplier"]),
                "wind_multiplier": float(sc["wind_multiplier"]),
                "total_cost": total_cost,
                "total_emission": total_emission,
                "renewable_fraction_avg": renewable_fraction,
                "peak_load_kw": peak_load_kw,
                "total_unmet_load_kwh": unmet,
            }
        )
    return pd.DataFrame(rows)


def generate_bundle(
    *,
    out_dir: str,
    periods: int,
    seed: int,
    nasa_lat: float | None,
    nasa_lon: float | None,
    nasa_timeout_s: float,
) -> BundlePaths:
    out_path = Path(out_dir)
    _safe_mkdir(out_path)
    now = datetime.now(timezone.utc)
    start = (now - timedelta(hours=int(periods) - 1)).replace(minute=0, second=0, microsecond=0)
    end = start + timedelta(hours=int(periods) - 1)

    weather_df = None
    if nasa_lat is not None and nasa_lon is not None:
        weather_df = _nasa_power_hourly(float(nasa_lat), float(nasa_lon), start, end, timeout_s=float(nasa_timeout_s))
    if weather_df is None:
        weather_df = _synthetic_weather(periods=int(periods), start_utc=start, seed=int(seed))

    demand_df = _build_simulated_demand(periods=int(periods), start_utc=start, seed=int(seed))
    forecast_df, train_info = _build_forecast_output(demand_df, seed=int(seed))
    supply_df = _build_supply_from_weather(weather_df)
    baseline_df = _baseline_dispatch(demand_df)
    ecoaims_df = _ecoaims_dispatch(demand_df, supply_df)
    scenario_df = _scenario_summary(demand_df, supply_df)

    weather_path = out_path / "weather_timeseries.csv"
    demand_path = out_path / "demand_simulated.csv"
    forecast_path = out_path / "forecast_output.csv"
    baseline_path = out_path / "baseline_dispatch.csv"
    ecoaims_path = out_path / "ecoaims_dispatch.csv"
    scenario_path = out_path / "scenario_summary.csv"
    meta_path = out_path / "forecast_train_info.json"

    weather_df.to_csv(weather_path, index=False)
    demand_df.assign(timestamp=demand_df["timestamp"].apply(_iso)).to_csv(demand_path, index=False)
    forecast_df.assign(timestamp=forecast_df["timestamp"].apply(_iso)).to_csv(forecast_path, index=False)
    baseline_df.assign(timestamp=baseline_df["timestamp"].apply(_iso)).to_csv(baseline_path, index=False)
    ecoaims_df.assign(timestamp=ecoaims_df.get("timestamp").apply(_iso)).to_csv(ecoaims_path, index=False)
    scenario_df.to_csv(scenario_path, index=False)
    meta_path.write_text(json.dumps(train_info, ensure_ascii=False, indent=2), encoding="utf-8")

    return BundlePaths(
        weather_timeseries_csv=str(weather_path),
        demand_simulated_csv=str(demand_path),
        forecast_output_csv=str(forecast_path),
        baseline_dispatch_csv=str(baseline_path),
        ecoaims_dispatch_csv=str(ecoaims_path),
        scenario_summary_csv=str(scenario_path),
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=os.getenv("ECOAIMS_REPORTS_OUT_DIR", "output/reports"))
    parser.add_argument("--periods", type=int, default=int(os.getenv("ECOAIMS_REPORTS_PERIODS", "168")))
    parser.add_argument("--seed", type=int, default=int(os.getenv("ECOAIMS_REPORTS_SEED", "29")))
    parser.add_argument("--nasa-lat", type=float, default=float(os.getenv("ECOAIMS_NASA_LAT", "0") or 0) or None)
    parser.add_argument("--nasa-lon", type=float, default=float(os.getenv("ECOAIMS_NASA_LON", "0") or 0) or None)
    parser.add_argument("--nasa-timeout-s", type=float, default=float(os.getenv("ECOAIMS_NASA_TIMEOUT_S", "8")))
    args = parser.parse_args()

    lat = args.nasa_lat
    lon = args.nasa_lon
    if lat == 0.0 and os.getenv("ECOAIMS_NASA_LAT") is None:
        lat = None
    if lon == 0.0 and os.getenv("ECOAIMS_NASA_LON") is None:
        lon = None

    paths = generate_bundle(
        out_dir=str(args.out_dir),
        periods=int(args.periods),
        seed=int(args.seed),
        nasa_lat=lat,
        nasa_lon=lon,
        nasa_timeout_s=float(args.nasa_timeout_s),
    )
    print(json.dumps(paths.__dict__, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
