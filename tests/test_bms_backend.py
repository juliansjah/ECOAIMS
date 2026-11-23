import pytest
from battery.bms_backend import BatteryManagementSystem, BatteryCell

def test_bms_init():
    bms = BatteryManagementSystem()
    assert bms.get_soc() == 0.5
    assert len(bms.cells) == 14

def test_soc_bounds():
    bms = BatteryManagementSystem()
    bms.soc = 0.1
    assert not bms.allow_discharge()
    bms.soc = 0.9
    assert not bms.allow_charge()

def test_voltage_protection():
    bms = BatteryManagementSystem()
    bms.update_cell_measurement([4.3] * 14, [25] * 14)
    assert "OVER_VOLTAGE_cell_0" in bms.alerts

def test_balance():
    bms = BatteryManagementSystem()
    bms.update_cell_measurement([3.5, 3.6] + [3.55] * 12, [25] * 14)
    bal = bms.balance_cells()
    assert bal["cell_1"] > 0  # sel 1 lebih tinggi, balancing aktif

def test_renewable_integration():
    bms = BatteryManagementSystem()
    res = bms.integrate_renewable(pv_power=2000, wind_power=1000, load_power=1500)
    assert res["charge_a"] > 0  # surplus, charge baterai