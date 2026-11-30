"""Tes CLI precooling.krke_params: zona floor2_a memakai parameter KRKE, zona lain tidak berubah."""

from ai_forecast.mpc_adapter import isolated_precooling_config


def test_cli_simpan_krke_hanya_zona_dipilih(tmp_path, capsys):
    with isolated_precooling_config(str(tmp_path)):
        import precooling.config_service as cs
        from precooling import krke_params as k
        assert k.main(["--zone", "floor2_a", "--weather", "aws"]) == 0
        a = cs._CONFIG_SERVICE.get_active("floor2_a")
        assert a.building.floor_area_m2 == 100.8 and a.building.thermal_tau_h == 3.03
        assert (a.comfort.minimum_indoor_temperature_c, a.comfort.maximum_indoor_temperature_c) == (23.0, 26.0)
        assert a.hvac.max_setpoint_rate_c_per_h == 1.5
        assert cs._CONFIG_SERVICE.get_active("floor1_a").building.floor_area_m2 != 100.8
    assert '"zone": "floor2_a"' in capsys.readouterr().out
