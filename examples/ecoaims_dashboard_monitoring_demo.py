from dashboard.monitoring import DashboardMonitoringService
from optimizer.adaptive_control import AdaptiveDispatchOptimizer, simulate_optimizer_forecasts


def main():
    """Simulasi dashboard monitoring ECO-AIMS dengan forecast, dispatch, alert, dan export artefak."""
    demand_df, supply_df = simulate_optimizer_forecasts(periods=24, seed=29)
    optimizer = AdaptiveDispatchOptimizer(
        optimizer_backend="hybrid",
        end_use_cols=["HVAC", "Lighting", "Pump"],
        critical_loads=["Lighting", "Pump"],
        flexible_loads=["HVAC"],
    )
    result = optimizer.optimize_dispatch(demand_df, supply_df)
    dashboard = DashboardMonitoringService(end_use_cols=["HVAC", "Lighting", "Pump"])
    for _, row in demand_df.iterrows():
        sensor_row = {
            "timestamp": row["timestamp"],
            "hvac": float(row["HVAC"]),
            "lighting": float(row["Lighting"]),
            "pump": float(row["Pump"]),
        }
        forecast_row = {
            "timestamp": row["timestamp"],
            "hvac": float(row["HVAC"]) * 1.02,
            "lighting": float(row["Lighting"]) * 0.98,
            "pump": float(row["Pump"]) * 1.01,
        }
        dashboard.update_forecast(stream_id="demo-dashboard", actual_row=sensor_row, forecast_row=forecast_row)
    dashboard.update_dispatch(
        stream_id="demo-dashboard",
        dispatch_rows=result.schedule.to_dict(orient="records"),
        kpi=result.kpi,
    )
    forecast_payload = dashboard.get_forecast_payload("demo-dashboard")
    dispatch_payload = dashboard.get_dispatch_payload("demo-dashboard")
    kpi_payload = dashboard.get_kpi_payload("demo-dashboard")
    artifacts = dashboard.export_certification_snapshot("demo-dashboard")

    print("=== ECO-AIMS Dashboard Monitoring Demo ===")
    print("Forecast history:", forecast_payload["history_size"])
    print("Dispatch history:", dispatch_payload["history_size"])
    print("Alert count:", len(kpi_payload["alerts"]))
    print("KPI:", kpi_payload["kpi"])
    print("Artifact files:", artifacts)


if __name__ == "__main__":
    main()
