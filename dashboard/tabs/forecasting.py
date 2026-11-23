
from dash import dcc, html, Input, Output, callback
import dash_bootstrap_components as dbc
import plotly.graph_objects as go
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

class ForecastingTab:
    """
    Komponen Tab Forecasting untuk Dashboard ECO-AIMS.
    Menampilkan prediksi konsumsi energi, produksi RE (PV & Wind), dan analisis akurasi.
    """
    
    def __init__(self):
        pass
        
    def layout(self):
        return dbc.Container([
            dbc.Row([
                dbc.Col([
                    html.H4("Energy Forecasting & Analysis", className="mb-4 text-center"),
                ], width=12)
            ]),
            
            # Controls
            dbc.Row([
                dbc.Col([
                    html.Label("Forecast Horizon:"),
                    dcc.Dropdown(
                        id="forecast-horizon-dropdown",
                        options=[
                            {"label": "24 Hours", "value": 24},
                            {"label": "48 Hours", "value": 48},
                            {"label": "7 Days", "value": 168}
                        ],
                        value=24,
                        clearable=False,
                        className="text-dark"
                    )
                ], width=4, className="mb-4")
            ]),
            
            # Graphs
            dbc.Row([
                # 1. Consumption Forecast
                dbc.Col([
                    dbc.Card([
                        dbc.CardHeader("Predicted Energy Consumption"),
                        dbc.CardBody([
                            dcc.Graph(id="consumption-forecast-graph")
                        ])
                    ], color="secondary", outline=True, className="mb-4")
                ], width=6),
                
                # 2. Renewable Generation Forecast
                dbc.Col([
                    dbc.Card([
                        dbc.CardHeader("Renewable Generation Forecast (PV & Wind)"),
                        dbc.CardBody([
                            dcc.Graph(id="re-forecast-graph")
                        ])
                    ], color="secondary", outline=True, className="mb-4")
                ], width=6)
            ]),
            
            dbc.Row([
                # 3. Historical vs Predicted Analysis
                dbc.Col([
                    dbc.Card([
                        dbc.CardHeader("Accuracy Analysis: Historical vs Predicted"),
                        dbc.CardBody([
                            dcc.Graph(id="accuracy-analysis-graph")
                        ])
                    ], color="secondary", outline=True)
                ], width=12)
            ])
        ], fluid=True, className="p-3")

    def register_callbacks(self, app):
        @app.callback(
            [Output("consumption-forecast-graph", "figure"),
             Output("re-forecast-graph", "figure"),
             Output("accuracy-analysis-graph", "figure")],
            [Input("forecast-horizon-dropdown", "value"),
             Input("interval-component", "n_intervals")] # Update real-time
        )
        def update_forecast_graphs(horizon, n):
            # --- Mock Data Generation (Replace with ML Model in Production) ---
            now = datetime.now()
            timestamps = [now + timedelta(hours=i) for i in range(horizon)]
            hist_timestamps = [now - timedelta(hours=i) for i in range(24)][::-1]
            
            # 1. Consumption Data
            # Pola harian sederhana + noise
            t = np.arange(horizon)
            consumption_pred = 50 + 20 * np.sin(2 * np.pi * t / 24) + np.random.normal(0, 2, horizon)
            
            # 2. RE Data
            pv_pred = np.clip(40 * np.sin(np.pi * (t % 24 - 6) / 12), 0, None) # Siang hari saja
            wind_pred = 20 + 10 * np.sin(2 * np.pi * t / 12) + np.random.normal(0, 5, horizon)
            
            # 3. Historical Data for Accuracy
            hist_actual = 50 + 20 * np.sin(2 * np.pi * np.arange(24) / 24) + np.random.normal(0, 2, 24)
            hist_pred = hist_actual + np.random.normal(0, 5, 24) # Ada error prediksi
            
            # --- Create Figures ---
            
            # Fig 1: Consumption
            fig_cons = go.Figure()
            fig_cons.add_trace(go.Scatter(x=timestamps, y=consumption_pred, mode='lines', name='Predicted Demand', line=dict(color='#00bc8c', width=3)))
            fig_cons.update_layout(
                template="plotly_dark",
                margin=dict(l=40, r=40, t=40, b=40),
                xaxis_title="Time",
                yaxis_title="Energy (kWh)",
                legend=dict(orientation="h", y=1.1)
            )
            
            # Fig 2: RE Generation
            fig_re = go.Figure()
            fig_re.add_trace(go.Scatter(x=timestamps, y=pv_pred, mode='lines', name='Solar PV', fill='tozeroy', line=dict(color='#f39c12')))
            fig_re.add_trace(go.Scatter(x=timestamps, y=wind_pred, mode='lines', name='Wind Turbine', fill='tonexty', line=dict(color='#3498db')))
            fig_re.update_layout(
                template="plotly_dark",
                margin=dict(l=40, r=40, t=40, b=40),
                xaxis_title="Time",
                yaxis_title="Generation (kWh)",
                legend=dict(orientation="h", y=1.1)
            )
            
            # Fig 3: Accuracy
            fig_acc = go.Figure()
            fig_acc.add_trace(go.Scatter(x=hist_timestamps, y=hist_actual, mode='lines+markers', name='Actual', line=dict(color='#e74c3c')))
            fig_acc.add_trace(go.Scatter(x=hist_timestamps, y=hist_pred, mode='lines', name='Predicted (Past)', line=dict(color='#95a5a6', dash='dash')))
            fig_acc.update_layout(
                template="plotly_dark",
                margin=dict(l=40, r=40, t=40, b=40),
                xaxis_title="Time (Past 24h)",
                yaxis_title="Energy (kWh)",
                legend=dict(orientation="h", y=1.1)
            )
            
            return fig_cons, fig_re, fig_acc
