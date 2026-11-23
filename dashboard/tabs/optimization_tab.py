from __future__ import annotations
import json
import os
import numpy as np
from dash import html, dcc, Input, Output
import dash_bootstrap_components as dbc
import plotly.graph_objects as go

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_MANIFEST = os.path.join(_ROOT, "models", "demand_manifest.json")
if not os.path.exists(_MANIFEST):
    _MANIFEST = os.path.join(os.getcwd(), "models", "demand_manifest.json")

def _load():
    with open(_MANIFEST, encoding="utf-8") as f:
        return json.load(f)["models"]
try:
    MODELS = _load()
except Exception:
    MODELS = []

C = {
    "bg":"#0d1117","card":"#161b22","border":"#30363d","accent":"#00d4aa",
    "blue":"#0ea5e9","warn":"#f59e0b","danger":"#ef4444","purple":"#a78bfa",
    "text":"#e6edf3","muted":"#8b949e","success":"#22c55e",
}

def _kpi(title, value, unit, color=None, icon="📊"):
    color = color or C["accent"]
    return dbc.Col(
        dbc.Card(dbc.CardBody([
            html.Div(icon, style={"fontSize":"1.25rem","marginBottom":"2px"}),
            html.Div(title, style={"fontSize":"0.62rem","color":C["muted"],"textTransform":"uppercase","letterSpacing":"1px"}),
            html.Div([
                html.Span(value, style={"fontSize":"1.5rem","fontWeight":"700","color":color}),
                html.Span(f" {unit}", style={"fontSize":"0.75rem","color":C["muted"]}),
            ]),
        ], style={"padding":"12px 16px"}),
        style={"background":C["card"],"border":f"1px solid {C['border']}","borderRadius":"8px","borderTop":f"3px solid {color}"}),
        md=3, className="mb-2",
    )

def _panel_supply():
    cats = ["Cost","Carbon","Comfort","Reliability","Peak Shaving"]
    before = [0.55,0.40,0.80,0.70,0.50]
    after  = [0.82,0.75,0.88,0.91,0.78]
    fig_r = go.Figure()
    fig_r.add_trace(go.Scatterpolar(r=before+[before[0]],theta=cats+[cats[0]],fill="toself",name="Baseline",line=dict(color=C["muted"],width=1.5),fillcolor="rgba(139,148,158,0.12)"))
    fig_r.add_trace(go.Scatterpolar(r=after+[after[0]],theta=cats+[cats[0]],fill="toself",name="Optimized",line=dict(color=C["accent"],width=2),fillcolor="rgba(0,212,170,0.12)"))
    fig_r.update_layout(paper_bgcolor="rgba(0,0,0,0)",polar=dict(bgcolor="rgba(0,0,0,0)",radialaxis=dict(visible=True,range=[0,1],gridcolor=C["border"],color=C["muted"]),angularaxis=dict(gridcolor=C["border"],color=C["text"])),font=dict(color=C["text"]),legend=dict(bgcolor="rgba(0,0,0,0)",orientation="h",x=0.25,y=-0.08),margin=dict(l=50,r=50,t=50,b=60))
    impr = [(a-b)/b*100 for a,b in zip(after,before)]
    fig_b = go.Figure(go.Bar(x=cats,y=impr,marker_color=[C["accent"] if v>=0 else C["danger"] for v in impr],text=[f"+{v:.0f}%" if v>=0 else f"{v:.0f}%" for v in impr],textposition="outside",textfont=dict(size=9,color=C["muted"])))
    fig_b.update_layout(paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",font=dict(color=C["text"],size=10),xaxis=dict(showgrid=False),yaxis=dict(showgrid=True,gridcolor=C["border"],title="Peningkatan (%)"),margin=dict(l=44,r=20,t=30,b=44),showlegend=False,title=dict(text="Peningkatan per Dimensi Optimasi",font=dict(size=11,color=C["muted"]),x=0.01))
    return html.Div([
        dbc.Row([_kpi("Cost Saving","27.4","%",C["purple"],"💰"),_kpi("Carbon Reduction","35.1","%",C["accent"],"🌿"),_kpi("Comfort Index","+10.2","pts",C["blue"],"🏢"),_kpi("Reliability","99.1","%",C["warn"],"🛡️")],className="g-2 mb-3"),
        dbc.Row([dbc.Col(dcc.Graph(figure=fig_r,config={"displayModeBar":False},style={"height":"340px"}),md=6),dbc.Col(dcc.Graph(figure=fig_b,config={"displayModeBar":False},style={"height":"340px"}),md=6)]),
        html.Div("Tahap 9 ECOAIMS",style={"color":C["muted"],"fontSize":"0.78rem","textAlign":"center","marginTop":"10px"}),
    ])

def _panel_demand():
    if not MODELS:
        return dbc.Alert("Manifest tidak ditemukan", color="danger")
    mapes      = [m["metrics"]["mape"]*100 for m in MODELS]
    compliance = [m["metrics"]["compliance_rate"]*100 for m in MODELS]
    names      = [m["name"] for m in MODELS]
    types_     = [m["type"] for m in MODELS]
    inf_times  = [m["metrics"]["inference_time"]*1000 for m in MODELS]
    is_prod    = [m.get("is_production_ready",False) for m in MODELS]
    fig = go.Figure()
    fig.add_hrect(y0=95,y1=103,fillcolor="rgba(0,212,170,0.07)",line_width=0,annotation_text="Zona Operasional Aman (>=95%)",annotation_font_size=8.5,annotation_font_color=C["accent"],annotation_position="top left")
    fig.add_trace(go.Scatter(
        x=mapes, y=compliance, mode="markers+text",
        text=[n.split()[0] for n in names], textposition="top center",
        textfont=dict(size=8,color=C["muted"]),
        marker=dict(color=[C["accent"] if p else C["blue"] for p in is_prod],size=[22 if p else 10 for p in is_prod],symbol=["star" if p else "circle" for p in is_prod],line=dict(width=1,color=C["border"])),
        customdata=list(zip(names,types_,[f"{c:.1f}%" for c in compliance],[f"{t:.0f} ms" for t in inf_times])),
        hovertemplate="<b>%{customdata[0]}</b><br>MAPE: %{x:.1f}% | Compliance: %{customdata[2]}<extra></extra>",
        showlegend=False,
    ))
    fig.add_hline(y=95,line_color=C["warn"],line_dash="dash",line_width=1.5,annotation_text="Threshold 95%",annotation_font_size=8.5,annotation_font_color=C["warn"],annotation_position="bottom right")
    h = next((m for m in MODELS if m.get("is_production_ready")),None)
    if h:
        fig.add_annotation(x=h["metrics"]["mape"]*100,y=h["metrics"]["compliance_rate"]*100,text="Hybrid-Cascade<br>(Model Produksi)",showarrow=True,arrowhead=2,arrowcolor=C["accent"],font=dict(size=9,color=C["accent"]),bgcolor=C["card"],bordercolor=C["accent"],borderwidth=1,ax=70,ay=-50)
    fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",font=dict(color=C["text"],size=10),margin=dict(l=52,r=28,t=48,b=52),xaxis=dict(showgrid=True,gridcolor=C["border"],zeroline=False,autorange="reversed",title="MAPE (%) — lebih rendah lebih baik"),yaxis=dict(showgrid=True,gridcolor=C["border"],zeroline=False,title="Compliance Rate (%)",range=[62,105]),title=dict(text="Accuracy vs Compliance — 12 Model",font=dict(size=12,color=C["muted"]),x=0.01))
    return html.Div([
        dbc.Alert([html.Strong("Argumen Disertasi: "),"Hybrid-Cascade dipilih bukan karena MAPE terkecil, melainkan satu-satunya yang memenuhi hard constraint operasional (compliance=100%) pada seluruh skenario uji."],color="info",className="py-2 mb-3",style={"fontSize":"0.80rem"}),
        dbc.Row([_kpi("Model Benchmark","11","model",C["blue"],"🔬"),_kpi("Model Produksi","1","model",C["accent"],"⭐"),_kpi("Compliance 100%","1/12","model",C["accent"],"🛡️"),_kpi("Best MAPE",f"{min(mapes):.1f}","%",C["purple"],"📈")],className="g-2 mb-3"),
        dcc.Graph(figure=fig,config={"displayModeBar":False},style={"height":"420px"}),
    ])

def build_optimization_layout():
    return html.Div([
        dbc.Row([
            dbc.Col(html.Div([
                html.Span("MULTI-OBJECTIVE OPTIMIZATION",style={"fontSize":"0.60rem","color":C["purple"],"letterSpacing":"2px","fontWeight":"700"}),
                html.H5("Analisis Pareto & Model Selection",style={"color":C["text"],"margin":"3px 0 0","fontWeight":"700"}),
            ]),md=6),
            dbc.Col(html.Div([
                html.Label("Mode Tampilan:",style={"color":C["muted"],"fontSize":"0.70rem","display":"block","marginBottom":"6px"}),
                dbc.RadioItems(
                    id="ecoaims-opt-mode-toggle",
                    options=[{"label":"Supply Optimization","value":"supply"},{"label":"Demand Model Analysis","value":"demand"}],
                    value="supply",inline=True,
                    inputStyle={"marginRight":"5px"},
                    labelStyle={"marginRight":"20px","fontSize":"0.84rem","color":C["text"],"cursor":"pointer"},
                ),
            ]),md=6,style={"display":"flex","flexDirection":"column","justifyContent":"flex-end"}),
        ],className="mb-4 align-items-end"),
        html.Hr(style={"borderColor":C["border"],"margin":"0 0 20px 0"}),
        html.Div(id="ecoaims-opt-panel"),
    ],style={"padding":"20px 24px"})

def register_optimization_callbacks(app):
    @app.callback(Output("ecoaims-opt-panel","children"),Input("ecoaims-opt-mode-toggle","value"))
    def _switch(mode):
        return _panel_demand() if mode=="demand" else _panel_supply()
