from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from threading import RLock
from typing import Any

import numpy as np
import pandas as pd

from ai_models.forecasting import MultiEndUseForecaster
from optimizer.adaptive_control import AdaptiveDispatchOptimizer, OptimizerConfig

logger = logging.getLogger(__name__)


class CalibrationTestingCertificationService:
    def __init__(
        self,
        end_use_cols: list[str] | None = None,
        renewable_cols: list[str] | None = None,
        artifact_dir: str = "output/calibration",
        dashboard_service: Any | None = None,
    ):
        self._end_use_cols = [str(c).strip().lower() for c in (end_use_cols or ["HVAC", "Lighting", "Pump"])]
        self._renewable_cols = [str(c).strip().lower() for c in (renewable_cols or ["PV_potential_kWh", "WT_potential_kWh"])]
        self._artifact_dir = Path(artifact_dir)
        self._dashboard_service = dashboard_service
        self._calibration_status: dict[str, dict[str, Any]] = {}
        self._calibration_logs: list[dict[str, Any]] = []
        self._test_logs: list[dict[str, Any]] = []
        self._export_logs: list[dict[str, Any]] = []
        self._last_export_status: dict[str, Any] | None = None
        self._calibration_summary_cache: dict[str, Any] = {}
        self._testing_summary_cache: dict[str, Any] = {}
        self._health_summary_cache: dict[str, Any] = {}
        self._last_health_error_alert_signature: tuple[str, ...] | None = None
        self._lock = RLock()
        with self._lock:
            self._refresh_health_snapshot_locked()

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _normalize_sensor_name(sensor_name: str) -> str:
        return str(sensor_name).strip().lower()

    @staticmethod
    def _safe_list(values: pd.Series) -> list[float | None]:
        out: list[float | None] = []
        for item in values:
            val = pd.to_numeric(item, errors="coerce")
            out.append(float(val) if pd.notna(val) else None)
        return out

    @staticmethod
    def _to_iso_utc(value: Any) -> str | None:
        if value is None:
            return None
        if isinstance(value, datetime):
            dt = value.astimezone(timezone.utc) if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
            return dt.isoformat()
        text = str(value).strip()
        if not text:
            return None
        if text.endswith("Z"):
            text = f"{text[:-1]}+00:00"
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            ts = pd.to_datetime(text, errors="coerce", utc=True)
            if pd.isna(ts):
                return None
            return ts.to_pydatetime().astimezone(timezone.utc).isoformat()
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()

    @staticmethod
    def _status_priority(value: str) -> int:
        norm = str(value).strip().lower()
        if norm == "error":
            return 0
        if norm == "calibrated":
            return 1
        return 99

    def _build_status_by_sensor_locked(self) -> dict[str, dict[str, Any]]:
        status_by_sensor: dict[str, dict[str, Any]] = {}
        for sensor, state in self._calibration_status.items():
            status_by_sensor[sensor] = {
                "status": "calibrated",
                "last_time": self._to_iso_utc(state.get("calibrated_at")),
            }
        for event in self._calibration_logs:
            sensor = str(event.get("sensor", "")).strip().lower()
            if not sensor:
                continue
            event_status = str(event.get("status", "")).strip().lower()
            if event_status == "error":
                status_by_sensor[sensor] = {
                    "status": "error",
                    "last_time": self._to_iso_utc(event.get("timestamp")),
                }
            elif event_status == "success" and sensor not in status_by_sensor:
                status_by_sensor[sensor] = {
                    "status": "calibrated",
                    "last_time": self._to_iso_utc(event.get("timestamp")),
                }
        return {
            sensor: data
            for sensor, data in sorted(
                status_by_sensor.items(),
                key=lambda item: (self._status_priority(item[1].get("status", "")), item[0]),
            )
        }

    def _refresh_health_snapshot_locked(self) -> None:
        now = self._now_iso()
        status_by_sensor = self._build_status_by_sensor_locked()
        calibration_summary = {
            "status": "ok",
            "sensor_count": int(len(self._calibration_status)),
            "sensors": sorted(self._calibration_status.keys()),
            "status_by_sensor": status_by_sensor,
            "calibration_status": deepcopy(self._calibration_status),
            "calibration_logs": deepcopy(self._calibration_logs[-200:]),
            "updated_at": now,
        }
        testing_summary = {
            "status": "ok",
            "test_case_count": int(len(self._test_logs)),
            "test_logs": deepcopy(self._test_logs[-200:]),
            "last_export_status": deepcopy(self._last_export_status),
            "updated_at": now,
        }
        health_summary = {
            "status": "ok",
            "timestamp": now,
            "stream_id": None,
            "last_export_status": deepcopy(self._last_export_status),
            "calibration_summary": {
                "sensor_count": calibration_summary["sensor_count"],
                "sensors": calibration_summary["sensors"],
                "status_by_sensor": deepcopy(calibration_summary["status_by_sensor"]),
                "updated_at": now,
            },
            "test_summary": {
                "test_case_count": testing_summary["test_case_count"],
                "updated_at": now,
            },
        }
        self._calibration_summary_cache = calibration_summary
        self._testing_summary_cache = testing_summary
        self._health_summary_cache = health_summary

    @property
    def last_export_status(self) -> dict[str, Any] | None:
        return self._last_export_status

    def get_calibration_summary(self) -> dict[str, Any]:
        with self._lock:
            return deepcopy(self._calibration_summary_cache)

    def calibrate_sensor(
        self,
        sensor_name: str,
        raw_values: list[Any] | pd.Series,
        reference_values: list[Any] | pd.Series,
        method: str = "auto",
    ) -> dict[str, Any]:
        with self._lock:
            sensor = self._normalize_sensor_name(sensor_name)
            raw = pd.to_numeric(pd.Series(raw_values), errors="coerce")
            ref = pd.to_numeric(pd.Series(reference_values), errors="coerce")
            aligned = pd.DataFrame({"raw": raw, "ref": ref}).dropna()
            if len(aligned) < 2:
                message = f"insufficient valid samples for sensor '{sensor}'"
                event = {
                    "timestamp": self._now_iso(),
                    "sensor": sensor,
                    "status": "error",
                    "method": method,
                    "message": message,
                }
                self._calibration_logs.append(event)
                self._refresh_health_snapshot_locked()
                raise ValueError(message)
            selected_method = str(method).strip().lower()
            if selected_method not in {"auto", "offset", "scale", "regression"}:
                message = "method must be auto, offset, scale, or regression"
                event = {
                    "timestamp": self._now_iso(),
                    "sensor": sensor,
                    "status": "error",
                    "method": selected_method,
                    "message": message,
                }
                self._calibration_logs.append(event)
                self._refresh_health_snapshot_locked()
                raise ValueError(message)
            x = aligned["raw"].astype(float).to_numpy()
            y = aligned["ref"].astype(float).to_numpy()
            chosen = selected_method
            if chosen == "auto":
                if len(x) >= 3 and np.nanstd(x) > 1e-9:
                    chosen = "regression"
                else:
                    chosen = "offset"
            slope = 1.0
            intercept = 0.0
            if chosen == "offset":
                intercept = float(np.nanmean(y - x))
            elif chosen == "scale":
                denominator = np.nanmean(np.abs(x))
                if abs(denominator) <= 1e-9:
                    slope = 1.0
                else:
                    slope = float(np.nanmean(y) / denominator)
                intercept = float(np.nanmean(y - slope * x))
            else:
                fit = np.polyfit(x, y, 1)
                slope = float(fit[0])
                intercept = float(fit[1])
            y_hat = slope * x + intercept
            mae_before = float(np.nanmean(np.abs(y - x)))
            mae_after = float(np.nanmean(np.abs(y - y_hat)))
            status = {
                "sensor": sensor,
                "status": "calibrated",
                "method": chosen,
                "slope": slope,
                "intercept": intercept,
                "mae_before": mae_before,
                "mae_after": mae_after,
                "sample_count": int(len(aligned)),
                "calibrated_at": self._now_iso(),
            }
            self._calibration_status[sensor] = status
            self._calibration_logs.append(
                {
                    "timestamp": status["calibrated_at"],
                    "sensor": sensor,
                    "status": "success",
                    "method": chosen,
                    "mae_before": mae_before,
                    "mae_after": mae_after,
                }
            )
            self._refresh_health_snapshot_locked()
            logger.info(
                "calibration_sensor sensor=%s method=%s mae_before=%.6f mae_after=%.6f",
                sensor,
                chosen,
                mae_before,
                mae_after,
            )
            corrected = slope * raw.fillna(0.0) + intercept
            corrected = corrected.where(raw.notna(), np.nan)
            return {
                "status": "success",
                "sensor": sensor,
                "method": chosen,
                "corrected_values": self._safe_list(corrected),
                "calibration_status": status,
            }

    def calibrate_dataset(
        self,
        raw_df: pd.DataFrame,
        reference_df: pd.DataFrame,
        sensor_cols: list[str],
        method: str = "auto",
    ) -> dict[str, Any]:
        with self._lock:
            if raw_df is None or reference_df is None or len(raw_df) == 0 or len(reference_df) == 0:
                raise ValueError("raw_df and reference_df must not be empty")
            raw = raw_df.copy()
            raw.columns = [str(c).strip().lower() for c in raw.columns]
            ref = reference_df.copy()
            ref.columns = [str(c).strip().lower() for c in ref.columns]
            normalized_cols = [str(c).strip().lower() for c in sensor_cols]
            missing_raw = [c for c in normalized_cols if c not in raw.columns]
            missing_ref = [c for c in normalized_cols if c not in ref.columns]
            if missing_raw:
                raise ValueError(f"sensor columns missing in raw_df: {missing_raw}")
            if missing_ref:
                raise ValueError(f"sensor columns missing in reference_df: {missing_ref}")
            curated = raw.copy()
            per_sensor: dict[str, Any] = {}
            for sensor in normalized_cols:
                result = self.calibrate_sensor(
                    sensor_name=sensor,
                    raw_values=raw[sensor],
                    reference_values=ref[sensor],
                    method=method,
                )
                curated[sensor] = pd.to_numeric(pd.Series(result["corrected_values"]), errors="coerce")
                per_sensor[sensor] = result["calibration_status"]
            return {
                "status": "success",
                "sensor_count": int(len(normalized_cols)),
                "sensor_status": per_sensor,
                "curated_df": curated,
                "timestamp": self._now_iso(),
            }

    def run_stress_test(
        self,
        base_df: pd.DataFrame,
        stream_id: str = "stress-test",
    ) -> dict[str, Any]:
        if base_df is None or len(base_df) == 0:
            raise ValueError("base_df must not be empty")
        df = base_df.copy()
        df.columns = [str(c).strip().lower() for c in df.columns]
        for col in self._end_use_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce") * 1.35
        for col in self._renewable_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce") * 0.65
        return self._run_end_to_end_validation(df=df, stream_id=stream_id, test_type="stress_test")

    def run_scenario_test(
        self,
        base_df: pd.DataFrame,
        scenario: str,
        stream_id: str = "scenario-test",
    ) -> dict[str, Any]:
        if base_df is None or len(base_df) == 0:
            raise ValueError("base_df must not be empty")
        scenario_name = str(scenario).strip().lower()
        if scenario_name not in {"load_shifting", "precooling", "pv_wt_curtailment"}:
            raise ValueError("scenario must be load_shifting, precooling, or pv_wt_curtailment")
        df = base_df.copy()
        df.columns = [str(c).strip().lower() for c in df.columns]
        if "timestamp" in df.columns:
            ts = pd.to_datetime(df["timestamp"], errors="coerce")
            hour = ts.dt.hour.fillna(0).astype(int)
        else:
            hour = pd.Series([0] * len(df))
        if scenario_name == "load_shifting":
            target_col = self._end_use_cols[0] if self._end_use_cols else "hvac"
            if target_col in df.columns:
                source_mask = hour.between(12, 18)
                sink_mask = hour.between(0, 5)
                shifted = pd.to_numeric(df[target_col], errors="coerce").fillna(0.0)
                delta = shifted[source_mask] * 0.1
                shifted.loc[source_mask] = shifted.loc[source_mask] - delta
                if sink_mask.sum() > 0:
                    distribute = float(delta.sum()) / float(sink_mask.sum())
                    shifted.loc[sink_mask] = shifted.loc[sink_mask] + distribute
                df[target_col] = shifted
        elif scenario_name == "precooling":
            target_col = self._end_use_cols[0] if self._end_use_cols else "hvac"
            if target_col in df.columns:
                values = pd.to_numeric(df[target_col], errors="coerce").fillna(0.0)
                morning = hour.between(5, 8)
                afternoon = hour.between(13, 16)
                values.loc[morning] = values.loc[morning] * 1.15
                values.loc[afternoon] = values.loc[afternoon] * 0.85
                df[target_col] = values
        else:
            for col in self._renewable_cols:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors="coerce") * 0.7
        return self._run_end_to_end_validation(df=df, stream_id=stream_id, test_type=f"scenario_test:{scenario_name}")

    def validate_end_to_end(
        self,
        curated_df: pd.DataFrame,
        stream_id: str = "validation-e2e",
        auto_export: bool = False,
        artifact_type: str = "greenship",
        user: str = "system",
        output_dir: str | None = None,
    ) -> dict[str, Any]:
        result = self._run_end_to_end_validation(df=curated_df, stream_id=stream_id, test_type="end_to_end_validation")
        if auto_export:
            export_result = self.export_certification_artifacts(
                stream_id=stream_id,
                artifact_type=artifact_type,
                user=user,
                output_dir=output_dir,
                request_source="auto_testing",
                datasets={
                    "curated": curated_df,
                    "forecast": result.get("forecast_df"),
                    "dispatch": result.get("dispatch_df"),
                    "kpi": result.get("kpi", {}),
                },
            )
            result["auto_export"] = export_result
        return result

    def _run_end_to_end_validation(self, df: pd.DataFrame, stream_id: str, test_type: str) -> dict[str, Any]:
        data = df.copy()
        data.columns = [str(c).strip().lower() for c in data.columns]
        if "timestamp" not in data.columns:
            data["timestamp"] = pd.date_range(start="2026-01-01", periods=len(data), freq="h")
        model = MultiEndUseForecaster(
            end_use_cols=self._end_use_cols,
            sequence_length=3,
            forecast_horizon=1,
            model_type="linear",
            scaler_type="standard",
        )
        optimizer = AdaptiveDispatchOptimizer(config=OptimizerConfig(), optimizer_backend="hybrid", end_use_cols=self._end_use_cols)
        forecast_records: list[dict[str, Any]] = []
        dispatch_records: list[dict[str, Any]] = []
        errors: list[float] = []
        actual_values: list[float] = []
        for _, row in data.iterrows():
            timestamp = row.get("timestamp")
            sensor_row = {"timestamp": timestamp}
            for col in self._end_use_cols:
                sensor_row[col] = float(pd.to_numeric(row.get(col), errors="coerce")) if pd.notna(pd.to_numeric(row.get(col), errors="coerce")) else 0.0
            try:
                update = model.update_stream(sensor_row=sensor_row, retrain_every=1, retrain_window=max(16, len(data)))
                forecast = update.get("forecast") or {}
            except Exception as e:
                logger.warning("calibration_forecast_fallback stream_id=%s reason=%s", stream_id, e)
                forecast = {col: sensor_row.get(col, 0.0) for col in self._end_use_cols}
            forecast_record = {"timestamp": timestamp}
            for col in self._end_use_cols:
                actual_val = float(sensor_row.get(col, 0.0))
                pred_val = pd.to_numeric(forecast.get(col), errors="coerce")
                pred_float = float(pred_val) if pd.notna(pred_val) else None
                forecast_record[f"actual_{col}"] = actual_val
                forecast_record[f"forecast_{col}"] = pred_float
                if pred_float is not None:
                    errors.append(abs(actual_val - pred_float))
                    actual_values.append(abs(actual_val))
            forecast_records.append(forecast_record)
            demand_row = {"timestamp": timestamp, **{c: sensor_row[c] for c in self._end_use_cols}}
            supply_row = {
                "timestamp": timestamp,
                "pv_potential_kwh": float(pd.to_numeric(row.get(self._renewable_cols[0], 0.0), errors="coerce") or 0.0),
                "wt_potential_kwh": float(pd.to_numeric(row.get(self._renewable_cols[1], 0.0), errors="coerce") or 0.0),
            }
            result = optimizer.rolling_update(pd.DataFrame([demand_row]), pd.DataFrame([supply_row]))
            latest_dispatch = result.schedule.tail(1).to_dict(orient="records")[0] if len(result.schedule) > 0 else {}
            dispatch_records.append(latest_dispatch)
            if self._dashboard_service is not None:
                self._dashboard_service.update_forecast(stream_id=stream_id, actual_row=sensor_row, forecast_row=forecast)
                self._dashboard_service.update_dispatch(stream_id=stream_id, dispatch_rows=[latest_dispatch], kpi=result.kpi)
        schedule = pd.DataFrame(dispatch_records)
        kpi = result.kpi if "result" in locals() else {}
        mae = float(np.mean(errors)) if errors else 0.0
        baseline = float(np.mean(actual_values)) if actual_values else 1.0
        accuracy = max(0.0, min(1.0, 1.0 - (mae / max(baseline, 1e-9))))
        battery_utilization = 0.0
        if len(schedule) > 0:
            charge = pd.to_numeric(schedule.get("battery_charge_kwh"), errors="coerce").fillna(0.0)
            discharge = pd.to_numeric(schedule.get("battery_discharge_kwh"), errors="coerce").fillna(0.0)
            battery_utilization = float((charge.abs() + discharge.abs()).mean())
        metrics = {
            "accuracy_forecast": accuracy,
            "unmet_load": float(pd.to_numeric(kpi.get("total_unmet_load_kwh", 0.0), errors="coerce") or 0.0),
            "battery_utilization": battery_utilization,
            "renewable_fraction": float(pd.to_numeric(kpi.get("renewable_fraction", 0.0), errors="coerce") or 0.0),
        }
        report = {
            "status": "success",
            "test_type": test_type,
            "stream_id": stream_id,
            "row_count": int(len(data)),
            "metrics": metrics,
            "kpi": kpi,
            "timestamp": self._now_iso(),
            "forecast_df": pd.DataFrame(forecast_records),
            "dispatch_df": schedule,
        }
        event = {
            "timestamp": report["timestamp"],
            "test_type": test_type,
            "stream_id": stream_id,
            "status": "success",
            "metrics": metrics,
        }
        self._test_logs.append(event)
        self._refresh_health_snapshot_locked()
        logger.info("calibration_testing_complete test_type=%s stream_id=%s metrics=%s", test_type, stream_id, metrics)
        return report

    def export_certification_artifacts(
        self,
        stream_id: str,
        artifact_type: str,
        user: str = "anonymous",
        output_dir: str | None = None,
        request_source: str = "api",
        datasets: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            timestamp = self._now_iso()
            sid = str(stream_id or "default")
            kind = str(artifact_type).strip().lower()
            if kind not in {"greenship", "nze"}:
                status = {
                    "status": "error",
                    "file_path": "",
                    "timestamp": timestamp,
                    "error": {"error_code": "invalid_artifact_type", "message": "artifact_type must be 'greenship' or 'nze'"},
                }
                self._last_export_status = status
                self._export_logs.append({"timestamp": timestamp, "stream_id": sid, "status": "error", "error": status["error"], "user": user})
                self._refresh_health_snapshot_locked()
                return status
            base = Path(output_dir) if output_dir else self._artifact_dir
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            target = base / sid / kind / stamp
            target.mkdir(parents=True, exist_ok=True)
            data_inputs = datasets or {}
            if self._dashboard_service is not None:
                data_inputs.setdefault("forecast", pd.DataFrame(self._dashboard_service.get_forecast_payload(sid).get("records", [])))
                data_inputs.setdefault("dispatch", pd.DataFrame(self._dashboard_service.get_dispatch_payload(sid).get("records", [])))
                data_inputs.setdefault("kpi", self._dashboard_service.get_kpi_payload(sid).get("kpi", {}))
            paths: dict[str, str] = {}
            for name in ["raw", "curated", "features", "forecast", "dispatch"]:
                obj = data_inputs.get(name)
                if obj is None:
                    continue
                path_csv = target / f"{name}.csv"
                path_json = target / f"{name}.json"
                if isinstance(obj, pd.DataFrame):
                    frame = obj
                else:
                    frame = pd.DataFrame(obj if isinstance(obj, list) else [obj])
                frame.to_csv(path_csv, index=False)
                path_json.write_text(
                    json.dumps(frame.to_dict(orient="records"), ensure_ascii=False, indent=2, default=str),
                    encoding="utf-8",
                )
                paths[f"{name}_csv"] = str(path_csv)
                paths[f"{name}_json"] = str(path_json)
            kpi = data_inputs.get("kpi", {})
            kpi_json = target / "kpi.json"
            kpi_csv = target / "kpi.csv"
            kpi_json.write_text(json.dumps(kpi, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
            pd.DataFrame([kpi]).to_csv(kpi_csv, index=False)
            paths["kpi_json"] = str(kpi_json)
            paths["kpi_csv"] = str(kpi_csv)
            manifest = {
                "stream_id": sid,
                "artifact_type": kind,
                "user": str(user).strip().lower(),
                "request_source": str(request_source).strip().lower(),
                "timestamp": timestamp,
                "paths": paths,
            }
            manifest_path = target / "manifest.json"
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
            result = {
                "status": "success",
                "file_path": str(manifest_path),
                "timestamp": timestamp,
                "error": None,
                "artifact_type": kind,
                "stream_id": sid,
                "paths": paths,
            }
            self._last_export_status = result
            self._export_logs.append(
                {
                    "timestamp": timestamp,
                    "stream_id": sid,
                    "artifact_type": kind,
                    "user": str(user).strip().lower(),
                    "status": "success",
                    "file_path": str(manifest_path),
                }
            )
            self._refresh_health_snapshot_locked()
            logger.info(
                "calibration_export_success stream_id=%s artifact_type=%s user=%s path=%s",
                sid,
                kind,
                user,
                manifest_path,
            )
            return result

    def get_testing_summary(self) -> dict[str, Any]:
        with self._lock:
            return deepcopy(self._testing_summary_cache)

    def get_health_snapshot(self, stream_id: str | None = None, emit_alert: bool = True) -> dict[str, Any]:
        with self._lock:
            payload = deepcopy(self._health_summary_cache)
            selected_stream = str(stream_id).strip() if stream_id is not None else None
            payload["stream_id"] = selected_stream
            if selected_stream and isinstance(payload.get("last_export_status"), dict):
                if str(payload["last_export_status"].get("stream_id", "")) != selected_stream:
                    payload["last_export_status"] = None
            if emit_alert:
                error_sensors = [
                    sensor
                    for sensor, info in (payload.get("calibration_summary", {}).get("status_by_sensor", {}) or {}).items()
                    if str((info or {}).get("status", "")).strip().lower() == "error"
                ]
                if error_sensors:
                    signature = tuple(error_sensors)
                    if signature != self._last_health_error_alert_signature:
                        alert_ts = self._now_iso()
                        logger.warning(
                            "calibration_health_sensor_error timestamp=%s stream_id=%s sensors=%s",
                            alert_ts,
                            selected_stream,
                            error_sensors,
                        )
                        if self._dashboard_service is not None and hasattr(self._dashboard_service, "_register_alert"):
                            self._dashboard_service._register_alert(
                                selected_stream or "calibration",
                                code="calibration_sensor_error",
                                severity="high",
                                message=f"sensor calibration error detected: {', '.join(error_sensors)}",
                                context={"timestamp": alert_ts, "sensor_ids": error_sensors},
                            )
                        self._last_health_error_alert_signature = signature
            return payload
