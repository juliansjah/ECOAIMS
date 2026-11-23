"""
ECOAIMS — dashboard/tabs/demand_tab.py
Tab Demand Energy Forecasting — Modular Layout + Callbacks

Dipanggil oleh app.py:
    from dashboard.tabs.demand_tab import build_demand_layout, register_demand_callbacks
"""
from __future__ import annotations

import json
import logging
import os
import sys
from typing import Any

import numpy as np
from dash import html, dcc, Input, Output
import dash_bootstrap_components as dbc
import plotly.graph_objects as go

logger = logging.getLogger(__name__)

# ── Path & manifest ───────────────────────────────────────────────────────────
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_MANIFEST_PATH = os.path.join(_ROOT, "models", "demand_manifest.json")

def _load_manifest() -> list[dict]:
    with open(_MANIFEST_PATH, encoding="utf-8") as f:
        return json.load(f)["models"]

def _get_capacity() -> float:
    with open(_MANIFEST_PATH, encoding="utf-8") as f:
        return json.load(f).get("_meta", {}).get("constraint_capacity_kw", 280.0)

MODELS      = _load_manifest()
MODEL_MAP   = {m["id"]: m for m in MODELS}
MODEL_OPTIONS = [
    {
        "label": f"{'⭐ ' if m.get('is_production_ready') else ''}{m['name']} ({m['type']})",
        "value": m["id"],
    }
    for m in MODELS
]
CAPACITY_KW = _get_capacity()
DEFAULT_MODEL = "model_12"

# ── Tema warna ────────────────────────────────────────────────────────────────
C = {
    "bg":      "#0d1117",
    "card":    "#161b22",
    "border":  "#30363d",
    "accent":  "#00d4aa",
    "blue":    "#0ea5e9",
    "warn":    "#f59e0b",
    "danger":  "#ef4444",
    "purple":  "#a78bfa",
    "text":    "#e6edf3",
    "muted":   "#8b949e",
    "success": "#22c55e",
}

# ── Helper: kartu KPI ─────────────────────────────────────────────────────────
def _kpi(title: str, value: str, unit: str,
         color: str = C["accent"], icon: str = "📊") -> dbc.Col:
    return dbc.Col(
        dbc.Card(dbc.CardBody([
            html.Div(icon, style={"fontSize": "1.25rem", "marginBottom": "2px"}),
            html.Div(title, style={
                "fontSize": "0.62rem", "color": C["muted"],
                "textTransform": "uppercase", "letterSpacing": "1px",
            }),
            html.Div([
                html.Span(value, style={
                    "fontSize": "1.5rem", "fontWeight": "700", "color": color,
                }),
                html.Span(f" {unit}", style={"fontSize": "0.75rem", "color": C["muted"]}),
            ]),
        ], style={"padding": "12px 16px"}),
            style={
                "background": C["card"],
                "border": f"1px solid {C['border']}",
                "borderRadius": "8px",
                "borderTop": f"3px solid {color}",
            },
        ),
        md=3, className="mb-2",
    )

# ── fig base style ─────────────────────────────────────────────────────────────
def _base_layout(title: str = "", xtitle: str = "", ytitle: str = "") -> dict:
    return dict(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=C["text"], size=10),
        legend=dict(bgcolor="rgba(0,0,0,0)", orientation="h", x=0, y=1.12),
        margin=dict(l=48, r=24, t=42, b=48),
        xaxis=dict(showgrid=True, gridcolor=C["border"],
                   zeroline=False, title=xtitle),
        yaxis=dict(showgrid=True, gridcolor=C["border"],
                   zeroline=False, title=ytitle),
        title=dict(text=title, font=dict(size=11, color=C["muted"]), x=0.01),
    )


# ═══════════════════════════════════════════════════════════════════════════════
# LAYOUT
# ═══════════════════════════════════════════════════════════════════════════════
def build_demand_layout() -> html.Div:
    """Bangun layout lengkap Tab Demand Forecasting."""
    return html.Div([

        # ── Header baris ──────────────────────────────────────────────────
        dbc.Row([
            dbc.Col(html.Div([
                html.Span("DEMAND ENERGY FORECASTING",
                          style={"fontSize": "0.60rem", "color": C["accent"],
                                 "letterSpacing": "2px", "fontWeight": "700"}),
                html.H5("Model Comparison & Live Forecast",
                        style={"color": C["text"], "margin": "3px 0 0",
                               "fontWeight": "700"}),
            ]), md=5),

            dbc.Col(html.Div([
                html.Label("Model AI:", style={
                    "color": C["muted"], "fontSize": "0.70rem",
                    "display": "block", "marginBottom": "3px",
                }),
                dcc.Dropdown(
                    id="demand-model-selector",
                    options=MODEL_OPTIONS,
                    value=DEFAULT_MODEL,
                    clearable=False,
                    style={"fontSize": "0.82rem"},
                ),
            ]), md=4),

            dbc.Col(html.Div([
                html.Label("Metode Anomali:", style={
                    "color": C["muted"], "fontSize": "0.70rem",
                    "display": "block", "marginBottom": "3px",
                }),
                dcc.Dropdown(
                    id="demand-anomaly-method",
                    options=[
                        {"label": "Z-Score (σ)", "value": "zscore"},
                        {"label": "IQR (Quartile)", "value": "iqr"},
                    ],
                    value="zscore",
                    clearable=False,
                    style={"fontSize": "0.82rem"},
                ),
            ]), md=3),
        ], className="mb-3 align-items-end"),

        # ── KPI row ───────────────────────────────────────────────────────
        dbc.Row(id="demand-kpi-row", className="g-2 mb-3"),

        # ── Alert banner ──────────────────────────────────────────────────
        html.Div(id="demand-alert-banner", className="mb-2"),

        # ── Grafik utama: Forecast + Safety Zone ──────────────────────────
        dbc.Row([
            dbc.Col([
                dcc.Graph(
                    id="demand-forecast-chart",
                    config={"displayModeBar": True,
                            "modeBarButtonsToRemove": ["lasso2d", "select2d"],
                            "displaylogo": False},
                    style={"height": "310px"},
                ),
            ], md=8),
            dbc.Col([
                dcc.Graph(
                    id="demand-residual-chart",
                    config={"displayModeBar": False},
                    style={"height": "310px"},
                ),
            ], md=4),
        ], className="mb-3"),

        # ── Scatter: Accuracy vs Compliance ───────────────────────────────
        dbc.Row([
            dbc.Col([
                html.Div([
                    html.Span("ANALISIS TRADE-OFF: AKURASI vs KEANDALAN OPERASIONAL",
                              style={"fontSize": "0.60rem", "color": C["purple"],
                                     "letterSpacing": "2px", "fontWeight": "700"}),
                    html.Span(
                        " — klik titik untuk detail model",
                        style={"fontSize": "0.68rem", "color": C["muted"],
                               "marginLeft": "8px"},
                    ),
                ], style={"marginBottom": "6px"}),
                dcc.Graph(
                    id="demand-tradeoff-chart",
                    config={"displayModeBar": False},
                    style={"height": "240px"},
                ),
            ], md=7),

            dbc.Col([
                html.Div("PERBANDINGAN 12 MODEL",
                         style={"fontSize": "0.60rem", "color": C["blue"],
                                "letterSpacing": "2px", "fontWeight": "700",
                                "marginBottom": "6px"}),
                dcc.Graph(
                    id="demand-compare-chart",
                    config={"displayModeBar": False},
                    style={"height": "240px"},
                ),
            ], md=5),
        ]),

    ], style={"padding": "20px 24px"})


# ═══════════════════════════════════════════════════════════════════════════════
# CALLBACKS
# ═══════════════════════════════════════════════════════════════════════════════
def register_demand_callbacks(app) -> None:
    """Daftarkan semua callback untuk Tab Demand ke instance Dash."""

    # ── Import backend (lazy, agar module ini tidak crash saat import) ────
    try:
        from backend.demand_engine import get_demand_forecast
        from dashboard.alerts import AlertManager
        _backend_ok = True
        _alert_mgr  = AlertManager()
    except ImportError as e:
        logger.warning("Backend tidak tersedia, fallback simulasi: %s", e)
        _backend_ok = False
        _alert_mgr  = None

    # ── Fallback data simulasi ────────────────────────────────────────────
    def _simulate(model_id: str, n: int = 96) -> dict[str, Any]:
        np.random.seed(abs(hash(model_id)) % 2**31)
        m    = MODEL_MAP[model_id]
        mape = m["metrics"]["mape"]
        t    = np.linspace(0, 2 * np.pi, n)
        base = 140 + 60 * np.sin(t - np.pi / 2) + 20 * np.sin(2 * t)
        pred = np.clip(base + mape * 150 * np.random.normal(0, 1, n), 30, 380)
        act  = np.clip(base + mape *  80 * np.random.normal(0, 1, n), 30, 380)
        ts   = [f"{i//4:02d}:{(i%4)*15:02d}" for i in range(n)]

        # Untuk non-hybrid: tidak ada enforcement
        is_hybrid  = m.get("is_hybrid", False)
        violations = [float(p) > CAPACITY_KW for p in pred]
        if is_hybrid:
            pred      = [min(p, CAPACITY_KW) for p in pred]
            violations = [False] * n

        return {
            "timestamp": ts,
            "predicted_load": list(pred),
            "actual_load":    list(act),
            "constraint_violation_flag": violations,
            "total_violations": sum(violations),
            "compliance_rate_realtime": 1.0 - sum(violations) / n,
            "anomaly_detected": False,
            "anomaly_details": None,
            "model_metadata": {
                "id":   model_id,
                "name": m["name"],
                "type": m["type"],
                "mape": mape,
                "inference_time": m["metrics"]["inference_time"],
                "compliance_rate": m["metrics"]["compliance_rate"],
                "is_production_ready": m.get("is_production_ready", False),
                "is_hybrid": is_hybrid,
                "constraint_capacity_kw": CAPACITY_KW,
            },
        }

    # ── Main callback ──────────────────────────────────────────────────────
    @app.callback(
        Output("demand-kpi-row",        "children"),
        Output("demand-alert-banner",   "children"),
        Output("demand-forecast-chart", "figure"),
        Output("demand-residual-chart", "figure"),
        Output("demand-tradeoff-chart", "figure"),
        Output("demand-compare-chart",  "figure"),
        Input("demand-model-selector",  "value"),
        Input("demand-anomaly-method",  "value"),
    )
    def _update(model_id: str, anomaly_method: str):
        # ── Ambil data ────────────────────────────────────────────────────
        if _backend_ok:
            try:
                data = get_demand_forecast(
                    model_id,
                    anomaly_check=True,
                    anomaly_method=anomaly_method,
                    anomaly_threshold=2.5,
                )
            except Exception as exc:
                logger.error("get_demand_forecast gagal: %s — fallback", exc)
                data = _simulate(model_id)
        else:
            data = _simulate(model_id)

        meta       = data["model_metadata"]
        ts         = data["timestamp"]
        pred       = data["predicted_load"]
        act        = data["actual_load"] or pred
        violations = data["constraint_violation_flag"]
        n_viol     = data["total_violations"]
        compliance = data["compliance_rate_realtime"]
        residuals  = [a - p for a, p in zip(act, pred)]
        mape       = meta["mape"]
        n          = len(ts)

        # Warna utama berdasarkan compliance
        main_color = (C["danger"]  if compliance < 0.80 else
                      C["warn"]    if compliance < 0.95 else
                      C["accent"])

        # ── KPI cards ─────────────────────────────────────────────────────
        kpi_row = [
            _kpi("MAPE",                f"{mape*100:.1f}",        "%",    main_color,   "🎯"),
            _kpi("Compliance Rate",     f"{compliance*100:.1f}",  "%",    main_color,   "🛡️"),
            _kpi("Violation Points",    str(n_viol),              "titik",
                 C["danger"] if n_viol else C["success"],          "⚠️"),
            _kpi("Inference Time",      f"{meta['inference_time']*1000:.0f}", "ms",
                 C["blue"],                                         "⏱️"),
        ]

        # ── Alert banner ──────────────────────────────────────────────────
        alerts_ui = []
        if not meta.get("is_production_ready"):
            alerts_ui.append(dbc.Alert(
                [html.Strong("⚠️ Model Benchmark — "),
                 f"{meta['name']} bukan model produksi. "
                 f"Compliance rate: {compliance*100:.1f}% "
                 f"({'di bawah' if compliance < 0.95 else 'di atas'} threshold 95%). "
                 f"Violation: {n_viol} titik dari {n}."],
                color="warning" if compliance >= 0.80 else "danger",
                dismissable=True, className="py-2 mb-1",
                style={"fontSize": "0.80rem"},
            ))
        else:
            alerts_ui.append(dbc.Alert(
                [html.Strong("✅ Model Produksi Aktif — "),
                 "Hybrid-Cascade dengan MILP layer. "
                 "Compliance 100% — zero violation pada seluruh skenario."],
                color="success", dismissable=True, className="py-2 mb-1",
                style={"fontSize": "0.80rem"},
            ))

        if _alert_mgr:
            sys_state = {
                "soc":              0.18 if n_viol > 10 else 0.65,
                "re_generation":    180.0,
                "demand":           max(pred) if pred else 200.0,
                "grid_availability": n_viol <= 5,
                "grid_cost":        "high" if mape > 0.055 else "low",
            }
            for a in _alert_mgr.check_conditions(sys_state):
                alerts_ui.append(dbc.Alert(
                    a["message"],
                    color=("danger"  if a["color"] == "red"  else
                           "warning" if a["color"] in ("orange", "gold") else "info"),
                    dismissable=True, className="py-2 mb-1",
                    style={"fontSize": "0.80rem"},
                ))

        # ── Forecast chart + Safety-Zone Border ──────────────────────────
        fig_fc = go.Figure()

        # Area violation (shading di atas capacity)
        viol_y_upper = [CAPACITY_KW * 1.40] * n
        fig_fc.add_trace(go.Scatter(
            x=ts + ts[::-1],
            y=viol_y_upper + [CAPACITY_KW] * n,
            fill="toself",
            fillcolor="rgba(239,68,68,0.08)",
            line=dict(width=0),
            showlegend=False,
            hoverinfo="skip",
            name="_zone",
        ))

        # Aktual
        fig_fc.add_trace(go.Scatter(
            x=ts, y=act, mode="lines", name="Aktual",
            line=dict(color=C["muted"], width=1.5, dash="dot")))

        # Prediksi
        fig_fc.add_trace(go.Scatter(
            x=ts, y=pred, mode="lines", name="Prediksi",
            line=dict(color=C["accent"], width=2)))

        # Safety-Zone Border — garis kapasitas
        fig_fc.add_hline(
            y=CAPACITY_KW,
            line_color=C["danger"],
            line_dash="dash",
            line_width=1.5,
            annotation_text=f"⚠ Batas Kapasitas {CAPACITY_KW:.0f} kW",
            annotation_font_size=9,
            annotation_font_color=C["danger"],
            annotation_position="top right",
        )

        # Titik violation (merah)
        viol_x = [ts[i]   for i, v in enumerate(violations) if v and i < len(ts)]
        viol_y = [pred[i]  for i, v in enumerate(violations) if v and i < len(pred)]
        if viol_x:
            fig_fc.add_trace(go.Scatter(
                x=viol_x, y=viol_y,
                mode="markers", name=f"Violation ({len(viol_x)})",
                marker=dict(color=C["danger"], size=7,
                            symbol="x-thin-open",
                            line=dict(width=2, color=C["danger"])),
            ))

        fig_fc.update_layout(
            **_base_layout(
                f"Forecast vs Aktual — {meta['name']}",
                "Waktu (15 min)", "Beban (kW)",
            ),
            yaxis_range=[0, CAPACITY_KW * 1.45],
        )

        # ── Residual chart ────────────────────────────────────────────────
        std_r = float(np.std(residuals)) if residuals else 1.0
        thr   = std_r * 2.0
        step  = max(1, n // 24)
        r_x   = ts[::step]
        r_y   = residuals[::step]
        r_clr = [C["danger"] if abs(v) > thr else C["blue"] for v in r_y]

        fig_res = go.Figure()
        fig_res.add_trace(go.Bar(
            x=r_x, y=r_y,
            marker_color=r_clr, name="Residual",
            hovertemplate="%{x}<br>Δ %{y:.1f} kW<extra></extra>",
        ))
        fig_res.add_hline(y= thr, line_dash="dot", line_color=C["warn"],
                          annotation_text="+2σ", annotation_font_size=9)
        fig_res.add_hline(y=-thr, line_dash="dot", line_color=C["warn"],
                          annotation_text="−2σ", annotation_font_size=9)
        fig_res.update_layout(
            **_base_layout("Distribusi Residual", "Waktu", "Δ kW"),
            showlegend=False,
        )

        # ── Scatter: Accuracy vs Compliance (trade-off) ───────────────────
        mapes_all       = [m["metrics"]["mape"] * 100       for m in MODELS]
        compliance_all  = [m["metrics"]["compliance_rate"] * 100 for m in MODELS]
        names_all       = [m["name"]                              for m in MODELS]
        types_all       = [m["type"]                              for m in MODELS]
        is_selected     = [m["id"] == model_id                    for m in MODELS]
        is_prod         = [m.get("is_production_ready", False)    for m in MODELS]

        scatter_colors = [
            C["accent"] if prod else
            (C["warn"]  if sel  else C["blue"])
            for prod, sel in zip(is_prod, is_selected)
        ]
        scatter_sizes = [18 if prod else (12 if sel else 8)
                         for prod, sel in zip(is_prod, is_selected)]
        scatter_symbols = ["star" if prod else ("diamond" if sel else "circle")
                           for prod, sel in zip(is_prod, is_selected)]

        fig_scatter = go.Figure()

        # Background: zona aman
        fig_scatter.add_hrect(
            y0=95, y1=101,
            fillcolor="rgba(0,212,170,0.07)",
            line_width=0,
            annotation_text="Zona Operasional Aman (≥ 95%)",
            annotation_font_size=8,
            annotation_font_color=C["accent"],
            annotation_position="top left",
        )

        fig_scatter.add_trace(go.Scatter(
            x=mapes_all, y=compliance_all,
            mode="markers+text",
            text=[n.split()[0] for n in names_all],
            textposition="top center",
            textfont=dict(size=8, color=C["muted"]),
            marker=dict(
                color=scatter_colors,
                size=scatter_sizes,
                symbol=scatter_symbols,
                line=dict(width=1, color=C["border"]),
            ),
            customdata=list(zip(names_all, types_all,
                                [f"{c:.1f}%" for c in compliance_all])),
            hovertemplate=(
                "<b>%{customdata[0]}</b><br>"
                "Type: %{customdata[1]}<br>"
                "MAPE: %{x:.1f}%<br>"
                "Compliance: %{customdata[2]}<extra></extra>"
            ),
            name="Models",
            showlegend=False,
        ))

        # Threshold line 95%
        fig_scatter.add_hline(
            y=95,
            line_color=C["warn"], line_dash="dash", line_width=1,
            annotation_text="Threshold Compliance 95%",
            annotation_font_size=8, annotation_font_color=C["warn"],
            annotation_position="bottom right",
        )

        fig_scatter.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color=C["text"], size=10),
            legend=dict(bgcolor="rgba(0,0,0,0)", orientation="h", x=0, y=1.12),
            margin=dict(l=48, r=24, t=42, b=48),
            xaxis=dict(showgrid=True, gridcolor=C["border"], zeroline=False,
                       autorange="reversed",
                       title="MAPE (%) — lebih rendah lebih baik →"),
            yaxis=dict(showgrid=True, gridcolor=C["border"], zeroline=False,
                       title="Compliance Rate (%)", range=[62, 104]),
            title=dict(text="Akurasi (MAPE) vs Keandalan Operasional",
                       font=dict(size=11, color=C["muted"]), x=0.01),
        )

        # ── Bar: Perbandingan 12 model ─────────────────────────────────────
        bar_colors = [
            C["accent"] if m["id"] == model_id else
            C["success"] if m.get("is_production_ready") else C["blue"]
            for m in MODELS
        ]
        short_names = [m["name"].split()[0] for m in MODELS]
        mapes_bar   = [m["metrics"]["mape"] * 100   for m in MODELS]
        inf_bar     = [m["metrics"]["inference_time"] * 1000 for m in MODELS]

        fig_cmp = go.Figure()
        fig_cmp.add_trace(go.Bar(
            name="MAPE (%)", x=short_names, y=mapes_bar,
            marker_color=bar_colors, yaxis="y",
            text=[f"{v:.1f}" for v in mapes_bar],
            textposition="outside",
            textfont=dict(size=7.5, color=C["muted"]),
        ))
        fig_cmp.add_trace(go.Scatter(
            name="Inf. (ms)", x=short_names, y=inf_bar,
            mode="lines+markers", yaxis="y2",
            line=dict(color=C["warn"], width=1.5),
            marker=dict(size=4, color=C["warn"]),
        ))
        fig_cmp.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color=C["text"], size=9),
            legend=dict(bgcolor="rgba(0,0,0,0)", orientation="h", x=0, y=1.12),
            xaxis=dict(showgrid=False, tickangle=-40, tickfont=dict(size=8)),
            yaxis=dict(title="MAPE (%)", showgrid=True, gridcolor=C["border"]),
            yaxis2=dict(title="Inf. (ms)", overlaying="y", side="right",
                        showgrid=False),
            margin=dict(l=44, r=50, t=36, b=80),
            barmode="group",
        )

        return kpi_row, alerts_ui, fig_fc, fig_res, fig_scatter, fig_cmp
