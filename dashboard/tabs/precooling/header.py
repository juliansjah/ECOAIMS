from dash import dcc, html
import dash_bootstrap_components as dbc


def layout() -> dbc.Row:
    floor_options = [
        {"label": "All Lantai (1–4)", "value": "all"},
        {"label": "Lantai 1", "value": 1},
        {"label": "Lantai 2", "value": 2},
        {"label": "Lantai 3", "value": 3},
        {"label": "Lantai 4", "value": 4},
    ]
    zone_options = [
        {"label": "All Zone (A,B,C)", "value": "all"},
        {"label": "Zone A", "value": "a"},
        {"label": "Zone B", "value": "b"},
        {"label": "Zone C", "value": "c"},
    ]
    return dbc.Row(
        [
            dbc.Col(
                [
                    html.H4("Precooling / LAEOPF", className="text-center mb-3"),
                ],
                width=12,
            ),
            dbc.Col(
                [
                    html.Label("Scope/Lantai"),
                    dcc.Dropdown(
                        id="precooling-floor",
                        options=floor_options,
                        value=[1],
                        multi=True,
                        clearable=True,
                        className="text-dark",
                    ),
                ],
                width=3,
                className="mb-3",
            ),
            dbc.Col(
                [
                    html.Label("Zone"),
                    dcc.Dropdown(
                        id="precooling-zone",
                        options=zone_options,
                        value=["a"],
                        multi=True,
                        clearable=True,
                        className="text-dark",
                    ),
                ],
                width=3,
                className="mb-3",
            ),
            dbc.Col(
                [
                    html.Label("Scenario"),
                    dcc.Dropdown(
                        id="precooling-scenario",
                        options=[
                            {"label": "baseline", "value": "baseline"},
                            {"label": "rule_based", "value": "rule_based"},
                            {"label": "optimized", "value": "optimized"},
                        ],
                        value="optimized",
                        clearable=False,
                        className="text-dark",
                    ),
                ],
                width=3,
                className="mb-3",
            ),
            dbc.Col(
                [
                    html.Label("Optimizer Backend"),
                    dcc.Dropdown(
                        id="precooling-backend",
                        options=[
                            {"label": "grid", "value": "grid"},
                            {"label": "milp", "value": "milp"},
                            {"label": "mpc", "value": "mpc"},
                            {"label": "cem", "value": "cem"},
                            {"label": "ga", "value": "ga"},
                        ],
                        value="ga",
                        clearable=False,
                        className="text-dark",
                    ),
                ],
                width=3,
                className="mb-3",
            ),
            dbc.Col(
                [
                    html.Label("Fallback"),
                    dbc.Button("Force Fallback", id="precooling-force-fallback", color="warning", className="mt-1"),
                ],
                width=3,
                className="mb-3",
            ),
            dbc.Col(
                [
                    dbc.Button("Run Simulation", id="precooling-run", color="primary", className="me-2 mb-2"),
                    dbc.Button("Apply Recommendation", id="precooling-apply", color="success", className="me-2 mb-2"),
                    dbc.Button("Export Report", id="precooling-export", color="info", className="mb-2"),
                    html.Div(id="precooling-action-msg", className="mt-2"),
                ],
                width=12,
                className="mb-2",
            ),
        ],
        className="mb-3",
    )
