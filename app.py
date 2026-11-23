"""
ECOAIMS Dashboard — app.py  (Fase 2 — Modular Architecture)

Import tabs dari dashboard/tabs/:
  demand_tab       → Tab Demand Forecasting (fully interactive)
  supply_tab       → Tab Supply Forecasting
  optimization_tab → Tab Optimization + Mode Switcher
"""
from __future__ import annotations

import os
import sys
import logging

from dash import Dash, html, dcc
import dash_bootstrap_components as dbc

# ── sys.path ──────────────────────────────────────────────────────────────────
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("ecoaims.app")

# ── Import tab modules ────────────────────────────────────────────────────────
from dashboard.tabs.demand_tab       import build_demand_layout,       register_demand_callbacks
from dashboard.tabs.supply_tab       import build_supply_layout
from dashboard.tabs.optimization_tab import build_optimization_layout, register_optimization_callbacks

# ── Status backend ────────────────────────────────────────────────────────────
try:
    from backend.demand_engine import load_manifest
    _manifest_meta_ok = True
    logger.info("✅ Backend demand_engine tersambung")
except ImportError:
    _manifest_meta_ok = False
    logger.warning("⚠️  Backend tidak tersedia — mode simulasi aktif")

# ── Tema & konstanta ──────────────────────────────────────────────────────────
C = {
    "bg":      "#0d1117",
    "card":    "#161b22",
    "border":  "#30363d",
    "accent":  "#00d4aa",
    "text":    "#e6edf3",
    "muted":   "#8b949e",
    "success": "#22c55e",
    "warn":    "#f59e0b",
}

TAB_STYLE = dict(
    style={
        "background": C["card"], "color": C["muted"],
        "border": f"1px solid {C['border']}",
        "padding": "10px 22px", "fontWeight": "500", "fontSize": "0.84rem",
    },
    selected_style={
        "background": C["bg"], "color": C["accent"],
        "border": f"1px solid {C['border']}",
        "borderTop": f"2px solid {C['accent']}",
        "borderBottom": f"1px solid {C['bg']}",
        "padding": "10px 22px", "fontWeight": "600", "fontSize": "0.84rem",
    },
)

# ── Header ────────────────────────────────────────────────────────────────────
HEADER = html.Div(
    dbc.Row([
        dbc.Col(html.Div([
            html.Span("ECO",  style={"color": C["accent"], "fontWeight": "800",
                                     "fontSize": "1.5rem", "letterSpacing": "1px"}),
            html.Span("AIMS", style={"color": C["text"],   "fontWeight": "800",
                                     "fontSize": "1.5rem"}),
            html.Span(" · Smart BEMS",
                      style={"color": C["muted"], "fontSize": "0.85rem",
                             "marginLeft": "8px"}),
        ]), md=5,
           style={"display": "flex", "alignItems": "center"}),

        dbc.Col(html.Div([
            html.Div("Building Energy Management & AI Monitoring System",
                     style={"color": C["muted"], "fontSize": "0.72rem",
                            "letterSpacing": "0.5px"}),
            html.Div([
                html.Span(
                    "✅ Backend: Connected" if _manifest_meta_ok
                    else "⚠️  Simulation Mode",
                    style={"fontSize": "0.68rem",
                           "color": C["success"] if _manifest_meta_ok else C["warn"]},
                ),
                html.Span(" · ", style={"color": C["muted"], "fontSize": "0.68rem"}),
                html.Span("12 Demand Models · MILP Layer Active",
                          style={"color": C["muted"], "fontSize": "0.68rem"}),
            ]),
        ]), md=7,
           style={"textAlign": "right", "display": "flex",
                  "flexDirection": "column", "justifyContent": "center"}),
    ], align="center"),
    style={
        "background": C["card"],
        "padding": "10px 24px",
        "borderBottom": f"1px solid {C['border']}",
    },
)

# ── App ───────────────────────────────────────────────────────────────────────
app = Dash(
    __name__,
    external_stylesheets=[dbc.themes.BOOTSTRAP],
    suppress_callback_exceptions=True,
    title="ECOAIMS · Smart BEMS",
)

app.layout = html.Div([
    HEADER,
    dcc.Tabs(
        id="main-tabs",
        value="demand",
        children=[
            dcc.Tab(
                label="⚡ Demand Forecasting",
                value="demand",
                children=build_demand_layout(),
                **TAB_STYLE,
            ),
            dcc.Tab(
                label="☀️ Supply Forecasting",
                value="supply",
                children=build_supply_layout(),
                **TAB_STYLE,
            ),
            dcc.Tab(
                label="🎯 Optimization",
                value="optimization",
                children=build_optimization_layout(),
                **TAB_STYLE,
            ),
        ],
        colors={
            "border":     C["border"],
            "primary":    C["accent"],
            "background": C["card"],
        },
    ),
], style={
    "background":   C["bg"],
    "minHeight":    "100vh",
    "fontFamily":   "'Segoe UI', system-ui, -apple-system, sans-serif",
})

# ── Daftarkan semua callbacks ─────────────────────────────────────────────────
register_demand_callbacks(app)
register_optimization_callbacks(app)

# ── Run ───────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    # Read env variables for production mode compatibility
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8050"))
    debug_mode = int(os.getenv("DASH_DEBUG", "1")) == 1
    use_reloader = int(os.getenv("DASH_USE_RELOADER", str(int(debug_mode)))) == 1
    
    logger.info(f"🚀 ECOAIMS Dashboard starting on http://{host}:{port}")
    logger.info(f"   Debug mode: {debug_mode}, Reloader: {use_reloader}")
    
    app.run(
        host=host,
        port=port,
        debug=debug_mode,
        use_reloader=use_reloader
    )
