from dash import html
import dash_bootstrap_components as dbc


def layout() -> dbc.Row:
    return dbc.Row(
        [
            dbc.Col(
                dbc.Card(
                    [
                        dbc.CardHeader("Status"),
                        dbc.CardBody(html.Div(id="precooling-status-card")),
                    ],
                    color="secondary",
                    outline=True,
                ),
                width=4,
                className="mb-3",
            ),
            dbc.Col(
                dbc.Card(
                    [
                        dbc.CardHeader("Quick KPI"),
                        dbc.CardBody(html.Div(id="precooling-kpi-cards")),
                    ],
                    color="secondary",
                    outline=True,
                ),
                width=8,
                className="mb-3",
            ),
        ]
    )

