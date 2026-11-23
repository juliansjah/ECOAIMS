import numpy as np
import pandas as pd
import pytest

from optimizer.adaptive_control import AdaptiveDispatchOptimizer, OptimizerConfig, run_optimizer_demo, simulate_optimizer_forecasts


def test_optimize_dispatch_returns_expected_schema():
    demand_df, supply_df = simulate_optimizer_forecasts(periods=24, seed=10)
    optimizer = AdaptiveDispatchOptimizer(
        end_use_cols=["HVAC", "Lighting", "Pump"],
        critical_loads=["Lighting", "Pump"],
        flexible_loads=["HVAC"],
    )
    result = optimizer.optimize_dispatch(demand_df, supply_df)
    assert len(result.schedule) == 24
    assert "dispatch_end_use_HVAC_kwh" in result.schedule.columns
    assert "grid_import_kwh" in result.schedule.columns
    assert "soc" in result.schedule.columns
    assert "total_cost" in result.kpi
    assert "renewable_fraction" in result.kpi
    assert result.dashboard_payload["schema_version"] == "optimizer_dispatch_v1"


def test_optimizer_respects_basic_constraints():
    demand_df, supply_df = simulate_optimizer_forecasts(periods=24, seed=20)
    cfg = OptimizerConfig(
        battery_soc_initial=0.4,
        battery_soc_min=0.2,
        battery_soc_max=0.9,
        grid_import_limit_kw=50.0,
    )
    optimizer = AdaptiveDispatchOptimizer(config=cfg)
    result = optimizer.optimize_dispatch(demand_df, supply_df)
    sched = result.schedule
    assert (sched["soc"] >= cfg.battery_soc_min - 1e-9).all()
    assert (sched["soc"] <= cfg.battery_soc_max + 1e-9).all()
    assert (sched["grid_import_kwh"] <= cfg.grid_import_limit_kw * cfg.timestep_hours + 1e-9).all()
    assert (sched["unmet_load_kwh"] >= 0).all()


def test_rolling_update_and_fallback_path():
    optimizer = AdaptiveDispatchOptimizer()
    demand_df, supply_df = simulate_optimizer_forecasts(periods=8, seed=12)
    result = optimizer.rolling_update(demand_df, supply_df)
    assert len(result.schedule) == 8
    corrupt_demand = pd.DataFrame({"timestamp": demand_df["timestamp"], "HVAC": [np.nan] * 8})
    fallback = optimizer.rolling_update(corrupt_demand, supply_df)
    assert "strategy" in fallback.schedule.columns
    assert fallback.schedule["strategy"].iloc[0] in {"hybrid_mpc", "grid_fallback"}


def test_optimizer_demo_runs():
    out = run_optimizer_demo(periods=24, seed=41)
    assert len(out.schedule) == 24
    assert out.kpi["total_cost"] >= 0
    assert 0 <= out.kpi["renewable_fraction"] <= 1.0 + 1e-9


def test_optimize_dispatch_milp_backend_runs():
    demand_df, supply_df = simulate_optimizer_forecasts(periods=24, seed=77)
    optimizer = AdaptiveDispatchOptimizer(
        optimizer_backend="milp",
        end_use_cols=["HVAC", "Lighting", "Pump"],
        critical_loads=["Lighting", "Pump"],
        flexible_loads=["HVAC"],
    )
    result = optimizer.optimize_dispatch(demand_df, supply_df)
    assert len(result.schedule) == 24
    assert (result.schedule["strategy"] == "milp").all()
    assert "grid_import_kwh" in result.schedule.columns
    assert "total_cost" in result.kpi


def test_milp_charge_before_export_when_surplus_and_battery_has_room():
    demand_df = pd.DataFrame(
        [
            {"timestamp": "2026-04-02T00:00:00+00:00", "HVAC": 6.0, "Lighting": 2.0, "Pump": 2.0},
        ]
    )
    supply_df = pd.DataFrame(
        [
            {"timestamp": "2026-04-02T00:00:00+00:00", "PV_potential_kWh": 20.0, "WT_potential_kWh": 0.0},
        ]
    )
    cfg = OptimizerConfig(
        battery_soc_initial=0.2,
        battery_soc_min=0.2,
        battery_soc_max=0.8,
        battery_capacity_kwh=80.0,
        battery_max_charge_kw=30.0,
        grid_export_limit_kw=80.0,
        charge_before_export=True,
        allow_grid_export=True,
    )
    optimizer = AdaptiveDispatchOptimizer(
        config=cfg,
        optimizer_backend="milp",
        end_use_cols=["HVAC", "Lighting", "Pump"],
        critical_loads=["Lighting", "Pump"],
        flexible_loads=["HVAC"],
    )
    result = optimizer.optimize_dispatch(demand_df, supply_df)
    row = result.schedule.iloc[0].to_dict()
    assert float(row["battery_charge_kwh"]) == pytest.approx(10.0, abs=1e-6)
    assert float(row["grid_export_kwh"]) + float(row["curtailment_kwh"]) == pytest.approx(0.0, abs=1e-6)


def test_milp_charges_to_cap_then_allows_export_or_curtailment():
    demand_df = pd.DataFrame(
        [
            {"timestamp": "2026-04-02T00:00:00+00:00", "HVAC": 6.0, "Lighting": 2.0, "Pump": 2.0},
        ]
    )
    supply_df = pd.DataFrame(
        [
            {"timestamp": "2026-04-02T00:00:00+00:00", "PV_potential_kWh": 50.0, "WT_potential_kWh": 0.0},
        ]
    )
    cfg = OptimizerConfig(
        battery_soc_initial=0.2,
        battery_soc_min=0.2,
        battery_soc_max=0.8,
        battery_capacity_kwh=80.0,
        battery_max_charge_kw=30.0,
        grid_export_limit_kw=80.0,
        charge_before_export=True,
        allow_grid_export=True,
    )
    optimizer = AdaptiveDispatchOptimizer(
        config=cfg,
        optimizer_backend="milp",
        end_use_cols=["HVAC", "Lighting", "Pump"],
        critical_loads=["Lighting", "Pump"],
        flexible_loads=["HVAC"],
    )
    result = optimizer.optimize_dispatch(demand_df, supply_df)
    row = result.schedule.iloc[0].to_dict()
    assert float(row["battery_charge_kwh"]) == pytest.approx(30.0, abs=1e-6)
    assert float(row["grid_export_kwh"]) + float(row["curtailment_kwh"]) == pytest.approx(10.0, abs=1e-6)


def test_optimize_dispatch_rl_backend_runs():
    demand_df, supply_df = simulate_optimizer_forecasts(periods=24, seed=88)
    cfg = OptimizerConfig(
        rl_enabled=True,
        rl_train_episodes=10,
        rl_random_seed=7,
    )
    optimizer = AdaptiveDispatchOptimizer(
        config=cfg,
        optimizer_backend="rl",
        end_use_cols=["HVAC", "Lighting", "Pump"],
        critical_loads=["Lighting", "Pump"],
        flexible_loads=["HVAC"],
    )
    result = optimizer.optimize_dispatch(demand_df, supply_df)
    assert len(result.schedule) == 24
    assert (result.schedule["strategy"] == "rl_q").all()
    assert "dispatch_end_use_HVAC_kwh" in result.schedule.columns
    assert "grid_import_kwh" in result.schedule.columns
    assert "soc" in result.schedule.columns
    assert "total_cost" in result.kpi


def test_rl_charge_before_export_forces_charging_from_surplus():
    cfg = OptimizerConfig(
        battery_soc_initial=0.2,
        battery_soc_min=0.2,
        battery_soc_max=0.8,
        battery_capacity_kwh=80.0,
        battery_max_charge_kw=30.0,
        grid_export_limit_kw=80.0,
        charge_before_export=True,
        allow_grid_export=True,
    )
    optimizer = AdaptiveDispatchOptimizer(
        config=cfg,
        optimizer_backend="rl",
        end_use_cols=["HVAC", "Lighting", "Pump"],
        critical_loads=["Lighting", "Pump"],
        flexible_loads=["HVAC"],
    )
    demand_row = pd.Series({"timestamp": "2026-04-02T00:00:00+00:00", "HVAC": 6.0, "Lighting": 2.0, "Pump": 2.0})
    step, _, _ = optimizer._rl_step(
        t_idx=0,
        demand_row=demand_row,
        pv_potential=20.0,
        wt_potential=0.0,
        soc_energy=cfg.battery_soc_min * cfg.battery_capacity_kwh,
        battery_action_level=0.0,
        biofuel_on=False,
    )
    assert float(step["battery_charge_kwh"]) == pytest.approx(10.0, abs=1e-6)
    assert float(step["grid_export_kwh"]) + float(step["curtailment_kwh"]) == pytest.approx(0.0, abs=1e-6)


def test_rl_allow_grid_export_false_blocks_export():
    cfg = OptimizerConfig(
        battery_soc_initial=0.2,
        battery_soc_min=0.2,
        battery_soc_max=0.8,
        battery_capacity_kwh=80.0,
        battery_max_charge_kw=30.0,
        grid_export_limit_kw=80.0,
        charge_before_export=True,
        allow_grid_export=False,
    )
    optimizer = AdaptiveDispatchOptimizer(
        config=cfg,
        optimizer_backend="rl",
        end_use_cols=["HVAC", "Lighting", "Pump"],
        critical_loads=["Lighting", "Pump"],
        flexible_loads=["HVAC"],
    )
    demand_row = pd.Series({"timestamp": "2026-04-02T00:00:00+00:00", "HVAC": 6.0, "Lighting": 2.0, "Pump": 2.0})
    step, _, _ = optimizer._rl_step(
        t_idx=0,
        demand_row=demand_row,
        pv_potential=50.0,
        wt_potential=0.0,
        soc_energy=cfg.battery_soc_min * cfg.battery_capacity_kwh,
        battery_action_level=0.0,
        biofuel_on=False,
    )
    assert float(step["battery_charge_kwh"]) == pytest.approx(30.0, abs=1e-6)
    assert float(step["grid_export_kwh"]) == pytest.approx(0.0, abs=1e-6)
    assert float(step["curtailment_kwh"]) == pytest.approx(10.0, abs=1e-6)
