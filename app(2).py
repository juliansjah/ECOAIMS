import json
import os
import numpy as np
from dash import Dash, html, dcc, Input, Output, callback
import dash_bootstrap_components as dbc
import plotly.graph_objects as go
import plotly.express as px

# ── Load manifest ─────────────────────────────────────────────────────────────
# Gunakan path relatif terhadap lokasi file app.py
# File manifest berada di folder models/
MANIFEST_PATH = os.path.join(os.path.dirname(__file__), "models", "demand_manifest.json")
with open(MANIFEST_PATH) as f:
    MANIFEST = json.load(f)
MODELS = MANIFEST["models"]
MODEL_OPTIONS = [{"label": m["name"], "value": m["id"]} for m in MODELS]
MODEL_MAP = {m["id"]: m for m in MODELS}

# ── Warna tema ECOAIMS ────────────────────────────────────────────────────────
COLORS = {
    "bg":       "#0d1117",
    "card":     "#161b22",
    "border":   "#30363d",
    "accent":   "#00d4aa",
    "accent2":  "#0ea5e9",
    "warn":     "#f59e0b",
    "danger":   "#ef4444",
    "text":     "#e6edf3",
    "muted":    "#8b949e",
}

# ── Helper: generate simulasi data time-series ───────────────────────────────
def simulate_forecast(model_id, n=96):
    np.random.seed(hash(model_id) % 2**31)
    m = MODEL_MAP[model_id]
    t = np.linspace(0, 4 * np.pi, n)
    base = 120 + 40 * np.sin(t - np.pi / 2)
    noise_scale = m["mape"] * 120
    actual = base + np.random.normal(0, noise_scale * 0.5, n)
    predicted = base + np.random.normal(0, noise_scale, n)
    hours = [f"{i//4:02d}:{(i%4)*15:02d}" for i in range(n)]
    return hours, actual, predicted

# ── Komponen kartu metrik ─────────────────────────────────────────────────────
def metric_card(title, value, unit, color=COLORS["accent"], icon="📊"):
    return dbc.Card(
        dbc.CardBody([
            html.Div(icon, style={"fontSize": "1.4rem", "marginBottom": "4px"}),
            html.Div(title, style={"fontSize": "0.7rem", "color": COLORS["muted"],
                                   "textTransform": "uppercase", "letterSpacing": "1px"}),
            html.Div([
                html.Span(value, style={"fontSize": "1.6rem", "fontWeight": "700",
                                        "color": color}),
                html.Span(f" {unit}", style={"fontSize": "0.8rem", "color": COLORS["muted"]}),
            ]),
        ], style={"padding": "14px"}),
        style={"background": COLORS["card"], "border": f"1px solid {COLORS['border']}",
               "borderRadius": "8px", "borderTop": f"3px solid {color}"},
    )

# ── TAB 1 : Demand Forecasting ────────────────────────────────────────────────
def build_demand_tab():
    best = min(MODELS, key=lambda x: x["mape"])
    return html.Div([
        # Header baris
        dbc.Row([
            dbc.Col(html.Div([
                html.Div("DEMAND ENERGY FORECASTING",
                         style={"fontSize": "0.65rem", "color": COLORS["accent"],
                                "letterSpacing": "2px", "fontWeight": "600"}),
                html.H4("Model Comparison & Live Forecast",
                        style={"color": COLORS["text"], "margin": "4px 0 0 0",
                               "fontWeight": "700"}),
            ]), md=8),
            dbc.Col(html.Div([
                html.Label("Pilih Model:", style={"color": COLORS["muted"],
                                                   "fontSize": "0.75rem",
                                                   "display": "block", "marginBottom": "4px"}),
                dcc.Dropdown(
                    id="model-selector",
                    options=MODEL_OPTIONS,
                    value=best["id"],
                    clearable=False,
                    style={"background": COLORS["card"], "color": COLORS["text"]},
                ),
            ]), md=4),
        ], className="mb-3"),

        # KPI row
        dbc.Row(id="kpi-row", className="mb-3 g-2"),

        # Grafik utama
        dbc.Row([
            dbc.Col(dcc.Graph(id="forecast-chart",
                              config={"displayModeBar": False},
                              style={"height": "320px"}), md=8),
            dbc.Col(dcc.Graph(id="anomaly-chart",
                              config={"displayModeBar": False},
                              style={"height": "320px"}), md=4),
        ], className="mb-3"),

        # Tabel perbandingan semua model
        dbc.Row([
            dbc.Col([
                html.Div("PERBANDINGAN SEMUA MODEL",
                         style={"fontSize": "0.65rem", "color": COLORS["accent2"],
                                "letterSpacing": "2px", "fontWeight": "600",
                                "marginBottom": "8px"}),
                dcc.Graph(id="model-compare-chart",
                          config={"displayModeBar": False},
                          style={"height": "260px"}),
            ])
        ]),
    ], style={"padding": "20px"})


# ── TAB 2 : Supply Forecasting (placeholder profesional) ──────────────────────
def build_supply_tab():
    fig = go.Figure()
    np.random.seed(42)
    x = list(range(24))
    fig.add_trace(go.Scatter(x=x, y=200 + 60 * np.sin(np.linspace(0, 2*np.pi, 24))
                             + np.random.normal(0, 5, 24),
                             mode="lines+markers", name="PV Generation",
                             line=dict(color=COLORS["warn"], width=2)))
    fig.add_trace(go.Scatter(x=x, y=80 + 20 * np.cos(np.linspace(0, 2*np.pi, 24))
                             + np.random.normal(0, 3, 24),
                             mode="lines", name="Grid Import",
                             line=dict(color=COLORS["accent2"], width=2, dash="dot")))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=COLORS["text"], size=11),
        legend=dict(bgcolor="rgba(0,0,0,0)"),
        xaxis=dict(showgrid=True, gridcolor=COLORS["border"],
                   title="Jam ke-"),
        yaxis=dict(showgrid=True, gridcolor=COLORS["border"],
                   title="kW"),
        margin=dict(l=40, r=20, t=30, b=40),
    )
    return html.Div([
        html.Div("SUPPLY ENERGY FORECASTING",
                 style={"fontSize": "0.65rem", "color": COLORS["warn"],
                        "letterSpacing": "2px", "fontWeight": "600", "marginBottom": "6px"}),
        html.H4("Proyeksi Supply 24 Jam", style={"color": COLORS["text"], "marginBottom": "16px"}),
        dbc.Row([
            dbc.Col(metric_card("PV Peak", "248", "kW", COLORS["warn"], "☀️"), md=3),
            dbc.Col(metric_card("Grid Import", "92", "kW", COLORS["accent2"], "🔌"), md=3),
            dbc.Col(metric_card("Self-Sufficiency", "72.3", "%", COLORS["accent"], "⚡"), md=3),
            dbc.Col(metric_card("Storage SoC", "65.4", "%", "#a78bfa", "🔋"), md=3),
        ], className="mb-3 g-2"),
        dcc.Graph(figure=fig, config={"displayModeBar": False}, style={"height": "340px"}),
        html.Div("⚙️  Modul ini dalam pengembangan aktif (Tahap 8 ECOAIMS)",
                 style={"color": COLORS["muted"], "fontSize": "0.8rem",
                        "marginTop": "12px", "textAlign": "center"}),
    ], style={"padding": "20px"})


# ── TAB 3 : Optimization (placeholder profesional) ────────────────────────────
def build_optimization_tab():
    categories = ["Cost", "Carbon", "Comfort", "Reliability", "Peak Shaving"]
    vals_before = [0.55, 0.40, 0.80, 0.70, 0.50]
    vals_after  = [0.82, 0.75, 0.88, 0.91, 0.78]
    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(r=vals_before + [vals_before[0]],
                                   theta=categories + [categories[0]],
                                   fill="toself", name="Baseline",
                                   line=dict(color=COLORS["muted"])))
    fig.add_trace(go.Scatterpolar(r=vals_after + [vals_after[0]],
                                   theta=categories + [categories[0]],
                                   fill="toself", name="Optimized",
                                   line=dict(color=COLORS["accent"])))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        polar=dict(bgcolor="rgba(0,0,0,0)",
                   radialaxis=dict(visible=True, range=[0, 1],
                                   gridcolor=COLORS["border"], color=COLORS["muted"]),
                   angularaxis=dict(gridcolor=COLORS["border"], color=COLORS["text"])),
        font=dict(color=COLORS["text"]),
        legend=dict(bgcolor="rgba(0,0,0,0)"),
        margin=dict(l=40, r=40, t=40, b=40),
    )
    return html.Div([
        html.Div("MULTI-OBJECTIVE OPTIMIZATION",
                 style={"fontSize": "0.65rem", "color": "#a78bfa",
                        "letterSpacing": "2px", "fontWeight": "600", "marginBottom": "6px"}),
        html.H4("Analisis Pareto & Optimasi Energi", style={"color": COLORS["text"], "marginBottom": "16px"}),
        dbc.Row([
            dbc.Col(metric_card("Cost Saving", "27.4", "%", "#a78bfa", "💰"), md=3),
            dbc.Col(metric_card("Carbon Reduction", "35.1", "%", COLORS["accent"], "🌿"), md=3),
            dbc.Col(metric_card("Comfort Index", "+10.2", "pts", COLORS["accent2"], "🏢"), md=3),
            dbc.Col(metric_card("Reliability", "99.1", "%", COLORS["warn"], "🛡️"), md=3),
        ], className="mb-3 g-2"),
        dcc.Graph(figure=fig, config={"displayModeBar": False}, style={"height": "360px"}),
        html.Div("⚙️  Modul ini dalam pengembangan aktif (Tahap 9 ECOAIMS)",
                 style={"color": COLORS["muted"], "fontSize": "0.8rem",
                        "marginTop": "12px", "textAlign": "center"}),
    ], style={"padding": "20px"})


# ── Layout utama ──────────────────────────────────────────────────────────────
app = Dash(__name__, external_stylesheets=[dbc.themes.BOOTSTRAP])

HEADER = html.Div([
    dbc.Row([
        dbc.Col(html.Div([
            html.Span("ECO", style={"color": COLORS["accent"], "fontWeight": "800",
                                    "fontSize": "1.5rem", "letterSpacing": "1px"}),
            html.Span("AIMS", style={"color": COLORS["text"], "fontWeight": "800",
                                     "fontSize": "1.5rem"}),
            html.Span(" · Smart BEMS",
                      style={"color": COLORS["muted"], "fontSize": "0.9rem",
                             "marginLeft": "8px"}),
        ]), md=6),
        dbc.Col(html.Div(
            "Building Energy Management & AI Monitoring System",
            style={"color": COLORS["muted"], "fontSize": "0.75rem",
                   "textAlign": "right", "paddingTop": "8px",
                   "letterSpacing": "0.5px"}
        ), md=6),
    ], align="center"),
], style={"background": COLORS["card"], "padding": "12px 24px",
          "borderBottom": f"1px solid {COLORS['border']}",
          "marginBottom": "0px"})

TAB_STYLE = {
    "background": COLORS["card"],
    "color": COLORS["muted"],
    "border": f"1px solid {COLORS['border']}",
    "padding": "10px 20px",
    "fontWeight": "500",
    "fontSize": "0.85rem",
}
TAB_SELECTED = {
    **TAB_STYLE,
    "background": COLORS["bg"],
    "color": COLORS["accent"],
    "borderTop": f"2px solid {COLORS['accent']}",
    "borderBottom": f"1px solid {COLORS['bg']}",
}

app.layout = html.Div([
    HEADER,
    dcc.Tabs(
        id="main-tabs",
        value="demand",
        children=[
            dcc.Tab(label="⚡ Demand Forecasting", value="demand",
                    style=TAB_STYLE, selected_style=TAB_SELECTED,
                    children=build_demand_tab()),
            dcc.Tab(label="☀️ Supply Forecasting", value="supply",
                    style=TAB_STYLE, selected_style=TAB_SELECTED,
                    children=build_supply_tab()),
            dcc.Tab(label="🎯 Optimization", value="optimization",
                    style=TAB_STYLE, selected_style=TAB_SELECTED,
                    children=build_optimization_tab()),
        ],
        style={"background": COLORS["card"], "borderBottom": f"1px solid {COLORS['border']}"},
        colors={"border": COLORS["border"], "primary": COLORS["accent"],
                "background": COLORS["card"]},
    ),
], style={"background": COLORS["bg"], "minHeight": "100vh",
          "fontFamily": "'Segoe UI', sans-serif"})


# ── Callbacks: Demand Tab ─────────────────────────────────────────────────────
@callback(
    Output("kpi-row", "children"),
    Output("forecast-chart", "figure"),
    Output("anomaly-chart", "figure"),
    Output("model-compare-chart", "figure"),
    Input("model-selector", "value"),
)
def update_demand_charts(model_id):
    m = MODEL_MAP[model_id]
    hours, actual, predicted = simulate_forecast(model_id)
    residuals = actual - predicted
    n_anomalies = int(len(residuals) * m["mape"])
    anomaly_color = COLORS["accent"] if m["mape"] < 0.05 else \
                    COLORS["warn"] if m["mape"] < 0.06 else COLORS["danger"]

    # ── KPI cards ──
    kpis = html.Fragment if False else [
        dbc.Col(metric_card("MAPE",
                            f"{m['mape']*100:.1f}", "%", anomaly_color, "🎯"), md=3),
        dbc.Col(metric_card("Inference Time",
                            f"{m['inference_time']*1000:.0f}", "ms",
                            COLORS["accent2"], "⏱️"), md=3),
        dbc.Col(metric_card("Anomali Terdeteksi",
                            str(n_anomalies), "titik",
                            anomaly_color, "🔍"), md=3),
        dbc.Col(metric_card("Model Aktif",
                            m["name"].split()[0], "",
                            COLORS["accent"], "🤖"), md=3),
    ]

    # ── Forecast chart ──
    fig_fc = go.Figure()
    fig_fc.add_trace(go.Scatter(
        x=hours, y=actual, mode="lines", name="Aktual",
        line=dict(color=COLORS["text"], width=1.5)))
    fig_fc.add_trace(go.Scatter(
        x=hours, y=predicted, mode="lines", name="Prediksi",
        line=dict(color=COLORS["accent"], width=2)))
    # Highlight anomali sederhana
    threshold = np.std(residuals) * 2
    anomaly_idx = np.where(np.abs(residuals) > threshold)[0]
    if len(anomaly_idx):
        fig_fc.add_trace(go.Scatter(
            x=[hours[i] for i in anomaly_idx],
            y=[actual[i] for i in anomaly_idx],
            mode="markers", name="Anomali",
            marker=dict(color=anomaly_color, size=7, symbol="x")))
    _style_fig(fig_fc, "Forecast 24 Jam (kW)", "Jam", "kW")

    # ── Residual chart ──
    fig_res = go.Figure()
    bar_colors = [anomaly_color if abs(r) > threshold else COLORS["accent2"]
                  for r in residuals]
    fig_res.add_trace(go.Bar(
        x=hours[::4], y=residuals[::4],
        marker_color=bar_colors[::4], name="Residual"))
    _style_fig(fig_res, "Distribusi Residual (kW)", "Jam", "Δ kW")

    # ── Model comparison chart ──
    names = [m2["name"] for m2 in MODELS]
    mapes = [m2["mape"] * 100 for m2 in MODELS]
    times = [m2["inference_time"] * 1000 for m2 in MODELS]
    bar_c = [COLORS["accent"] if m2["id"] == model_id else COLORS["accent2"]
             for m2 in MODELS]
    fig_cmp = go.Figure()
    fig_cmp.add_trace(go.Bar(
        name="MAPE (%)", x=names, y=mapes,
        marker_color=bar_c, yaxis="y"))
    fig_cmp.add_trace(go.Scatter(
        name="Inference (ms)", x=names, y=times,
        mode="lines+markers", yaxis="y2",
        line=dict(color=COLORS["warn"], width=2),
        marker=dict(size=6)))
    fig_cmp.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=COLORS["text"], size=10),
        legend=dict(bgcolor="rgba(0,0,0,0)", orientation="h", x=0, y=1.1),
        xaxis=dict(showgrid=False, tickangle=-30),
        yaxis=dict(title="MAPE (%)", showgrid=True, gridcolor=COLORS["border"]),
        yaxis2=dict(title="Inference (ms)", overlaying="y", side="right",
                    showgrid=False),
        margin=dict(l=40, r=60, t=30, b=80),
        barmode="group",
    )

    return kpis, fig_fc, fig_res, fig_cmp


def _style_fig(fig, title, xlabel, ylabel):
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=COLORS["text"], size=10),
        legend=dict(bgcolor="rgba(0,0,0,0)", orientation="h", x=0, y=1.08),
        xaxis=dict(showgrid=True, gridcolor=COLORS["border"],
                   title=xlabel, nticks=8),
        yaxis=dict(showgrid=True, gridcolor=COLORS["border"], title=ylabel),
        margin=dict(l=40, r=20, t=30, b=40),
        title=dict(text=title, font=dict(size=11, color=COLORS["muted"]),
                   x=0.01),
    )


if __name__ == "__main__":
    app.run(debug=True, port=8050)
