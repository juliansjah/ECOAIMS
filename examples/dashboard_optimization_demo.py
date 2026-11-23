
import dash
from dash import dcc, html, Input, Output, State
import dash_bootstrap_components as dbc
import plotly.graph_objects as go
import requests
import json

app = dash.Dash(__name__, external_stylesheets=[dbc.themes.DARKLY, dbc.icons.BOOTSTRAP])
server = app.server
app.title = "ECO-AIMS Optimization Demo"

# --- Layout ---
app.layout = dbc.Container([
    # Header
    dbc.Row([
        dbc.Col(html.H2("Energy Distribution Optimization", className="text-center my-4"), width=12)
    ]),
    
    # Input Form
    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardHeader("Optimization Parameters"),
                dbc.CardBody([
                    html.Label("Demand Energy (kWh):"),
                    dcc.Input(id="demand-input", type="number", value=150, className="form-control mb-3"),
                    
                    html.Label("Renewable Availability (kWh):"),
                    dcc.Input(id="re-input", type="number", value=100, className="form-control mb-3"),
                    
                    html.Label("Grid Availability (kWh):"),
                    dcc.Input(id="grid-input", type="number", value=100, className="form-control mb-3"),
                    
                    html.Label("Battery SOC (0.0 - 1.0):"),
                    dcc.Slider(id="battery-slider", min=0, max=1, step=0.1, value=0.6, 
                               marks={0: '0%', 0.5: '50%', 1: '100%'}, className="mb-3"),
                    
                    html.Label("Priority Strategy:"),
                    dcc.Dropdown(
                        id="priority-dropdown",
                        options=[
                            {'label': 'Renewable First', 'value': 'renewable'},
                            {'label': 'Battery First', 'value': 'battery'},
                            {'label': 'Grid First', 'value': 'grid'}
                        ],
                        value='renewable',
                        clearable=False,
                        className="text-dark mb-3"
                    ),
                    
                    dbc.Button("Run Optimization", id="optimize-btn", color="primary", className="w-100")
                ])
            ], color="secondary", outline=True)
        ], width=4),
        
        # Results
        dbc.Col([
            dbc.Card([
                dbc.CardHeader("Optimization Result"),
                dbc.CardBody([
                    dcc.Graph(id="optimization-result-graph"),
                    html.Div(id="recommendation-text", className="mt-3 text-info")
                ])
            ], color="secondary", outline=True)
        ], width=8),
    ]),
    
    # Audio Alert (Hidden)
    html.Audio(id="alert-audio", src="/assets/alert_sound.mp3", autoPlay=False),
    
], fluid=True)

# --- Callbacks ---
@app.callback(
    [Output("optimization-result-graph", "figure"),
     Output("recommendation-text", "children")],
    [Input("optimize-btn", "n_clicks")],
    [State("demand-input", "value"),
     State("re-input", "value"),
     State("grid-input", "value"),
     State("battery-slider", "value"),
     State("priority-dropdown", "value")]
)
def update_optimization(n_clicks, demand, re_avail, grid_avail, battery_soc, priority):
    if not n_clicks:
        return go.Figure(), "Enter parameters and click 'Run Optimization'"
        
    payload = {
        "renewable_energy_avail": float(re_avail),
        "demand_energy": float(demand),
        "battery_SOC": float(battery_soc),
        "grid_energy_avail": float(grid_avail),
        "priority": priority
    }
    
    try:
        # Panggil API Backend
        # Pastikan backend berjalan (misal: uvicorn api.qa_scorecard_fastapi:app --reload --port 8000)
        # Jika backend dan frontend beda port, gunakan URL lengkap.
        # Di sini kita asumsikan backend di port 8008 sesuai README.
        response = requests.post("http://127.0.0.1:8008/optimize", json=payload, timeout=5)
        response.raise_for_status()
        data = response.json()
        
        dist = data.get("energy_distribution", {})
        
        # Buat Grafik
        fig = go.Figure(data=[
            go.Bar(name='Energy Source', 
                   x=list(dist.keys()), 
                   y=list(dist.values()), 
                   marker_color=['#f1c40f', '#3498db', '#2ecc71', '#e74c3c', '#95a5a6']) # Solar(Yellow), Wind(Blue), Battery(Green), Grid(Red), Unmet(Grey)
        ])
        fig.update_layout(
            template="plotly_dark",
            title="Energy Distribution Optimization Result",
            yaxis_title="Energy (kWh)",
            xaxis_title="Source"
        )
        
        rec_text = f"Optimization Successful. Priority used: {priority}. Unmet Demand: {dist.get('unmet', 0)} kWh."
        return fig, rec_text
        
    except requests.exceptions.RequestException as e:
        return go.Figure(), f"Error connecting to backend: {str(e)}. Make sure API is running on port 8008."
    except Exception as e:
        return go.Figure(), f"Error processing data: {str(e)}"

if __name__ == "__main__":
    app.run_server(debug=True, port=8050)
