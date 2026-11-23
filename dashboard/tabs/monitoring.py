
import json

from dash import Input, Output, dcc, html
import dash_bootstrap_components as dbc

class MonitoringTab:
    """
    Komponen Tab Real-Time Monitoring untuk Dashboard ECO-AIMS.
    Menampilkan status baterai, keseimbangan energi, grid, dan alerts.
    """
    
    def layout(self):
        return html.Div([
            # System Status Cards
            dbc.Row([
                dbc.Col([
                    dbc.Card([
                        dbc.CardHeader("Battery Status"),
                        dbc.CardBody([
                            html.H4(id="soc-display", className="text-center"),
                            dbc.Progress(id="soc-progress", value=50, striped=True, animated=True)
                        ])
                    ], color="secondary", outline=True)
                ], width=4),
                dbc.Col([
                    dbc.Card([
                        dbc.CardHeader("Energy Balance"),
                        dbc.CardBody([
                            html.P(id="energy-display")
                        ])
                    ], color="secondary", outline=True)
                ], width=4),
                dbc.Col([
                    dbc.Card([
                        dbc.CardHeader("Grid Status"),
                        dbc.CardBody([
                            html.P(id="grid-display")
                        ])
                    ], color="secondary", outline=True)
                ], width=4),
            ], className="mb-4 mt-4"),
            
            # Alert Section
            dbc.Row([
                dbc.Col([
                    html.H4("System Alerts", className="mb-3"),
                    html.Div(id="alert-container")
                ], width=12)
            ]),
        ])

    def register_callbacks(self, app):
        @app.callback(
            [Output("soc-display", "children"),
             Output("soc-progress", "value"),
             Output("soc-progress", "color"),
             Output("soc-progress", "label"),
             Output("energy-display", "children"),
             Output("grid-display", "children"),
             Output("alert-container", "children")],
            [Input("system-state-store", "data")]
        )
        def update_monitoring(data):
            if not data:
                return "---", 0, "secondary", "", "Waiting for data...", "Waiting for data...", []
            
            try:
                state = json.loads(data)
                
                # --- Battery Status ---
                soc_candidate = state.get("soc")
                if soc_candidate is None:
                    soc_pct_candidate = state.get("battery_soc_pct")
                    if soc_pct_candidate is None and isinstance(state.get("battery"), dict):
                        soc_pct_candidate = state["battery"].get("soc_pct")
                    if soc_pct_candidate is not None:
                        soc_candidate = float(soc_pct_candidate) / 100.0
                if soc_candidate is None and isinstance(state.get("battery"), dict):
                    soc_candidate = state["battery"].get("soc")
                if soc_candidate is None:
                    return "---", 0, "secondary", "", "Waiting for data...", "Waiting for data...", []

                soc_val_safe = float(max(0.2, min(0.8, float(soc_candidate))))
                soc_pct = soc_val_safe * 100
                
                soc_color = "success"
                status_label = ""
                
                if soc_val_safe < 0.2:
                    soc_color = "danger"
                    status_label = "CRITICAL LOW"
                elif soc_val_safe > 0.8:
                    soc_color = "warning"
                    status_label = "HIGH"
                
                soc_text = f"{soc_val_safe * 100:.1f}%"
                
                # --- Energy Balance ---
                re_gen = state.get("pv_power", 0) + state.get("wind_power", 0)
                demand = state.get("load_power", 0)
                balance = re_gen - demand
                
                if balance >= 0:
                    energy_text = f"SURPLUS: +{balance:.1f} kW (Charging/Exporting)"
                    energy_color = "text-success"
                else:
                    energy_text = f"DEFICIT: {balance:.1f} kW (Discharging/Importing)"
                    energy_color = "text-danger"
                
                energy_comp = html.Span(energy_text, className=energy_color)
                
                # --- Grid Status ---
                grid_imp = state.get("grid_import", 0)
                grid_exp = state.get("grid_export", 0)
                
                if grid_imp > 0:
                    grid_text = f"Importing: {grid_imp:.1f} kW"
                elif grid_exp > 0:
                    grid_text = f"Exporting: {grid_exp:.1f} kW"
                else:
                    grid_text = "Idle / Disconnected"
                    
                # --- Alerts ---
                # This should ideally come from AlertManager, but for monitoring tab display:
                alerts_display = []
                if soc_val_safe < 0.2:
                    alerts_display.append(dbc.Alert("Critical: Battery SOC too low!", color="danger"))
                
                return soc_text, soc_pct, soc_color, status_label, energy_comp, grid_text, alerts_display
                
            except Exception as e:
                return "Error", 0, "secondary", "", f"Error: {str(e)}", "Error", []
