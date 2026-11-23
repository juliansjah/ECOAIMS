from dash import dcc, html
import dash_bootstrap_components as dbc


def layout() -> dbc.Row:
    return dbc.Row(
        [
            dbc.Col(
                dbc.Card(
                    [
                        dbc.CardHeader("Schedule"),
                        dbc.CardBody(
                            [
                                dcc.Graph(id="precooling-schedule-graph"),
                                html.Div(id="precooling-schedule-table"),
                            ]
                        ),
                    ],
                    color="secondary",
                    outline=True,
                ),
                width=12,
                className="mb-3",
            )
        ]
    )

