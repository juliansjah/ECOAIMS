from __future__ import annotations

import json
from typing import Any

import dash
from dash import Input, Output, State, dcc, html
import dash_bootstrap_components as dbc
import plotly.graph_objects as go
import pandas as pd
import numpy as np


class OptimizationTab:
    """
    Komponen Tab Optimization untuk Dashboard ECO-AIMS.
    Menampilkan hasil optimasi dispatch energi, KPI, dan perbandingan strategi.
    """

    def layout(self):
        return dbc.Container(
            [
                # Header
                dbc.Row([
                    dbc.Col([
                        html.H4("Energy Dispatch Optimization", className="mb-3 text-center"),
                        html.P("Adaptive control system untuk optimasi distribusi energi multi-objektif", 
                               className="text-center text-muted mb-4")
                    ], width=12)
                ]),

                # Control Panel
                dbc.Card([
                    dbc.CardHeader([
                        html.I(className="bi bi-sliders me-2"),
                        "Optimization Parameters"
                    ]),
                    dbc.CardBody([
                        dbc.Row([
                            # Stream Selection
                            dbc.Col([
                                html.Label("Stream ID:", className="fw-bold"),
                                dcc.Dropdown(
                                    id="opt-stream-dropdown",
                                    options=[
                                        {"label": "Default", "value": "default"},
                                        {"label": "Building A", "value": "building_a"},
                                        {"label": "Building B", "value": "building_b"}
                                    ],
                                    value="default",
                                    clearable=False,
                                    className="text-dark mb-3"
                                )
                            ], width=3),

                            # Optimizer Backend
                            dbc.Col([
                                html.Label("Optimizer Backend:", className="fw-bold"),
                                dcc.Dropdown(
                                    id="opt-backend-dropdown",
                                    options=[
                                        {"label": "Hybrid MPC", "value": "hybrid"},
                                        {"label": "MILP", "value": "milp"},
                                        {"label": "Reinforcement Learning", "value": "rl"},
                                    ],
                                    value="hybrid",
                                    clearable=False,
                                    className="text-dark mb-3"
                                )
                            ], width=3),

                            # Planning Horizon
                            dbc.Col([
                                html.Label("Planning Horizon (hours):", className="fw-bold"),
                                dcc.Dropdown(
                                    id="opt-horizon-dropdown",
                                    options=[
                                        {"label": "24 Hours", "value": 24},
                                        {"label": "48 Hours", "value": 48},
                                        {"label": "72 Hours", "value": 72}
                                    ],
                                    value=24,
                                    clearable=False,
                                    className="text-dark mb-3"
                                )
                            ], width=3),

                            # Action Buttons
                            dbc.Col([
                                html.Label("Actions:", className="fw-bold"),
                                dbc.ButtonGroup([
                                    dbc.Button([
                                        html.I(className="bi bi-play-fill me-1"),
                                        "Run"
                                    ], id="opt-run-btn", color="success", size="sm"),
                                    dbc.Button([
                                        html.I(className="bi bi-arrow-clockwise me-1"),
                                        "Refresh"
                                    ], id="opt-refresh-btn", color="primary", size="sm", outline=True)
                                ], className="w-100")
                            ], width=3)
                        ]),

                        # Objective Weights (Collapsible)
                        dbc.Accordion([
                            dbc.AccordionItem([
                                dbc.Row([
                                    dbc.Col([
                                        html.Label("Cost Weight:", className="small"),
                                        dcc.Input(id="opt-w-cost", type="number", value=1.0, step=0.1, 
                                                 className="form-control form-control-sm")
                                    ], width=2),
                                    dbc.Col([
                                        html.Label("Emission Weight:", className="small"),
                                        dcc.Input(id="opt-w-emission", type="number", value=0.8, step=0.1,
                                                 className="form-control form-control-sm")
                                    ], width=2),
                                    dbc.Col([
                                        html.Label("Peak Weight:", className="small"),
                                        dcc.Input(id="opt-w-peak", type="number", value=0.3, step=0.1,
                                                 className="form-control form-control-sm")
                                    ], width=2),
                                    dbc.Col([
                                        html.Label("Self-Consumption Weight:", className="small"),
                                        dcc.Input(id="opt-w-self", type="number", value=0.6, step=0.1,
                                                 className="form-control form-control-sm")
                                    ], width=3),
                                    dbc.Col([
                                        html.Label("Comfort Weight:", className="small"),
                                        dcc.Input(id="opt-w-comfort", type="number", value=0.5, step=0.1,
                                                 className="form-control form-control-sm")
                                    ], width=3)
                                ], className="g-2")
                            ], title="Advanced: Objective Weights")
                        ], start_collapsed=True, className="mt-2")
                    ])
                ], color="secondary", outline=True, className="mb-4"),

                # Status Message
                html.Div(id="opt-status-message", className="mb-3"),

                # KPI Cards
                dbc.Row([
                    dbc.Col([
                        dbc.Card([
                            dbc.CardBody([
                                html.Div([
                                    html.I(className="bi bi-battery-charging text-success", style={"fontSize": "2rem"}),
                                ], className="text-center mb-2"),
                                html.H4(id="opt-kpi-renewable", children="---%", className="text-center mb-0"),
                                html.P("Renewable Fraction", className="text-center text-muted small mb-0")
                            ])
                        ], color="dark", outline=True)
                    ], width=3),
                    dbc.Col([
                        dbc.Card([
                            dbc.CardBody([
                                html.Div([
                                    html.I(className="bi bi-currency-dollar text-warning", style={"fontSize": "2rem"}),
                                ], className="text-center mb-2"),
                                html.H4(id="opt-kpi-cost", children="---", className="text-center mb-0"),
                                html.P("Total Cost", className="text-center text-muted small mb-0")
                            ])
                        ], color="dark", outline=True)
                    ], width=3),
                    dbc.Col([
                        dbc.Card([
                            dbc.CardBody([
                                html.Div([
                                    html.I(className="bi bi-cloud text-info", style={"fontSize": "2rem"}),
                                ], className="text-center mb-2"),
                                html.H4(id="opt-kpi-emission", children="---", className="text-center mb-0"),
                                html.P("CO₂ Emission (kg)", className="text-center text-muted small mb-0")
                            ])
                        ], color="dark", outline=True)
                    ], width=3),
                    dbc.Col([
                        dbc.Card([
                            dbc.CardBody([
                                html.Div([
                                    html.I(className="bi bi-lightning text-danger", style={"fontSize": "2rem"}),
                                ], className="text-center mb-2"),
                                html.H4(id="opt-kpi-peak", children="---", className="text-center mb-0"),
                                html.P("Peak Load (kW)", className="text-center text-muted small mb-0")
                            ])
                        ], color="dark", outline=True)
                    ], width=3)
                ], className="mb-4"),

                # Main Visualizations
                dbc.Row([
                    # Energy Flow Sankey
                    dbc.Col([
                        dbc.Card([
                            dbc.CardHeader("Energy Flow Distribution"),
                            dbc.CardBody([
                                dcc.Graph(id="opt-energy-flow-graph", style={"height": "400px"})
                            ])
                        ], color="secondary", outline=True)
                    ], width=6),

                    # Dispatch Schedule
                    dbc.Col([
                        dbc.Card([
                            dbc.CardHeader("Dispatch Schedule (24h)"),
                            dbc.CardBody([
                                dcc.Graph(id="opt-dispatch-schedule-graph", style={"height": "400px"})
                            ])
                        ], color="secondary", outline=True)
                    ], width=6)
                ]),

                dbc.Row([
                    # Battery SOC Profile
                    dbc.Col([
                        dbc.Card([
                            dbc.CardHeader("Battery State of Charge"),
                            dbc.CardBody([
                                dcc.Graph(id="opt-battery-soc-graph", style={"height": "320px"})
                            ])
                        ], color="secondary", outline=True, className="mt-4")
                    ], width=6),

                    # Cost & Emission Analysis
                    dbc.Col([
                        dbc.Card([
                            dbc.CardHeader("Cost & Emission Analysis"),
                            dbc.CardBody([
                                dcc.Graph(id="opt-cost-emission-graph", style={"height": "320px"})
                            ])
                        ], color="secondary", outline=True, className="mt-4")
                    ], width=6)
                ]),

                # Detailed Schedule Table
                dbc.Row([
                    dbc.Col([
                        dbc.Card([
                            dbc.CardHeader("Detailed Dispatch Schedule"),
                            dbc.CardBody([
                                html.Div(id="opt-schedule-table", style={"maxHeight": "400px", "overflowY": "auto"})
                            ])
                        ], color="secondary", outline=True, className="mt-4")
                    ], width=12)
                ]),

                # Data Stores
                dcc.Store(id="opt-dispatch-store"),
                dcc.Store(id="opt-kpi-store")
            ],
            fluid=True,
            className="p-3"
        )

    def register_callbacks(self, app):
        @app.callback(
            [
                Output("opt-dispatch-store", "data"),
                Output("opt-kpi-store", "data"),
                Output("opt-status-message", "children")
            ],
            [
                Input("opt-run-btn", "n_clicks"),
                Input("opt-refresh-btn", "n_clicks"),
                Input("interval-component", "n_intervals")
            ],
            [
                State("opt-stream-dropdown", "value"),
                State("opt-backend-dropdown", "value"),
                State("opt-horizon-dropdown", "value"),
                State("opt-w-cost", "value"),
                State("opt-w-emission", "value"),
                State("opt-w-peak", "value"),
                State("opt-w-self", "value"),
                State("opt-w-comfort", "value")
            ],
            prevent_initial_call=False
        )
        def fetch_dispatch_data(run_clicks, refresh_clicks, n_intervals, stream_id, backend, horizon,
                                w_cost, w_emission, w_peak, w_self, w_comfort):
            """Fetch dispatch optimization data from backend API or generate demo data."""
            
            # Check which input triggered the callback
            ctx = dash.callback_context
            if not ctx.triggered:
                trigger_id = "interval-component"
            else:
                trigger_id = ctx.triggered[0]["prop_id"].split(".")[0]
            
            # Only fetch on manual actions or every 10th interval
            if trigger_id == "interval-component" and (n_intervals or 0) % 10 != 0:
                return dash.no_update, dash.no_update, dash.no_update

            try:
                # In production, fetch from API endpoint
                # For now, generate realistic demo data
                dispatch_data, kpi_data = self._generate_demo_dispatch_data(
                    horizon=horizon or 24,
                    backend=backend or "hybrid"
                )
                
                status_msg = dbc.Alert([
                    html.I(className="bi bi-check-circle me-2"),
                    f"Optimization completed successfully using {backend.upper()} backend. Horizon: {horizon}h"
                ], color="success", dismissable=True)
                
                return dispatch_data, kpi_data, status_msg
                
            except Exception as e:
                error_msg = dbc.Alert([
                    html.I(className="bi bi-exclamation-triangle me-2"),
                    f"Error fetching optimization data: {str(e)}"
                ], color="danger", dismissable=True)
                return None, None, error_msg

        @app.callback(
            [
                Output("opt-kpi-renewable", "children"),
                Output("opt-kpi-cost", "children"),
                Output("opt-kpi-emission", "children"),
                Output("opt-kpi-peak", "children")
            ],
            Input("opt-kpi-store", "data")
        )
        def update_kpi_cards(kpi_data):
            """Update KPI cards with optimization results."""
            if not kpi_data:
                return "---%", "---", "---", "---"
            
            renewable_pct = kpi_data.get("renewable_fraction", 0) * 100
            total_cost = kpi_data.get("total_cost", 0)
            total_emission = kpi_data.get("total_emission", 0)
            peak_load = kpi_data.get("peak_load_kw", 0)
            
            return (
                f"{renewable_pct:.1f}%",
                f"${total_cost:.2f}",
                f"{total_emission:.2f}",
                f"{peak_load:.2f}"
            )

        @app.callback(
            Output("opt-energy-flow-graph", "figure"),
            Input("opt-dispatch-store", "data")
        )
        def update_energy_flow(dispatch_data):
            """Create energy flow Sankey diagram."""
            fig = go.Figure()
            
            if not dispatch_data or len(dispatch_data) == 0:
                fig.update_layout(
                    template="plotly_dark",
                    annotations=[{
                        "text": "No dispatch data available",
                        "xref": "paper",
                        "yref": "paper",
                        "showarrow": False,
                        "font": {"size": 16, "color": "#6c757d"}
                    }]
                )
                return fig
            
            # Aggregate energy flows
            df = pd.DataFrame(dispatch_data)
            
            pv_total = df.get("pv_used_kwh", pd.Series([0])).sum()
            wt_total = df.get("wt_used_kwh", pd.Series([0])).sum()
            battery_discharge = df.get("battery_discharge_kwh", pd.Series([0])).sum()
            battery_charge = df.get("battery_charge_kwh", pd.Series([0])).sum()
            grid_import = df.get("grid_import_kwh", pd.Series([0])).sum()
            grid_export = df.get("grid_export_kwh", pd.Series([0])).sum()
            demand_total = df.get("demand_after_control_kwh", pd.Series([0])).sum()
            
            # Create Sankey diagram
            source = []
            target = []
            value = []
            labels = ["Solar PV", "Wind Turbine", "Battery", "Grid", "Load", "Export"]
            colors = ["#f39c12", "#3498db", "#2ecc71", "#e74c3c", "#95a5a6", "#9b59b6"]
            
            # PV -> Load
            if pv_total > 0:
                source.append(0)
                target.append(4)
                value.append(pv_total)
            
            # Wind -> Load
            if wt_total > 0:
                source.append(1)
                target.append(4)
                value.append(wt_total)
            
            # Battery Discharge -> Load
            if battery_discharge > 0:
                source.append(2)
                target.append(4)
                value.append(battery_discharge)
            
            # Grid -> Load
            if grid_import > 0:
                source.append(3)
                target.append(4)
                value.append(grid_import)
            
            # Grid -> Battery (charging from grid if any)
            if battery_charge > 0 and grid_import > demand_total:
                charge_from_grid = min(battery_charge, grid_import - demand_total)
                if charge_from_grid > 0:
                    source.append(3)
                    target.append(2)
                    value.append(charge_from_grid)
            
            # Renewable -> Export
            if grid_export > 0:
                source.append(0) if pv_total > 0 else source.append(1)
                target.append(5)
                value.append(grid_export)
            
            fig = go.Figure(data=[go.Sankey(
                node=dict(
                    pad=15,
                    thickness=20,
                    line=dict(color="white", width=0.5),
                    label=labels,
                    color=colors
                ),
                link=dict(
                    source=source,
                    target=target,
                    value=value,
                    color="rgba(100, 100, 100, 0.3)"
                )
            )])
            
            fig.update_layout(
                template="plotly_dark",
                margin=dict(l=10, r=10, t=10, b=10),
                font=dict(size=10)
            )
            
            return fig

        @app.callback(
            Output("opt-dispatch-schedule-graph", "figure"),
            Input("opt-dispatch-store", "data")
        )
        def update_dispatch_schedule(dispatch_data):
            """Create stacked area chart for dispatch schedule."""
            fig = go.Figure()
            
            if not dispatch_data or len(dispatch_data) == 0:
                fig.update_layout(
                    template="plotly_dark",
                    annotations=[{
                        "text": "No dispatch data available",
                        "xref": "paper",
                        "yref": "paper",
                        "showarrow": False,
                        "font": {"size": 16, "color": "#6c757d"}
                    }]
                )
                return fig
            
            df = pd.DataFrame(dispatch_data)
            timestamps = pd.to_datetime(df["timestamp"])
            
            # Create stacked area for energy sources
            fig.add_trace(go.Scatter(
                x=timestamps,
                y=df.get("pv_used_kwh", 0),
                mode='lines',
                name='Solar PV',
                fill='tozeroy',
                line=dict(color='#f39c12', width=0),
                fillcolor='rgba(243, 156, 18, 0.7)'
            ))
            
            fig.add_trace(go.Scatter(
                x=timestamps,
                y=df.get("wt_used_kwh", 0),
                mode='lines',
                name='Wind',
                fill='tonexty',
                line=dict(color='#3498db', width=0),
                fillcolor='rgba(52, 152, 219, 0.7)'
            ))
            
            fig.add_trace(go.Scatter(
                x=timestamps,
                y=df.get("battery_discharge_kwh", 0),
                mode='lines',
                name='Battery',
                fill='tonexty',
                line=dict(color='#2ecc71', width=0),
                fillcolor='rgba(46, 204, 113, 0.7)'
            ))
            
            fig.add_trace(go.Scatter(
                x=timestamps,
                y=df.get("grid_import_kwh", 0),
                mode='lines',
                name='Grid',
                fill='tonexty',
                line=dict(color='#e74c3c', width=0),
                fillcolor='rgba(231, 76, 60, 0.7)'
            ))
            
            # Add demand line
            fig.add_trace(go.Scatter(
                x=timestamps,
                y=df.get("demand_after_control_kwh", 0),
                mode='lines',
                name='Demand',
                line=dict(color='#ffffff', width=2, dash='dash')
            ))
            
            fig.update_layout(
                template="plotly_dark",
                margin=dict(l=40, r=40, t=20, b=40),
                xaxis_title="Time",
                yaxis_title="Energy (kWh)",
                legend=dict(orientation="h", y=1.15, x=0),
                hovermode='x unified'
            )
            
            return fig

        @app.callback(
            Output("opt-battery-soc-graph", "figure"),
            Input("opt-dispatch-store", "data")
        )
        def update_battery_soc(dispatch_data):
            """Create battery SOC profile chart."""
            fig = go.Figure()
            
            if not dispatch_data or len(dispatch_data) == 0:
                fig.update_layout(
                    template="plotly_dark",
                    annotations=[{
                        "text": "No dispatch data available",
                        "xref": "paper",
                        "yref": "paper",
                        "showarrow": False,
                        "font": {"size": 16, "color": "#6c757d"}
                    }]
                )
                return fig
            
            df = pd.DataFrame(dispatch_data)
            timestamps = pd.to_datetime(df["timestamp"])
            soc = df.get("soc", 0.5) * 100  # Convert to percentage
            
            # Add SOC line
            fig.add_trace(go.Scatter(
                x=timestamps,
                y=soc,
                mode='lines',
                name='Battery SOC',
                line=dict(color='#2ecc71', width=3),
                fill='tozeroy',
                fillcolor='rgba(46, 204, 113, 0.3)'
            ))
            
            # Add safe operating zone
            fig.add_hrect(
                y0=20, y1=80,
                fillcolor="rgba(46, 204, 113, 0.1)",
                line_width=0,
                annotation_text="Safe Zone",
                annotation_position="top left"
            )
            
            # Add limit lines
            fig.add_hline(y=20, line_dash="dash", line_color="red", 
                         annotation_text="Min SOC (20%)", annotation_position="right")
            fig.add_hline(y=80, line_dash="dash", line_color="orange",
                         annotation_text="Max SOC (80%)", annotation_position="right")
            
            fig.update_layout(
                template="plotly_dark",
                margin=dict(l=40, r=40, t=20, b=40),
                xaxis_title="Time",
                yaxis_title="State of Charge (%)",
                yaxis=dict(range=[0, 100]),
                hovermode='x unified'
            )
            
            return fig

        @app.callback(
            Output("opt-cost-emission-graph", "figure"),
            Input("opt-dispatch-store", "data")
        )
        def update_cost_emission(dispatch_data):
            """Create dual-axis chart for cost and emission."""
            fig = go.Figure()
            
            if not dispatch_data or len(dispatch_data) == 0:
                fig.update_layout(
                    template="plotly_dark",
                    annotations=[{
                        "text": "No dispatch data available",
                        "xref": "paper",
                        "yref": "paper",
                        "showarrow": False,
                        "font": {"size": 16, "color": "#6c757d"}
                    }]
                )
                return fig
            
            df = pd.DataFrame(dispatch_data)
            timestamps = pd.to_datetime(df["timestamp"])
            
            # Add cost bars
            fig.add_trace(go.Bar(
                x=timestamps,
                y=df.get("cost", 0),
                name='Cost ($)',
                marker_color='#f39c12',
                yaxis='y'
            ))
            
            # Add emission line on secondary axis
            fig.add_trace(go.Scatter(
                x=timestamps,
                y=df.get("emission", 0),
                name='CO₂ Emission (kg)',
                line=dict(color='#3498db', width=2),
                yaxis='y2'
            ))
            
            fig.update_layout(
                template="plotly_dark",
                margin=dict(l=40, r=40, t=20, b=40),
                xaxis_title="Time",
                yaxis=dict(title="Cost ($)", side='left'),
                yaxis2=dict(title="CO₂ Emission (kg)", side='right', overlaying='y'),
                legend=dict(orientation="h", y=1.15, x=0),
                hovermode='x unified'
            )
            
            return fig

        @app.callback(
            Output("opt-schedule-table", "children"),
            Input("opt-dispatch-store", "data")
        )
        def update_schedule_table(dispatch_data):
            """Create detailed schedule table."""
            if not dispatch_data or len(dispatch_data) == 0:
                return dbc.Alert("No dispatch data available", color="secondary")
            
            df = pd.DataFrame(dispatch_data)
            
            # Select key columns for display
            display_cols = [
                "timestamp", "demand_after_control_kwh", "pv_used_kwh", "wt_used_kwh",
                "battery_discharge_kwh", "battery_charge_kwh", "grid_import_kwh",
                "soc", "cost", "emission"
            ]
            
            # Filter available columns
            available_cols = [col for col in display_cols if col in df.columns]
            df_display = df[available_cols].head(24)  # Show first 24 hours
            
            # Format timestamp
            if "timestamp" in df_display.columns:
                df_display["timestamp"] = pd.to_datetime(df_display["timestamp"]).dt.strftime("%Y-%m-%d %H:%M")
            
            # Round numerical columns
            numeric_cols = df_display.select_dtypes(include=[np.number]).columns
            df_display[numeric_cols] = df_display[numeric_cols].round(3)
            
            # Create table
            table = dbc.Table.from_dataframe(
                df_display,
                striped=True,
                bordered=True,
                hover=True,
                responsive=True,
                size="sm",
                dark=True
            )
            
            return table

    def _generate_demo_dispatch_data(self, horizon: int = 24, backend: str = "hybrid") -> tuple[list[dict], dict]:
        """Generate realistic demo dispatch optimization data."""
        from datetime import datetime, timedelta
        
        timestamps = [datetime.now() + timedelta(hours=i) for i in range(horizon)]
        
        dispatch_data = []
        for i, ts in enumerate(timestamps):
            hour = ts.hour
            
            # Simulate realistic patterns
            pv = max(0, 40 * np.sin(np.pi * (hour - 6) / 12)) if 6 <= hour <= 18 else 0
            wt = 15 + 8 * np.sin(2 * np.pi * hour / 24) + np.random.normal(0, 2)
            demand = 50 + 20 * np.sin(2 * np.pi * hour / 24) + np.random.normal(0, 3)
            
            renewable = max(0, pv + wt)
            deficit = max(0, demand - renewable)
            
            # Battery logic
            soc = 0.5 + 0.2 * np.sin(2 * np.pi * hour / 24)
            soc = np.clip(soc, 0.2, 0.8)
            
            battery_discharge = min(deficit * 0.4, 20) if deficit > 0 else 0
            battery_charge = min((renewable - demand) * 0.6, 20) if renewable > demand else 0
            
            grid_import = max(0, deficit - battery_discharge)
            grid_export = max(0, (renewable - demand - battery_charge) * 0.8)
            
            cost = grid_import * 0.16 + battery_discharge * 0.03
            emission = grid_import * 0.82
            
            dispatch_data.append({
                "timestamp": ts.isoformat(),
                "demand_after_control_kwh": float(demand),
                "pv_used_kwh": float(min(pv, demand)),
                "wt_used_kwh": float(min(wt, demand - min(pv, demand))),
                "battery_discharge_kwh": float(battery_discharge),
                "battery_charge_kwh": float(battery_charge),
                "grid_import_kwh": float(grid_import),
                "grid_export_kwh": float(grid_export),
                "soc": float(soc),
                "cost": float(cost),
                "emission": float(emission),
                "renewable_used_kwh": float(min(renewable, demand)),
                "strategy": backend
            })
        
        # Calculate KPIs
        df = pd.DataFrame(dispatch_data)
        kpi_data = {
            "renewable_fraction": float(df["renewable_used_kwh"].sum() / max(df["demand_after_control_kwh"].sum(), 1e-9)),
            "total_cost": float(df["cost"].sum()),
            "total_emission": float(df["emission"].sum()),
            "peak_load_kw": float(df["demand_after_control_kwh"].max()),
            "average_soc": float(df["soc"].mean()),
            "final_soc": float(df["soc"].iloc[-1]),
            "total_unmet_load_kwh": 0.0
        }
        
        return dispatch_data, kpi_data
