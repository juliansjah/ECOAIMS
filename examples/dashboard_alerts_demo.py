
import dash
from dash import dcc, html, Input, Output, State, callback_context
import dash_bootstrap_components as dbc
import pandas as pd
import numpy as np
import time
from dashboard.alerts import AlertManager
from dashboard.tabs import MonitoringTab, ForecastingTab

# --- Mock Data Simulator ---
class SystemSimulator:
    def __init__(self):
        self.step = 0
        
    def get_next_state(self):
        self.step += 1
        # Simulasi siklus SoC naik turun
        soc = 0.5 + 0.4 * np.sin(self.step * 0.1) # Oscillate between 0.1 and 0.9
        
        # Simulasi RE vs Demand
        re_gen = 50 + 20 * np.sin(self.step * 0.2)
        demand = 40 + 10 * np.cos(self.step * 0.15)
        
        # Simulasi Grid Issues
        grid_avail = True
        if self.step % 50 > 45: # Grid mati sebentar
            grid_avail = False
            
        grid_cost = 'low'
        if self.step % 30 > 25:
            grid_cost = 'high'
            
        return {
            "soc": soc,
            "re_generation": re_gen,
            "demand": demand,
            "grid_availability": grid_avail,
            "grid_cost": grid_cost
        }

# --- Dash App Setup ---
app = dash.Dash(__name__, external_stylesheets=[dbc.themes.DARKLY, dbc.icons.BOOTSTRAP])
server = app.server
app.title = "ECO-AIMS Alert System"

simulator = SystemSimulator()
alert_manager = AlertManager()
monitoring_tab = MonitoringTab()
forecasting_tab = ForecastingTab()

# --- Layout ---
app.layout = dbc.Container([
    # Header
    dbc.Row([
        dbc.Col(html.H2("ECO-AIMS Real-Time Monitoring", className="text-center my-4"), width=12)
    ]),
    
    dbc.Tabs([
        dbc.Tab(label="Real-Time Monitoring", tab_id="tab-monitoring", children=[
            monitoring_tab.layout()
        ]),
        
        dbc.Tab(label="Forecasting", tab_id="tab-forecasting", children=[
            forecasting_tab.layout()
        ]),
    ], id="tabs", active_tab="tab-monitoring"),
    
    # Audio Element (Hidden)
    html.Audio(id="alert-audio", src="/assets/alert_sound.mp3", autoPlay=False),
    
    # Interval for updates (1 second for demo)
    dcc.Interval(id="interval-component", interval=2000, n_intervals=0)
    
], fluid=True)

# --- Register Callbacks ---
forecasting_tab.register_callbacks(app)

# --- Monitoring Callbacks ---
@app.callback(
    [
        Output("soc-display", "children"),
        Output("soc-progress", "value"),
        Output("soc-progress", "color"),
        Output("energy-display", "children"),
        Output("grid-display", "children"),
        Output("alert-container", "children"),
        Output("alert-audio", "autoPlay") # Trigger audio
    ],
    [Input("interval-component", "n_intervals")]
)
def update_dashboard(n):
    # 1. Get Simulation State
    state = simulator.get_next_state()
    
    # 2. Check Alerts
    active_alerts = alert_manager.check_conditions(state)
    play_sound = alert_manager.get_audio_trigger()
    
    # 3. Update UI Components
    
    # Battery
    soc_pct = state['soc'] * 100
    soc_color = "success"
    if state['soc'] < 0.2: soc_color = "danger"
    elif state['soc'] > 0.8: soc_color = "warning"
    
    soc_text = f"{soc_pct:.1f}%"
    
    # Energy
    energy_text = [
        html.Span(f"RE Gen: {state['re_generation']:.1f} kW", className="d-block text-success"),
        html.Span(f"Demand: {state['demand']:.1f} kW", className="d-block text-info")
    ]
    
    # Grid
    grid_status = "Available" if state['grid_availability'] else "UNAVAILABLE"
    grid_color = "text-success" if state['grid_availability'] else "text-danger"
    if state['grid_cost'] == 'high':
        grid_status += " (High Cost)"
        grid_color = "text-warning"
        
    grid_text = html.Span(grid_status, className=f"d-block {grid_color}")
    
    # Alerts Rendering
    alert_elements = []
    if not active_alerts:
        alert_elements.append(
            dbc.Alert("System Normal", color="success", className="d-flex align-items-center")
        )
    else:
        for alert in active_alerts:
            # Map internal colors to bootstrap colors or styles
            bs_color = "danger" if alert['color'] == "red" else \
                       "warning" if alert['color'] in ["orange", "gold"] else \
                       "info"
            
            icon = html.I(className=f"bi bi-{alert['icon']} me-2")
            
            alert_elements.append(
                dbc.Alert([icon, alert['message']], color=bs_color, className="d-flex align-items-center fw-bold")
            )
            
    # Audio Trigger logic
    # autoPlay property in HTML audio element is boolean. 
    # If True, it plays. However, browsers block autoplay often.
    # In a real app, use a client-side callback or dedicated audio library component.
    # For this demo, we toggle the prop.
    
    return (
        soc_text, 
        soc_pct, 
        soc_color, 
        energy_text, 
        grid_text, 
        alert_elements, 
        play_sound
    )

if __name__ == "__main__":
    app.run_server(debug=True, port=8050)
