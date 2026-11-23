from pathlib import Path

import pytest

from api.database import SessionLocal
from api.models import AppConfig, SimulationData
from dashboard.monitoring import DashboardMonitoringService
from precooling.config_models import PrecoolingSettings


def test_dashboard_service_forecast_dispatch_kpi_and_alerts():
    service = DashboardMonitoringService(end_use_cols=["HVAC", "Lighting", "Pump"])
    service.update_forecast(
        stream_id="site-a",
        actual_row={"timestamp": "2026-03-10T00:00:00", "HVAC": 50.0, "Lighting": 20.0, "Pump": 10.0},
        forecast_row={"timestamp": "2026-03-10T00:00:00", "HVAC": 51.0, "Lighting": 19.5, "Pump": 10.2},
    )
    service.update_dispatch(
        stream_id="site-a",
        dispatch_rows=[
            {
                "timestamp": "2026-03-10T00:00:00",
                "soc": 0.15,
                "unmet_load_kwh": 7.2,
                "renewable_used_kwh": 10.0,
                "grid_import_kwh": 40.0,
                "dispatch_end_use_hvac_kwh": 50.0,
            }
        ],
        kpi={"total_cost": 220.0, "total_emission": 280.0, "renewable_fraction": 0.2},
    )
    f_payload = service.get_forecast_payload("site-a")
    d_payload = service.get_dispatch_payload("site-a")
    k_payload = service.get_kpi_payload("site-a")
    # In memory store returns only inserted rows if DB doesn't have old rows.
    # We will just assert that the length is at least 1
    assert f_payload["history_size"] >= 1
    assert "hvac" in f_payload["series_by_end_use"]
    assert d_payload["history_size"] >= 1
    assert "soc" in d_payload["dispatch_energy_series"]
    assert isinstance(k_payload["kpi"], dict)
    alert_codes = {a["code"] for a in k_payload["alerts"]}
    assert "battery_soc_low" in alert_codes
    assert "unmet_load_high" in alert_codes
    assert "cost_high" in alert_codes


def test_dashboard_service_export_certification_snapshot(tmp_path):
    service = DashboardMonitoringService(end_use_cols=["HVAC", "Lighting", "Pump"])
    service.update_forecast(
        stream_id="site-export",
        actual_row={"timestamp": "2026-03-10T01:00:00", "HVAC": 44.0, "Lighting": 19.0, "Pump": 9.0},
        forecast_row={"timestamp": "2026-03-10T01:00:00", "HVAC": 45.0, "Lighting": 18.5, "Pump": 9.2},
    )
    service.update_dispatch(
        stream_id="site-export",
        dispatch_rows=[
            {
                "timestamp": "2026-03-10T01:00:00",
                "soc": 0.55,
                "unmet_load_kwh": 0.0,
                "renewable_used_kwh": 15.0,
                "grid_import_kwh": 22.0,
            }
        ],
        kpi={"total_cost": 30.0, "total_emission": 18.0, "renewable_fraction": 0.62},
    )
    out = service.export_certification_snapshot(stream_id="site-export", output_dir=str(tmp_path))
    assert Path(out["forecast_csv"]).exists()
    assert Path(out["dispatch_csv"]).exists()
    assert Path(out["kpi_json"]).exists()
    assert Path(out["alerts_json"]).exists()
    assert Path(out["snapshot_json"]).exists()


def test_dashboard_service_kpi_overrides_invalid_mape_fields():
    service = DashboardMonitoringService(end_use_cols=["HVAC", "Lighting", "Pump"])
    service.update_forecast(
        stream_id="site-mape-override",
        actual_row={"timestamp": "2026-03-10T00:00:00", "HVAC": 50.0, "Lighting": 20.0, "Pump": 10.0},
        forecast_row={"timestamp": "2026-03-10T00:00:00", "HVAC": 51.0, "Lighting": 19.5, "Pump": 10.2},
    )
    service.update_dispatch(
        stream_id="site-mape-override",
        dispatch_rows=[{"timestamp": "2026-03-10T00:00:00", "soc": 0.5, "unmet_load_kwh": 0.0}],
        kpi={"mape_pct": None, "mape": None, "eui_kwh_per_m2": None, "eui": None},
    )
    payload = service.get_kpi_payload("site-mape-override")
    kpi = payload["kpi"]
    assert isinstance(kpi["mape_pct"], float)
    assert isinstance(kpi["mape"], float)
    assert 0.0 <= kpi["mape_pct"] <= 100.0
    assert 0.0 <= kpi["mape"] <= 100.0
    assert isinstance(kpi["eui_kwh_per_m2"], float)
    assert isinstance(kpi["eui"], float)


def test_dashboard_service_kpi_uses_active_floor_area_when_no_override(monkeypatch):
    monkeypatch.delenv("ECOAIMS_BUILDING_AREA_M2", raising=False)
    key = "precooling_active"
    new_area = 2000.0
    stream_id = "site-area-default"

    with SessionLocal() as db:
        for prefix in ("forecast", "dispatch", "kpi", "alerts"):
            db.query(SimulationData).filter(SimulationData.id == f"{prefix}_{stream_id}").delete()
        db.commit()

    with SessionLocal() as db:
        prev = db.query(AppConfig).filter(AppConfig.key == key).first()
        prev_value = prev.value if prev else None
        settings = PrecoolingSettings.model_validate({"version": 1, "building": {"floor_area_m2": new_area}})
        payload = settings.model_dump(mode="json")
        if prev:
            prev.value = payload
        else:
            db.add(AppConfig(key=key, value=payload))
        db.commit()

    try:
        service = DashboardMonitoringService(end_use_cols=["HVAC", "Lighting", "Pump"])
        service.update_forecast(
            stream_id=stream_id,
            actual_row={"timestamp": "2026-03-10T00:00:00", "HVAC": 50.0, "Lighting": 20.0, "Pump": 10.0},
            forecast_row={"timestamp": "2026-03-10T00:00:00", "HVAC": 51.0, "Lighting": 19.5, "Pump": 10.2},
        )
        out = service.get_kpi_payload(stream_id)
        assert float(out["meta"]["building_area_m2"]) == pytest.approx(new_area, abs=1e-9)
        assert float(out["kpi"]["eui_kwh_per_m2"]) == pytest.approx(80.0 / new_area, abs=1e-9)
    finally:
        with SessionLocal() as db:
            row = db.query(AppConfig).filter(AppConfig.key == key).first()
            if prev_value is None:
                if row:
                    db.delete(row)
            else:
                if row:
                    row.value = prev_value
                else:
                    db.add(AppConfig(key=key, value=prev_value))
            for prefix in ("forecast", "dispatch", "kpi", "alerts"):
                db.query(SimulationData).filter(SimulationData.id == f"{prefix}_{stream_id}").delete()
            db.commit()


def test_dashboard_service_kpi_window_uses_latest_live_record_when_enabled(monkeypatch):
    monkeypatch.setenv("ECOAIMS_DISABLE_LIVE_ENERGY_FILE", "0")
    records = [
        {"timestamp": "2026-04-07T06:45:00+00:00", "meter_kwh": 2.5},
        {"timestamp": "2026-04-07T06:50:00+00:00", "meter_kwh": 3.0},
    ]
    service = DashboardMonitoringService(end_use_cols=["HVAC", "Lighting", "Pump"])
    service.ingest_live_energy_payload({"stream_id": "default", "records": records})
    out = service.get_kpi_payload("default")
    assert out["window"]["end_ts"].startswith("2026-04-07T13:50:00")
    assert out["kpi"]["eui_numerator_source"] == "sensor_live_meter_kwh"
