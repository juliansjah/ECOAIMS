from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from fastapi import Body, FastAPI, HTTPException, Query
from pydantic import BaseModel


class AlertCheckPayload(BaseModel):
    soc: float
    re_generation: float
    demand: float
    grid_availability: bool = True
    grid_cost: str = "low"


def register_monitoring_dashboard_routes(
    app: FastAPI,
    *,
    contract_version: str,
    contract_hash: str,
    alert_manager: Any,
) -> Callable[..., dict[str, Any]]:
    def _sanitize_stream_id(stream_id: str) -> str:
        raw = str(stream_id or "").strip()
        if not raw:
            return "default"
        out = []
        for ch in raw:
            if ch.isalnum() or ch in {"_", "-"}:
                out.append(ch.lower())
            else:
                out.append("_")
        token = "".join(out).strip("_")
        return (token or "default")[:80]

    def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)

    def _live_energy_enabled() -> bool:
        return str(os.getenv("ECOAIMS_DISABLE_LIVE_ENERGY_FILE", "")).strip().lower() not in {"1", "true", "yes", "y", "on"}

    def _clamp_soc_pct(value: float) -> float:
        try:
            v = float(value)
        except Exception:
            v = 60.0
        return min(80.0, max(20.0, v))

    def _read_live_energy_point(stream_id: str) -> dict[str, Any] | None:
        sid = _sanitize_stream_id(stream_id)
        store = getattr(app.state, "energy_live_payload_by_stream", None)
        if isinstance(store, dict):
            raw = store.get(sid)
            if isinstance(raw, dict):
                return raw
        if sid == "default":
            override = getattr(app.state, "energy_live_payload", None)
            if isinstance(override, dict):
                return override
        if not _live_energy_enabled():
            return None
        candidate_paths = []
        if sid == "default":
            candidate_paths = [
                Path("output").joinpath("energy_live.json"),
                Path("output").joinpath("dashboard").joinpath("energy_live.json"),
                Path("output").joinpath("dashboard").joinpath("latest_energy.json"),
            ]
        else:
            candidate_paths = [
                Path("output").joinpath(f"energy_live.{sid}.json"),
                Path("output").joinpath("dashboard").joinpath(f"energy_live.{sid}.json"),
            ]
        for p in candidate_paths:
            try:
                if p.exists():
                    raw = json.loads(p.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        return raw
            except Exception:
                continue
        return None

    def _parse_sensor_timestamp(value: Any) -> datetime | None:
        if value is None:
            return None
        if isinstance(value, (int, float)):
            v = float(value)
            if v > 10_000_000_000:
                v = v / 1000.0
            try:
                return datetime.fromtimestamp(v, tz=timezone.utc)
            except Exception:
                return None
        if isinstance(value, str):
            s = value.strip()
            if not s:
                return None
            if s.endswith("Z"):
                s = s[:-1] + "+00:00"
            try:
                dt = datetime.fromisoformat(s)
            except Exception:
                return None
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        return None

    def _normalize_energy_live(payload: dict[str, Any], *, source: str, stream_id: str, max_records: int) -> dict[str, Any]:
        now = datetime.now(timezone.utc).replace(microsecond=0)
        out: dict[str, Any] = {
            "source": str(payload.get("source") or source),
            "timestamp": now.isoformat(),
            "stream_id": str(payload.get("stream_id") or stream_id),
        }
        for k in ["solar", "wind", "grid", "biofuel", "battery", "soc_pct", "battery_status"]:
            if k in payload:
                out[k] = payload.get(k)
        raw_records = payload.get("records")
        if isinstance(raw_records, list) and raw_records:
            parsed: list[tuple[datetime, dict[str, Any]]] = []
            for item in raw_records:
                if not isinstance(item, dict):
                    continue
                dt = _parse_sensor_timestamp(item.get("timestamp"))
                if dt is None:
                    continue
                parsed.append((dt, item))
            parsed.sort(key=lambda x: x[0])
            if parsed:
                trimmed = parsed[-max_records:]
                out_records: list[dict[str, Any]] = []
                for dt, item in trimmed:
                    d = dict(item)
                    d["timestamp"] = dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()
                    if "stream_id" not in d:
                        d["stream_id"] = out["stream_id"]
                    out_records.append(d)
                out["records"] = out_records
                last = out_records[-1]
                for k in ["solar", "wind", "grid", "biofuel", "battery", "soc_pct", "battery_status"]:
                    if k in last and k not in out:
                        out[k] = last.get(k)
        return out

    def _ingest_energy_live(
        payload: dict[str, Any],
        *,
        stream_id: str,
        source: str,
        write_file: bool,
        max_records: int,
    ) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail={"ok": False, "error": "payload_must_be_object"})
        sid = _sanitize_stream_id(stream_id)
        normalized = _normalize_energy_live(payload, source=str(source or "sensor_push"), stream_id=sid, max_records=int(max_records))
        if not hasattr(app.state, "energy_live_payload_by_stream") or not isinstance(getattr(app.state, "energy_live_payload_by_stream"), dict):
            app.state.energy_live_payload_by_stream = {}
        app.state.energy_live_payload_by_stream[sid] = normalized
        if sid == "default":
            app.state.energy_live_payload = normalized
        dashboard_service = getattr(app.state, "dashboard_service", None)
        if dashboard_service is not None and hasattr(dashboard_service, "ingest_live_energy_payload"):
            try:
                dashboard_service.ingest_live_energy_payload(normalized)
            except Exception:
                pass
        wrote = False
        out_path: str | None = None
        if bool(write_file):
            if sid == "default":
                _atomic_write_json(Path("output").joinpath("energy_live.json"), normalized)
                out_path = "output/energy_live.json"
            else:
                _atomic_write_json(Path("output").joinpath(f"energy_live.{sid}.json"), normalized)
                out_path = f"output/energy_live.{sid}.json"
            wrote = True
        return {
            "ok": True,
            "ts": int(datetime.now(timezone.utc).timestamp()),
            "live_energy_file_enabled": bool(_live_energy_enabled()),
            "written": bool(wrote),
            "path": out_path,
            "stream_id": sid,
        }

    @app.post("/api/sensors/energy-live")
    def ingest_energy_live(
        payload: dict[str, Any] = Body(...),
        stream_id: str = Query(default="default"),
        source: str = Query(default="sensor_push"),
        write_file: bool = Query(default=True),
        max_records: int = Query(default=500, ge=1, le=10_000),
    ) -> dict[str, Any]:
        return _ingest_energy_live(
            payload,
            stream_id=stream_id,
            source=source,
            write_file=write_file,
            max_records=max_records,
        )

    @app.post("/api/sensors/energy-live/{floor}/{zone}")
    def ingest_energy_live_by_scope(
        floor: int,
        zone: str,
        payload: dict[str, Any] = Body(...),
        source: str = Query(default="sensor_push"),
        write_file: bool = Query(default=True),
        max_records: int = Query(default=500, ge=1, le=10_000),
    ) -> dict[str, Any]:
        fl = int(floor)
        if fl not in {1, 2, 3, 4}:
            raise HTTPException(status_code=400, detail={"ok": False, "error": "invalid_floor"})
        z = str(zone or "").strip().lower()
        if z in {"a", "b", "c"}:
            sid = f"floor{fl}_{z}"
            return _ingest_energy_live(payload, stream_id=sid, source=source, write_file=write_file, max_records=max_records)
        if z in {"all", "abc"}:
            results = []
            for zk in ["a", "b", "c"]:
                sid = f"floor{fl}_{zk}"
                results.append(_ingest_energy_live(payload, stream_id=sid, source=source, write_file=write_file, max_records=max_records))
            return {"ok": True, "ts": int(datetime.now(timezone.utc).timestamp()), "floor": fl, "zone": "all", "results": results}
        raise HTTPException(status_code=400, detail={"ok": False, "error": "invalid_zone"})

    @app.get("/api/sensors/energy-live")
    def get_ingested_energy_live(stream_id: str = Query(default="default")) -> dict[str, Any]:
        sid = _sanitize_stream_id(stream_id)
        live = _read_live_energy_point(sid)
        return {
            "ok": True,
            "live_energy_file_enabled": bool(_live_energy_enabled()),
            "stream_id": sid,
            "data": live,
        }

    @app.get("/api/energy-data")
    def api_energy_data(stream_id: str = Query(default="default"), limit: int = Query(default=12, ge=1, le=200)):
        now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        sid = _sanitize_stream_id(stream_id)
        live = _read_live_energy_point(sid)
        source = "simulated"
        solar_max = 100.0
        wind_max = 150.0
        grid_max = 100.0
        biofuel_max = 50.0
        battery_max = 200.0
        sid = sid
        limit_i = int(limit)

        solar_val = 95.0
        wind_val = 7.0
        grid_val = 55.0
        bio_val = 45.0
        batt_val = -16.0
        soc_pct = 60.0
        batt_status = "Charging"
        records: list[dict[str, Any]] = []

        if isinstance(live, dict):
            source = str(live.get("source") or "sensor_live")

            live_records = live.get("records")
            if isinstance(live_records, list) and live_records:
                parsed: list[tuple[datetime, dict[str, Any]]] = []
                for item in live_records:
                    if not isinstance(item, dict):
                        continue
                    dt = _parse_sensor_timestamp(item.get("timestamp"))
                    if dt is None:
                        continue
                    parsed.append((dt, item))
                parsed.sort(key=lambda x: x[0])
                parsed = parsed[-limit_i:]
                if parsed:
                    now = parsed[-1][0].replace(second=0, microsecond=0)
                    last = parsed[-1][1]
                    solar_val = float(last.get("solar", live.get("solar", solar_val)))
                    wind_val = float(last.get("wind", live.get("wind", wind_val)))
                    grid_val = float(last.get("grid", live.get("grid", grid_val)))
                    bio_val = float(last.get("biofuel", live.get("biofuel", bio_val)))
                    batt_val = float(last.get("battery", live.get("battery", batt_val)))
                    soc_pct = _clamp_soc_pct(float(last.get("soc_pct", live.get("soc_pct", soc_pct))))
                    batt_status = str(last.get("battery_status") or live.get("battery_status") or ("Charging" if batt_val < 0 else "Discharging"))
                    for dt, item in parsed:
                        records.append(
                            {
                                "timestamp": dt.astimezone(timezone.utc).replace(microsecond=0).isoformat(),
                                "solar": float(item.get("solar", solar_val)),
                                "wind": float(item.get("wind", wind_val)),
                                "battery": float(item.get("battery", batt_val)),
                                "grid": float(item.get("grid", grid_val)),
                                "biofuel": float(item.get("biofuel", bio_val)),
                                "soc_pct": _clamp_soc_pct(float(item.get("soc_pct", soc_pct))),
                                "stream_id": sid,
                            }
                        )

        if records and len(records) < limit_i:
            try:
                first_dt = datetime.fromisoformat(str(records[0].get("timestamp")).replace("Z", "+00:00"))
                if first_dt.tzinfo is None:
                    first_dt = first_dt.replace(tzinfo=timezone.utc)
                first_dt = first_dt.astimezone(timezone.utc).replace(second=0, microsecond=0)
            except Exception:
                first_dt = now.astimezone(timezone.utc).replace(second=0, microsecond=0)
            missing = int(limit_i - len(records))
            pad: list[dict[str, Any]] = []
            for i in range(missing):
                ts = first_dt - timedelta(minutes=(missing - i))
                pad.append(
                    {
                        "timestamp": ts.isoformat(),
                        "solar": solar_val,
                        "wind": wind_val,
                        "battery": batt_val,
                        "grid": grid_val,
                        "biofuel": bio_val,
                        "soc_pct": _clamp_soc_pct(soc_pct),
                        "stream_id": sid,
                    }
                )
            records = pad + records

            if not records:
                dt = _parse_sensor_timestamp(live.get("timestamp") or live.get("ts"))
                if dt is not None:
                    now = dt.replace(second=0, microsecond=0)
                solar_val = float(live.get("solar", solar_val))
                wind_val = float(live.get("wind", wind_val))
                grid_val = float(live.get("grid", grid_val))
                bio_val = float(live.get("biofuel", bio_val))
                batt_val = float(live.get("battery", batt_val))
                soc_pct = _clamp_soc_pct(float(live.get("soc_pct", soc_pct)))
                batt_status = str(live.get("battery_status") or ("Charging" if batt_val < 0 else "Discharging"))
                records.append(
                    {
                        "timestamp": now.astimezone(timezone.utc).replace(microsecond=0).isoformat(),
                        "solar": solar_val,
                        "wind": wind_val,
                        "battery": batt_val,
                        "grid": grid_val,
                        "biofuel": bio_val,
                        "soc_pct": _clamp_soc_pct(soc_pct),
                        "stream_id": sid,
                    }
                )

        if not records:
            for i in range(limit_i):
                ts = now - timedelta(minutes=(limit_i - 1 - i))
                records.append(
                    {
                        "timestamp": ts.isoformat(),
                        "solar": solar_val,
                        "wind": wind_val,
                        "battery": batt_val,
                        "grid": grid_val,
                        "biofuel": bio_val,
                        "soc_pct": _clamp_soc_pct(soc_pct),
                        "stream_id": sid,
                    }
                )

        battery_capacity_kwh = 100.0
        battery_soc_pct = float(_clamp_soc_pct(soc_pct))
        battery_soc = battery_soc_pct / 100.0
        battery_energy_kwh = battery_soc * battery_capacity_kwh
        return {
            "contract_manifest_id": "energy_data_contract",
            "contract_manifest_version": contract_version,
            "contract_manifest_hash": contract_hash,
            "timestamp": now.isoformat(),
            "source": source,
            "stream_id": sid,
            "data_available": True,
            "solar": {"value": solar_val, "max": solar_max, "source": source},
            "wind": {"value": wind_val, "max": wind_max, "source": source},
            "grid": {"value": grid_val, "max": grid_max, "source": source},
            "biofuel": {"value": bio_val, "max": biofuel_max, "source": source},
            "battery": {
                "value": batt_val,
                "max": battery_max,
                "status": batt_status,
                "soc_pct": battery_soc_pct,
                "soc": battery_soc,
                "energy_kwh": battery_energy_kwh,
                "capacity_kwh": battery_capacity_kwh,
                "source": source,
            },
            "battery_status": batt_status,
            "battery_energy_kwh": battery_energy_kwh,
            "battery_capacity_kwh": battery_capacity_kwh,
            "battery_soc_pct": battery_soc_pct,
            "records": records,
            "applied_limit": int(limit),
            "returned_records_len": int(len(records)),
            "available_records_len": int(len(records)),
            "trimmed": False,
        }

    @app.get("/dashboard/state")
    def dashboard_state(stream_id: str = Query(default="default")):
        data = api_energy_data(stream_id=stream_id, limit=12)
        batt = data.get("battery") if isinstance(data, dict) else {}
        solar = data.get("solar") if isinstance(data, dict) else {}
        wind = data.get("wind") if isinstance(data, dict) else {}
        grid = data.get("grid") if isinstance(data, dict) else {}
        bio = data.get("biofuel") if isinstance(data, dict) else {}

        def _num(x, d=0.0):
            try:
                return float(x)
            except Exception:
                return float(d)

        pv_power = _num(solar.get("value"))
        wind_power = _num(wind.get("value"))
        grid_import = max(0.0, _num(grid.get("value")))
        grid_export = max(0.0, _num(grid.get("grid_export"), 0.0))
        biofuel_power = _num(bio.get("value"))
        battery_power = _num(batt.get("value"))
        load_kw = max(0.0, pv_power + wind_power + biofuel_power + grid_import + max(0.0, battery_power))
        capacity_kwh = _num(batt.get("capacity_kwh"), 100.0)
        soc_pct = _num(batt.get("soc_pct"), 60.0)
        energy_kwh = _num(batt.get("energy_kwh"), (soc_pct / 100.0) * capacity_kwh)
        status = batt.get("status") if isinstance(batt.get("status"), str) else "Unknown"
        denom = max(1e-9, load_kw)
        mix_kw = {
            "solar_pv": pv_power,
            "wind_turbine": wind_power,
            "pln_grid": grid_import,
            "biofuel": biofuel_power,
            "battery": max(0.0, battery_power),
        }
        mix_pct = {
            "solar_pv": (pv_power / denom) * 100.0,
            "wind_turbine": (wind_power / denom) * 100.0,
            "pln_grid": (grid_import / denom) * 100.0,
            "biofuel": (biofuel_power / denom) * 100.0,
            "battery": (max(0.0, battery_power) / denom) * 100.0,
        }
        return {
            "contract_manifest_id": "dashboard_state_contract",
            "contract_manifest_version": contract_version,
            "contract_manifest_hash": contract_hash,
            "timestamp": data.get("timestamp"),
            "source": data.get("source"),
            "data_available": True,
            "pv_power": pv_power,
            "wind_power": wind_power,
            "grid_import": grid_import,
            "grid_export": grid_export,
            "biofuel_power": biofuel_power,
            "battery_soc_pct": soc_pct,
            "battery_capacity_kwh": capacity_kwh,
            "battery_energy_kwh": energy_kwh,
            "battery_status": status,
            "energy_mix_kw": mix_kw,
            "energy_mix_pct": mix_pct,
        }

    @app.post("/dashboard/alerts/check")
    def check_system_alerts(payload: AlertCheckPayload):
        system_state = {
            "soc": payload.soc,
            "re_generation": payload.re_generation,
            "demand": payload.demand,
            "grid_availability": payload.grid_availability,
            "grid_cost": payload.grid_cost,
        }
        active_alerts = alert_manager.check_conditions(system_state)
        play_sound = alert_manager.get_audio_trigger()
        return {
            "contract_manifest_id": "dashboard_alerts_contract",
            "contract_manifest_version": contract_version,
            "contract_manifest_hash": contract_hash,
            "status": "ok",
            "alerts": active_alerts,
            "play_sound": play_sound,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    return api_energy_data
