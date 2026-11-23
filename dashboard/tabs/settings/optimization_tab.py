"""
ECOAIMS — dashboard/tabs/optimization_tab.py
Tab Multi-Objective Optimization dengan Mode-Switcher Supply/Demand

Toggle switch:
  OFF (default) → Panel Supply: radar multi-objective
  ON            → Panel Demand: scatter "Cost of Accuracy vs Value of Compliance"
"""
from __future__ import annotations

import json
import os

import numpy as np
from dash import html, dcc, Input, Output, State
import dash_bootstrap_components as dbc
import plotly.graph_objects as go

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_MANIFEST_PATH = os.path.join(_ROOT, "models", "demand_manifest.json")

def _load_models() -> list[dict]:
    with open(_MANIFEST_PATH, encoding="utf-8") as f:
        return json.load(f)["models"]

MODELS = _load_models()

C = {
    "bg":     "#0d1117",
    "card":   "#161b22",
    "border": "#30363d",
    "accent": "#00d4aa",
    "blue":   "#0ea5e9",
    "warn":   "#f59e0b",
    "danger": "#ef4444",
    "purple": "#a78bfa",
    "text":   "#e6edf3",
    "muted":  "#8b949e",
    "success":"#22c55e",
}

def _kpi(title: str, value: str, unit: str,
         color: str = C["accent"], icon: str = "📊") -> dbc.Col:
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

# ── Panel Supply (default, statis) ────────────────────────────────────────────
def _build_supply_panel() -> html.Div:
    cats   = ["Cost", "Carbon", "Comfort", "Reliability", "Peak Shaving"]
    before = [0.55, 0.40, 0.80, 0.70, 0.50]
    after  = [0.82, 0.75, 0.88, 0.91, 0.78]

    fig_radar = go.Figure()
    fig_radar.add_trace(go.Scatterpolar(
        r=before + [before[0]], theta=cats + [cats[0]],
        fill="toself", name="Baseline",
        line=dict(color=C["muted"], width=1.5),
        fillcolor="rgba(139,148,158,0.12)"))
    fig_radar.add_trace(go.Scatterpolar(
        r=after + [after[0]], theta=cats + [cats[0]],
        fill="toself", name="Optimized",
        line=dict(color=C["accent"], width=2),
        fillcolor="rgba(0,212,170,0.12)"))
    fig_radar.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        polar=dict(
            bgcolor="rgba(0,0,0,0)",
            radialaxis=dict(visible=True, range=[0, 1],
                            gridcolor=C["border"], color=C["muted"]),
            angularaxis=dict(gridcolor=C["border"], color=C["text"]),
        ),
        font=dict(color=C["text"]),
        legend=dict(bgcolor="rgba(0,0,0,0)", orientation="h", x=0.28, y=-0.08),
        margin=dict(l=50, r=50, t=50, b=60),
    )

    # Bar: improvement per dimensi
    improvements = [(a - b) / b * 100 for a, b in zip(after, before)]
    fig_bar = go.Figure(go.Bar(
        x=cats, y=improvements,
        marker_color=[C["accent"] if v >= 0 else C["danger"] for v in improvements],
        text=[f"+{v:.0f}%" if v >= 0 else f"{v:.0f}%" for v in improvements],
        textposition="outside", textfont=dict(size=9, color=C["muted"]),
    ))
    fig_bar.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=C["text"], size=10),
        xaxis=dict(showgrid=False),
        yaxis=dict(showgrid=True, gridcolor=C["border"], title="Peningkatan (%)"),
        margin=dict(l=44, r=20, t=30, b=44),
        showlegend=False,
        title=dict(text="Peningkatan per Dimensi Optimasi",
                   font=dict(size=11, color=C["muted"]), x=0.01),
    )

    return html.Div([
        dbc.Row([
            _kpi("Cost Saving",      "27.4", "%",   C["purple"], "💰"),
            _kpi("Carbon Reduction", "35.1", "%",   C["accent"], "🌿"),
            _kpi("Comfort Index",    "+10.2","pts", C["blue"],   "🏢"),
            _kpi("Reliability",      "99.1", "%",   C["warn"],   "🛡️"),
        ], className="g-2 mb-3"),
        dbc.Row([
            dbc.Col(dcc.Graph(figure=fig_radar, config={"displayModeBar": False},
                              style={"height": "360px"}), md=6),
            dbc.Col(dcc.Graph(figure=fig_bar,   config={"displayModeBar": False},
                              style={"height": "360px"}), md=6),
        ]),
        html.Div("⚙️  Multi-Objective Optimization — Tahap 9 ECOAIMS",
                 style={"color": C["muted"], "fontSize": "0.78rem",
                        "textAlign": "center", "marginTop": "10px"}),
    ])


# ── Panel Demand (aktif saat toggle ON) ───────────────────────────────────────
def _build_demand_panel() -> html.Div:
    """
    Scatter chart: The Cost of Accuracy vs The Value of Compliance.
    Data real dari demand_manifest.json.
    """
    mapes      = [m["metrics"]["mape"] * 100       for m in MODELS]
    compliance = [m["metrics"]["compliance_rate"] * 100 for m in MODELS]
    names      = [m["name"]                              for m in MODELS]
    types      = [m["type"]                              for m in MODELS]
    inf_times  = [m["metrics"]["inference_time"] * 1000  for m in MODELS]
    is_prod    = [m.get("is_production_ready", False)    for m in MODELS]

    colors  = [C["accent"] if p else C["blue"] for p in is_prod]
    sizes   = [20 if p else 9 for p in is_prod]
    symbols = ["star" if p else "circle" for p in is_prod]

    fig = go.Figure()

    # Zona aman
    fig.add_hrect(
        y0=95, y1=102,
        fillcolor="rgba(0,212,170,0.07)", line_width=0,
        annotation_text="✅ Zona Operasional Aman (Compliance ≥ 95%)",
        annotation_font_size=8.5, annotation_font_color=C["accent"],
        annotation_position="top left",
    )

    fig.add_trace(go.Scatter(
        x=mapes, y=compliance,
        mode="markers+text",
        text=[n.split()[0] for n in names],
        textposition="top center",
        textfont=dict(size=8, color=C["muted"]),
        marker=dict(color=colors, size=sizes, symbol=symbols,
                    line=dict(width=1, color=C["border"])),
        customdata=list(zip(names, types,
                            [f"{c:.1f}%" for c in compliance],
                            [f"{t:.0f} ms" for t in inf_times])),
        hovertemplate=(
            "<b>%{customdata[0]}</b><br>"
            "Type: %{customdata[1]}<br>"
            "MAPE: %{x:.1f}%  |  Compliance: %{customdata[2]}<br>"
            "Inference: %{customdata[3]}<extra></extra>"
        ),
        showlegend=False,
    ))

    # Threshold
    fig.add_hline(y=95, line_color=C["warn"], line_dash="dash", line_width=1.2,
                  annotation_text="Compliance Threshold 95%",
                  annotation_font_size=8, annotation_font_color=C["warn"],
                  annotation_position="bottom right")

    # Annotasi khusus Hybrid-Cascade
    hybrid = next((m for m in MODELS if m.get("is_production_ready")), None)
    if hybrid:
        fig.add_annotation(
            x=hybrid["metrics"]["mape"] * 100,
            y=hybrid["metrics"]["compliance_rate"] * 100,
            text="⭐ Hybrid-Cascade<br>(Model Produksi)",
            showarrow=True, arrowhead=2, arrowcolor=C["accent"],
            font=dict(size=8.5, color=C["accent"]),
            bgcolor=C["card"], bordercolor=C["accent"], borderwidth=1,
            ax=60, ay=-40,
        )

    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=C["text"], size=10),
        margin=dict(l=48, r=24, t=44, b=48),
        xaxis=dict(showgrid=True, gridcolor=C["border"],
                   autorange="reversed",
                   title="MAPE (%) — lebih rendah = lebih akurat →",
                   zeroline=False),
        yaxis=dict(showgrid=True, gridcolor=C["border"],
                   title="Compliance Rate (%)", range=[65, 103],
                   zeroline=False),
        title=dict(
            text="The Cost of Accuracy vs The Value of Compliance",
            font=dict(size=11, color=C["muted"]), x=0.01,
        ),
    )

    return html.Div([
        dbc.Alert([
            html.Strong("💡 Argumen Disertasi: "),
            "Model dipilih bukan karena MAPE terkecil, melainkan karena satu-satunya "
            "yang memenuhi hard constraint operasional (compliance ≥ 95%) pada seluruh "
            "skenario uji. Hybrid-Cascade: trade-off MAPE yang diterima demi "
            "keamanan operasional 100%.",
        ], color="info", className="py-2 mb-3", style={"fontSize": "0.80rem"}),
        dbc.Row([
            _kpi("Model Benchmark",    "11",    "model",  C["blue"],   "🔬"),
            _kpi("Model Produksi",     "1",     "model",  C["accent"], "⭐"),
            _kpi("Compliance 100%",    "1/12",  "model",  C["accent"], "🛡️"),
            _kpi("Best Pure MAPE",     f"{min(mapes):.1f}", "%", C["purple"], "📈"),
        ], className="g-2 mb-3"),
        dcc.Graph(figure=fig, config={"displayModeBar": False},
                  style={"height": "400px"}),
    ])


# ═══════════════════════════════════════════════════════════════════════════════
# LAYOUT
# ═══════════════════════════════════════════════════════════════════════════════
def build_optimization_layout() -> html.Div:
    return html.Div([
        # ── Header + Toggle ───────────────────────────────────────────────
        dbc.Row([
            dbc.Col(html.Div([
                html.Span("MULTI-OBJECTIVE OPTIMIZATION",
                          style={"fontSize": "0.60rem", "color": C["purple"],
                                 "letterSpacing": "2px", "fontWeight": "700"}),
                html.H5("Analisis Pareto & Model Selection",
                        style={"color": C["text"], "margin": "3px 0 0",
                               "fontWeight": "700"}),
            ]), md=7),

            dbc.Col(html.Div([
                html.Label("Mode Tampilan:",
                           style={"color": C["muted"], "fontSize": "0.70rem",
                                  "display": "block", "marginBottom": "4px"}),
                dbc.RadioItems(
                    id="opt-mode-toggle",
                    options=[
                        {"label": "⚡ Supply Optimization", "value": "supply"},
                        {"label": "📊 Demand Model Analysis", "value": "demand"},
                    ],
                    value="supply",
                    inline=True,
                    inputStyle={"marginRight": "4px"},
                    labelStyle={"marginRight": "16px", "fontSize": "0.82rem",
                                "color": C["text"]},
                ),
            ]), md=5),
        ], className="mb-3 align-items-end"),

        # ── Panel container ───────────────────────────────────────────────
        html.Div(id="opt-panel-container"),

    ], style={"padding": "20px 24px"})


# ═══════════════════════════════════════════════════════════════════════════════
# CALLBACKS
# ═══════════════════════════════════════════════════════════════════════════════
def register_optimization_callbacks(app) -> None:

    @app.callback(
        Output("opt-panel-container", "children"),
        Input("opt-mode-toggle", "value"),
    )
    def _switch_panel(mode: str):
        if mode == "demand":
            return _build_demand_panel()
        return _build_supply_panel()
