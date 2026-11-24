"""Model RH lama yang dikalibrasi untuk AC split tanpa kontrol RH (tracker 3.20)."""
from precooling.contracts import BuildingParams, PrecoolingEngineInput
from precooling.simulator import _dehum_params, simulate_setpoint_schedule
from tests.test_precooling_engine import _payload


def _m(**b):
    m = PrecoolingEngineInput.model_validate(_payload())
    return m.model_copy(update={"building": BuildingParams(**b)}) if b else m


def test_default_keeps_old_behaviour():
    m = _m()
    s, tgt = _dehum_params(m, 3.0, 57.0)
    assert tgt == 57.0 and abs(s - min(1.0, 0.6 * 3.0 / m.hvac.cooling_capacity_kw)) < 1e-12


def test_calibrated_target_ignores_rh_setpoint():
    m = _m(ac_rh_equilibrium_pct=52.0, ac_dehum_strength=1.0, ach=0.13)
    assert _dehum_params(m, 3.0, 60.0) == (1.0, 52.0)
    assert _dehum_params(m, 0.0, 60.0)[0] == 0.0          # AC tidak mendinginkan -> tidak mengeringkan


def test_rh_setpoint_no_longer_changes_result_when_calibrated():
    m = _m(ac_rh_equilibrium_pct=52.0, ach=0.13)
    n = len(m.weather)
    a = simulate_setpoint_schedule(m, [24.0] * n, [45.0] * n).series["zone_rh_pct"]
    b = simulate_setpoint_schedule(m, [24.0] * n, [60.0] * n).series["zone_rh_pct"]
    assert a == b


def test_empirical_tau_overrides_mass_class():
    from precooling.thermal_state import building_thermal_params
    r, c = building_thermal_params(BuildingParams(thermal_tau_h=1.7))
    assert r == 1.2 and abs(r * c - 1.7) < 1e-12
    assert building_thermal_params(BuildingParams()) == (1.2, 5.0)


def test_two_node_room_barely_follows_outdoor_swing():
    """Model dua simpul KRKE: suhu luar naik 8 K selama 6 jam, udara ruang (tanpa AC) naik < 1 K."""
    from precooling.thermal_state import ThermalState, step_thermal_2node
    s = ThermalState(zone_temp_c=28.0, mass_temp_c=28.0)
    for _ in range(24):
        s = step_thermal_2node(s, 34.0, 0.3, 0.0, 1.2, 2.4 / 1.2, 5.24, 20.8, 0.49, 0.25)
    assert 28.0 < s.zone_temp_c < 29.0


def test_two_node_thermostat_reaches_setpoint_without_overshoot():
    from precooling.thermal_state import ThermalState, hvac_cooling_2node, step_thermal_2node
    s = ThermalState(zone_temp_c=28.0, mass_temp_c=28.0)
    temps = []
    for _ in range(16):
        q = hvac_cooling_2node(s, 2.8, 26.0, 21.1, 1.2, 2.0, 0.49, 0.25)
        s = step_thermal_2node(s, 31.0, 2.8, q, 1.2, 2.0, 5.24, 20.8, 0.49, 0.25)
        temps.append(s.zone_temp_c)
    assert min(temps) > 25.9 and abs(temps[-1] - 26.0) < 0.05


def test_krke_params_validate():
    from precooling.config_service import validate_settings
    from precooling.krke_params import krke_settings
    assert validate_settings(krke_settings()) == []
