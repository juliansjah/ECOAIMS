from dash import html
import dash_bootstrap_components as dbc


def layout() -> dbc.Row:
    return dbc.Row(
        [
            dbc.Col(
                dbc.Card(
                    [
                        dbc.CardHeader("Alerts"),
                        dbc.CardBody(html.Div(id="precooling-alerts-panel")),
                    ],
                    color="secondary",
                    outline=True,
                ),
                width=6,
                className="mb-3",
            ),
            dbc.Col(
                dbc.Card(
                    [
                        dbc.CardHeader("Audit Trail"),
                        dbc.CardBody(html.Div(id="precooling-audit-panel")),
                    ],
                    color="secondary",
                    outline=True,
                ),
                width=6,
                className="mb-3",
            ),
        ]
    )

