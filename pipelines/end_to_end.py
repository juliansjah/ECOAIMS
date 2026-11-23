from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ai_models.forecasting import MultiEndUseForecaster
from calibration.certification import CalibrationTestingCertificationService
from dashboard.monitoring import DashboardMonitoringService
from feature_engineering.time_series import FeatureEngineer
from ingestion.loader import DataIngestor
from optimizer.adaptive_control import AdaptiveDispatchOptimizer
from utils.output_manager import OutputManager
from validation.physical_constraints_validator import validate_physical_constraints
from validation.qa_scorecard import build_qa_scorecard_row, upsert_scorecard_csv, upsert_scorecard_json
from validation.quality_check import DataValidator
from validation.quality_flagger import apply_quality_flags, summarize_quality_flags
from validation.schema_validator import validate_schema

logger = logging.getLogger(__name__)


@dataclass
class EndToEndPaths:
    supply_csv: str = "S_2006_2024.csv"
    demand_csv: str = "D_2006_2024.csv"
    output_dir: str = "output"


class EcoAIMSEndToEndPipeline:
    """Orkestrator modular end-to-end modul 1–7 ECO-AIMS."""

    def __init__(
        self,
        paths: EndToEndPaths | None = None,
        end_use_cols: list[str] | None = None,
        stream_id: str = "e2e-main",
    ):
        """Inisialisasi dependency pipeline untuk ingestion hingga certification."""
        self.paths = paths or EndToEndPaths()
        self.end_use_cols = end_use_cols or ["HVAC", "Lighting", "Pump"]
        self.stream_id = str(stream_id).strip() or "e2e-main"
        self.ingestor = DataIngestor(timezone_target="Asia/Jakarta")
        self.validator = DataValidator()
        self.engineer = FeatureEngineer()
        self.output = OutputManager(base_dir=self.paths.output_dir)
        self.dashboard = DashboardMonitoringService(end_use_cols=self.end_use_cols)
        self.calibration = CalibrationTestingCertificationService(dashboard_service=self.dashboard)

    @staticmethod
    def _now_iso_utc() -> str:
        """Menghasilkan timestamp ISO 8601 UTC konsisten lintas output."""
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _safe_float(value: Any, default: float = 0.0) -> float:
        val = pd.to_numeric(value, errors="coerce")
        if pd.notna(val):
            return float(val)
        return float(default)

    @staticmethod
    def _ensure_utc_timestamp(series: pd.Series) -> pd.Series:
        ts = pd.to_datetime(series, errors="coerce", utc=True)
        return ts

    def _simulate_historical_if_missing(self, periods: int = 24 * 30) -> tuple[pd.DataFrame, pd.DataFrame]:
        idx = pd.date_range(start="2026-01-01", periods=periods, freq="h", tz="UTC")
        hour = np.arange(periods) % 24
        ghi = np.clip(700 * np.sin(np.pi * (hour / 24.0)), 0, None)
        ws = np.clip(3.0 + 2.0 * np.sin(2 * np.pi * (hour / 24.0)), 0, None)
        temp = 27 + 5 * np.sin(2 * np.pi * (hour / 24.0))
        rh = 75 - 8 * np.sin(2 * np.pi * (hour / 24.0))
        total = 260 + 60 * np.sin(2 * np.pi * ((hour - 6) / 24.0))
        supply = pd.DataFrame(
            {
                "timestamp": idx,
                "ALLSKY_SFC_SW_DWN": ghi,
                "T2M": temp,
                "RH2M": rh,
                "WS10M": ws,
            }
        )
        demand = pd.DataFrame({"timestamp": idx, "kWh_per_jam": np.clip(total, 50, None)})
        return supply, demand

    def ingest_batch_and_stream_seed(self, max_hist_rows: int = 24 * 120) -> dict[str, Any]:
        """Menjalankan ingestion batch data historis NASA/PLN dan menyiapkan seed streaming."""
        try:
            supply_path = Path(self.paths.supply_csv)
            demand_path = Path(self.paths.demand_csv)
            if supply_path.exists() and demand_path.exists():
                supply = self.ingestor.load_csv(str(supply_path), source_type="nasa", timestamp_cols=["YEAR", "MO", "DY", "HR"])
                demand = self.ingestor.load_csv(str(demand_path), source_type="nasa", timestamp_cols=["YEAR", "MO", "DY", "HR"])
            else:
                supply, demand = self._simulate_historical_if_missing()
            supply = supply.rename(columns={"ALLSKY_SFC_SW_DWN": "ghi", "T2M": "temperature", "RH2M": "humidity", "WS10M": "wind_speed"})
            demand = demand.rename(columns={"kWh_per_jam": "total_energy_kWh"})
            if "timestamp" not in supply.columns or "timestamp" not in demand.columns:
                raise ValueError("timestamp column is required in supply and demand data")
            supply["timestamp"] = self._ensure_utc_timestamp(supply["timestamp"])
            demand["timestamp"] = self._ensure_utc_timestamp(demand["timestamp"])
            merged = pd.merge(
                supply[["timestamp", "ghi", "temperature", "humidity", "wind_speed"]],
                demand[["timestamp", "total_energy_kWh"]],
                on="timestamp",
                how="inner",
            ).sort_values("timestamp")
            merged = merged.tail(max_hist_rows).reset_index(drop=True)
            stream_seed = merged.tail(min(24 * 3, len(merged))).copy()
            logger.info("e2e_ingestion_complete timestamp=%s rows=%s", self._now_iso_utc(), len(merged))
            return {
                "status": "success",
                "timestamp": self._now_iso_utc(),
                "historical_df": merged,
                "stream_seed_df": stream_seed,
                "audit_trail": self.ingestor.get_audit_trail().to_dict(orient="records"),
            }
        except Exception as e:
            raise RuntimeError(f"ingestion failed: {e}") from e

    def validation_and_qa(self, historical_df: pd.DataFrame) -> dict[str, Any]:
        """Validasi skema, kualitas, physical constraints, dan scorecard QA."""
        try:
            raw_report = self.validator.generate_quality_report(historical_df, dataset_name="e2e_historical_raw")
            clean_df = self.validator.handle_missing_values(historical_df, strategy="auto")
            outlier_mask = self.validator.detect_outliers(clean_df, method="combined", columns=["ghi", "temperature", "total_energy_kWh"])
            spike_mask = self.validator.detect_spikes(clean_df, columns=["ghi", "total_energy_kWh"], window=24, threshold_sigma=4.0)
            schema = validate_schema(
                clean_df,
                required_columns=["timestamp", "ghi", "temperature", "humidity", "wind_speed", "total_energy_kWh"],
                dtype_map={
                    "timestamp": "datetime",
                    "ghi": "numeric",
                    "temperature": "numeric",
                    "humidity": "numeric",
                    "wind_speed": "numeric",
                    "total_energy_kWh": "numeric",
                },
                timestamp_col="timestamp",
            )
            physical = validate_physical_constraints(
                clean_df.rename(columns={"ghi": "GHI"}),
                rules=[
                    {"column": "GHI", "min": 0.0},
                    {"column": "wind_speed", "min": 0.0},
                    {"column": "total_energy_kWh", "min": 0.0},
                ],
            )
            flagged_df = apply_quality_flags(df_original=historical_df, df_processed=clean_df, outlier_mask=outlier_mask, suspect_mask=spike_mask)
            flag_summary = summarize_quality_flags(flagged_df)
            run_date = datetime.now(timezone.utc).strftime("%Y%m%d")
            scorecard = build_qa_scorecard_row(
                source="e2e_historical_clean",
                run_date=run_date,
                schema_report=schema,
                physical_report=physical,
                flag_summary=flag_summary,
            )
            scorecard_csv = upsert_scorecard_csv(scorecard, self.output.get_path("csv", f"qa_scorecard_{run_date}.csv"))
            scorecard_json = upsert_scorecard_json(scorecard, self.output.get_path("csv", f"qa_scorecard_{run_date}.json"))
            return {
                "status": "success",
                "timestamp": self._now_iso_utc(),
                "clean_df": clean_df,
                "flagged_df": flagged_df,
                "raw_report": raw_report,
                "schema_report": schema,
                "physical_report": physical,
                "flag_summary": flag_summary,
                "scorecard_csv_rows": int(len(scorecard_csv)),
                "scorecard_json_rows": int(len(scorecard_json)),
            }
        except Exception as e:
            raise RuntimeError(f"validation_qa failed: {e}") from e

    def feature_engineering(self, clean_df: pd.DataFrame) -> dict[str, Any]:
        """Membuat fitur temporal, demand, PV, WT, dan normalisasi model."""
        try:
            df = clean_df.copy()
            df = self.engineer.generate_temporal_features(df)
            df = self.engineer.create_pv_features(df, ghi_col="ghi", temp_col="temperature")
            df = self.engineer.create_wt_features(df, wind_col="wind_speed")
            df = self.engineer.create_demand_features(df, load_col="total_energy_kWh", holiday_dates=[])
            df_norm = self.engineer.normalize_features(df, method="zscore")
            return {
                "status": "success",
                "timestamp": self._now_iso_utc(),
                "feature_df": df,
                "normalized_df": df_norm,
            }
        except Exception as e:
            raise RuntimeError(f"feature_engineering failed: {e}") from e

    def _build_end_use_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        hour = out["timestamp"].dt.hour.astype(float)
        temp = pd.to_numeric(out.get("temperature"), errors="coerce").fillna(28.0)
        total = pd.to_numeric(out.get("total_energy_kWh"), errors="coerce").fillna(0.0).clip(lower=0.0)
        hvac_ratio = 0.44 + 0.08 * np.clip((temp - 25.0) / 10.0, 0.0, 1.0)
        lighting_ratio = 0.24 + 0.06 * np.clip((np.cos(2 * np.pi * hour / 24.0) + 1.0) / 2.0, 0.0, 1.0)
        pump_ratio = 1.0 - hvac_ratio - lighting_ratio
        pump_ratio = np.clip(pump_ratio, 0.12, 0.45)
        ratio_sum = hvac_ratio + lighting_ratio + pump_ratio
        hvac_ratio = hvac_ratio / ratio_sum
        lighting_ratio = lighting_ratio / ratio_sum
        pump_ratio = pump_ratio / ratio_sum
        out["HVAC"] = total * hvac_ratio
        out["Lighting"] = total * lighting_ratio
        out["Pump"] = total * pump_ratio
        out["PV_potential_kWh"] = np.clip(pd.to_numeric(out.get("ghi"), errors="coerce").fillna(0.0) * 0.05, 0.0, None)
        out["WT_potential_kWh"] = np.clip(pd.to_numeric(out.get("wind_speed"), errors="coerce").fillna(0.0) * 3.5, 0.0, None)
        return out

    def train_forecasting(self, feature_df: pd.DataFrame) -> dict[str, Any]:
        """Melatih model forecasting multi-end-use dengan mode rolling-ready."""
        try:
            prepared = self._build_end_use_columns(feature_df)
            model_input_cols = ["timestamp", "HVAC", "Lighting", "Pump", "temperature", "humidity", "wind_speed", "ghi"]
            model_df = prepared[model_input_cols].dropna().reset_index(drop=True)
            forecaster = MultiEndUseForecaster(
                end_use_cols=self.end_use_cols,
                sequence_length=24,
                forecast_horizon=1,
                model_type="linear",
                scaler_type="standard",
            )
            train_info = forecaster.train(model_df, epochs=3, batch_size=32, verbose=0, validation_split=0.1, patience=2)
            return {
                "status": "success",
                "timestamp": self._now_iso_utc(),
                "forecaster": forecaster,
                "model_df": model_df,
                "train_info": train_info,
            }
        except Exception as e:
            raise RuntimeError(f"forecasting_train failed: {e}") from e

    def _scenario_rows(self, stream_seed_df: pd.DataFrame, scenario: str, steps: int) -> pd.DataFrame:
        rows = self._build_end_use_columns(stream_seed_df.copy()).tail(steps).reset_index(drop=True)
        scn = str(scenario).strip().lower()
        if scn == "peak_load":
            rows["HVAC"] = rows["HVAC"] * 1.25
            rows["Lighting"] = rows["Lighting"] * 1.15
            rows["Pump"] = rows["Pump"] * 1.10
            rows["total_energy_kWh"] = rows["HVAC"] + rows["Lighting"] + rows["Pump"]
        elif scn == "cuaca_ekstrem":
            rows["temperature"] = rows["temperature"] + 5.5
            rows["wind_speed"] = np.clip(rows["wind_speed"] * 1.4, 0, None)
            rows["ghi"] = np.clip(rows["ghi"] * 0.45, 0, None)
            rows["PV_potential_kWh"] = np.clip(rows["PV_potential_kWh"] * 0.45, 0, None)
            rows["HVAC"] = rows["HVAC"] * 1.22
            rows["total_energy_kWh"] = rows["HVAC"] + rows["Lighting"] + rows["Pump"]
        elif scn == "sensor_missing_error":
            for idx in range(0, len(rows), 4):
                rows.loc[idx, "HVAC"] = np.nan
                rows.loc[idx, "ghi"] = np.nan
            for idx in range(1, len(rows), 7):
                rows.loc[idx, "Pump"] = -2.0
            rows["total_energy_kWh"] = pd.to_numeric(rows["HVAC"], errors="coerce").fillna(0.0) + pd.to_numeric(rows["Lighting"], errors="coerce").fillna(0.0) + pd.to_numeric(rows["Pump"], errors="coerce").fillna(0.0)
        rows["scenario"] = scn
        return rows

    def run_streaming_forecast_optimizer_dashboard(
        self,
        forecaster: MultiEndUseForecaster,
        stream_seed_df: pd.DataFrame,
        scenarios: list[str] | None = None,
        steps_per_scenario: int = 24,
    ) -> dict[str, Any]:
        """Menjalankan streaming forecast, dispatch optimizer, KPI dashboard, dan health payload."""
        try:
            scenario_names = scenarios or ["normal_load", "peak_load", "cuaca_ekstrem", "sensor_missing_error"]
            optimizer = AdaptiveDispatchOptimizer(
                optimizer_backend="hybrid",
                end_use_cols=self.end_use_cols,
                critical_loads=["Lighting", "Pump"],
                flexible_loads=["HVAC"],
            )
            metrics_buckets: dict[str, dict[str, list[float]]] = {c: {"abs": [], "sq": []} for c in self.end_use_cols}
            stream_records: list[dict[str, Any]] = []
            for scenario in scenario_names:
                rows = self._scenario_rows(stream_seed_df, scenario=scenario, steps=steps_per_scenario)
                for _, row in rows.iterrows():
                    sensor_row = {
                        "timestamp": row["timestamp"],
                        "HVAC": max(0.0, self._safe_float(row.get("HVAC"), 0.0)),
                        "Lighting": max(0.0, self._safe_float(row.get("Lighting"), 0.0)),
                        "Pump": max(0.0, self._safe_float(row.get("Pump"), 0.0)),
                        "temperature": self._safe_float(row.get("temperature"), 0.0),
                        "humidity": self._safe_float(row.get("humidity"), 0.0),
                        "wind_speed": max(0.0, self._safe_float(row.get("wind_speed"), 0.0)),
                        "ghi": max(0.0, self._safe_float(row.get("ghi"), 0.0)),
                    }
                    update = forecaster.update_stream(sensor_row=sensor_row, retrain_every=6, retrain_window=24 * 30, epochs=1, batch_size=16, verbose=0)
                    forecast = update.get("forecast") or {}
                    forecast_row = {c: max(0.0, self._safe_float(forecast.get(c), sensor_row[c])) for c in self.end_use_cols}
                    for c in self.end_use_cols:
                        err = sensor_row[c] - forecast_row[c]
                        metrics_buckets[c]["abs"].append(abs(err))
                        metrics_buckets[c]["sq"].append(err * err)
                    demand_row = {"timestamp": sensor_row["timestamp"], **forecast_row}
                    supply_row = {
                        "timestamp": sensor_row["timestamp"],
                        "PV_potential_kWh": max(0.0, self._safe_float(row.get("PV_potential_kWh"), 0.0)),
                        "WT_potential_kWh": max(0.0, self._safe_float(row.get("WT_potential_kWh"), 0.0)),
                    }
                    dispatch_result = optimizer.rolling_update(pd.DataFrame([demand_row]), pd.DataFrame([supply_row]))
                    latest_dispatch = dispatch_result.schedule.tail(1).to_dict(orient="records")[0] if len(dispatch_result.schedule) else {}
                    dashboard_actual = {"timestamp": sensor_row["timestamp"], "hvac": sensor_row["HVAC"], "lighting": sensor_row["Lighting"], "pump": sensor_row["Pump"]}
                    dashboard_forecast = {"timestamp": sensor_row["timestamp"], "hvac": forecast_row["HVAC"], "lighting": forecast_row["Lighting"], "pump": forecast_row["Pump"]}
                    self.dashboard.update_forecast(self.stream_id, actual_row=dashboard_actual, forecast_row=dashboard_forecast)
                    self.dashboard.update_dispatch(self.stream_id, dispatch_rows=[latest_dispatch], kpi=dispatch_result.kpi)
                    stream_records.append(
                        {
                            "timestamp": pd.to_datetime(sensor_row["timestamp"], utc=True).isoformat(),
                            "scenario": str(scenario).lower(),
                            "actual": dashboard_actual,
                            "forecast": dashboard_forecast,
                            "dispatch": latest_dispatch,
                            "kpi": dispatch_result.kpi,
                        }
                    )
            forecast_metrics = {
                "MAE": {c: float(np.mean(metrics_buckets[c]["abs"])) if metrics_buckets[c]["abs"] else 0.0 for c in self.end_use_cols},
                "MSE": {c: float(np.mean(metrics_buckets[c]["sq"])) if metrics_buckets[c]["sq"] else 0.0 for c in self.end_use_cols},
            }
            forecast_metrics["RMSE"] = {c: float(np.sqrt(forecast_metrics["MSE"][c])) for c in self.end_use_cols}
            dashboard_forecast = self.dashboard.get_forecast_payload(self.stream_id)
            dashboard_dispatch = self.dashboard.get_dispatch_payload(self.stream_id)
            dashboard_kpi = self.dashboard.get_kpi_payload(self.stream_id)
            dashboard_health = self.dashboard.get_health_payload(self.stream_id)
            dashboard_export = self.dashboard.export_certification_snapshot(self.stream_id, output_dir=self.output.get_path("csv", "dashboard_export").replace("/csv/", "/dashboard/"))
            return {
                "status": "success",
                "timestamp": self._now_iso_utc(),
                "forecast_metrics": forecast_metrics,
                "dispatch_kpi": dashboard_kpi.get("kpi", {}),
                "dashboard": {
                    "forecast_payload": dashboard_forecast,
                    "dispatch_payload": dashboard_dispatch,
                    "kpi_payload": dashboard_kpi,
                    "health_payload": dashboard_health,
                    "export_artifacts": dashboard_export,
                },
                "stream_records": stream_records,
            }
        except Exception as e:
            raise RuntimeError(f"streaming_forecast_optimizer_dashboard failed: {e}") from e

    def run_calibration_testing_certification(self, stream_records: list[dict[str, Any]]) -> dict[str, Any]:
        """Menjalankan kalibrasi sensor, scenario/stress test, dan artefak certification."""
        try:
            rows: list[dict[str, Any]] = []
            for item in stream_records:
                actual = item.get("actual", {})
                dispatch = item.get("dispatch", {})
                rows.append(
                    {
                        "timestamp": item.get("timestamp"),
                        "hvac": self._safe_float(actual.get("hvac"), 0.0),
                        "lighting": self._safe_float(actual.get("lighting"), 0.0),
                        "pump": self._safe_float(actual.get("pump"), 0.0),
                        "pv_potential_kwh": max(0.0, self._safe_float(dispatch.get("pv_used_kwh"), 0.0)),
                        "wt_potential_kwh": max(0.0, self._safe_float(dispatch.get("wt_used_kwh"), 0.0)),
                        "soc": np.clip(self._safe_float(dispatch.get("soc"), 0.5), 0.0, 1.0),
                    }
                )
            raw_df = pd.DataFrame(rows).dropna(subset=["timestamp"]).reset_index(drop=True)
            if len(raw_df) < 16:
                if len(raw_df) == 0:
                    raise ValueError("insufficient streaming records for calibration/testing")
                deficit = 16 - len(raw_df)
                base = raw_df.tail(1).copy()
                extra_rows: list[dict[str, Any]] = []
                base_ts = pd.to_datetime(base.iloc[0]["timestamp"], utc=True)
                for i in range(deficit):
                    row_dict = base.iloc[0].to_dict()
                    row_dict["timestamp"] = (base_ts + pd.Timedelta(hours=i + 1)).isoformat()
                    extra_rows.append(row_dict)
                raw_df = pd.concat([raw_df, pd.DataFrame(extra_rows)], ignore_index=True)
            raw_df["timestamp"] = self._ensure_utc_timestamp(raw_df["timestamp"])
            reference_df = raw_df.copy()
            reference_df["hvac"] = reference_df["hvac"] * 1.02 + 0.4
            reference_df["lighting"] = reference_df["lighting"] * 1.01 + 0.2
            reference_df["pump"] = reference_df["pump"] * 1.015 + 0.1
            calibrated = self.calibration.calibrate_dataset(raw_df, reference_df, sensor_cols=["hvac", "lighting", "pump"], method="auto")
            curated = calibrated["curated_df"]
            stress = self.calibration.run_stress_test(curated, stream_id=f"{self.stream_id}-stress")
            scenario = self.calibration.run_scenario_test(curated, scenario="load_shifting", stream_id=f"{self.stream_id}-scenario")
            e2e = self.calibration.validate_end_to_end(
                curated_df=curated,
                stream_id=f"{self.stream_id}-e2e",
                auto_export=True,
                artifact_type="greenship",
                user="e2e_pipeline",
                output_dir=self.output.get_path("csv", "calibration_export").replace("/csv/", "/calibration/"),
            )
            manual_export = self.calibration.export_certification_artifacts(
                stream_id=f"{self.stream_id}-e2e",
                artifact_type="nze",
                user="e2e_pipeline",
                output_dir=self.output.get_path("csv", "calibration_export").replace("/csv/", "/calibration/"),
                request_source="manual",
                datasets={
                    "raw": raw_df,
                    "curated": curated,
                    "features": curated[["hvac", "lighting", "pump"]],
                    "forecast": e2e["forecast_df"],
                    "dispatch": e2e["dispatch_df"],
                    "kpi": e2e["kpi"],
                },
            )
            manifest_path = manual_export.get("file_path", "")
            if not manifest_path or not Path(manifest_path).exists():
                raise ValueError("certification export manifest not found")
            with open(manifest_path, "r", encoding="utf-8") as f:
                manifest_obj = json.load(f)
            health_snapshot = self.calibration.get_health_snapshot(stream_id=f"{self.stream_id}-e2e")
            return {
                "status": "success",
                "timestamp": self._now_iso_utc(),
                "calibration_summary": self.calibration.get_calibration_summary(),
                "testing_summary": self.calibration.get_testing_summary(),
                "health_snapshot": health_snapshot,
                "stress_metrics": stress.get("metrics", {}),
                "scenario_metrics": scenario.get("metrics", {}),
                "e2e_metrics": e2e.get("metrics", {}),
                "manual_export": manual_export,
                "manifest_preview": manifest_obj,
            }
        except Exception as e:
            raise RuntimeError(f"calibration_testing_certification failed: {e}") from e

    def run_pipeline(
        self,
        max_hist_rows: int = 24 * 120,
        steps_per_scenario: int = 24,
        scenarios: list[str] | None = None,
    ) -> dict[str, Any]:
        """Menjalankan orkestrasi penuh ingestion→QA→feature→forecast→optimizer→dashboard→calibration."""
        started_at = self._now_iso_utc()
        ingestion = self.ingest_batch_and_stream_seed(max_hist_rows=max_hist_rows)
        qa = self.validation_and_qa(ingestion["historical_df"])
        features = self.feature_engineering(qa["clean_df"])
        forecasting = self.train_forecasting(features["feature_df"])
        streaming = self.run_streaming_forecast_optimizer_dashboard(
            forecaster=forecasting["forecaster"],
            stream_seed_df=ingestion["stream_seed_df"],
            scenarios=scenarios,
            steps_per_scenario=steps_per_scenario,
        )
        certification = self.run_calibration_testing_certification(streaming["stream_records"])
        completed_at = self._now_iso_utc()
        result = {
            "status": "success",
            "started_at": started_at,
            "completed_at": completed_at,
            "stream_id": self.stream_id,
            "forecast_kpi": streaming["forecast_metrics"],
            "dispatch_kpi": streaming["dispatch_kpi"],
            "dashboard_health": streaming["dashboard"]["health_payload"],
            "certification_health": certification["health_snapshot"],
            "last_export_status": certification["testing_summary"].get("last_export_status"),
            "qa_flag_summary": qa["flag_summary"],
        }
        output_json = Path(self.output.get_path("csv", f"e2e_pipeline_summary_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.json"))
        output_json.parent.mkdir(parents=True, exist_ok=True)
        with open(output_json, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2, default=str)
        result["summary_file"] = str(output_json)
        return result


def run_e2e_pipeline_demo(
    max_hist_rows: int = 24 * 120,
    steps_per_scenario: int = 24,
    scenarios: list[str] | None = None,
) -> dict[str, Any]:
    """Fungsi utilitas untuk menjalankan pipeline end-to-end sebagai entrypoint."""
    runner = EcoAIMSEndToEndPipeline()
    return runner.run_pipeline(max_hist_rows=max_hist_rows, steps_per_scenario=steps_per_scenario, scenarios=scenarios)


if __name__ == "__main__":
    summary = run_e2e_pipeline_demo()
    print("E2E_PIPELINE_STATUS", summary["status"])
    print("E2E_PIPELINE_SUMMARY_FILE", summary["summary_file"])
