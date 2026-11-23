import json
from datetime import datetime
from pathlib import Path

from ecoaims_end_to_end_pipeline import EcoAIMSEndToEndPipeline, EndToEndPaths


def test_e2e_pipeline_runs_with_all_scenarios(tmp_path):
    runner = EcoAIMSEndToEndPipeline(
        paths=EndToEndPaths(
            supply_csv="S_2006_2024.csv",
            demand_csv="D_2006_2024.csv",
            output_dir=str(tmp_path),
        ),
        stream_id="qa-e2e-pipeline",
    )
    out = runner.run_pipeline(
        max_hist_rows=24 * 40,
        steps_per_scenario=4,
        scenarios=["normal_load", "peak_load", "cuaca_ekstrem", "sensor_missing_error"],
    )
    assert out["status"] == "success"
    assert isinstance(out["started_at"], str)
    assert isinstance(out["completed_at"], str)
    assert datetime.fromisoformat(out["started_at"]).tzinfo is not None
    assert datetime.fromisoformat(out["completed_at"]).tzinfo is not None
    assert "forecast_kpi" in out
    assert "dispatch_kpi" in out
    assert "dashboard_health" in out
    assert "certification_health" in out
    assert "last_export_status" in out
    assert out["last_export_status"]["status"] == "success"
    assert Path(out["summary_file"]).exists()


def test_e2e_pipeline_summary_json_shape(tmp_path):
    runner = EcoAIMSEndToEndPipeline(
        paths=EndToEndPaths(
            supply_csv="S_2006_2024.csv",
            demand_csv="D_2006_2024.csv",
            output_dir=str(tmp_path),
        ),
        stream_id="qa-e2e-pipeline-json",
    )
    out = runner.run_pipeline(max_hist_rows=24 * 30, steps_per_scenario=3, scenarios=["normal_load", "peak_load"])
    summary_file = Path(out["summary_file"])
    payload = json.loads(summary_file.read_text(encoding="utf-8"))
    expected_keys = {
        "status",
        "started_at",
        "completed_at",
        "stream_id",
        "forecast_kpi",
        "dispatch_kpi",
        "dashboard_health",
        "certification_health",
        "last_export_status",
        "qa_flag_summary",
    }
    assert set(payload.keys()) == expected_keys
    assert payload["status"] == "success"
    assert payload["forecast_kpi"]["MAE"]["HVAC"] >= 0.0
