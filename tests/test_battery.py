import pytest
from battery.simulation import Battery

def test_battery_init():
    b = Battery(capacity_kwh=10, max_charge_kw=5, max_discharge_kw=5)
    assert b.capacity_kwh == 10
    assert b.get_soc() == 0.5  # default 50 %

def test_charge_discharge():
    b = Battery(capacity_kwh=10, max_charge_kw=5, max_discharge_kw=5)
    res = b.step(net_load_kw=-3, dt_hours=1)  # surplus
    assert res["soc"] == pytest.approx(0.8, 0.01)

def test_soc_bounds():
    b = Battery(capacity_kwh=10, max_charge_kw=5, max_discharge_kw=5, soc_min=0.2, soc_max=0.8)
    # force to min
    b.current_energy_kwh = 2
    res = b.step(net_load_kw=20, dt_hours=1)
    assert res["soc"] >= 0.2