from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

import dash
from dash import Input, Output, State, dcc, html
import dash_bootstrap_components as dbc
import plotly.graph_objects as go

from dashboard.tabs.precooling import alerts_panel, header, kpi_panel, optimization_panel, overview_cards, schedule_panel, scenario_lab, thermal_panel
from dashboard.tabs.precooling.services import precooling_api


def _resolve_floors(values: Any) -> list[int]:
    raw = values if isinstance(values, list) else [values]
    items = [v for v in raw if v is not None]
    if not items or any(str(v).strip().lower() == "all" for v in items):
        return [1, 2, 3, 4]
    out: list[int] = []
    for v in items:
        try:
            i = int(v)
        except Exception:
            continue
        if i in {1, 2, 3, 4} and i not in out:
            out.append(i)
    return out or [1]


def _resolve_zones(values: Any) -> list[str]:
    raw = values if isinstance(values, list) else [values]
    items = [str(v).strip().lower() for v in raw if v is not None and str(v).strip()]
    if not items:
        return ["a", "b", "c"]
    if "all" in items:
        return ["a", "b", "c"]
    out: list[str] = []
    for v in items:
        if v in {"a", "b", "c"} and v not in out:
            out.append(v)
    return out or ["a", "b", "c"]


def _zone_ids(floor_values: Any, zone_values: Any) -> list[str]:
    floors = _resolve_floors(floor_values)
    zones = _resolve_zones(zone_values)
    out: list[str] = []
    for f in floors:
        for z in zones:
            out.append(f"floor{f}_{z}")
    return out


class PrecoolingTab:
    def layout(self):
        return dbc.Container(
            [
                header.layout(),
                dbc.Accordion(
                    [
                        dbc.AccordionItem(
                            [
                                dbc.Row(
                                    [
                                        dbc.Col(
                                            [
                                                html.Label("Objective Weights"),
                                                dbc.Row(
                                                    [
                                                        dbc.Col(dbc.Input(id="precooling-w-cost", type="number", value=1.0, step=0.1), width=2),
                                                        dbc.Col(dbc.Input(id="precooling-w-co2", type="number", value=1.0, step=0.1), width=2),
                                                        dbc.Col(dbc.Input(id="precooling-w-peak", type="number", value=1.0, step=0.1), width=2),
                                                        dbc.Col(dbc.Input(id="precooling-w-comfort", type="number", value=2.0, step=0.1), width=2),
                                                        dbc.Col(dbc.Input(id="precooling-w-batt", type="number", value=0.5, step=0.1), width=2),
                                                        dbc.Col(dbc.Input(id="precooling-w-exergy", type="number", value=0.5, step=0.1), width=2),
                                                    ],
                                                    className="g-2",
                                                ),
                                            ],
                                            width=12,
                                            className="mb-3",
                                        ),
                                        dbc.Col(
                                            [
                                                html.Label("Payload JSON (optional)"),
                                                dbc.Textarea(id="precooling-payload-json", value="", placeholder="Paste JSON with weather/indoor/energy ...", style={"height": "140px"}),
                                            ],
                                            width=12,
                                        ),
                                    ]
                                ),
                            ],
                            title="Scenario Builder",
                        )
                    ],
                    start_collapsed=True,
                    className="mb-3",
                ),
                overview_cards.layout(),
                schedule_panel.layout(),
                scenario_lab.layout(),
                thermal_panel.layout(),
                optimization_panel.layout(),
                kpi_panel.layout(),
                alerts_panel.layout(),
                dcc.Store(id="precooling-status-store"),
                dcc.Store(id="precooling-schedule-store"),
                dcc.Store(id="precooling-kpi-store"),
                dcc.Store(id="precooling-alerts-store"),
                dcc.Store(id="precooling-audit-store"),
                dcc.Store(id="precooling-scenarios-store"),
                dcc.Store(id="precooling-sim-store"),
                dcc.Store(id="precooling-refresh-token", data=0),
                dcc.Download(id="precooling-download"),
                dbc.Modal(
                    [
                        dbc.ModalHeader(dbc.ModalTitle("Force Fallback")),
                        dbc.ModalBody("Aktifkan fallback rule-based untuk zona ini?"),
                        dbc.ModalFooter(
                            [
                                dbc.Button("Cancel", id="precooling-fallback-cancel", color="secondary", className="me-2"),
                                dbc.Button("Confirm", id="precooling-fallback-confirm", color="warning"),
                            ]
                        ),
                    ],
                    id="precooling-fallback-modal",
                    is_open=False,
                ),
            ],
            fluid=True,
            className="p-3",
        )

    def register_callbacks(self, app):
        @app.callback(
            Output("precooling-fallback-modal", "is_open"),
            [Input("precooling-force-fallback", "n_clicks"), Input("precooling-fallback-cancel", "n_clicks"), Input("precooling-fallback-confirm", "n_clicks")],
            State("precooling-fallback-modal", "is_open"),
            prevent_initial_call=True,
        )
        def toggle_fallback_modal(open_clicks, cancel_clicks, confirm_clicks, is_open):
            tid = dash.ctx.triggered_id
            if tid == "precooling-force-fallback":
                return True
            if tid in {"precooling-fallback-cancel", "precooling-fallback-confirm"}:
                return False
            return is_open

        @app.callback(
            [
                Output("precooling-sim-store", "data"),
                Output("precooling-refresh-token", "data"),
                Output("precooling-action-msg", "children"),
            ],
            [
                Input("precooling-fallback-confirm", "n_clicks"),
                Input("precooling-run", "n_clicks"),
                Input("precooling-apply", "n_clicks"),
                Input("pcs-apply", "n_clicks"),
            ],
            [
                State("precooling-floor", "value"),
                State("precooling-zone", "value"),
                State("precooling-scenario", "value"),
                State("precooling-backend", "value"),
                State("precooling-w-cost", "value"),
                State("precooling-w-co2", "value"),
                State("precooling-w-peak", "value"),
                State("precooling-w-comfort", "value"),
                State("precooling-w-batt", "value"),
                State("precooling-w-exergy", "value"),
                State("precooling-payload-json", "value"),
                State("precooling-refresh-token", "data"),
            ],
            prevent_initial_call=True,
        )
        def precooling_actions(fallback_n, run_n, apply_n, pcs_apply_n, floor_scope, zone_scope, scenario, backend, w_cost, w_co2, w_peak, w_comfort, w_batt, w_exergy, payload_json, token):
            tid = dash.ctx.triggered_id
            target_zone_ids = _zone_ids(floor_scope, zone_scope)
            primary_zone_id = target_zone_ids[0] if target_zone_ids else "floor1_a"
            tok = int(token or 0)

            if tid == "pcs-apply":
                return dash.no_update, tok + 1, dash.no_update

            if tid == "precooling-fallback-confirm":
                ok_count = 0
                errors: list[str] = []
                for zid in target_zone_ids:
                    resp = precooling_api.post_force_fallback(zone_id=zid, active=True, user="dash", note="ui_force_fallback")
                    if resp.get("ok"):
                        ok_count += 1
                    else:
                        errors.append(f"{zid}:{resp.get('error')}")
                if ok_count > 0:
                    msg = f"Fallback diaktifkan untuk {ok_count}/{len(target_zone_ids)} zone."
                    if errors:
                        msg = msg + f" Error: {errors[0]}"
                    return dash.no_update, tok + 1, dbc.Alert(msg, color=("warning" if errors else "warning"), dismissable=True)
                return dash.no_update, dash.no_update, dbc.Alert(f"Gagal mengaktifkan fallback: {errors[0] if errors else 'unknown_error'}", color="danger", dismissable=True)

            if tid == "precooling-apply":
                ok_count = 0
                errors: list[str] = []
                for zid in target_zone_ids:
                    resp = precooling_api.post_apply(zone_id=zid, user="dash", note="ui_apply")
                    if resp.get("ok") and (resp.get("data") or {}).get("status") == "success":
                        ok_count += 1
                    else:
                        errors.append(f"{zid}:{(resp.get('data') or {}).get('message') or resp.get('error')}")
                if ok_count > 0:
                    msg = f"Recommendation applied untuk {ok_count}/{len(target_zone_ids)} zone."
                    if errors:
                        msg = msg + f" Error: {errors[0]}"
                    return dash.no_update, tok + 1, dbc.Alert(msg, color=("warning" if errors else "success"), dismissable=True)
                return dash.no_update, dash.no_update, dbc.Alert(f"Gagal apply: {errors[0] if errors else 'unknown_error'}", color="danger", dismissable=True)

            if tid == "precooling-run":
                objective = {
                    "cost": float(w_cost or 1.0),
                    "co2": float(w_co2 or 1.0),
                    "peak": float(w_peak or 1.0),
                    "comfort": float(w_comfort or 2.0),
                    "battery_health": float(w_batt or 0.5),
                    "exergy": float(w_exergy or 0.5),
                }

                payload: dict[str, Any] = {}
                if payload_json and str(payload_json).strip():
                    try:
                        payload = json.loads(payload_json)
                    except Exception as e:
                        return dash.no_update, dash.no_update, dbc.Alert(f"Payload JSON tidak valid: {e}", color="danger", dismissable=True)
                else:
                    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
                    timestamps = [now + timedelta(minutes=15 * i) for i in range(13)]
                    weather = []
                    energy = []
                    for i, ts in enumerate(timestamps):
                        weather.append(
                            {
                                "timestamp": ts.isoformat(),
                                "outdoor_temp_c": 30.0 + 0.3 * i,
                                "outdoor_rh_pct": 70.0 + 0.4 * i,
                                "ghi_w_m2": max(0.0, 150.0 * (i / 12.0)),
                                "wind_speed_m_s": 2.0,
                            }
                        )
                        energy.append(
                            {
                                "timestamp": ts.isoformat(),
                                "pv_forecast_kw": max(0.0, 1.0 + 0.25 * i),
                                "wt_forecast_kw": 1.0,
                                "battery_soc": 0.6,
                                "battery_power_limit_kw": 20.0,
                                "grid_tariff_rp_per_kwh": 1600.0,
                                "grid_emission_factor_kg_per_kwh": 0.68,
                            }
                        )
                    payload = {
                        "weather": weather,
                        "indoor": [{"timestamp": timestamps[0].isoformat(), "zone_temp_c": 26.0, "zone_rh_pct": 60.0, "co2_ppm": 600}],
                        "energy": energy,
                        "optimizer_backend": backend or "grid",
                    }

                resp = precooling_api.post_simulate(zone_id=primary_zone_id, scenario=scenario or "optimized", payload=payload, objective_weights=objective)
                if resp.get("ok"):
                    return resp["data"], tok + 1, dbc.Alert(f"Simulasi berhasil dijalankan ({primary_zone_id}). Target scope: {len(target_zone_ids)} zone(s).", color="success", dismissable=True)
                return dash.no_update, dash.no_update, dbc.Alert(f"Simulasi gagal: {resp.get('error')}", color="danger", dismissable=True)

            return dash.no_update, dash.no_update, dash.no_update

        @app.callback(
            [
                Output("precooling-status-store", "data"),
                Output("precooling-schedule-store", "data"),
                Output("precooling-kpi-store", "data"),
                Output("precooling-alerts-store", "data"),
                Output("precooling-audit-store", "data"),
                Output("precooling-scenarios-store", "data"),
            ],
            [
                Input("tabs", "active_tab"),
                Input("interval-component", "n_intervals"),
                Input("precooling-floor", "value"),
                Input("precooling-zone", "value"),
                Input("precooling-refresh-token", "data"),
            ],
        )
        def refresh_data(active_tab, n, floor_scope, zone_scope, token):
            if active_tab != "tab-precooling":
                return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update
            if dash.ctx.triggered_id == "interval-component" and int(n or 0) % 5 != 0:
                return dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update, dash.no_update
            target_zone_ids = _zone_ids(floor_scope, zone_scope)
            zone = target_zone_ids[0] if target_zone_ids else "floor1_a"
            status = precooling_api.get_status(zone)
            schedule = precooling_api.get_schedule(zone)
            kpi = precooling_api.get_kpi(zone)
            alerts = precooling_api.get_alerts(zone)
            audit = precooling_api.get_audit(limit=200)
            scenarios = precooling_api.get_scenarios(zone)
            return status, schedule, kpi, alerts, audit, scenarios

        @app.callback(
            [
                Output("precooling-status-card", "children"),
                Output("precooling-kpi-cards", "children"),
                Output("precooling-schedule-graph", "figure"),
                Output("precooling-schedule-table", "children"),
                Output("precooling-comparison-graph", "figure"),
                Output("precooling-comparison-table", "children"),
                Output("precooling-thermal-graph", "figure"),
                Output("precooling-latent-graph", "figure"),
                Output("precooling-optimization-insight", "children"),
                Output("precooling-kpi-panel", "children"),
                Output("precooling-alerts-panel", "children"),
                Output("precooling-audit-panel", "children"),
            ],
            [
                Input("precooling-status-store", "data"),
                Input("precooling-schedule-store", "data"),
                Input("precooling-kpi-store", "data"),
                Input("precooling-alerts-store", "data"),
                Input("precooling-audit-store", "data"),
                Input("precooling-scenarios-store", "data"),
                Input("precooling-sim-store", "data"),
            ],
        )
        def render(status, schedule, kpi, alerts, audit, scenarios, sim_data):
            status_card = _render_status(status)
            kpi_cards = _render_quick_kpi(kpi)

            sched_fig, sched_table = _render_schedule(schedule)
            cmp_fig, cmp_table = _render_comparison(scenarios, sim_data)
            th_fig, rh_fig = _render_thermal(sim_data, scenarios)
            insight = _render_insight(sim_data, scenarios)
            kpi_panel_view = _render_kpi_panel(kpi, sim_data)
            alerts_view = _render_alerts(alerts)
            audit_view = _render_audit(audit)

            return (
                status_card,
                kpi_cards,
                sched_fig,
                sched_table,
                cmp_fig,
                cmp_table,
                th_fig,
                rh_fig,
                insight,
                kpi_panel_view,
                alerts_view,
                audit_view,
            )

        @app.callback(
            Output("precooling-download", "data"),
            Input("precooling-export", "n_clicks"),
            [
                State("precooling-sim-store", "data"),
                State("precooling-scenarios-store", "data"),
                State("precooling-floor", "value"),
                State("precooling-zone", "value"),
            ],
            prevent_initial_call=True,
        )
        def export_report(n, sim_data, scenarios, floor_scope, zone_scope):
            if not n:
                return dash.no_update
            target_zone_ids = _zone_ids(floor_scope, zone_scope)
            zone = target_zone_ids[0] if target_zone_ids else "floor1_a"
            payload = sim_data or scenarios or {}
            content = json.dumps(payload, indent=2)
            return dict(content=content, filename=f"precooling_{zone}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")


def _render_status(status: dict[str, Any] | None):
    if not status:
        return dbc.Alert("Status precooling belum tersedia.", color="secondary")
    if not status.get("ok"):
        return dbc.Alert(f"Gagal memuat status: {status.get('error')}", color="danger")
    data = status.get("data") or {}
    items = [
        html.Div(f"Active: {data.get('active')}"),
        html.Div(f"Mode: {data.get('mode')}"),
        html.Div(f"Zone: {data.get('zone_id')}"),
        html.Div(f"Last Update: {data.get('last_update')}"),
        html.Div(f"Data Health: {data.get('data_health')}"),
        html.Div(f"Fallback Active: {data.get('fallback_active')}"),
    ]
    return html.Div(items)


def _fmt(v: Any, suffix: str = "") -> str:
    if v is None:
        return "N/A"
    try:
        return f"{float(v):.2f}{suffix}"
    except Exception:
        return str(v)


def _render_quick_kpi(kpi: dict[str, Any] | None):
    if not kpi:
        return dbc.Alert("KPI belum tersedia.", color="secondary")
    if not kpi.get("ok"):
        return dbc.Alert(f"Gagal memuat KPI: {kpi.get('error')}", color="danger")
    data = (kpi.get("data") or {}).get("kpi") or {}
    cards = dbc.Row(
        [
            dbc.Col(dbc.Badge(f"Energy Saving: {_fmt(data.get('energy_saving_kwh'), ' kWh')}", color="primary"), width=4, className="mb-2"),
            dbc.Col(dbc.Badge(f"Peak Reduction: {_fmt(data.get('peak_reduction_kw'), ' kW')}", color="info"), width=4, className="mb-2"),
            dbc.Col(dbc.Badge(f"Comfort: {_fmt(data.get('comfort_compliance_pct'), ' %')}", color="success"), width=4, className="mb-2"),
        ],
        className="g-2",
    )
    return cards


def _render_schedule(schedule: dict[str, Any] | None):
    fig = go.Figure()
    fig.update_layout(template="plotly_dark", height=260, margin=dict(l=30, r=30, t=30, b=30))
    if not schedule:
        return fig, dbc.Alert("Schedule belum tersedia.", color="secondary")
    if not schedule.get("ok"):
        return fig, dbc.Alert(f"Gagal memuat schedule: {schedule.get('error')}", color="danger")
    sched = (schedule.get("data") or {}).get("schedule")
    if not sched:
        return fig, dbc.Alert("Schedule belum tersedia.", color="secondary")
    temp = sched.get("temperature_schedule") or []
    ts = [p.get("timestamp") for p in temp]
    vals = [p.get("temp_setpoint_c") for p in temp]
    if ts and vals:
        fig.add_trace(go.Scatter(x=ts, y=vals, mode="lines", name="T setpoint (C)"))
    table = dbc.Table(
        [
            html.Thead(html.Tr([html.Th("Start"), html.Th("End"), html.Th("Duration (min)") ])),
            html.Tbody(
                [
                    html.Tr(
                        [
                            html.Td(sched.get("start_time")),
                            html.Td(sched.get("end_time")),
                            html.Td(sched.get("duration_min")),
                        ]
                    )
                ]
            ),
        ],
        bordered=True,
        dark=True,
        hover=True,
        responsive=True,
        size="sm",
        className="mt-2",
    )
    return fig, table


def _render_comparison(scenarios: dict[str, Any] | None, sim_data: dict[str, Any] | None):
    fig = go.Figure()
    fig.update_layout(template="plotly_dark", height=320, margin=dict(l=30, r=30, t=30, b=30))
    rows = []

    comp = None
    if scenarios and scenarios.get("ok"):
        comp = (scenarios.get("data") or {}).get("comparison") or {}
    if sim_data and isinstance(sim_data, dict) and sim_data.get("comparison"):
        comp = sim_data.get("comparison")

    if not comp:
        return fig, dbc.Alert("Belum ada perbandingan skenario.", color="secondary")

    for name, entry in comp.items():
        series = (entry or {}).get("series") or {}
        ts = (entry or {}).get("timestamps") or []
        hvac = series.get("hvac_electrical_kw") or []
        if ts and hvac:
            fig.add_trace(go.Scatter(x=ts, y=hvac, mode="lines", name=f"{name}: hvac_electrical_kw"))
        k = (entry or {}).get("kpi") or {}
        rows.append(
            html.Tr(
                [
                    html.Td(name),
                    html.Td(_fmt(k.get("energy_saving_kwh"), " kWh")),
                    html.Td(_fmt(k.get("peak_reduction_kw"), " kW")),
                    html.Td(_fmt(k.get("comfort_compliance_pct"), " %")),
                    html.Td(_fmt(k.get("shr_avg"), "")),
                    html.Td(_fmt(k.get("exergy_efficiency"), "")),
                    html.Td(_fmt(k.get("ipei"), "")),
                ]
            )
        )

    table = dbc.Table(
        [
            html.Thead(html.Tr([html.Th("Scenario"), html.Th("Energy"), html.Th("Peak"), html.Th("Comfort"), html.Th("SHR"), html.Th("Exergy"), html.Th("IPEI")])),
            html.Tbody(rows),
        ],
        bordered=True,
        dark=True,
        hover=True,
        responsive=True,
        size="sm",
        className="mt-2",
    )
    return fig, table


def _render_thermal(sim_data: dict[str, Any] | None, scenarios: dict[str, Any] | None):
    fig_t = go.Figure()
    fig_t.update_layout(template="plotly_dark", height=260, margin=dict(l=30, r=30, t=30, b=30))
    fig_rh = go.Figure()
    fig_rh.update_layout(template="plotly_dark", height=260, margin=dict(l=30, r=30, t=30, b=30))

    comp = None
    if sim_data and isinstance(sim_data, dict) and sim_data.get("comparison"):
        comp = sim_data.get("comparison")
    elif scenarios and scenarios.get("ok"):
        comp = (scenarios.get("data") or {}).get("comparison") or {}

    if not comp:
        return fig_t, fig_rh

    opt = comp.get("optimized") or next(iter(comp.values()), {})
    series = (opt or {}).get("series") or {}
    ts = (opt or {}).get("timestamps") or []
    if ts:
        tvals = series.get("zone_temp_c") or []
        rhvals = series.get("zone_rh_pct") or []
        if tvals:
            fig_t.add_trace(go.Scatter(x=ts, y=tvals, mode="lines", name="Zone Temp (C)"))
        if rhvals:
            fig_rh.add_trace(go.Scatter(x=ts, y=rhvals, mode="lines", name="Zone RH (%)"))
    return fig_t, fig_rh


def _render_insight(sim_data: dict[str, Any] | None, scenarios: dict[str, Any] | None):
    root = sim_data if sim_data else (scenarios.get("data") if scenarios and scenarios.get("ok") else {})
    explain = (root or {}).get("explainability") or {}
    constraint = (root or {}).get("constraint_check") or {}

    if not explain and not constraint:
        return dbc.Alert("Belum ada insight optimasi.", color="secondary")

    reasons = explain.get("reason") or []
    warn = explain.get("warnings") or []
    body = [
        html.Div("Explainability"),
        html.Ul([html.Li(r) for r in reasons]) if reasons else html.Div("N/A"),
        html.Div(f"Confidence: {explain.get('confidence_score')}"),
        html.Div(f"Fallback Used: {explain.get('fallback_used')}"),
        html.Hr(),
        html.Div("Constraint Check"),
        html.Div(f"Temperature: {constraint.get('temperature')}"),
        html.Div(f"Humidity: {constraint.get('humidity')}"),
        html.Div(f"HVAC Capacity: {constraint.get('hvac_capacity')}"),
        html.Div(f"Battery SOC: {constraint.get('battery_soc')}"),
        html.Ul([html.Li(w) for w in warn]) if warn else html.Div(),
    ]
    return html.Div(body)


def _render_kpi_panel(kpi: dict[str, Any] | None, sim_data: dict[str, Any] | None):
    base = {}
    if kpi and kpi.get("ok"):
        base = (kpi.get("data") or {}).get("kpi") or {}
    if sim_data and isinstance(sim_data, dict) and sim_data.get("kpi"):
        base = sim_data.get("kpi") or base

    if not base:
        return dbc.Alert("KPI belum tersedia.", color="secondary")

    items = [
        ("Energy Saving (kWh)", base.get("energy_saving_kwh")),
        ("Peak Reduction (kW)", base.get("peak_reduction_kw")),
        ("Cost Saving (Rp)", base.get("cost_saving_rp")),
        ("CO2 Reduction (kg)", base.get("co2_reduction_kg")),
        ("Comfort Compliance (%)", base.get("comfort_compliance_pct")),
        ("SHR Avg", base.get("shr_avg")),
        ("Exergy Efficiency", base.get("exergy_efficiency")),
        ("IPEI", base.get("ipei")),
    ]
    return dbc.Table(
        [html.Tbody([html.Tr([html.Td(k), html.Td(_fmt(v))]) for k, v in items])],
        bordered=True,
        dark=True,
        hover=True,
        responsive=True,
        size="sm",
    )


def _render_alerts(alerts: dict[str, Any] | None):
    if not alerts:
        return dbc.Alert("Alert belum tersedia.", color="secondary")
    if not alerts.get("ok"):
        return dbc.Alert(f"Gagal memuat alerts: {alerts.get('error')}", color="danger")
    data = (alerts.get("data") or {}).get("alerts") or []
    if not data:
        return dbc.Alert("Tidak ada alert.", color="success")
    comps = []
    for a in data:
        color = "warning" if (a.get("severity") == "warning") else "danger"
        comps.append(dbc.Alert(f"{a.get('type')}: {a.get('message')}", color=color))
    return html.Div(comps)


def _render_audit(audit: dict[str, Any] | None):
    if not audit:
        return dbc.Alert("Audit belum tersedia.", color="secondary")
    if not audit.get("ok"):
        return dbc.Alert(f"Gagal memuat audit: {audit.get('error')}", color="danger")
    items = (audit.get("data") or {}).get("items") or []
    if not items:
        return dbc.Alert("Audit kosong.", color="secondary")
    rows = []
    for it in items[:20]:
        rows.append(html.Tr([html.Td(it.get("timestamp")), html.Td(it.get("action")), html.Td(it.get("zone_id")), html.Td(it.get("status") or it.get("result") or it.get("active"))]))
    return dbc.Table(
        [
            html.Thead(html.Tr([html.Th("Timestamp"), html.Th("Action"), html.Th("Zone"), html.Th("Result")])),
            html.Tbody(rows),
        ],
        bordered=True,
        dark=True,
        hover=True,
        responsive=True,
        size="sm",
    )
