from __future__ import annotations

import copy
import json
from typing import Any

import dash
from dash import Input, Output, State, dcc, html
import dash_bootstrap_components as dbc
import requests

from dashboard.tabs.precooling.services import precooling_api


def _field(label: str, component, help_text: str | None = None):
    body = [html.Div(label, className="text-muted small mb-1"), component]
    if help_text:
        body.append(html.Div(help_text, className="text-muted small mt-1"))
    return html.Div(body, className="mb-2")


def _num(id_: str, value: float | int, step: float = 1.0, min_: float | None = None, max_: float | None = None):
    return dbc.Input(id=id_, type="number", value=value, step=step, min=min_, max=max_, className="text-dark")


def _text(id_: str, value: str, placeholder: str = ""):
    return dbc.Input(id=id_, type="text", value=value, placeholder=placeholder, className="text-dark")


def _toggle(id_: str, value: bool):
    return dbc.Checklist(options=[{"label": "", "value": "on"}], value=(["on"] if value else []), id=id_, switch=True)


def _toggle_value(v: list[str] | None) -> bool:
    return bool(v) and "on" in v


def _floor_options() -> list[dict[str, Any]]:
    return [
        {"label": "All Lantai (1–4)", "value": "all"},
        {"label": "Lantai 1", "value": 1},
        {"label": "Lantai 2", "value": 2},
        {"label": "Lantai 3", "value": 3},
        {"label": "Lantai 4", "value": 4},
    ]


def _zone_kind_options() -> list[dict[str, Any]]:
    return [
        {"label": "All Zone (A,B,C)", "value": "all"},
        {"label": "Zone A", "value": "a"},
        {"label": "Zone B", "value": "b"},
        {"label": "Zone C", "value": "c"},
    ]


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


class SettingsTab:
    def layout(self):
        return dbc.Container(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            [
                                html.H4("Settings", className="mb-1"),
                                html.Div("Konfigurasi sistem ECO-AIMS", className="text-muted"),
                            ],
                            width=12,
                            className="mb-3",
                        )
                    ]
                ),
                dbc.Tabs(
                    [
                        dbc.Tab(label="Precooling", tab_id="settings-precooling", children=[self._precooling_layout()]),
                        dbc.Tab(label="Lane / Mode", tab_id="settings-lane", children=[self._lane_layout()]),
                    ],
                    id="settings-tabs",
                    active_tab="settings-precooling",
                    className="mb-3",
                ),
                dcc.Store(id="pcs-active-store"),
                dcc.Store(id="pcs-saved-store"),
                dcc.Store(id="pcs-default-store"),
                dcc.Store(id="pcs-dirty-store", data=False),
                dcc.Store(id="pcs-validation-store"),
                dcc.Store(id="lane-runtime-store"),
                dcc.Store(id="live-energy-enabled-store", data=False),
            ],
            fluid=True,
            className="p-3",
        )

    def _lane_layout(self):
        return dbc.Container(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            [
                                html.H5("Lane / Mode (Sumber Data Energi)", className="mb-1"),
                                html.Div(
                                    "Mode ini mengatur apakah backend membaca file live output/energy_live.json (realtime) atau mengabaikannya (demo).",
                                    className="text-muted",
                                ),
                            ],
                            width=12,
                            className="mb-3",
                        )
                    ]
                ),
                dbc.Row(
                    [
                        dbc.Col(
                            [
                                dbc.Card(
                                    [
                                        dbc.CardHeader("Lane / Mode", className="text-center"),
                                        dbc.CardBody(
                                            [
                                                dcc.RadioItems(
                                                    id="lane-mode-radio",
                                                    options=[
                                                        {"label": "Demo (Canonical)", "value": "demo"},
                                                        {"label": "Live (External/Realtime)", "value": "live"},
                                                    ],
                                                    value="demo",
                                                    labelStyle={"display": "block"},
                                                )
                                            ]
                                        ),
                                    ],
                                    color="secondary",
                                    outline=True,
                                )
                            ],
                            width=6,
                        ),
                        dbc.Col(
                            [
                                dbc.Card(
                                    [
                                        dbc.CardHeader("Live Energy Mode (Enable/Disable)", className="text-center"),
                                        dbc.CardBody(
                                            [
                                                dcc.RadioItems(
                                                    id="live-energy-mode-radio",
                                                    options=[
                                                        {"label": "Disable", "value": "disable"},
                                                        {"label": "Enable", "value": "enable"},
                                                    ],
                                                    value="disable",
                                                    labelStyle={"display": "block"},
                                                )
                                            ]
                                        ),
                                    ],
                                    color="secondary",
                                    outline=True,
                                )
                            ],
                            width=6,
                        ),
                    ],
                    className="g-3",
                ),
                dbc.Row(
                    [
                        dbc.Col(
                            [
                                dbc.Button(
                                    "Apply Live Energy Mode",
                                    id="live-energy-apply",
                                    color="primary",
                                    size="sm",
                                    className="mt-3",
                                )
                            ],
                            width=12,
                            className="d-flex justify-content-center",
                        )
                    ]
                ),
                dbc.Row(
                    [
                        dbc.Col(
                            [
                                dbc.Card(
                                    [
                                        dbc.CardHeader(
                                            dbc.Row(
                                                [
                                                    dbc.Col(html.Div("Status Runtime"), width="auto"),
                                                    dbc.Col(
                                                        dbc.Button(
                                                            "Refresh Status",
                                                            id="lane-refresh",
                                                            color="secondary",
                                                            size="sm",
                                                        ),
                                                        width=True,
                                                        className="d-flex justify-content-end",
                                                    ),
                                                ],
                                                className="g-0 align-items-center",
                                            )
                                        ),
                                        dbc.CardBody(
                                            [
                                                html.Pre(
                                                    "Klik Refresh Status.",
                                                    id="lane-status-pre",
                                                    style={"whiteSpace": "pre-wrap"},
                                                ),
                                                html.Div(id="lane-action-msg", className="mt-3"),
                                            ]
                                        ),
                                    ],
                                    color="secondary",
                                    outline=True,
                                    className="mt-3",
                                )
                            ],
                            width=12,
                        )
                    ]
                ),
            ],
            fluid=True,
        )

    def _precooling_layout(self):
        return dbc.Container(
            [
                dbc.Row(
                    [
                        dbc.Col(
                            [
                                html.Div("Scope (Lantai / Zone)", className="text-muted small mb-1"),
                                dbc.Row(
                                    [
                                        dbc.Col(
                                            dcc.Dropdown(
                                                id="pcs-floor",
                                                options=_floor_options(),
                                                value=[1],
                                                multi=True,
                                                clearable=True,
                                                className="text-dark",
                                            ),
                                            width=6,
                                        ),
                                        dbc.Col(
                                            dcc.Dropdown(
                                                id="pcs-zone",
                                                options=_zone_kind_options(),
                                                value=["all"],
                                                multi=True,
                                                clearable=True,
                                                className="text-dark",
                                            ),
                                            width=6,
                                        ),
                                    ],
                                    className="g-2",
                                ),
                                html.Div("Semua aksi Load/Save/Validate/Reset/Apply berlaku untuk scope yang dipilih.", className="text-muted small mt-1"),
                            ],
                            width=6,
                            className="mb-2",
                        )
                    ]
                ),
                dbc.Row(
                    [
                        dbc.Col(
                            [
                                dbc.Button("Load Current Settings", id="pcs-load", color="primary", className="me-2 mb-2"),
                                dbc.Button("Save Settings", id="pcs-save", color="success", className="me-2 mb-2"),
                                dbc.Button("Validate Settings", id="pcs-validate", color="info", className="me-2 mb-2"),
                                dbc.Button("Reset to Default", id="pcs-reset", color="secondary", className="me-2 mb-2"),
                                dbc.Button("Apply to Precooling Engine", id="pcs-apply", color="warning", className="mb-2"),
                                html.Div(id="pcs-action-msg", className="mt-2"),
                            ],
                            width=12,
                        )
                    ],
                    className="mb-2",
                ),
                dbc.Row(
                    [
                        dbc.Col(html.Div(id="pcs-badges"), width=12, className="mb-3"),
                    ]
                ),
                dbc.Accordion(
                    [
                        dbc.AccordionItem(self._section_general(), title="General Settings"),
                        dbc.AccordionItem(self._section_time_window(), title="Time Window"),
                        dbc.AccordionItem(self._section_comfort(), title="Comfort Limits"),
                        dbc.AccordionItem(self._section_hvac(), title="HVAC Constraints"),
                        dbc.AccordionItem(self._section_building(), title="Building Parameters"),
                        dbc.AccordionItem(self._section_energy(), title="Energy Coordination"),
                        dbc.AccordionItem(self._section_objective(), title="Objective Weights"),
                        dbc.AccordionItem(self._section_fallback(), title="Fallback Rules"),
                        dbc.AccordionItem(self._section_advanced(), title="Advanced / Research Settings"),
                    ],
                    start_collapsed=True,
                    always_open=True,
                ),
            ],
            fluid=True,
        )

    def _section_general(self):
        return dbc.Row(
            [
                dbc.Col(_field("Enable Precooling", _toggle("pcs-enable-precooling", True)), width=4),
                dbc.Col(_field("Enable LAEOPF Mode", _toggle("pcs-enable-laeopf", True)), width=4),
                dbc.Col(
                    _field(
                        "Default Operation Mode",
                        dcc.Dropdown(
                            id="pcs-default-operation-mode",
                            options=[
                                {"label": "Monitoring", "value": "monitoring"},
                                {"label": "Advisory", "value": "advisory"},
                                {"label": "Auto", "value": "auto"},
                                {"label": "Fallback", "value": "fallback"},
                            ],
                            value="advisory",
                            clearable=False,
                            className="text-dark",
                        ),
                    ),
                    width=4,
                ),
                dbc.Col(
                    _field(
                        "Default Scenario Type",
                        dcc.Dropdown(
                            id="pcs-default-scenario",
                            options=[
                                {"label": "Baseline", "value": "baseline"},
                                {"label": "Rule-Based", "value": "rule_based"},
                                {"label": "Optimized", "value": "optimized"},
                            ],
                            value="optimized",
                            clearable=False,
                            className="text-dark",
                        ),
                    ),
                    width=4,
                ),
            ],
            className="g-3",
        )

    def _section_time_window(self):
        return dbc.Row(
            [
                dbc.Col(_field("Earliest Allowed Start Time (HH:MM)", _text("pcs-earliest-start", "04:00")), width=4),
                dbc.Col(_field("Latest Allowed Start Time (HH:MM)", _text("pcs-latest-start", "09:00")), width=4),
                dbc.Col(_field("Candidate Step (min)", _num("pcs-candidate-step", 30, step=5, min_=5)), width=4),
                dbc.Col(_field("Minimum Precooling Duration (min)", _num("pcs-min-duration", 60, step=5, min_=1)), width=4),
                dbc.Col(_field("Maximum Precooling Duration (min)", _num("pcs-max-duration", 150, step=5, min_=1)), width=4),
                dbc.Col(_field("Weekday Profile Enabled", _toggle("pcs-weekday-enabled", True)), width=4),
                dbc.Col(_field("Weekend Profile Enabled", _toggle("pcs-weekend-enabled", True)), width=4),
                dbc.Col(
                    _field(
                        "Holiday Behavior",
                        dcc.Dropdown(
                            id="pcs-holiday-behavior",
                            options=[
                                {"label": "As Weekend", "value": "as_weekend"},
                                {"label": "Disable", "value": "disable"},
                                {"label": "Enable", "value": "enable"},
                            ],
                            value="as_weekend",
                            clearable=False,
                            className="text-dark",
                        ),
                    ),
                    width=4,
                ),
            ],
            className="g-3",
        )

    def _section_comfort(self):
        return dbc.Row(
            [
                dbc.Col(_field("Minimum Indoor Temperature (°C)", _num("pcs-comfort-tmin", 21.0, step=0.5)), width=4),
                dbc.Col(_field("Maximum Indoor Temperature (°C)", _num("pcs-comfort-tmax", 25.0, step=0.5)), width=4),
                dbc.Col(_field("Pre-Occupancy Target Temperature (°C)", _num("pcs-preocc-t", 22.0, step=0.5)), width=4),
                dbc.Col(_field("Minimum RH (%)", _num("pcs-comfort-rhmin", 40.0, step=1)), width=4),
                dbc.Col(_field("Maximum RH (%)", _num("pcs-comfort-rhmax", 60.0, step=1)), width=4),
                dbc.Col(_field("Pre-Occupancy Target RH (%)", _num("pcs-preocc-rh", 55.0, step=1)), width=4),
                dbc.Col(
                    _field(
                        "Comfort Priority Level (1-5)",
                        _num("pcs-comfort-priority", 3, step=1, min_=1, max_=5),
                    ),
                    width=4,
                ),
            ],
            className="g-3",
        )

    def _section_hvac(self):
        return dbc.Row(
            [
                dbc.Col(_field("Cooling Capacity Limit (kW)", _num("pcs-hvac-cap", 30.0, step=1, min_=0.1)), width=4),
                dbc.Col(_field("Minimum Runtime (min)", _num("pcs-hvac-minrt", 30, step=5, min_=0)), width=4),
                dbc.Col(_field("Maximum Runtime (min)", _num("pcs-hvac-maxrt", 240, step=5, min_=0)), width=4),
                dbc.Col(_field("Setpoint Lower Bound (°C)", _num("pcs-hvac-tlow", 18.0, step=0.5)), width=4),
                dbc.Col(_field("Setpoint Upper Bound (°C)", _num("pcs-hvac-thigh", 28.0, step=0.5)), width=4),
                dbc.Col(_field("RH Lower Bound (%)", _num("pcs-hvac-rhlow", 40.0, step=1)), width=4),
                dbc.Col(_field("RH Upper Bound (%)", _num("pcs-hvac-rhhigh", 65.0, step=1)), width=4),
                dbc.Col(_field("Anti Short Cycle Enabled", _toggle("pcs-hvac-anti-short", True)), width=4),
                dbc.Col(_field("Ramp Limit Enabled", _toggle("pcs-hvac-ramp", False)), width=4),
            ],
            className="g-3",
        )

    def _section_building(self):
        return dbc.Row(
            [
                dbc.Col(
                    _field(
                        "Thermal Mass Class",
                        dcc.Dropdown(
                            id="pcs-bldg-mass",
                            options=[
                                {"label": "Light", "value": "light"},
                                {"label": "Medium", "value": "medium"},
                                {"label": "Heavy", "value": "heavy"},
                            ],
                            value="medium",
                            clearable=False,
                            className="text-dark",
                        ),
                    ),
                    width=4,
                ),
                dbc.Col(_field("Floor Area (m²)", _num("pcs-bldg-area", 100.0, step=1, min_=1)), width=4),
                dbc.Col(_field("Volume (m³)", _num("pcs-bldg-vol", 300.0, step=1, min_=1)), width=4),
                dbc.Col(_field("U-value Wall (W/m²K)", _num("pcs-bldg-uwall", 1.5, step=0.1, min_=0.1)), width=4),
                dbc.Col(_field("U-value Roof (W/m²K)", _num("pcs-bldg-uroof", 1.0, step=0.1, min_=0.1)), width=4),
                dbc.Col(_field("SHGC", _num("pcs-bldg-shgc", 0.5, step=0.05, min_=0, max_=1)), width=4),
                dbc.Col(_field("ACH / Infiltration Rate", _num("pcs-bldg-ach", 0.5, step=0.1, min_=0)), width=4),
                dbc.Col(_field("Internal Gain Estimate (W)", _num("pcs-bldg-gain", 800.0, step=50, min_=0)), width=4),
            ],
            className="g-3",
        )

    def _section_energy(self):
        return dbc.Row(
            [
                dbc.Col(_field("Prioritize PV Surplus", _toggle("pcs-energy-pv", True)), width=4),
                dbc.Col(_field("Allow Battery Support", _toggle("pcs-energy-batt", True)), width=4),
                dbc.Col(_field("Disallow Grid-Only Precooling", _toggle("pcs-energy-no-grid", False)), width=4),
                dbc.Col(_field("Enable Tariff-Aware Strategy", _toggle("pcs-energy-tariff", True)), width=4),
                dbc.Col(_field("Enable CO2-Aware Strategy", _toggle("pcs-energy-co2", True)), width=4),
                dbc.Col(_field("Battery SOC Minimum", _num("pcs-energy-soc-min", 0.15, step=0.01, min_=0, max_=1)), width=4),
                dbc.Col(_field("Battery SOC Maximum", _num("pcs-energy-soc-max", 0.85, step=0.01, min_=0, max_=1)), width=4),
            ],
            className="g-3",
        )

    def _section_objective(self):
        return dbc.Row(
            [
                dbc.Col(_field("Weight Cost", _num("pcs-w-cost", 1.0, step=0.1, min_=0)), width=3),
                dbc.Col(_field("Weight CO2", _num("pcs-w-co2", 1.0, step=0.1, min_=0)), width=3),
                dbc.Col(_field("Weight Peak Reduction", _num("pcs-w-peak", 1.0, step=0.1, min_=0)), width=3),
                dbc.Col(_field("Weight Comfort", _num("pcs-w-comfort", 2.0, step=0.1, min_=0)), width=3),
                dbc.Col(_field("Weight Battery Health", _num("pcs-w-batt", 0.5, step=0.1, min_=0)), width=3),
                dbc.Col(_field("Weight Exergy", _num("pcs-w-exergy", 0.5, step=0.1, min_=0)), width=3),
            ],
            className="g-3",
        )

    def _section_fallback(self):
        return dbc.Row(
            [
                dbc.Col(_field("Enable Fallback", _toggle("pcs-fb-enable", True)), width=4),
                dbc.Col(_field("Fallback Start Time (HH:MM)", _text("pcs-fb-start", "06:00")), width=4),
                dbc.Col(_field("Fallback Duration (min)", _num("pcs-fb-dur", 120, step=5, min_=1)), width=4),
                dbc.Col(_field("Fallback Temperature (°C)", _num("pcs-fb-temp", 22.0, step=0.5)), width=4),
                dbc.Col(_field("Fallback RH (%)", _num("pcs-fb-rh", 55.0, step=1)), width=4),
                dbc.Col(_field("Trigger on Missing Data", _toggle("pcs-fb-missing", True)), width=4),
                dbc.Col(_field("Trigger on Optimizer Failure", _toggle("pcs-fb-optfail", True)), width=4),
                dbc.Col(_field("Trigger on Battery Constraint", _toggle("pcs-fb-batt", True)), width=4),
                dbc.Col(_field("Trigger on Comfort Risk", _toggle("pcs-fb-comfort", True)), width=4),
            ],
            className="g-3",
        )

    def _section_advanced(self):
        return dbc.Row(
            [
                dbc.Col(_field("Enable Latent Model (Beta)", _toggle("pcs-adv-latent", True)), width=4),
                dbc.Col(_field("Enable Exergy Model (Beta)", _toggle("pcs-adv-exergy", True)), width=4),
                dbc.Col(_field("Enable Psychrometric Diagnostics (Experimental)", _toggle("pcs-adv-psy", False)), width=4),
                dbc.Col(_field("Enable Candidate Ranking Debug (Experimental)", _toggle("pcs-adv-rank", False)), width=4),
                dbc.Col(_field("Enable Experimental Scenario Runner (Experimental)", _toggle("pcs-adv-exp", False)), width=4),
            ],
            className="g-3",
        )

    def register_callbacks(self, app):
        form_ids = [
            "pcs-enable-precooling",
            "pcs-enable-laeopf",
            "pcs-default-operation-mode",
            "pcs-default-scenario",
            "pcs-earliest-start",
            "pcs-latest-start",
            "pcs-candidate-step",
            "pcs-min-duration",
            "pcs-max-duration",
            "pcs-weekday-enabled",
            "pcs-weekend-enabled",
            "pcs-holiday-behavior",
            "pcs-comfort-tmin",
            "pcs-comfort-tmax",
            "pcs-preocc-t",
            "pcs-comfort-rhmin",
            "pcs-comfort-rhmax",
            "pcs-preocc-rh",
            "pcs-comfort-priority",
            "pcs-hvac-cap",
            "pcs-hvac-minrt",
            "pcs-hvac-maxrt",
            "pcs-hvac-tlow",
            "pcs-hvac-thigh",
            "pcs-hvac-rhlow",
            "pcs-hvac-rhhigh",
            "pcs-hvac-anti-short",
            "pcs-hvac-ramp",
            "pcs-bldg-mass",
            "pcs-bldg-area",
            "pcs-bldg-vol",
            "pcs-bldg-uwall",
            "pcs-bldg-uroof",
            "pcs-bldg-shgc",
            "pcs-bldg-ach",
            "pcs-bldg-gain",
            "pcs-energy-pv",
            "pcs-energy-batt",
            "pcs-energy-no-grid",
            "pcs-energy-tariff",
            "pcs-energy-co2",
            "pcs-energy-soc-min",
            "pcs-energy-soc-max",
            "pcs-w-cost",
            "pcs-w-co2",
            "pcs-w-peak",
            "pcs-w-comfort",
            "pcs-w-batt",
            "pcs-w-exergy",
            "pcs-fb-enable",
            "pcs-fb-start",
            "pcs-fb-dur",
            "pcs-fb-temp",
            "pcs-fb-rh",
            "pcs-fb-missing",
            "pcs-fb-optfail",
            "pcs-fb-batt",
            "pcs-fb-comfort",
            "pcs-adv-latent",
            "pcs-adv-exergy",
            "pcs-adv-psy",
            "pcs-adv-rank",
            "pcs-adv-exp",
        ]

        @app.callback(
            [
                Output("live-energy-enabled-store", "data"),
                Output("lane-runtime-store", "data"),
                Output("lane-status-pre", "children"),
                Output("lane-action-msg", "children"),
            ],
            [
                Input("tabs", "active_tab"),
                Input("lane-mode-radio", "value"),
                Input("live-energy-mode-radio", "value"),
                Input("lane-refresh", "n_clicks"),
                Input("live-energy-apply", "n_clicks"),
            ],
            [State("live-energy-enabled-store", "data")],
            prevent_initial_call=False,
        )
        def lane_runtime_controller(active_tab, lane_mode, live_mode, refresh_n, apply_n, live_enabled):
            if active_tab != "tab-settings":
                return dash.no_update, dash.no_update, dash.no_update, dash.no_update

            tid = dash.ctx.triggered_id
            base_url = precooling_api.get_base_url()

            if tid is None or tid == "tabs" or tid == "lane-refresh":
                try:
                    resp = requests.get(f"{base_url}/api/system/runtime-config", timeout=5)
                    if resp.status_code >= 400:
                        msg = dbc.Alert(f"Gagal memuat runtime config: HTTP {resp.status_code} {resp.text}", color="danger", dismissable=True)
                        return dash.no_update, None, "runtime_config_error", msg
                    data = resp.json()
                    live_enabled_resp = bool((data or {}).get("live_energy_file_enabled"))
                    pretty = json.dumps(data, ensure_ascii=False, indent=2)
                    msg = dbc.Alert("Runtime config termuat.", color="success", dismissable=True)
                    return live_enabled_resp, data, pretty, msg
                except Exception as e:
                    msg = dbc.Alert(f"Gagal memuat runtime config: {e}", color="danger", dismissable=True)
                    return dash.no_update, None, "runtime_config_exception", msg

            if tid == "live-energy-apply":
                enabled = bool(live_enabled)
                try:
                    resp = requests.post(f"{base_url}/api/system/runtime-config/live-energy-file", json={"enabled": enabled}, timeout=5)
                    if resp.status_code >= 400:
                        msg = dbc.Alert(f"Gagal apply live energy mode: HTTP {resp.status_code} {resp.text}", color="danger", dismissable=True)
                        return dash.no_update, dash.no_update, dash.no_update, msg
                    data = resp.json()
                    live_enabled_resp = bool((data or {}).get("live_energy_file_enabled"))
                    pretty = json.dumps(data, ensure_ascii=False, indent=2)
                    msg = dbc.Alert(
                        "Mode berhasil diterapkan. Jika data sensor belum masuk, pastikan sensor-bridge berjalan dan output/energy_live.json ter-update.",
                        color="success",
                        dismissable=True,
                    )
                    return live_enabled_resp, data, pretty, msg
                except Exception as e:
                    msg = dbc.Alert(f"Gagal apply live energy mode: {e}", color="danger", dismissable=True)
                    return dash.no_update, dash.no_update, dash.no_update, msg

            if tid == "lane-mode-radio":
                desired = str(lane_mode or "demo").strip().lower() == "live"
                if bool(live_enabled) == desired:
                    return dash.no_update, dash.no_update, dash.no_update, dash.no_update
                return bool(desired), dash.no_update, dash.no_update, dash.no_update

            if tid == "live-energy-mode-radio":
                desired = str(live_mode or "disable").strip().lower() == "enable"
                if bool(live_enabled) == desired:
                    return dash.no_update, dash.no_update, dash.no_update, dash.no_update
                return bool(desired), dash.no_update, dash.no_update, dash.no_update

            return dash.no_update, dash.no_update, dash.no_update, dash.no_update

        @app.callback(
            [Output("lane-mode-radio", "value"), Output("live-energy-mode-radio", "value")],
            [Input("live-energy-enabled-store", "data")],
            [State("lane-mode-radio", "value"), State("live-energy-mode-radio", "value")],
            prevent_initial_call=False,
        )
        def reflect_live_energy_to_ui(live_enabled, lane_mode, live_mode):
            desired_lane = "live" if bool(live_enabled) else "demo"
            desired_live = "enable" if bool(live_enabled) else "disable"
            out_lane = desired_lane if lane_mode != desired_lane else dash.no_update
            out_live = desired_live if live_mode != desired_live else dash.no_update
            return out_lane, out_live

        @app.callback(
            [Output(i, "value") for i in form_ids] + [Output("pcs-badges", "children")],
            [Input("pcs-saved-store", "data"), Input("pcs-active-store", "data"), Input("pcs-dirty-store", "data")],
        )
        def hydrate_form(saved, active, dirty):
            base = saved or active or {}
            if not base:
                return [dash.no_update for _ in form_ids] + [dbc.Alert("Konfigurasi belum tersedia.", color="secondary")]
            b = copy.deepcopy(base)
            g = b.get("general") or {}
            tw = b.get("time_window") or {}
            c = b.get("comfort") or {}
            hv = b.get("hvac") or {}
            bl = b.get("building") or {}
            en = b.get("energy") or {}
            obj = (b.get("objective") or {}).get("weights") or {}
            fb = b.get("fallback") or {}
            adv = b.get("advanced") or {}

            badges = []
            if dirty:
                badges.append(dbc.Badge("Modified (unsaved vs active)", color="warning", className="me-2"))
            if active and active.get("updated_at"):
                badges.append(dbc.Badge(f"Active updated: {active.get('updated_at')}", color="info"))
            if base.get("updated_at"):
                badges.append(dbc.Badge(f"Saved updated: {base.get('updated_at')}", color="secondary", className="ms-2"))

            values = {
                "pcs-enable-precooling": ["on"] if g.get("enable_precooling", True) else [],
                "pcs-enable-laeopf": ["on"] if g.get("enable_laeopf_mode", True) else [],
                "pcs-default-operation-mode": g.get("default_operation_mode", "advisory"),
                "pcs-default-scenario": g.get("default_scenario", "optimized"),
                "pcs-earliest-start": tw.get("earliest_allowed_start_time", "04:00"),
                "pcs-latest-start": tw.get("latest_allowed_start_time", "09:00"),
                "pcs-candidate-step": tw.get("candidate_step_min", 30),
                "pcs-min-duration": tw.get("minimum_precooling_duration_min", 60),
                "pcs-max-duration": tw.get("maximum_precooling_duration_min", 150),
                "pcs-weekday-enabled": ["on"] if tw.get("weekday_profile_enabled", True) else [],
                "pcs-weekend-enabled": ["on"] if tw.get("weekend_profile_enabled", True) else [],
                "pcs-holiday-behavior": tw.get("holiday_behavior", "as_weekend"),
                "pcs-comfort-tmin": c.get("minimum_indoor_temperature_c", 21.0),
                "pcs-comfort-tmax": c.get("maximum_indoor_temperature_c", 25.0),
                "pcs-preocc-t": c.get("pre_occupancy_target_temperature_c", 22.0),
                "pcs-comfort-rhmin": c.get("minimum_rh_pct", 40.0),
                "pcs-comfort-rhmax": c.get("maximum_rh_pct", 60.0),
                "pcs-preocc-rh": c.get("pre_occupancy_target_rh_pct", 55.0),
                "pcs-comfort-priority": c.get("comfort_priority_level", 3),
                "pcs-hvac-cap": hv.get("cooling_capacity_limit_kw", 30.0),
                "pcs-hvac-minrt": hv.get("minimum_runtime_min", 30),
                "pcs-hvac-maxrt": hv.get("maximum_runtime_min", 240),
                "pcs-hvac-tlow": hv.get("setpoint_lower_bound_c", 18.0),
                "pcs-hvac-thigh": hv.get("setpoint_upper_bound_c", 28.0),
                "pcs-hvac-rhlow": hv.get("rh_lower_bound_pct", 40.0),
                "pcs-hvac-rhhigh": hv.get("rh_upper_bound_pct", 65.0),
                "pcs-hvac-anti-short": ["on"] if hv.get("anti_short_cycle_enabled", True) else [],
                "pcs-hvac-ramp": ["on"] if hv.get("ramp_limit_enabled", False) else [],
                "pcs-bldg-mass": bl.get("thermal_mass_class", "medium"),
                "pcs-bldg-area": bl.get("floor_area_m2", 100.0),
                "pcs-bldg-vol": bl.get("volume_m3", 300.0),
                "pcs-bldg-uwall": bl.get("u_value_wall_w_m2k", 1.5),
                "pcs-bldg-uroof": bl.get("u_value_roof_w_m2k", 1.0),
                "pcs-bldg-shgc": bl.get("shgc", 0.5),
                "pcs-bldg-ach": bl.get("ach", 0.5),
                "pcs-bldg-gain": bl.get("internal_gain_w", 800.0),
                "pcs-energy-pv": ["on"] if en.get("prioritize_pv_surplus", True) else [],
                "pcs-energy-batt": ["on"] if en.get("allow_battery_support_for_precooling", True) else [],
                "pcs-energy-no-grid": ["on"] if en.get("disallow_grid_only_precooling", False) else [],
                "pcs-energy-tariff": ["on"] if en.get("enable_tariff_aware_strategy", True) else [],
                "pcs-energy-co2": ["on"] if en.get("enable_co2_aware_strategy", True) else [],
                "pcs-energy-soc-min": en.get("battery_soc_min_for_precooling", 0.15),
                "pcs-energy-soc-max": en.get("battery_soc_max_for_precooling", 0.85),
                "pcs-w-cost": obj.get("cost", 1.0),
                "pcs-w-co2": obj.get("co2", 1.0),
                "pcs-w-peak": obj.get("peak", 1.0),
                "pcs-w-comfort": obj.get("comfort", 2.0),
                "pcs-w-batt": obj.get("battery_health", 0.5),
                "pcs-w-exergy": obj.get("exergy", 0.5),
                "pcs-fb-enable": ["on"] if fb.get("enable_fallback", True) else [],
                "pcs-fb-start": fb.get("fallback_start_time", "06:00"),
                "pcs-fb-dur": fb.get("fallback_duration_min", 120),
                "pcs-fb-temp": fb.get("fallback_temperature_c", 22.0),
                "pcs-fb-rh": fb.get("fallback_rh_pct", 55.0),
                "pcs-fb-missing": ["on"] if fb.get("trigger_on_missing_data", True) else [],
                "pcs-fb-optfail": ["on"] if fb.get("trigger_on_optimizer_failure", True) else [],
                "pcs-fb-batt": ["on"] if fb.get("trigger_on_battery_constraint", True) else [],
                "pcs-fb-comfort": ["on"] if fb.get("trigger_on_comfort_risk", True) else [],
                "pcs-adv-latent": ["on"] if adv.get("enable_latent_model", True) else [],
                "pcs-adv-exergy": ["on"] if adv.get("enable_exergy_model", True) else [],
                "pcs-adv-psy": ["on"] if adv.get("enable_psychrometric_diagnostics", False) else [],
                "pcs-adv-rank": ["on"] if adv.get("enable_candidate_ranking_debug", False) else [],
                "pcs-adv-exp": ["on"] if adv.get("enable_experimental_scenario_runner", False) else [],
            }
            return [values[i] for i in form_ids] + [html.Div(badges)]

        @app.callback(
            [
                Output("pcs-active-store", "data"),
                Output("pcs-saved-store", "data"),
                Output("pcs-default-store", "data"),
                Output("pcs-dirty-store", "data"),
                Output("pcs-validation-store", "data"),
                Output("precooling-w-cost", "value"),
                Output("precooling-w-co2", "value"),
                Output("precooling-w-peak", "value"),
                Output("precooling-w-comfort", "value"),
                Output("precooling-w-batt", "value"),
                Output("precooling-w-exergy", "value"),
                Output("pcs-action-msg", "children"),
            ],
            [
                Input("tabs", "active_tab"),
                Input("pcs-floor", "value"),
                Input("pcs-zone", "value"),
                Input("pcs-load", "n_clicks"),
                Input("pcs-save", "n_clicks"),
                Input("pcs-validate", "n_clicks"),
                Input("pcs-reset", "n_clicks"),
                Input("pcs-apply", "n_clicks"),
            ],
            [
                State("pcs-floor", "value"),
                State("pcs-zone", "value"),
                State("pcs-active-store", "data"),
                State("pcs-saved-store", "data"),
            ] + [State(i, "value") for i in form_ids],
            prevent_initial_call=False,
        )
        def settings_dispatch(active_tab, floor_input, zone_input, load_n, save_n, validate_n, reset_n, apply_n, floor_scope, zone_scope, active, saved, *form_vals):

            out = [dash.no_update] * 12
            if active_tab != "tab-settings":
                return tuple(out)

            tid = dash.ctx.triggered_id
            target_zone_ids = _zone_ids(floor_scope or floor_input, zone_scope or zone_input)
            primary_zone_id = target_zone_ids[0] if target_zone_ids else "floor1_all"

            if tid is None or tid in {"tabs", "pcs-floor", "pcs-zone", "pcs-load"}:
                resp = precooling_api.get_settings(zone_id=primary_zone_id)
                resp_def = precooling_api.get_settings_default(zone_id=primary_zone_id)
                if not resp.get("ok"):
                    out[0] = None
                    out[1] = None
                    out[2] = None
                    out[3] = False
                    out[11] = dbc.Alert(f"Gagal memuat konfigurasi precooling ({primary_zone_id}): {resp.get('error')}", color="danger", dismissable=True)
                    return tuple(out)
                if not resp_def.get("ok"):
                    out[0] = (resp.get("data") or {}).get("active")
                    out[1] = (resp.get("data") or {}).get("saved")
                    out[2] = None
                    out[3] = False
                    out[11] = dbc.Alert(f"Gagal memuat konfigurasi default ({primary_zone_id}): {resp_def.get('error')}", color="danger", dismissable=True)
                    return tuple(out)
                data = resp.get("data") or {}
                defaults = (resp_def.get("data") or {}).get("default")
                out[0] = data.get("active")
                out[1] = data.get("saved")
                out[2] = defaults
                out[3] = bool(data.get("dirty"))
                out[11] = dbc.Alert(f"Konfigurasi precooling termuat ({primary_zone_id}). Target scope: {len(target_zone_ids)} zone(s).", color="success", dismissable=True)
                return tuple(out)

            if tid == "pcs-save":
                form = self._collect_settings_from_form_values(dict(zip(form_ids, form_vals)))
                ok_count = 0
                last_ok: dict[str, Any] | None = None
                errors: list[str] = []
                for zid in target_zone_ids:
                    resp = precooling_api.post_settings_save(form, zone_id=zid)
                    if resp.get("ok"):
                        ok_count += 1
                        if zid == primary_zone_id:
                            last_ok = resp.get("data") if isinstance(resp.get("data"), dict) else None
                    else:
                        errors.append(f"{zid}:{resp.get('error')}")
                if ok_count > 0:
                    if last_ok is not None:
                        new_saved = (last_ok or {}).get("saved")
                        out[1] = new_saved
                        out[3] = bool((active or {}) and (new_saved or {}) != (active or {}))
                    msg = f"Pengaturan berhasil disimpan untuk {ok_count}/{len(target_zone_ids)} zone."
                    if errors:
                        msg = msg + f" Error: {errors[0]}"
                    out[11] = dbc.Alert(msg, color=("warning" if errors else "success"), dismissable=True)
                    return tuple(out)
                out[11] = dbc.Alert(f"Gagal menyimpan konfigurasi: {errors[0] if errors else 'unknown_error'}", color="danger", dismissable=True)
                return tuple(out)

            if tid == "pcs-validate":
                form = self._collect_settings_from_form_values(dict(zip(form_ids, form_vals)))
                resp = precooling_api.post_settings_validate(form, zone_id=primary_zone_id)
                if resp.get("ok"):
                    data = resp.get("data") or {}
                    out[4] = data
                    if data.get("valid"):
                        out[11] = dbc.Alert(f"Konfigurasi valid. Target scope: {len(target_zone_ids)} zone(s).", color="success", dismissable=True)
                    else:
                        out[11] = dbc.Alert(f"Konfigurasi tidak valid: {json.dumps(data.get('errors') or [])}", color="danger", dismissable=True)
                    return tuple(out)
                out[11] = dbc.Alert(f"Gagal memvalidasi konfigurasi: {resp.get('error')}", color="danger", dismissable=True)
                return tuple(out)

            if tid == "pcs-reset":
                ok_count = 0
                last_ok: dict[str, Any] | None = None
                errors: list[str] = []
                for zid in target_zone_ids:
                    resp = precooling_api.post_settings_reset(zone_id=zid)
                    if resp.get("ok"):
                        ok_count += 1
                        if zid == primary_zone_id:
                            last_ok = resp.get("data") if isinstance(resp.get("data"), dict) else None
                    else:
                        errors.append(f"{zid}:{resp.get('error')}")
                if ok_count > 0:
                    if last_ok is not None:
                        new_saved = (last_ok or {}).get("saved")
                        out[1] = new_saved
                        out[3] = bool((active or {}) and (new_saved or {}) != (active or {}))
                    msg = f"Konfigurasi default berhasil dimuat untuk {ok_count}/{len(target_zone_ids)} zone."
                    if errors:
                        msg = msg + f" Error: {errors[0]}"
                    out[11] = dbc.Alert(msg, color=("warning" if errors else "success"), dismissable=True)
                    return tuple(out)
                out[11] = dbc.Alert(f"Gagal reset konfigurasi: {errors[0] if errors else 'unknown_error'}", color="danger", dismissable=True)
                return tuple(out)

            if tid == "pcs-apply":
                ok_count = 0
                last_ok: dict[str, Any] | None = None
                errors: list[str] = []
                for zid in target_zone_ids:
                    resp = precooling_api.post_settings_apply(zone_id=zid)
                    if resp.get("ok"):
                        ok_count += 1
                        if zid == primary_zone_id:
                            last_ok = resp.get("data") if isinstance(resp.get("data"), dict) else None
                    else:
                        errors.append(f"{zid}:{resp.get('error')}")
                if ok_count > 0:
                    if last_ok is not None:
                        new_active = (last_ok or {}).get("active")
                        w = ((new_active or {}).get("objective") or {}).get("weights") or {}
                        out[0] = new_active
                        out[3] = bool((saved or {}) and (saved or {}) != (new_active or {}))
                        out[5] = w.get("cost", 1.0)
                        out[6] = w.get("co2", 1.0)
                        out[7] = w.get("peak", 1.0)
                        out[8] = w.get("comfort", 2.0)
                        out[9] = w.get("battery_health", 0.5)
                        out[10] = w.get("exergy", 0.5)
                    msg = f"Konfigurasi berhasil di-apply untuk {ok_count}/{len(target_zone_ids)} zone."
                    if errors:
                        msg = msg + f" Error: {errors[0]}"
                    out[11] = dbc.Alert(msg, color=("warning" if errors else "success"), dismissable=True)
                    return tuple(out)
                out[11] = dbc.Alert(f"Gagal apply konfigurasi: {errors[0] if errors else 'unknown_error'}", color="danger", dismissable=True)
                return tuple(out)

            return tuple(out)

    def _collect_settings_from_form_values(self, values: dict[str, Any]) -> dict[str, Any]:
        settings: dict[str, Any] = {
            "version": 1,
            "general": {
                "enable_precooling": _toggle_value(values.get("pcs-enable-precooling")),
                "enable_laeopf_mode": _toggle_value(values.get("pcs-enable-laeopf")),
                "default_operation_mode": values.get("pcs-default-operation-mode") or "advisory",
                "default_scenario": values.get("pcs-default-scenario") or "optimized",
            },
            "time_window": {
                "earliest_allowed_start_time": values.get("pcs-earliest-start") or "04:00",
                "latest_allowed_start_time": values.get("pcs-latest-start") or "09:00",
                "minimum_precooling_duration_min": int(values.get("pcs-min-duration") or 60),
                "maximum_precooling_duration_min": int(values.get("pcs-max-duration") or 150),
                "candidate_step_min": int(values.get("pcs-candidate-step") or 30),
                "weekday_profile_enabled": _toggle_value(values.get("pcs-weekday-enabled")),
                "weekend_profile_enabled": _toggle_value(values.get("pcs-weekend-enabled")),
                "holiday_behavior": values.get("pcs-holiday-behavior") or "as_weekend",
            },
            "comfort": {
                "minimum_indoor_temperature_c": float(values.get("pcs-comfort-tmin") or 21.0),
                "maximum_indoor_temperature_c": float(values.get("pcs-comfort-tmax") or 25.0),
                "pre_occupancy_target_temperature_c": float(values.get("pcs-preocc-t") or 22.0),
                "minimum_rh_pct": float(values.get("pcs-comfort-rhmin") or 40.0),
                "maximum_rh_pct": float(values.get("pcs-comfort-rhmax") or 60.0),
                "pre_occupancy_target_rh_pct": float(values.get("pcs-preocc-rh") or 55.0),
                "comfort_priority_level": int(values.get("pcs-comfort-priority") or 3),
            },
            "hvac": {
                "cooling_capacity_limit_kw": float(values.get("pcs-hvac-cap") or 30.0),
                "minimum_runtime_min": int(values.get("pcs-hvac-minrt") or 30),
                "maximum_runtime_min": int(values.get("pcs-hvac-maxrt") or 240),
                "setpoint_lower_bound_c": float(values.get("pcs-hvac-tlow") or 18.0),
                "setpoint_upper_bound_c": float(values.get("pcs-hvac-thigh") or 28.0),
                "rh_lower_bound_pct": float(values.get("pcs-hvac-rhlow") or 40.0),
                "rh_upper_bound_pct": float(values.get("pcs-hvac-rhhigh") or 65.0),
                "anti_short_cycle_enabled": _toggle_value(values.get("pcs-hvac-anti-short")),
                "ramp_limit_enabled": _toggle_value(values.get("pcs-hvac-ramp")),
            },
            "building": {
                "thermal_mass_class": values.get("pcs-bldg-mass") or "medium",
                "floor_area_m2": float(values.get("pcs-bldg-area") or 100.0),
                "volume_m3": float(values.get("pcs-bldg-vol") or 300.0),
                "u_value_wall_w_m2k": float(values.get("pcs-bldg-uwall") or 1.5),
                "u_value_roof_w_m2k": float(values.get("pcs-bldg-uroof") or 1.0),
                "shgc": float(values.get("pcs-bldg-shgc") or 0.5),
                "ach": float(values.get("pcs-bldg-ach") or 0.5),
                "internal_gain_w": float(values.get("pcs-bldg-gain") or 800.0),
            },
            "energy": {
                "prioritize_pv_surplus": _toggle_value(values.get("pcs-energy-pv")),
                "allow_battery_support_for_precooling": _toggle_value(values.get("pcs-energy-batt")),
                "disallow_grid_only_precooling": _toggle_value(values.get("pcs-energy-no-grid")),
                "enable_tariff_aware_strategy": _toggle_value(values.get("pcs-energy-tariff")),
                "enable_co2_aware_strategy": _toggle_value(values.get("pcs-energy-co2")),
                "battery_soc_min_for_precooling": float(values.get("pcs-energy-soc-min") or 0.15),
                "battery_soc_max_for_precooling": float(values.get("pcs-energy-soc-max") or 0.85),
            },
            "objective": {
                "weights": {
                    "cost": float(values.get("pcs-w-cost") or 1.0),
                    "co2": float(values.get("pcs-w-co2") or 1.0),
                    "peak": float(values.get("pcs-w-peak") or 1.0),
                    "comfort": float(values.get("pcs-w-comfort") or 2.0),
                    "battery_health": float(values.get("pcs-w-batt") or 0.5),
                    "exergy": float(values.get("pcs-w-exergy") or 0.5),
                }
            },
            "fallback": {
                "enable_fallback": _toggle_value(values.get("pcs-fb-enable")),
                "fallback_start_time": values.get("pcs-fb-start") or "06:00",
                "fallback_duration_min": int(values.get("pcs-fb-dur") or 120),
                "fallback_temperature_c": float(values.get("pcs-fb-temp") or 22.0),
                "fallback_rh_pct": float(values.get("pcs-fb-rh") or 55.0),
                "trigger_on_missing_data": _toggle_value(values.get("pcs-fb-missing")),
                "trigger_on_optimizer_failure": _toggle_value(values.get("pcs-fb-optfail")),
                "trigger_on_battery_constraint": _toggle_value(values.get("pcs-fb-batt")),
                "trigger_on_comfort_risk": _toggle_value(values.get("pcs-fb-comfort")),
            },
            "advanced": {
                "enable_latent_model": _toggle_value(values.get("pcs-adv-latent")),
                "enable_exergy_model": _toggle_value(values.get("pcs-adv-exergy")),
                "enable_psychrometric_diagnostics": _toggle_value(values.get("pcs-adv-psy")),
                "enable_candidate_ranking_debug": _toggle_value(values.get("pcs-adv-rank")),
                "enable_experimental_scenario_runner": _toggle_value(values.get("pcs-adv-exp")),
            },
        }
        return settings
