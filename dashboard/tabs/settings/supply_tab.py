"""
ECOAIMS — dashboard/tabs/supply_tab.py
Tab Supply Energy Forecasting
"""
from __future__ import annotations

import numpy as np
from dash import html, dcc
import dash_bootstrap_components as dbc
import plotly.graph_objects as go

C = {
    "card":   "#161b22", "border": "#30363d",
    "accent": "#00d4aa", "blue":   "#0ea5e9",
    "warn":   "#f59e0b", "purple": "#a78bfa",
    "text":   "#e6edf3", "muted":  "#8b949e",
}

def _kpi(title, value, unit, color=C["accent"], icon="📊"):
    return dbc.Col(
        dbc.Card(dbc.CardBody([
            html.Div(icon, style={"fontSize": "1.25rem", "marginBottom": "2px"}),
            html.Div(title, style={"fontSize": "0.62rem", "color": C["muted"],
                                   "textTransform": "uppercase", "letterSpacing": "1px"}),
            html.Div([
                html.Span(value, style={"fontSize": "1.5rem", "fontWeight": "700",
                                        "color": color}),
                html.Span(f" {unit}", style={"fontSize": "0.75rem", "color": C["muted"]}),
            ]),
        ], style={"padding": "12px 16px"}),
            style={"background": C["card"], "border": f"1px solid {C['border']}",
                   "borderRadius": "8px", "borderTop": f"3px solid {color}"}),
        md=3, className="mb-2",
    )


def build_supply_layout() -> html.Div:
    np.random.seed(42)
    x  = list(range(24))
    pv   = (200 + 60 * np.sin(np.linspace(0, 2*np.pi, 24)) + np.random.normal(0, 5, 24))
    grid = (80  + 20 * np.cos(np.linspace(0, 2*np.pi, 24)) + np.random.normal(0, 3, 24))
    batt = np.cumsum(pv - grid) % 100

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=x, y=pv.tolist(), mode="lines+markers",
                             name="PV Generation",
                             line=dict(color=C["warn"], width=2),
                             marker=dict(size=4)))
    fig.add_trace(go.Scatter(x=x, y=grid.tolist(), mode="lines",
                             name="Grid Import",
                             line=dict(color=C["blue"], width=2, dash="dot")))
    fig.add_trace(go.Bar(x=x, y=batt.tolist(), name="Battery SoC (%)",
                         marker_color="rgba(167,139,250,0.4)",
                         yaxis="y2"))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=C["text"], size=10),
        legend=dict(bgcolor="rgba(0,0,0,0)", orientation="h", x=0, y=1.12),
        margin=dict(l=44, r=50, t=40, b=44),
        xaxis=dict(showgrid=True, gridcolor=C["border"], title="Jam ke-"),
        yaxis=dict(showgrid=True, gridcolor=C["border"], title="kW"),
        yaxis2=dict(title="SoC (%)", overlaying="y", side="right",
                    showgrid=False, range=[0, 120]),
        title=dict(text="Proyeksi Supply 24 Jam",
                   font=dict(size=11, color=C["muted"]), x=0.01),
        barmode="overlay",
    )

    return html.Div([
        html.Span("SUPPLY ENERGY FORECASTING",
                  style={"fontSize": "0.60rem", "color": C["warn"],
                         "letterSpacing": "2px", "fontWeight": "700"}),
        html.H5("Proyeksi PV, Grid & Battery 24 Jam",
                style={"color": C["text"], "margin": "4px 0 14px", "fontWeight": "700"}),
        dbc.Row([
            _kpi("PV Peak",          "248",  "kW",  C["warn"],   "☀️"),
            _kpi("Grid Import",       "92",   "kW",  C["blue"],   "🔌"),
            _kpi("Self-Sufficiency", "72.3", "%",   C["accent"], "⚡"),
            _kpi("Storage SoC",      "65.4", "%",   C["purple"], "🔋"),
        ], className="g-2 mb-3"),
        dcc.Graph(figure=fig, config={"displayModeBar": False},
                  style={"height": "360px"}),
        html.Div("⚙️  Supply Forecasting — Tahap 8 ECOAIMS (dalam pengembangan)",
                 style={"color": C["muted"], "fontSize": "0.78rem",
                        "textAlign": "center", "marginTop": "10px"}),
    ], style={"padding": "20px 24px"})
