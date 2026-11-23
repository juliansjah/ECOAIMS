# Optimization Tab - ECO-AIMS Dashboard

## Overview

Tab **Optimization** adalah komponen dashboard ECO-AIMS yang menampilkan hasil optimasi dispatch energi secara real-time. Tab ini menggunakan algoritma adaptive control untuk mengoptimalkan distribusi energi dari berbagai sumber (PV, Wind, Battery, Grid) dengan mempertimbangkan multiple objectives seperti cost, emission, peak load, dan renewable self-consumption.

## Features

### 1. **Control Panel**
- **Stream ID Selection**: Memilih stream data yang akan dioptimasi
- **Optimizer Backend**: Pilih algoritma optimasi (Hybrid MPC, MILP, RL)
- **Planning Horizon**: Tentukan horizon perencanaan (24h, 48h, 72h)
- **Objective Weights**: Atur bobot untuk setiap objektif optimasi (cost, emission, peak, self-consumption, comfort)

### 2. **KPI Cards**
Menampilkan metrik utama hasil optimasi:
- **Renewable Fraction**: Persentase energi dari sumber terbarukan
- **Total Cost**: Total biaya energi ($)
- **CO₂ Emission**: Total emisi karbon (kg)
- **Peak Load**: Beban puncak (kW)

### 3. **Energy Flow Sankey Diagram**
Visualisasi aliran energi dari sumber ke beban menggunakan diagram Sankey:
- Solar PV → Load
- Wind Turbine → Load
- Battery → Load
- Grid → Load/Battery
- Surplus → Grid Export

### 4. **Dispatch Schedule (24h)**
Stacked area chart yang menampilkan:
- Kontribusi setiap sumber energi per jam
- Pola konsumsi demand
- Strategi dispatch optimal

### 5. **Battery State of Charge**
Grafik profil SOC baterai dengan:
- SOC real-time (%)
- Safe operating zone (20%-80%)
- Limit violations indicator

### 6. **Cost & Emission Analysis**
Dual-axis chart untuk analisis:
- Biaya per timestep (bars)
- Emisi CO₂ per timestep (line)

### 7. **Detailed Dispatch Table**
Tabel detail yang menampilkan:
- Timestamp
- Demand & supply breakdown
- Battery charge/discharge
- Grid import/export
- Cost & emission per timestep

## Technical Architecture

### Components

```
dashboard/tabs/optimization.py
├── OptimizationTab (class)
│   ├── layout()                  # UI Layout
│   ├── register_callbacks()      # Interactive callbacks
│   └── _generate_demo_dispatch_data()  # Demo data generator
```

### Data Flow

```
User Input (Stream, Backend, Horizon)
    ↓
Fetch Dispatch Data (API or Demo)
    ↓
Update Stores (dispatch-store, kpi-store)
    ↓
Render Visualizations
    ├── KPI Cards
    ├── Sankey Diagram
    ├── Dispatch Schedule
    ├── Battery SOC
    ├── Cost/Emission Chart
    └── Detailed Table
```

### Callbacks

1. **fetch_dispatch_data**: Mengambil data optimasi dari backend
2. **update_kpi_cards**: Update KPI cards
3. **update_energy_flow**: Render Sankey diagram
4. **update_dispatch_schedule**: Render stacked area chart
5. **update_battery_soc**: Render SOC profile
6. **update_cost_emission**: Render dual-axis chart
7. **update_schedule_table**: Render detailed table

## Integration with Backend

### API Endpoints (Production)

Tab ini dirancang untuk terintegrasi dengan endpoint berikut:

```python
# Get dispatch data
GET /dashboard/dispatch?stream_id={stream_id}

# Run optimization
POST /ai/optimizer/dispatch
{
    "stream_id": "default",
    "optimizer_backend": "hybrid",
    "demand_row": {...},
    "supply_row": {...},
    "optimizer_config": {
        "objective_weight_cost": 1.0,
        "objective_weight_emission": 0.8,
        ...
    }
}

# Get optimization job status
GET /ai/optimizer/jobs/{job_id}
```

### Demo Mode

Untuk development/testing, tab menggunakan `_generate_demo_dispatch_data()` yang mensimulasikan:
- Pola PV generation (daylight hours)
- Wind generation variability
- Demand patterns (diurnal)
- Battery charge/discharge cycles
- Grid interaction
- Cost & emission calculation

## Usage

### Basic Usage

```python
from dashboard.tabs import OptimizationTab

# Initialize tab
optimization_tab = OptimizationTab()

# Get layout
layout = optimization_tab.layout()

# Register callbacks
optimization_tab.register_callbacks(app)
```

### Running Demo

```bash
# Run demo dashboard
python examples/dashboard_optimization_tab_demo.py
```

Akses dashboard di: http://127.0.0.1:8050

### Integration in Main Dashboard

```python
import dash
import dash_bootstrap_components as dbc
from dashboard.tabs import MonitoringTab, ForecastingTab, OptimizationTab

app = dash.Dash(__name__, external_stylesheets=[dbc.themes.DARKLY])

# Initialize tabs
monitoring = MonitoringTab()
forecasting = ForecastingTab()
optimization = OptimizationTab()

# Create tabbed layout
app.layout = dbc.Container([
    dbc.Tabs([
        dbc.Tab(monitoring.layout(), label="Monitoring", tab_id="tab-monitoring"),
        dbc.Tab(forecasting.layout(), label="Forecasting", tab_id="tab-forecasting"),
        dbc.Tab(optimization.layout(), label="Optimization", tab_id="tab-optimization"),
    ], id="tabs", active_tab="tab-optimization"),
    dcc.Interval(id='interval-component', interval=5000)
])

# Register all callbacks
monitoring.register_callbacks(app)
forecasting.register_callbacks(app)
optimization.register_callbacks(app)
```

## Customization

### Modify Objective Weights

```python
# Default weights
weights = {
    "cost": 1.0,
    "emission": 0.8,
    "peak": 0.3,
    "self_consumption": 0.6,
    "comfort": 0.5
}

# User can adjust via UI accordion or programmatically
```

### Add New Visualizations

```python
# In register_callbacks()
@app.callback(
    Output("custom-graph", "figure"),
    Input("opt-dispatch-store", "data")
)
def update_custom_visualization(dispatch_data):
    # Custom visualization logic
    fig = create_custom_figure(dispatch_data)
    return fig
```

### Extend KPI Metrics

```python
# Add new KPI card in layout()
dbc.Col([
    dbc.Card([
        dbc.CardBody([
            html.H4(id="opt-kpi-custom", children="---"),
            html.P("Custom Metric")
        ])
    ])
], width=3)

# Update in callback
@app.callback(
    Output("opt-kpi-custom", "children"),
    Input("opt-kpi-store", "data")
)
def update_custom_kpi(kpi_data):
    value = kpi_data.get("custom_metric", 0)
    return f"{value:.2f}"
```

## Performance Optimization

### Data Caching
- Use `dcc.Store` for client-side data caching
- Minimize API calls with smart refresh logic
- Update only on manual trigger or every 10th interval

### Lazy Loading
- Load heavy computations only when tab is active
- Use `prevent_initial_call=False` strategically

### Responsive Design
- Bootstrap grid system for responsive layout
- Mobile-friendly table with horizontal scroll
- Adaptive chart heights

## Troubleshooting

### Issue: No data displayed

**Solution**: Check if `opt-dispatch-store` is populated
```python
# Debug callback
print(f"Dispatch data: {dispatch_data}")
```

### Issue: Callback errors

**Solution**: Ensure all required IDs exist in layout
```python
# Verify component IDs
"opt-stream-dropdown"
"opt-backend-dropdown"
"opt-dispatch-store"
"opt-kpi-store"
```

### Issue: API connection failed

**Solution**: Switch to demo mode or verify API endpoint
```python
# Check API endpoint
response = requests.get("http://127.0.0.1:8008/dashboard/dispatch")
print(response.status_code)
```

## Future Enhancements

### Planned Features
1. **Live API Integration**: Connect to real backend API
2. **Historical Comparison**: Compare current vs past optimization results
3. **Scenario Simulation**: What-if analysis with different parameters
4. **Export Reports**: Download optimization results as PDF/CSV
5. **Real-time Alerts**: Warnings for suboptimal dispatch
6. **Multi-stream View**: Compare multiple streams side-by-side
7. **Advanced Analytics**: Machine learning insights on optimization patterns

### Performance Improvements
- WebSocket for real-time updates
- Server-side caching with Redis
- Incremental data loading
- Lazy rendering for large datasets

## References

- **Optimizer Core**: `optimizer/adaptive_control.py`
- **API Routes**: `api/routes/ai/optimizer_dispatch.py`
- **Dashboard Service**: `dashboard/monitoring.py`
- **Example**: `examples/dashboard_optimization_tab_demo.py`

## Contributing

Untuk kontribusi pada tab Optimization:

1. Fork repository
2. Create feature branch
3. Implement changes
4. Add tests
5. Submit pull request

## License

Part of ECO-AIMS project. See main repository LICENSE.

---

**Created**: May 2026  
**Version**: 1.0.0  
**Maintainer**: ECO-AIMS Development Team
