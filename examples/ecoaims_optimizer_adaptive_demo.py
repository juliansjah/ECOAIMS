from optimizer.adaptive_control import AdaptiveDispatchOptimizer, run_optimizer_demo, simulate_optimizer_forecasts


def main():
    """Contoh penggunaan optimizer adaptive control untuk dispatch energi 24 jam."""
    demand_df, supply_df = simulate_optimizer_forecasts(periods=24, seed=23)
    optimizer = AdaptiveDispatchOptimizer(
        end_use_cols=["HVAC", "Lighting", "Pump"],
        critical_loads=["Lighting", "Pump"],
        flexible_loads=["HVAC"],
    )
    result = optimizer.optimize_dispatch(demand_df, supply_df)
    rolling_demand = demand_df.tail(6).reset_index(drop=True)
    rolling_supply = supply_df.tail(6).reset_index(drop=True)
    rolling_result = optimizer.rolling_update(rolling_demand, rolling_supply)
    quick = run_optimizer_demo(periods=24, seed=31)

    print("=== ECO-AIMS Optimizer & Adaptive Control Demo ===")
    print("Rows dispatch:", len(result.schedule))
    print("KPI:", result.kpi)
    print("Rolling rows:", len(rolling_result.schedule))
    print("Rolling KPI:", rolling_result.kpi)
    print("Quick demo total cost:", quick.kpi["total_cost"])
    print("Dashboard schema:", result.dashboard_payload["schema_version"])


if __name__ == "__main__":
    main()
