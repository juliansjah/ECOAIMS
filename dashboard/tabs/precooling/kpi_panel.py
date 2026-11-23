from dash import html
import dash_bootstrap_components as dbc


def layout() -> dbc.Row:
    return dbc.Row(
        [
            dbc.Col(
                dbc.Card(
                    [
                        dbc.CardHeader("KPI & Evaluation"),
                        dbc.CardBody(html.Div(id="precooling-kpi-panel")),
                    ],
                    color="secondary",
                    outline=True,
                ),
                width=12,
                className="mb-3",
            )
        ]
    )

