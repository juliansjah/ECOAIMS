from pathlib import Path

from datetime import datetime
import pandas as pd
import pytest

from calibration.certification import CalibrationTestingCertificationService
from dashboard.monitoring import DashboardMonitoringService


def _build_sensor_dataset() -> pd.DataFrame:
    ts = pd.date_range("2026-03-01T00:00:00", periods=12, freq="h")
    return pd.DataFrame(
        {
            "timestamp": ts,
            "hvac": [45, 46, 47, 49, 52, 55, 58, 56, 53, 50, 48, 46],
            "lighting": [18, 18, 19, 19, 20, 21, 22, 22, 21, 20, 19, 18],
            "pump": [9, 9, 9.5, 10, 10, 10.5, 11, 11, 10.5, 10, 9.5, 9],
            "pv_potential_kwh": [0, 0, 0, 1, 4, 8, 12, 10, 6, 2, 0, 0],
            "wt_potential_kwh": [6, 6, 7, 7, 8, 9, 9, 8, 8, 7, 6, 6],
            "soc": [0.55, 0.56, 0.57, 0.58, 0.60, 0.62, 0.64, 0.63, 0.61, 0.60, 0.58, 0.57],
        }
    )


def test_calibration_sensor_and_dataset_flow():
    raw = _build_sensor_dataset()
    ref = raw.copy()
    ref["hvac"] = ref["hvac"] * 1.03 + 0.8
    ref["lighting"] = ref["lighting"] * 1.02 + 0.2
    service = CalibrationTestingCertificationService()
    one = service.calibrate_sensor("hvac", raw["hvac"], ref["hvac"], method="auto")
    assert one["status"] == "success"
    assert one["calibration_status"]["mae_after"] <= one["calibration_status"]["mae_before"]
    all_result = service.calibrate_dataset(raw, ref, sensor_cols=["hvac", "lighting", "pump"], method="auto")
    assert all_result["status"] == "success"
    assert "curated_df" in all_result
    summary = service.get_calibration_summary()
    assert summary["status"] == "ok"
    assert summary["sensor_count"] >= 2
    assert summary["status_by_sensor"]["hvac"]["status"] == "calibrated"
    assert summary["status_by_sensor"]["hvac"]["last_time"] is not None
    with pytest.raises(ValueError):
        service.calibrate_sensor("battery", [None], [None], method="auto")
    summary_after_error = service.get_calibration_summary()
    assert summary_after_error["status_by_sensor"]["battery"]["status"] == "error"
    assert summary_after_error["status_by_sensor"]["battery"]["last_time"] is not None
    ordered_sensors = list(summary_after_error["status_by_sensor"].keys())
    assert ordered_sensors[0] == "battery"
    for data in summary_after_error["status_by_sensor"].values():
        assert isinstance(data["last_time"], str)
        assert datetime.fromisoformat(data["last_time"]).tzinfo is not None


def test_health_snapshot_json_shape_and_status_priority():
    service = CalibrationTestingCertificationService()
    with pytest.raises(ValueError):
        service.calibrate_sensor("pump", [None], [None], method="auto")
    service.calibrate_sensor("hvac", [10, 12, 14], [10.2, 12.3, 14.4], method="auto")
    health = service.get_health_snapshot()
    assert health["status"] == "ok"
    assert isinstance(health["timestamp"], str)
    assert datetime.fromisoformat(health["timestamp"]).tzinfo is not None
    assert set(health.keys()) == {"status", "timestamp", "stream_id", "last_export_status", "calibration_summary", "test_summary"}
    status_by_sensor = health["calibration_summary"]["status_by_sensor"]
    assert list(status_by_sensor.keys())[0] == "pump"
    assert status_by_sensor["pump"]["status"] == "error"
    assert status_by_sensor["hvac"]["status"] == "calibrated"


def test_testing_pipeline_and_export_artifacts(tmp_path):
    dashboard = DashboardMonitoringService(end_use_cols=["HVAC", "Lighting", "Pump"])
    service = CalibrationTestingCertificationService(dashboard_service=dashboard)
    raw = _build_sensor_dataset()
    stress = service.run_stress_test(raw, stream_id="qa-stress")
    scenario = service.run_scenario_test(raw, scenario="load_shifting", stream_id="qa-scenario")
    e2e = service.validate_end_to_end(
        curated_df=raw,
        stream_id="qa-e2e",
        auto_export=True,
        artifact_type="greenship",
        user="qa_tester",
        output_dir=str(tmp_path),
    )
    assert stress["status"] == "success"
    assert scenario["status"] == "success"
    assert e2e["status"] == "success"
    assert "metrics" in e2e
    export = service.export_certification_artifacts(
        stream_id="qa-e2e",
        artifact_type="nze",
        user="qa_tester",
        output_dir=str(tmp_path),
        datasets={
            "raw": raw,
            "curated": raw,
            "features": raw[["hvac", "lighting", "pump"]],
            "forecast": e2e["forecast_df"],
            "dispatch": e2e["dispatch_df"],
            "kpi": e2e["kpi"],
        },
    )
    assert export["status"] == "success"
    assert Path(export["file_path"]).exists()
    assert service.last_export_status is not None
    assert service.last_export_status["status"] == "success"


def test_export_invalid_artifact_type_returns_error():
    service = CalibrationTestingCertificationService()
    out = service.export_certification_artifacts(stream_id="x", artifact_type="iso50001")
    assert out["status"] == "error"
    assert out["error"]["error_code"] == "invalid_artifact_type"
    assert service.last_export_status is not None
    assert service.last_export_status["status"] == "error"
