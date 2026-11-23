from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
import json
import logging
import math
import os
from pathlib import Path
from threading import Lock, RLock
from typing import Any
from zoneinfo import ZoneInfo

import matplotlib

matplotlib.use(os.environ.get("MPLBACKEND", "Agg"))
import matplotlib.pyplot as plt
import pandas as pd
from precooling.config_store import PrecoolingConfigStore

logger = logging.getLogger(__name__)


from api.database import SessionLocal
from api.models import SimulationData

@dataclass
class DashboardThresholdConfig:
    """Konfigurasi threshold alert untuk dashboard monitoring."""

    battery_soc_low: float = 0.2
    unmet_load_high_kwh: float = 5.0
    total_cost_high: float = 200.0
    total_emission_high: float = 250.0
    renewable_fraction_low: float = 0.3


class DashboardMonitoringService:
    """Service dashboard untuk agregasi data forecast, dispatch, KPI, alert, dan artefak."""

    def __init__(
        self,
        end_use_cols: list[str] | None = None,
        thresholds: DashboardThresholdConfig | None = None,
        max_points: int = 720,
        artifact_dir: str = "output/dashboard",
    ):
        """Inisialisasi service dashboard monitoring."""
        self._end_use_cols = [str(c).strip().lower() for c in (end_use_cols or ["HVAC", "Lighting", "Pump"])]
        self._thresholds = thresholds or DashboardThresholdConfig()
        self._max_points = int(max(1, max_points))
        self._artifact_dir = Path(artifact_dir)
        self._forecast_history: dict[str, pd.DataFrame] = {}
        self._dispatch_history: dict[str, pd.DataFrame] = {}
        self._kpi_state: dict[str, dict[str, Any]] = {}
        self._alerts: dict[str, list[dict[str, Any]]] = {}
        self._last_export_status: dict[str, dict[str, Any]] = {}
        self._last_export_event: dict[str, Any] | None = None
        self._sensor_live_records_by_stream: dict[str, list[dict[str, Any]]] = {}
        self._lock = RLock()
        self._load_all_from_db()

    def ingest_live_energy_payload(self, payload: dict[str, Any]) -> None:
        if not isinstance(payload, dict):
            return
        sid = str(payload.get("stream_id") or "default").strip() or "default"
        raw_records = payload.get("records")
        if not isinstance(raw_records, list):
            return
        cleaned: list[dict[str, Any]] = []
        for item in raw_records:
            if isinstance(item, dict):
                cleaned.append(dict(item))
        with self._lock:
            self._sensor_live_records_by_stream[sid] = cleaned

    def _load_all_from_db(self):
        try:
            with SessionLocal() as db:
                for record in db.query(SimulationData).all():
                    key = record.id
                    if key.startswith("forecast_"):
                        sid = key.replace("forecast_", "")
                        self._forecast_history[sid] = pd.DataFrame(record.data)
                    elif key.startswith("dispatch_"):
                        sid = key.replace("dispatch_", "")
                        self._dispatch_history[sid] = pd.DataFrame(record.data)
                    elif key.startswith("kpi_"):
                        sid = key.replace("kpi_", "")
                        self._kpi_state[sid] = record.data
                    elif key.startswith("alerts_"):
                        sid = key.replace("alerts_", "")
                        self._alerts[sid] = record.data
        except Exception:
            logger.warning("Failed to load simulation data from DB", exc_info=True)

    def _save_to_db(self, prefix: str, stream_id: str, data: Any):
        try:
            with SessionLocal() as db:
                key = f"{prefix}_{stream_id}"
                record = db.query(SimulationData).filter(SimulationData.id == key).first()
                if record:
                    record.data = data
                else:
                    db.add(SimulationData(id=key, data=data))
                db.commit()
        except Exception:
            logger.warning(f"Failed to save {prefix} for {stream_id} to DB", exc_info=True)

    @staticmethod
    def _now_iso() -> str:
        """Menghasilkan timestamp UTC ISO 8601."""
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _normalize_record(record: dict[str, Any] | None) -> dict[str, Any]:
        """Menormalisasi key object agar konsisten lowercase."""
        if not record:
            return {}
        return {str(k).strip().lower(): v for k, v in record.items()}

    @staticmethod
    def _coerce_timestamp(value: Any) -> pd.Timestamp:
        """Mengonversi timestamp dengan fallback ke waktu sekarang UTC."""
        if value is None:
            return pd.Timestamp.utcnow().tz_localize(None)
        ts = pd.to_datetime(value, errors="coerce")
        if pd.isna(ts):
            return pd.Timestamp.utcnow().tz_localize(None)
        if isinstance(ts, pd.Timestamp) and ts.tz is not None:
            return ts.tz_convert("UTC").tz_localize(None)
        return ts

    def _append_frame(self, store: dict[str, pd.DataFrame], stream_id: str, row: dict[str, Any]) -> None:
        """Menambahkan satu row ke history dataframe stream dan menjaga window rolling."""
        existing = store.get(stream_id)
        row_df = pd.DataFrame([row])
        if existing is None or len(existing) == 0:
            # Inisialisasi frame dengan schema dari baris pertama
            merged = row_df.copy()
        else:
            all_cols = sorted(set(existing.columns) | set(row_df.columns))
            existing_aligned = existing.reindex(columns=all_cols)
            row_aligned = row_df.reindex(columns=all_cols)
            na_only_cols = [c for c in existing_aligned.columns if existing_aligned[c].isna().all()]
            if na_only_cols:
                existing_aligned = existing_aligned.astype({c: "object" for c in na_only_cols}, errors="ignore")
                row_aligned = row_aligned.astype({c: "object" for c in na_only_cols}, errors="ignore")
            row_values = row_aligned.iloc[0]
            keep_cols = [c for c in all_cols if c == "timestamp" or pd.notna(row_values[c])]
            row_aligned = row_aligned.reindex(columns=keep_cols)
            merged = pd.concat([existing_aligned, row_aligned], ignore_index=True)
        if len(merged) > self._max_points:
            merged = merged.tail(self._max_points).reset_index(drop=True)
        store[stream_id] = merged
        
        # Determine prefix based on the store
        prefix = "forecast" if store is self._forecast_history else "dispatch"
        
        # Only save primitive types by converting to dict
        data_to_save = merged.copy()
        if "timestamp" in data_to_save.columns:
            ts = pd.to_datetime(data_to_save["timestamp"], errors="coerce", utc=True)
            data_to_save["timestamp"] = ts.map(
                lambda v: v.tz_convert("UTC").tz_localize(None).strftime("%Y-%m-%dT%H:%M:%S") if pd.notna(v) else None
            )
        self._save_to_db(prefix, stream_id, data_to_save.to_dict(orient="records"))

    def _register_alert(
        self,
        stream_id: str,
        code: str,
        severity: str,
        message: str,
        context: dict[str, Any] | None = None,
    ) -> None:
        """Mencatat alert baru untuk stream."""
        alert = {
            "timestamp": self._now_iso(),
            "stream_id": stream_id,
            "code": str(code).strip().lower(),
            "severity": str(severity).strip().lower(),
            "message": message,
            "context": context or {},
        }
        bucket = self._alerts.setdefault(stream_id, [])
        bucket.append(alert)
        if len(bucket) > self._max_points:
            self._alerts[stream_id] = bucket[-self._max_points :]
        self._save_to_db("alerts", stream_id, self._alerts[stream_id])
        logger.warning("dashboard_alert stream_id=%s code=%s severity=%s msg=%s", stream_id, alert["code"], alert["severity"], message)

    def update_forecast(
        self,
        stream_id: str,
        actual_row: dict[str, Any] | None,
        forecast_row: dict[str, Any] | None,
    ) -> None:
        """Melakukan rolling update data forecast vs actual per end-use."""
        with self._lock:
            sid = str(stream_id or "default")
            actual = self._normalize_record(actual_row)
            forecast = self._normalize_record(forecast_row)
            timestamp = self._coerce_timestamp(actual.get("timestamp") or forecast.get("timestamp"))
            input_cols = {k for k in actual.keys() if k != "timestamp"} | {k for k in forecast.keys() if k != "timestamp"}
            all_cols = sorted(set(self._end_use_cols).intersection(input_cols) | input_cols)
            row: dict[str, Any] = {"timestamp": timestamp}
            for col in all_cols:
                a_val = pd.to_numeric(actual.get(col), errors="coerce")
                f_val = pd.to_numeric(forecast.get(col), errors="coerce")
                row[f"actual_{col}"] = float(a_val) if pd.notna(a_val) else None
                row[f"forecast_{col}"] = float(f_val) if pd.notna(f_val) else None
                if row[f"actual_{col}"] is None:
                    self._register_alert(
                        sid,
                        code="sensor_data_error",
                        severity="high",
                        message=f"actual value missing for {col}",
                        context={"field": col},
                    )
                if row[f"forecast_{col}"] is None:
                    self._register_alert(
                        sid,
                        code="forecast_null",
                        severity="medium",
                        message=f"forecast value missing for {col}",
                        context={"field": col},
                    )
            self._append_frame(self._forecast_history, sid, row)
            logger.info("dashboard_update_forecast stream_id=%s history_size=%s", sid, len(self._forecast_history.get(sid, [])))

    def update_dispatch(
        self,
        stream_id: str,
        dispatch_rows: list[dict[str, Any]] | pd.DataFrame | None,
        kpi: dict[str, Any] | None = None,
    ) -> None:
        """Melakukan rolling update dispatch schedule, KPI, dan evaluasi alert."""
        with self._lock:
            sid = str(stream_id or "default")
            if isinstance(dispatch_rows, pd.DataFrame):
                rows = dispatch_rows.to_dict(orient="records")
            else:
                rows = dispatch_rows or []
            for raw in rows:
                row = self._normalize_record(raw)
                row["timestamp"] = self._coerce_timestamp(row.get("timestamp"))
                self._append_frame(self._dispatch_history, sid, row)
                soc = pd.to_numeric(row.get("soc"), errors="coerce")
                unmet = pd.to_numeric(row.get("unmet_load_kwh"), errors="coerce")
                if pd.notna(soc) and float(soc) < self._thresholds.battery_soc_low:
                    self._register_alert(
                        sid,
                        code="battery_soc_low",
                        severity="high",
                        message=f"battery soc below threshold: {float(soc):.3f}",
                        context={"soc": float(soc), "threshold": self._thresholds.battery_soc_low},
                    )
                if pd.notna(unmet) and float(unmet) > self._thresholds.unmet_load_high_kwh:
                    self._register_alert(
                        sid,
                        code="unmet_load_high",
                        severity="high",
                        message=f"unmet load above threshold: {float(unmet):.3f}",
                        context={"unmet_load_kwh": float(unmet), "threshold": self._thresholds.unmet_load_high_kwh},
                    )
            if kpi:
                normalized_kpi = self._normalize_record(kpi)
                self._kpi_state[sid] = normalized_kpi
                self._save_to_db("kpi", sid, normalized_kpi)
                self._evaluate_kpi_alerts(sid, normalized_kpi)
            logger.info("dashboard_update_dispatch stream_id=%s history_size=%s", sid, len(self._dispatch_history.get(sid, [])))

    def _evaluate_kpi_alerts(self, stream_id: str, kpi: dict[str, Any]) -> None:
        """Memeriksa KPI terhadap threshold alert."""
        total_cost = pd.to_numeric(kpi.get("total_cost"), errors="coerce")
        total_emission = pd.to_numeric(kpi.get("total_emission"), errors="coerce")
        renewable_fraction = pd.to_numeric(kpi.get("renewable_fraction"), errors="coerce")
        if pd.notna(total_cost) and float(total_cost) > self._thresholds.total_cost_high:
            self._register_alert(
                stream_id,
                code="cost_high",
                severity="medium",
                message=f"total cost above threshold: {float(total_cost):.3f}",
                context={"total_cost": float(total_cost), "threshold": self._thresholds.total_cost_high},
            )
        if pd.notna(total_emission) and float(total_emission) > self._thresholds.total_emission_high:
            self._register_alert(
                stream_id,
                code="emission_high",
                severity="medium",
                message=f"total emission above threshold: {float(total_emission):.3f}",
                context={"total_emission": float(total_emission), "threshold": self._thresholds.total_emission_high},
            )
        if pd.notna(renewable_fraction) and float(renewable_fraction) < self._thresholds.renewable_fraction_low:
            self._register_alert(
                stream_id,
                code="renewable_fraction_low",
                severity="medium",
                message=f"renewable fraction below threshold: {float(renewable_fraction):.3f}",
                context={"renewable_fraction": float(renewable_fraction), "threshold": self._thresholds.renewable_fraction_low},
            )

    def _to_records(self, frame: pd.DataFrame | None) -> list[dict[str, Any]]:
        """Mengubah dataframe menjadi records JSON-friendly."""
        if frame is None or len(frame) == 0:
            return []
        out = frame.copy()
        if "timestamp" in out.columns:
            out["timestamp"] = pd.to_datetime(out["timestamp"], errors="coerce").dt.strftime("%Y-%m-%dT%H:%M:%S")
        out = out.astype(object).where(pd.notna(out), None)
        return out.to_dict(orient="records")

    def _build_series(self, frame: pd.DataFrame, prefixes: list[str]) -> dict[str, dict[str, list[float | None]]]:
        """Membangun struktur series per end-use berdasarkan prefix kolom."""
        series: dict[str, dict[str, list[float | None]]] = {}
        if frame is None or len(frame) == 0:
            return series
        ts = pd.to_datetime(frame["timestamp"], errors="coerce").dt.strftime("%Y-%m-%dT%H:%M:%S").tolist()
        for pref in prefixes:
            pref_cols = [c for c in frame.columns if c.startswith(pref)]
            for col in pref_cols:
                end_use = col.replace(pref, "")
                series.setdefault(end_use, {"timestamp": ts})
                values = pd.to_numeric(frame[col], errors="coerce")
                series[end_use][pref[:-1]] = [float(v) if pd.notna(v) else None for v in values]
        return series

    def get_forecast_payload(self, stream_id: str = "default") -> dict[str, Any]:
        """Mengambil payload dashboard forecast vs actual per end-use."""
        with self._lock:
            sid = str(stream_id or "default")
            frame = self._forecast_history.get(sid, pd.DataFrame())
            series = self._build_series(frame, prefixes=["actual_", "forecast_"])
            payload = {
                "stream_id": sid,
                "history_size": int(len(frame)),
                "series_by_end_use": series,
                "alerts": self._alerts.get(sid, []),
                "records": self._to_records(frame),
            }
            logger.info("dashboard_get_forecast stream_id=%s history_size=%s", sid, payload["history_size"])
            return payload

    def get_dispatch_payload(self, stream_id: str = "default") -> dict[str, Any]:
        """Mengambil payload dashboard dispatch energi dan dispatch per end-use."""
        with self._lock:
            sid = str(stream_id or "default")
            frame = self._dispatch_history.get(sid, pd.DataFrame())
            series_cols = [
                "demand_after_control_kwh",
                "renewable_used_kwh",
                "battery_charge_kwh",
                "battery_discharge_kwh",
                "pv_used_kwh",
                "wt_used_kwh",
                "grid_import_kwh",
                "grid_export_kwh",
                "curtailment_kwh",
                "soc",
                "unmet_load_kwh",
                "cost",
                "emission",
            ]
            ts = []
            if len(frame) > 0 and "timestamp" in frame.columns:
                ts = pd.to_datetime(frame["timestamp"], errors="coerce").dt.strftime("%Y-%m-%dT%H:%M:%S").tolist()
            energy_series = {}
            for col in series_cols:
                if col in frame.columns:
                    vals = pd.to_numeric(frame[col], errors="coerce")
                    energy_series[col] = [float(v) if pd.notna(v) else None for v in vals]
            end_use_series = {}
            end_use_cols = [c for c in frame.columns if c.startswith("dispatch_end_use_")]
            for col in end_use_cols:
                vals = pd.to_numeric(frame[col], errors="coerce")
                end_use_series[col.replace("dispatch_end_use_", "")] = [float(v) if pd.notna(v) else None for v in vals]
            payload = {
                "stream_id": sid,
                "history_size": int(len(frame)),
                "timestamp": ts,
                "dispatch_energy_series": energy_series,
                "dispatch_end_use_series": end_use_series,
                "alerts": self._alerts.get(sid, []),
                "records": self._to_records(frame),
            }
            logger.info("dashboard_get_dispatch stream_id=%s history_size=%s", sid, payload["history_size"])
            return payload

    def get_kpi_payload(
        self,
        stream_id: str = "default",
        period: str | None = None,
        tz: str | None = None,
        building_area_m2: float | None = None,
        include_by_zone: bool = False,
    ) -> dict[str, Any]:
        """Mengambil payload KPI dashboard beserta alert terbaru."""
        return self.get_kpi_payload_v2(
            stream_id=stream_id,
            period=period,
            tz=tz,
            building_area_m2=building_area_m2,
            include_by_zone=include_by_zone,
        )

    def get_kpi_payload_v2(
        self,
        *,
        stream_id: str = "default",
        period: str | None = None,
        tz: str | None = None,
        building_area_m2: float | None = None,
        include_by_zone: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            sid = str(stream_id or "default")
            try:
                use_period = str(period or os.getenv("ECOAIMS_KPI_PERIOD", "24h")).strip().lower() or "24h"
                tz_name = str(tz or os.getenv("ECOAIMS_KPI_TZ", os.getenv("ECOAIMS_TZ", "Asia/Jakarta"))).strip() or "Asia/Jakarta"
                zone = ZoneInfo(tz_name)
            except Exception:
                use_period = "24h"
                tz_name = "UTC"
                zone = ZoneInfo("UTC")
            delta = self._parse_kpi_period(use_period)
            area = self._resolve_building_area_m2(building_area_m2)

            end_utc = self._resolve_kpi_window_end_utc(sid)
            end_local = end_utc.astimezone(zone)
            start_local = end_local - delta
            start_utc = start_local.astimezone(timezone.utc)
            window = {
                "start_ts": start_local.isoformat(),
                "end_ts": end_local.isoformat(),
                "timezone": tz_name,
                "period": use_period,
            }

            kpi_raw = self._kpi_state.get(sid, {})
            kpi: dict[str, Any] = dict(kpi_raw) if isinstance(kpi_raw, dict) else {}

            actual_kwh, forecast_kwh, mape_pct = self._compute_forecast_kpis_for_window(
                sid=sid,
                start_utc=start_utc,
                end_utc=end_utc,
            )
            eui_numerator_source = "forecast_actual_window_kwh"
            if self._live_energy_enabled():
                live_kwh = self._compute_actual_kwh_from_live(sid=sid, start_utc=start_utc, end_utc=end_utc)
                if live_kwh > 0:
                    actual_kwh = float(live_kwh)
                    eui_numerator_source = "sensor_live_meter_kwh"
            eui = float(actual_kwh / max(area, 1e-9))
            eui = float(max(0.0, eui))

            def _is_finite_number(value: Any) -> bool:
                try:
                    return math.isfinite(float(value))
                except Exception:
                    return False

            kpi["eui_kwh_per_m2"] = float(eui)
            kpi["eui"] = float(eui)
            kpi["mape_pct"] = float(mape_pct)
            kpi["mape"] = float(mape_pct)
            kpi["eui_numerator_source"] = str(eui_numerator_source)

            renewable_source = "dispatch_kpi"
            renewable_val = kpi.get("renewable_fraction")
            if not _is_finite_number(renewable_val) or float(renewable_val) <= 0.0:
                dframe = self._dispatch_history.get(sid, pd.DataFrame())
                if isinstance(dframe, pd.DataFrame) and len(dframe) > 0 and "timestamp" in dframe.columns:
                    dts = pd.to_datetime(dframe["timestamp"], errors="coerce", utc=True)
                    dmask = (dts >= pd.Timestamp(start_utc)) & (dts <= pd.Timestamp(end_utc))
                    dsub = dframe.loc[dmask].copy()
                    ren = pd.to_numeric(dsub.get("renewable_used_kwh"), errors="coerce") if "renewable_used_kwh" in dsub.columns else None
                    grid = pd.to_numeric(dsub.get("grid_import_kwh"), errors="coerce") if "grid_import_kwh" in dsub.columns else None
                    if ren is not None and grid is not None:
                        ren_sum = float(pd.to_numeric(ren, errors="coerce").fillna(0.0).sum())
                        grid_sum = float(pd.to_numeric(grid, errors="coerce").fillna(0.0).sum())
                        denom = ren_sum + grid_sum
                        if denom > 1e-9:
                            renewable_val = max(0.0, min(1.0, ren_sum / denom))
                            renewable_source = "dispatch_series_renewable_used_vs_grid_import"
            if _is_finite_number(renewable_val):
                kpi["renewable_fraction"] = float(max(0.0, min(1.0, float(renewable_val))))
                kpi["renewable_fraction_source"] = str(renewable_source)

            if True:
                peak_kw = kpi.get("peak_load_kw")
                by_zone = kpi.get("by_zone")
                if not isinstance(by_zone, dict):
                    by_zone = {}
                by_zone[str(sid)] = {
                    "mape_pct": float(mape_pct),
                    "forecast_kwh": float(forecast_kwh),
                    "actual_kwh": float(actual_kwh),
                    "peak_kw": float(peak_kw) if peak_kw is not None else None,
                    "eui_kwh_per_m2": float(eui),
                }
                kpi["by_zone"] = by_zone

            meta = {
                "units": {
                    "peak_load_kw": "kW",
                    "total_emission": "kg",
                    "total_cost": "currency",
                    "renewable_fraction": "ratio",
                    "eui_kwh_per_m2": "kWh/m2",
                    "mape_pct": "%",
                    "forecast_kwh": "kWh",
                    "actual_kwh": "kWh",
                    "peak_kw": "kW",
                },
                "definitions": {
                    "eui_kwh_per_m2": "Total energi aktual (kWh) dalam window dibagi luas bangunan (m2).",
                    "mape_pct": "Mean Absolute Percentage Error (0-100) untuk forecast vs actual dalam window.",
                },
                "building_area_m2": float(area),
                "provenance": {
                    "forecast_history_size": int(len(self._forecast_history.get(sid, pd.DataFrame()))),
                    "dispatch_history_size": int(len(self._dispatch_history.get(sid, pd.DataFrame()))),
                    "live_energy_enabled": bool(self._live_energy_enabled()),
                },
            }

            payload = {
                "stream_id": sid,
                "window": window,
                "kpi": kpi,
                "eui_numerator_source": str(kpi.get("eui_numerator_source")),
                "alerts": self._alerts.get(sid, []),
                "meta": meta,
                "updated_at": self._now_iso(),
            }
            logger.info("dashboard_get_kpi_v2 stream_id=%s keys=%s", sid, sorted(payload["kpi"].keys()))
            return payload

    @staticmethod
    def _parse_kpi_period(value: str) -> timedelta:
        text = str(value or "").strip().lower()
        if text == "7d":
            return timedelta(days=7)
        return timedelta(hours=24)

    @staticmethod
    def _resolve_building_area_m2(value: float | None) -> float:
        area_candidates: list[float] = []
        if value is not None:
            try:
                area_candidates.append(float(value))
            except Exception:
                pass
        try:
            store = PrecoolingConfigStore()
            active = store.load_active()
            if active and getattr(active, "building", None):
                bl = active.building
                area = float(getattr(bl, "floor_area_m2", 0.0) or 0.0)
                if area > 0:
                    area_candidates.append(area)
        except Exception:
            pass
        raw = os.getenv("ECOAIMS_BUILDING_AREA_M2", "").strip()
        try:
            if raw:
                area_candidates.append(float(raw))
        except Exception:
            pass
        area = 0.0
        for a in area_candidates:
            if a and a > 0:
                area = float(a)
                break
        if area <= 0:
            area = 1000.0
        return float(area)

    def _resolve_kpi_window_end_utc(self, sid: str) -> datetime:
        if self._live_energy_enabled():
            live = self._read_live_energy_records(sid)
            if live:
                live_ts: list[pd.Timestamp] = []
                for item in live:
                    if not isinstance(item, dict):
                        continue
                    dt = self._parse_sensor_ts(item.get("timestamp"))
                    if dt is None:
                        continue
                    live_ts.append(dt)
                if live_ts:
                    mx = max(live_ts)
                    if pd.notna(mx):
                        return mx.to_pydatetime()

        candidates: list[pd.Timestamp] = []
        f = self._forecast_history.get(sid)
        if isinstance(f, pd.DataFrame) and len(f) > 0 and "timestamp" in f.columns:
            ts = pd.to_datetime(f["timestamp"], errors="coerce", utc=True)
            mx = ts.max()
            if pd.notna(mx):
                candidates.append(mx)
        d = self._dispatch_history.get(sid)
        if isinstance(d, pd.DataFrame) and len(d) > 0 and "timestamp" in d.columns:
            ts = pd.to_datetime(d["timestamp"], errors="coerce", utc=True)
            mx = ts.max()
            if pd.notna(mx):
                candidates.append(mx)
        if candidates:
            mx = max(candidates)
            return mx.to_pydatetime()
        return datetime.now(timezone.utc)

    @staticmethod
    def _live_energy_enabled() -> bool:
        return str(os.getenv("ECOAIMS_DISABLE_LIVE_ENERGY_FILE", "")).strip().lower() not in {"1", "true", "yes", "y", "on"}

    def _read_live_energy_records(self, stream_id: str) -> list[dict[str, Any]]:
        sid = str(stream_id or "default").strip()
        if not DashboardMonitoringService._live_energy_enabled():
            return []
        with self._lock:
            cached = self._sensor_live_records_by_stream.get(sid)
            if isinstance(cached, list) and cached:
                return list(cached)
        return DashboardMonitoringService._read_live_energy_records_from_files(sid)

    @staticmethod
    def _read_live_energy_records_from_files(stream_id: str) -> list[dict[str, Any]]:
        sid = str(stream_id or "default").strip()
        if not DashboardMonitoringService._live_energy_enabled():
            return []
        candidates: list[Path] = []
        if sid == "default":
            candidates = [
                Path("output").joinpath("energy_live.json"),
                Path("output").joinpath("dashboard").joinpath("energy_live.json"),
                Path("output").joinpath("dashboard").joinpath("latest_energy.json"),
            ]
        else:
            candidates = [
                Path("output").joinpath(f"energy_live.{sid}.json"),
                Path("output").joinpath("dashboard").joinpath(f"energy_live.{sid}.json"),
            ]
        for p in candidates:
            try:
                if p.exists():
                    raw = json.loads(p.read_text(encoding="utf-8"))
                    recs = raw.get("records") if isinstance(raw, dict) else None
                    if isinstance(recs, list):
                        return recs
            except Exception:
                continue
        return []

    @staticmethod
    def _parse_sensor_ts(value: Any) -> pd.Timestamp | None:
        try:
            ts = pd.to_datetime(value, errors="coerce", utc=True)
            if pd.isna(ts):
                return None
            return ts
        except Exception:
            return None

    def _compute_actual_kwh_from_live(self, *, sid: str, start_utc: datetime, end_utc: datetime) -> float:
        recs = self._read_live_energy_records(sid)
        if not recs:
            return 0.0
        total = 0.0
        for item in recs:
            if not isinstance(item, dict):
                continue
            ts = self._parse_sensor_ts(item.get("timestamp"))
            if ts is None:
                continue
            if not (pd.Timestamp(start_utc) <= ts <= pd.Timestamp(end_utc)):
                continue
            kwh = item.get("meter_kwh", item.get("consumption_kwh"))
            try:
                v = float(kwh)
            except Exception:
                v = None
            if v is None:
                continue
            total += float(max(0.0, v))
        return float(total)

    def _compute_forecast_kpis_for_window(
        self,
        *,
        sid: str,
        start_utc: datetime,
        end_utc: datetime,
    ) -> tuple[float, float, float]:
        frame = self._forecast_history.get(sid, pd.DataFrame())
        if not isinstance(frame, pd.DataFrame) or len(frame) == 0 or "timestamp" not in frame.columns:
            return 0.0, 0.0, 0.0
        ts = pd.to_datetime(frame["timestamp"], errors="coerce", utc=True)
        mask = (ts >= pd.Timestamp(start_utc)) & (ts <= pd.Timestamp(end_utc))
        sub = frame.loc[mask].copy()
        if len(sub) == 0:
            return 0.0, 0.0, 0.0
        end_uses = list(self._end_use_cols or [])
        preferred_cols = [c for c in end_uses if f"actual_{c}" in sub.columns and f"forecast_{c}" in sub.columns]

        def _pair_has_any_values(col: str) -> bool:
            a = pd.to_numeric(sub.get(f"actual_{col}"), errors="coerce")
            f = pd.to_numeric(sub.get(f"forecast_{col}"), errors="coerce")
            return bool((pd.notna(a).any() if a is not None else False) or (pd.notna(f).any() if f is not None else False))

        preferred_cols = [c for c in preferred_cols if _pair_has_any_values(c)]
        if not preferred_cols:
            dynamic_cols: list[str] = []
            for c in sub.columns:
                if not isinstance(c, str):
                    continue
                if c.startswith("actual_"):
                    suffix = c.replace("actual_", "", 1)
                    if suffix and f"forecast_{suffix}" in sub.columns:
                        dynamic_cols.append(suffix)
            dynamic_cols = sorted(set(dynamic_cols))
            dynamic_cols = [c for c in dynamic_cols if _pair_has_any_values(c)]
            if not dynamic_cols:
                return 0.0, 0.0, 0.0
            actual_cols = [f"actual_{c}" for c in dynamic_cols]
            forecast_cols = [f"forecast_{c}" for c in dynamic_cols]
        else:
            actual_cols = [f"actual_{c}" for c in preferred_cols]
            forecast_cols = [f"forecast_{c}" for c in preferred_cols]
        actual = pd.to_numeric(sub[actual_cols].sum(axis=1), errors="coerce")
        forecast = pd.to_numeric(sub[forecast_cols].sum(axis=1), errors="coerce")
        actual_total = float(pd.to_numeric(actual, errors="coerce").fillna(0.0).sum())
        forecast_total = float(pd.to_numeric(forecast, errors="coerce").fillna(0.0).sum())
        denom = actual.abs()
        valid = (pd.notna(actual) & pd.notna(forecast) & (denom > 1e-9))
        if not bool(valid.any()):
            return actual_total, forecast_total, 0.0
        ape = (actual[valid] - forecast[valid]).abs() / denom[valid]
        mape = float(ape.mean() * 100.0)
        if mape < 0:
            mape = 0.0
        if mape > 100:
            mape = 100.0
        return actual_total, forecast_total, float(mape)

    def get_health_payload(self, stream_id: str | None = None) -> dict[str, Any]:
        """Mengambil status kesehatan dashboard termasuk jumlah stream aktif dan status export terakhir."""
        with self._lock:
            active_streams = sorted(
                set(self._forecast_history.keys())
                | set(self._dispatch_history.keys())
                | set(self._kpi_state.keys())
                | set(self._alerts.keys())
            )
            selected_stream = str(stream_id).strip() if stream_id is not None else None
            if selected_stream:
                last_export = self._last_export_status.get(selected_stream)
            else:
                last_export = self._last_export_event
            payload = {
                "status": "ok",
                "active_stream_count": int(len(active_streams)),
                "active_streams": active_streams,
                "last_export_status": last_export,
                "updated_at": self._now_iso(),
            }
            logger.info(
                "dashboard_health active_stream_count=%s selected_stream=%s has_last_export=%s",
                payload["active_stream_count"],
                selected_stream,
                bool(last_export),
            )
            return payload

    def record_export_failure(
        self,
        stream_id: str,
        error_code: str,
        message: str,
        artifact_type: str | None = None,
        user: str | None = None,
        time_range: str | None = None,
    ) -> dict[str, Any]:
        """Mencatat status gagal export agar dapat dipantau dari endpoint health."""
        with self._lock:
            sid = str(stream_id or "default")
            failure = {
                "status": "error",
                "stream_id": sid,
                "artifact_type": str(artifact_type).strip().lower() if artifact_type is not None else None,
                "user": str(user).strip() if user is not None else None,
                "time_range": time_range,
                "error": {
                    "error_code": str(error_code).strip().lower(),
                    "message": str(message),
                },
                "exported_at": self._now_iso(),
            }
            self._last_export_status[sid] = failure
            self._last_export_event = failure
            logger.warning(
                "dashboard_export_failure_recorded stream_id=%s error_code=%s message=%s",
                sid,
                failure["error"]["error_code"],
                failure["error"]["message"],
            )
            return failure

    def export_certification_snapshot(self, stream_id: str, output_dir: str | None = None) -> dict[str, str]:
        """Mengekspor artefak dashboard JSON/CSV/PNG untuk audit GREENSHIP dan NZE."""
        with self._lock:
            sid = str(stream_id or "default")
            base = Path(output_dir) if output_dir else self._artifact_dir
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            target = base / sid / stamp
            target.mkdir(parents=True, exist_ok=True)
            forecast_df = self._forecast_history.get(sid, pd.DataFrame())
            dispatch_df = self._dispatch_history.get(sid, pd.DataFrame())
            kpi = self._kpi_state.get(sid, {})
            alerts = self._alerts.get(sid, [])
            forecast_csv = target / "forecast.csv"
            dispatch_csv = target / "dispatch.csv"
            kpi_json = target / "kpi.json"
            alerts_json = target / "alerts.json"
            snapshot_json = target / "snapshot.json"
            forecast_df.to_csv(forecast_csv, index=False)
            dispatch_df.to_csv(dispatch_csv, index=False)
            kpi_json.write_text(json.dumps(kpi, ensure_ascii=False, indent=2), encoding="utf-8")
            alerts_json.write_text(json.dumps(alerts, ensure_ascii=False, indent=2), encoding="utf-8")
            snapshot = {
                "stream_id": sid,
                "generated_at": self._now_iso(),
                "forecast_history_size": int(len(forecast_df)),
                "dispatch_history_size": int(len(dispatch_df)),
                "kpi": kpi,
                "alert_count": int(len(alerts)),
            }
            snapshot_json.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
            plot_paths = self._export_plots(target=target, forecast_df=forecast_df, dispatch_df=dispatch_df)
            out = {
                "forecast_csv": str(forecast_csv),
                "dispatch_csv": str(dispatch_csv),
                "kpi_json": str(kpi_json),
                "alerts_json": str(alerts_json),
                "snapshot_json": str(snapshot_json),
                **plot_paths,
            }
            export_status = {
                "status": "success",
                "stream_id": sid,
                "file_path": str(snapshot_json),
                "artifact_count": len(out),
                "artifacts": out,
                "error": None,
                "exported_at": self._now_iso(),
            }
            self._last_export_status[sid] = export_status
            self._last_export_event = export_status
            logger.info("dashboard_export_snapshot stream_id=%s path=%s", sid, target)
            return out

    def _export_plots(self, target: Path, forecast_df: pd.DataFrame, dispatch_df: pd.DataFrame) -> dict[str, str]:
        """Mengekspor visualisasi PNG untuk forecast, dispatch energi, dan battery SOC."""
        out: dict[str, str] = {}
        if len(forecast_df) > 0 and "timestamp" in forecast_df.columns:
            cols = [c for c in forecast_df.columns if c.startswith("actual_") or c.startswith("forecast_")]
            if cols:
                plt.figure(figsize=(12, 5))
                x = pd.to_datetime(forecast_df["timestamp"], errors="coerce")
                for col in cols:
                    plt.plot(x, pd.to_numeric(forecast_df[col], errors="coerce"), label=col)
                plt.legend(loc="best")
                plt.title("Forecast vs Actual per End-Use")
                plt.tight_layout()
                forecast_png = target / "forecast_timeseries.png"
                plt.savefig(forecast_png, dpi=150)
                plt.close()
                out["forecast_plot_png"] = str(forecast_png)
        if len(dispatch_df) > 0 and "timestamp" in dispatch_df.columns:
            x = pd.to_datetime(dispatch_df["timestamp"], errors="coerce")
            energy_cols = [c for c in ["renewable_used_kwh", "grid_import_kwh", "battery_discharge_kwh", "biofuel_kwh", "curtailment_kwh"] if c in dispatch_df.columns]
            if energy_cols:
                plt.figure(figsize=(12, 5))
                for col in energy_cols:
                    plt.plot(x, pd.to_numeric(dispatch_df[col], errors="coerce"), label=col)
                plt.legend(loc="best")
                plt.title("Dispatch Energy")
                plt.tight_layout()
                dispatch_png = target / "dispatch_energy.png"
                plt.savefig(dispatch_png, dpi=150)
                plt.close()
                out["dispatch_plot_png"] = str(dispatch_png)
            if "soc" in dispatch_df.columns:
                plt.figure(figsize=(12, 4))
                plt.plot(x, pd.to_numeric(dispatch_df["soc"], errors="coerce"), label="soc")
                plt.axhline(self._thresholds.battery_soc_low, linestyle="--")
                plt.legend(loc="best")
                plt.title("Battery SOC")
                plt.tight_layout()
                soc_png = target / "battery_soc.png"
                plt.savefig(soc_png, dpi=150)
                plt.close()
                out["battery_soc_plot_png"] = str(soc_png)
        return out

    def reset_stream(self, stream_id: str) -> dict[str, int]:
        with self._lock:
            sid = str(stream_id or "default")
            removed = 0
            if sid in self._forecast_history:
                del self._forecast_history[sid]
                removed += 1
            if sid in self._dispatch_history:
                del self._dispatch_history[sid]
                removed += 1
            if sid in self._kpi_state:
                del self._kpi_state[sid]
                removed += 1
            if sid in self._alerts:
                del self._alerts[sid]
                removed += 1
            try:
                with SessionLocal() as db:
                    for prefix in ("forecast", "dispatch", "kpi", "alerts"):
                        key = f"{prefix}_{sid}"
                        db.query(SimulationData).filter(SimulationData.id == key).delete()
                    db.commit()
            except Exception:
                logger.warning("reset_stream_db_cleanup_failed stream_id=%s", sid, exc_info=True)
            return {"removed_buckets": removed}

    def trim_stream_before(self, stream_id: str, cutoff_ts: datetime) -> dict[str, int]:
        with self._lock:
            sid = str(stream_id or "default")
            cutoff = pd.Timestamp(cutoff_ts, tz="UTC")
            f_len = 0
            d_len = 0
            f = self._forecast_history.get(sid)
            if isinstance(f, pd.DataFrame) and len(f) > 0 and "timestamp" in f.columns:
                ts = pd.to_datetime(f["timestamp"], errors="coerce", utc=True)
                sub = f.loc[ts >= cutoff].copy()
                self._forecast_history[sid] = sub
                f_len = int(len(sub))
                self._save_to_db("forecast", sid, sub.to_dict(orient="records"))
            d = self._dispatch_history.get(sid)
            if isinstance(d, pd.DataFrame) and len(d) > 0 and "timestamp" in d.columns:
                ts = pd.to_datetime(d["timestamp"], errors="coerce", utc=True)
                sub = d.loc[ts >= cutoff].copy()
                self._dispatch_history[sid] = sub
                d_len = int(len(sub))
                self._save_to_db("dispatch", sid, sub.to_dict(orient="records"))
            return {"forecast_len": f_len, "dispatch_len": d_len}
