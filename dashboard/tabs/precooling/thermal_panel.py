from dash import dcc
import dash_bootstrap_components as dbc


def layout() -> dbc.Row:
    return dbc.Row(
        [
            dbc.Col(
                dbc.Card(
                    [
                        dbc.CardHeader("Thermal & Latent State"),
                        dbc.CardBody(
                            [
                                dcc.Graph(id="precooling-thermal-graph"),
                                dcc.Graph(id="precooling-latent-graph"),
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

