from dash import html
import dash_bootstrap_components as dbc


def layout() -> dbc.Row:
    return dbc.Row(
        [
            dbc.Col(
                dbc.Card(
                    [
                        dbc.CardHeader("Optimization Insight"),
                        dbc.CardBody(html.Div(id="precooling-optimization-insight")),
                    ],
                    color="secondary",
                    outline=True,
                ),
                width=12,
                className="mb-3",
            )
        ]
    )

