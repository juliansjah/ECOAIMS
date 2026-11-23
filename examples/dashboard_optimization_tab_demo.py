"""
Demo Dashboard ECO-AIMS - Optimization Tab
Menampilkan tab optimization untuk energy dispatch optimization.
"""

import dash
from dash import dcc, html
import dash_bootstrap_components as dbc

from dashboard.tabs import MonitoringTab, ForecastingTab, OptimizationTab

# Initialize Dash app
app = dash.Dash(
    __name__, 
    external_stylesheets=[
        dbc.themes.DARKLY,
        dbc.icons.BOOTSTRAP
    ],
    suppress_callback_exceptions=True
)

server = app.server
app.title = "ECO-AIMS Dashboard - Optimization Demo"

# Initialize tabs
monitoring_tab = MonitoringTab()
forecasting_tab = ForecastingTab()
optimization_tab = OptimizationTab()

# Main Layout
app.layout = dbc.Container([
    # Header
    dbc.Row([
        dbc.Col([
            html.H2([
                html.I(className="bi bi-lightning-charge-fill me-2"),
                "ECO-AIMS Dashboard - Optimization Demo"
            ], className="text-center my-4"),
            html.P(
                "Energy Management System dengan AI-powered Optimization", 
                className="text-center text-muted mb-4"
            )
        ], width=12)
    ]),
    
    # Tabs Navigation
    dbc.Tabs([
        dbc.Tab(
            monitoring_tab.layout(),
            label=[html.I(className="bi bi-speedometer2 me-2"), "Monitoring"],
            tab_id="tab-monitoring",
            label_style={"cursor": "pointer"}
        ),
        dbc.Tab(
            forecasting_tab.layout(),
            label=[html.I(className="bi bi-graph-up me-2"), "Forecasting"],
            tab_id="tab-forecasting",
            label_style={"cursor": "pointer"}
        ),
        dbc.Tab(
            optimization_tab.layout(),
            label=[html.I(className="bi bi-sliders me-2"), "Optimization"],
            tab_id="tab-optimization",
            label_style={"cursor": "pointer"}
        ),
    ], id="tabs", active_tab="tab-optimization"),
    
    # Interval for real-time updates
    dcc.Interval(
        id='interval-component',
        interval=5*1000,  # Update every 5 seconds
        n_intervals=0
    ),
    
    # System state store (for monitoring tab)
    dcc.Store(id='system-state-store')
    
], fluid=True, className="p-3", style={"backgroundColor": "#222"})

# Register callbacks
monitoring_tab.register_callbacks(app)
forecasting_tab.register_callbacks(app)
optimization_tab.register_callbacks(app)

# Mock data generator for monitoring tab
@app.callback(
    dash.Output('system-state-store', 'data'),
    dash.Input('interval-component', 'n_intervals')
)
def update_system_state(n):
    """Generate mock system state data."""
    import json
    import numpy as np
    
    # Simulate realistic system state
    hour = (n % 24)
    
    # Battery SOC varies throughout the day
    soc = 0.5 + 0.2 * np.sin(2 * np.pi * hour / 24)
    soc = float(np.clip(soc, 0.2, 0.8))
    
    # PV generation during day
    pv_power = float(max(0, 40 * np.sin(np.pi * (hour - 6) / 12))) if 6 <= hour <= 18 else 0
    
    # Wind is variable
    wind_power = float(15 + 8 * np.sin(2 * np.pi * hour / 24) + np.random.normal(0, 2))
    wind_power = max(0, wind_power)
    
    # Load varies with time of day
    load_power = float(50 + 20 * np.sin(2 * np.pi * hour / 24) + np.random.normal(0, 3))
    load_power = max(0, load_power)
    
    # Calculate grid import/export
    renewable = pv_power + wind_power
    balance = renewable - load_power
    
    if balance >= 0:
        grid_import = 0
        grid_export = min(balance * 0.8, 30)
    else:
        grid_import = min(abs(balance), 50)
        grid_export = 0
    
    state = {
        "soc": soc,
        "battery_soc_pct": soc * 100,
        "pv_power": pv_power,
        "wind_power": wind_power,
        "load_power": load_power,
        "grid_import": grid_import,
        "grid_export": grid_export,
        "timestamp": f"2026-05-28 {hour:02d}:00:00"
    }
    
    return json.dumps(state)

if __name__ == "__main__":
    print("=" * 60)
    print("🚀 Starting ECO-AIMS Dashboard - Optimization Demo")
    print("=" * 60)
    print("\n📊 Dashboard Features:")
    print("   ✓ Real-time Monitoring")
    print("   ✓ Energy Forecasting")
    print("   ✓ Dispatch Optimization (NEW)")
    print("\n🌐 Access the dashboard at: http://127.0.0.1:8050")
    print("=" * 60)
    print("\n💡 Tips:")
    print("   - Switch to 'Optimization' tab to see energy dispatch optimization")
    print("   - Click 'Run' to trigger optimization")
    print("   - Adjust objective weights in advanced settings")
    print("   - View energy flow Sankey diagram")
    print("   - Monitor battery SOC profile")
    print("=" * 60)
    print("\nPress Ctrl+C to stop the server\n")
    
    app.run_server(debug=True, host='0.0.0.0', port=8050)
