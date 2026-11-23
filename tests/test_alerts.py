import pytest
from dashboard.alerts import AlertManager

def test_battery_low():
    mgr = AlertManager()
    alerts = mgr.check_conditions({"soc": 0.15, "re_generation": 0, "demand": 100, "grid_availability": True, "grid_cost": "low"})
    assert any("Baterai hampir habis" in a["message"] for a in alerts)

def test_grid_high_cost():
    mgr = AlertManager()
    alerts = mgr.check_conditions({"soc": 0.5, "re_generation": 0, "demand": 100, "grid_availability": True, "grid_cost": "high"})
    assert any("Biaya energi grid tinggi" in a["message"] for a in alerts)