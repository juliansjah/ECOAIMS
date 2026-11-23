from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd


def _iso_utc(ts: datetime | None = None) -> str:
    dt = ts or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _pick_col(df: pd.DataFrame, candidates: list[str]) -> str | None:
    cols = list(df.columns)
    cols_lower = {str(c).strip().lower(): str(c) for c in cols}
    for cand in candidates:
        key = str(cand).strip().lower()
        if key in cols_lower:
            return cols_lower[key]
    for cand in candidates:
        key = str(cand).strip().lower()
        for col in cols:
            if key in str(col).strip().lower():
                return str(col)
    return None


def _read_latest_points_from_csv(path: Path, *, max_points: int) -> tuple[list[dict[str, Any]], str | None]:
    if not path.exists():
        return [], "missing_csv"
    try:
        df = pd.read_csv(path)
    except Exception as e:
        return [], f"read_error:{type(e).__name__}"
    if len(df) < 1:
        return [], "empty_csv"

    ts_col = _pick_col(df, ["timestamp", "ts", "time", "datetime"])
    if ts_col is not None:
        df["_ts"] = pd.to_datetime(df[ts_col], errors="coerce", utc=True)
    else:
        year = _pick_col(df, ["year", "YEAR"])
        mo = _pick_col(df, ["mo", "month", "MO"])
        dy = _pick_col(df, ["dy", "day", "DY"])
        hr = _pick_col(df, ["hr", "hour", "HR"])
        if year and mo and dy and hr:
            tmp = df[[year, mo, dy, hr]].rename(columns={year: "year", mo: "month", dy: "day", hr: "hour"})
            df["_ts"] = pd.to_datetime(tmp, errors="coerce", utc=True)
        else:
            df["_ts"] = pd.to_datetime(datetime.now(timezone.utc), utc=True)

    df = df.dropna(subset=["_ts"])
    if len(df) < 1:
        return [], "no_valid_timestamp"
    df = df.sort_values("_ts").tail(int(max(1, max_points)))
    out: list[dict[str, Any]] = []
    for _, row in df.iterrows():
        out.append({"timestamp": _iso_utc(row["_ts"].to_pydatetime())})
    return out, None


def _as_float(value: Any, default: float) -> float:
    try:
        v = float(value)
        if v != v:
            return float(default)
        return v
    except Exception:
        return float(default)


def _get_file_age_seconds(path: Path) -> float | None:
    if not path.exists():
        return None
    try:
        return time.time() - path.stat().st_mtime
    except Exception:
        return None


def build_energy_live_payload_from_csv(
    *,
    supply_path: Path,
    demand_path: Path,
    out_records: int,
    stale_threshold_s: float = 300.0,
) -> dict[str, Any]:
    supply_points, supply_err = _read_latest_points_from_csv(supply_path, max_points=out_records)
    demand_points, demand_err = _read_latest_points_from_csv(demand_path, max_points=out_records)

    supply_age = _get_file_age_seconds(supply_path)
    demand_age = _get_file_age_seconds(demand_path)

    is_stale = False
    if supply_age is not None and supply_age > stale_threshold_s:
        is_stale = True
    if demand_age is not None and demand_age > stale_threshold_s:
        is_stale = True

    solar = 0.0
    wind = 0.0
    demand = 0.0
    soc_pct = 60.0
    battery = 0.0
    biofuel = 0.0
    grid = 0.0

    try:
        sdf = pd.read_csv(supply_path) if supply_path.exists() else pd.DataFrame()
    except Exception:
        sdf = pd.DataFrame()
    try:
        ddf = pd.read_csv(demand_path) if demand_path.exists() else pd.DataFrame()
    except Exception:
        ddf = pd.DataFrame()

    if len(sdf) > 0:
        solar_col = _pick_col(sdf, ["pv", "solar", "solar_kw", "pv_kw", "pv_power", "solar_power"])
        wind_col = _pick_col(sdf, ["wt", "wind", "wind_kw", "wt_kw", "wind_power"])
        bio_col = _pick_col(sdf, ["biofuel", "bio", "biofuel_kw", "bio_kw"])
        batt_col = _pick_col(sdf, ["battery", "battery_kw", "battery_power", "battery_p"])
        soc_col = _pick_col(sdf, ["soc_pct", "battery_soc_pct", "soc"])

        last = sdf.tail(1).iloc[0]
        if solar_col:
            solar = _as_float(last.get(solar_col), solar)
        if wind_col:
            wind = _as_float(last.get(wind_col), wind)
        if bio_col:
            biofuel = _as_float(last.get(bio_col), biofuel)
        if batt_col:
            battery = _as_float(last.get(batt_col), battery)
        if soc_col:
            s = _as_float(last.get(soc_col), soc_pct)
            soc_pct = s * 100.0 if 0.0 <= s <= 1.0 else s

    if len(ddf) > 0:
        demand_col = _pick_col(ddf, ["demand", "load", "kwh_per_jam", "kwh", "kw", "total_energy_kWh", "total"])
        if demand_col:
            last = ddf.tail(1).iloc[0]
            demand = _as_float(last.get(demand_col), demand)

    if demand > 0:
        grid = max(0.0, demand - max(0.0, solar) - max(0.0, wind) - max(0.0, biofuel) - max(0.0, battery))
    else:
        grid = 0.0

    ts = _iso_utc()
    records: list[dict[str, Any]] = []
    for item in (supply_points or demand_points)[-out_records:]:
        records.append(
            {
                "timestamp": item.get("timestamp") or ts,
                "solar": float(solar),
                "wind": float(wind),
                "grid": float(grid),
                "biofuel": float(biofuel),
                "battery": float(battery),
                "soc_pct": float(min(80.0, max(20.0, soc_pct))),
            }
        )

    errors = []
    if supply_err:
        errors.append(f"supply:{supply_err}")
    if demand_err:
        errors.append(f"demand:{demand_err}")

    payload: dict[str, Any] = {
        "source": "sensor_bridge_csv",
        "timestamp": ts,
        "is_stale": is_stale,
        "file_ages_s": {
            "supply": supply_age,
            "demand": demand_age,
        },
        "solar": float(solar),
        "wind": float(wind),
        "grid": float(grid),
        "biofuel": float(biofuel),
        "battery": float(battery),
        "soc_pct": float(min(80.0, max(20.0, soc_pct))),
        "records": records,
    }
    if errors:
        payload["errors"] = errors
    return payload


def write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", default=os.getenv("ECOAIMS_SENSOR_BRIDGE_MODE", "csv"))
    parser.add_argument("--interval-s", type=float, default=float(os.getenv("ECOAIMS_SENSOR_BRIDGE_INTERVAL_S", "2")))
    parser.add_argument("--out", default=os.getenv("ECOAIMS_SENSOR_BRIDGE_OUT", "output/energy_live.json"))
    parser.add_argument("--supply-path", default=os.getenv("ECOAIMS_SENSOR_BRIDGE_SUPPLY", "output/live_supply.csv"))
    parser.add_argument("--demand-path", default=os.getenv("ECOAIMS_SENSOR_BRIDGE_DEMAND", "output/live_demand.csv"))
    parser.add_argument("--records", type=int, default=int(os.getenv("ECOAIMS_SENSOR_BRIDGE_RECORDS", "12")))
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()

    mode = str(args.mode).strip().lower()
    out_path = Path(str(args.out)).expanduser()
    supply_path = Path(str(args.supply_path)).expanduser()
    demand_path = Path(str(args.demand_path)).expanduser()
    interval_s = float(max(0.0, args.interval_s))
    out_records = int(max(1, args.records))

    while True:
        if mode == "csv":
            payload = build_energy_live_payload_from_csv(
                supply_path=supply_path,
                demand_path=demand_path,
                out_records=out_records,
                stale_threshold_s=float(os.getenv("ECOAIMS_SENSOR_BRIDGE_STALE_S", "300")),
            )
        else:
            payload = {
                "source": f"sensor_bridge_{mode}",
                "timestamp": _iso_utc(),
                "is_stale": True,
                "file_ages_s": {},
                "solar": 0.0,
                "wind": 0.0,
                "grid": 0.0,
                "biofuel": 0.0,
                "battery": 0.0,
                "soc_pct": 60.0,
                "records": [],
                "errors": [f"unsupported_mode:{mode}"],
            }

        write_json_atomic(out_path, payload)
        if args.once or interval_s <= 0:
            return 0
        time.sleep(interval_s)


if __name__ == "__main__":
    raise SystemExit(main())

