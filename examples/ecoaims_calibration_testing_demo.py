import pandas as pd

from calibration.certification import CalibrationTestingCertificationService
from dashboard.monitoring import DashboardMonitoringService


def build_demo_sensor_data() -> pd.DataFrame:
    ts = pd.date_range("2026-03-01T00:00:00", periods=24, freq="h")
    return pd.DataFrame(
        {
            "timestamp": ts,
            "hvac": [44, 44, 45, 46, 47, 49, 52, 55, 58, 60, 62, 64, 65, 64, 62, 60, 58, 56, 54, 52, 50, 48, 46, 45],
            "lighting": [17, 17, 18, 18, 19, 20, 21, 22, 23, 23, 24, 24, 25, 24, 24, 23, 22, 22, 21, 20, 19, 18, 18, 17],
            "pump": [8.8, 8.8, 9.0, 9.1, 9.3, 9.6, 10.0, 10.4, 10.8, 11.0, 11.2, 11.3, 11.4, 11.3, 11.1, 10.9, 10.7, 10.5, 10.2, 9.9, 9.6, 9.3, 9.1, 9.0],
            "pv_potential_kwh": [0, 0, 0, 0, 1, 3, 7, 12, 18, 25, 31, 35, 36, 34, 29, 22, 14, 7, 2, 0, 0, 0, 0, 0],
            "wt_potential_kwh": [6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 10, 11, 11, 10, 10, 9, 9, 8, 8, 7, 7, 6, 6, 6],
            "soc": [0.55, 0.55, 0.56, 0.56, 0.57, 0.58, 0.60, 0.62, 0.64, 0.66, 0.67, 0.68, 0.69, 0.68, 0.66, 0.64, 0.62, 0.60, 0.58, 0.57, 0.56, 0.56, 0.55, 0.55],
        }
    )


def main() -> None:
    dashboard = DashboardMonitoringService(end_use_cols=["HVAC", "Lighting", "Pump"])
    service = CalibrationTestingCertificationService(dashboard_service=dashboard)
    raw = build_demo_sensor_data()
    reference = raw.copy()
    reference["hvac"] = reference["hvac"] * 1.025 + 0.6
    reference["lighting"] = reference["lighting"] * 1.015 + 0.3
    reference["pump"] = reference["pump"] * 1.02 + 0.2
    cal = service.calibrate_dataset(raw, reference, sensor_cols=["hvac", "lighting", "pump"], method="auto")
    curated = cal["curated_df"]
    stress = service.run_stress_test(curated, stream_id="demo-stress")
    scenario = service.run_scenario_test(curated, scenario="load_shifting", stream_id="demo-scenario")
    e2e = service.validate_end_to_end(
        curated_df=curated,
        stream_id="demo-e2e",
        auto_export=True,
        artifact_type="greenship",
        user="demo_user",
        output_dir="output/calibration_demo",
    )
    manual_export = service.export_certification_artifacts(
        stream_id="demo-e2e",
        artifact_type="nze",
        user="demo_user",
        output_dir="output/calibration_demo",
        request_source="manual",
        datasets={
            "raw": raw,
            "curated": curated,
            "features": curated[["hvac", "lighting", "pump"]],
            "forecast": e2e["forecast_df"],
            "dispatch": e2e["dispatch_df"],
            "kpi": e2e["kpi"],
        },
    )
    print("CALIBRATION_SUMMARY", service.get_calibration_summary()["sensor_count"])
    print("STRESS_METRICS", stress["metrics"])
    print("SCENARIO_METRICS", scenario["metrics"])
    print("E2E_METRICS", e2e["metrics"])
    print("MANUAL_EXPORT", manual_export["file_path"])
    print("LAST_EXPORT_STATUS", service.last_export_status)


if __name__ == "__main__":
    main()
