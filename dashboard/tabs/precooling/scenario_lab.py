from dash import dcc, html
import dash_bootstrap_components as dbc


def layout() -> dbc.Row:
    return dbc.Row(
        [
            dbc.Col(
                dbc.Card(
                    [
                        dbc.CardHeader("Scenario Comparison"),
                        dbc.CardBody(
                            [
                                dcc.Graph(id="precooling-comparison-graph"),
                                html.Div(id="precooling-comparison-table"),
                            ]
                        ),
                    ],
                    color="secondary",
                    outline=True,
                ),
                width=12,
                className="mb-3",
            ),
        ]
    )

