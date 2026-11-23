
import pandas as pd
import numpy as np
import argparse
import os
import sys

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import json
from visualization.renewable import (
    plot_re_timeseries,
    plot_re_distributions,
    plot_re_validation,
    plot_re_contribution,
    plot_re_temporal_patterns,
    plot_weibull_distribution,
    plot_wind_rose,
    plot_pv_temperature_analysis,
    plot_correlation_analysis,
    plot_grid_interaction,
    plot_pv_efficiency_analysis,
    plot_stacked_area_sc_ssr,
    plot_granular_heatmap_plotly,
    plot_seasonal_distribution,
    setup_plot_style
)
from utils.output_manager import OutputManager

def load_and_process_data(supply_path: str, demand_path: str, pv_capacity_kw: float, wt_capacity_kw: float) -> pd.DataFrame:
    """
    Load Supply and Demand CSVs, merge them, and calculate RE potentials.
    """
    print(f"Loading Supply data from {supply_path}...")
    try:
        sdf = pd.read_csv(supply_path)
    except Exception as e:
        print(f"Error reading Supply CSV: {e}")
        sys.exit(1)

    print(f"Loading Demand data from {demand_path}...")
    try:
        ddf = pd.read_csv(demand_path)
    except Exception as e:
        print(f"Error reading Demand CSV: {e}")
        sys.exit(1)

    # create timestamp columns
    print("Merging and processing data...")
    sdf['timestamp'] = pd.to_datetime(sdf[['YEAR', 'MO', 'DY', 'HR']].rename(columns={'YEAR': 'year', 'MO': 'month', 'DY': 'day', 'HR': 'hour'}))
    ddf['timestamp'] = pd.to_datetime(ddf[['YEAR', 'MO', 'DY', 'HR']].rename(columns={'YEAR': 'year', 'MO': 'month', 'DY': 'day', 'HR': 'hour'}))

    # Merge on timestamp
    # We use inner join to ensure we have both supply and demand
    df = pd.merge(sdf, ddf[['timestamp', 'kWh_per_jam']], on='timestamp', how='inner')

    # Rename columns to standard names expected by visualization module
    # GHI: ALLSKY_SFC_SW_DWN is usually in Wh/m^2 for hourly data, effectively W/m^2 average
    if 'ALLSKY_SFC_SW_DWN' in df.columns:
        df.rename(columns={'ALLSKY_SFC_SW_DWN': 'GHI'}, inplace=True)
        # Convert GHI to kW/m^2 if it looks large (e.g. > 2)
        # Assuming original is W/m^2, so divide by 1000 for kW/m^2 if needed for some calc, 
        # but standard PV formula often uses W/m^2 or kW/m^2. 
        # Let's check max value
        if df['GHI'].max() > 2.0: # Likely W/m^2
            df['GHI'] = df['GHI'] / 1000.0 # Convert to kW/m^2
            
    if 'T2M' in df.columns:
        df.rename(columns={'T2M': 'Temp'}, inplace=True)
    
    # Prefer WS50M for Wind Turbine, else WS10M
    if 'WS50M' in df.columns:
        df['wind_speed'] = df['WS50M']
    elif 'WS10M' in df.columns:
        df['wind_speed'] = df['WS10M']
        
    if 'WD50M' in df.columns:
        df['wind_direction'] = df['WD50M']
    elif 'WD10M' in df.columns:
        df['wind_direction'] = df['WD10M']
        
    if 'kWh_per_jam' in df.columns:
        df.rename(columns={'kWh_per_jam': 'total_energy_kWh'}, inplace=True)

    # --- Calculate Potentials ---
    
    # 1. PV Potential
    # Simple model: P = Capacity * (GHI / GHI_ref) * (1 - coeff * (T_cell - 25))
    # GHI_ref = 1 kW/m^2
    # Assuming GHI is now in kW/m^2
    # Temp coeff approx -0.004 per deg C
    # T_cell approx T_amb + (NOCT-20)/800 * GHI*1000
    # Simplified: T_cell = Temp + 0.025 * (GHI * 1000)
    
    t_cell = df['Temp'] + 0.025 * (df['GHI'] * 1000)
    temp_coeff = 1 - 0.004 * (t_cell - 25)
    
    # System efficiency (inverter, cabling, dirt) ~ 0.8
    system_efficiency = 0.8
    
    df['PV_potential_kWh'] = pv_capacity_kw * df['GHI'] * system_efficiency * temp_coeff
    df.loc[df['PV_potential_kWh'] < 0, 'PV_potential_kWh'] = 0
    
    # 2. WT Potential
    # Power curve for a generic turbine
    # Cut-in: 3 m/s, Rated: 12 m/s, Cut-out: 25 m/s
    
    # Create a vectorized function for power curve
    conditions = [
        (df['wind_speed'] < 3) | (df['wind_speed'] > 25),
        (df['wind_speed'] >= 3) & (df['wind_speed'] < 12),
        (df['wind_speed'] >= 12) & (df['wind_speed'] <= 25)
    ]
    choices = [
        0,
        wt_capacity_kw * ((df['wind_speed'] - 3) / (12 - 3))**3,
        wt_capacity_kw
    ]
    
    df['WT_potential_kWh'] = np.select(conditions, choices, default=0)
    
    print("Data processing complete.")
    return df

def generate_sample_data(start_date='2023-01-01', end_date='2023-12-31', freq='h') -> pd.DataFrame:
    """
    Generate realistic synthetic renewable energy dataset for demonstration.
    """
    dates = pd.date_range(start=start_date, end=end_date, freq=freq)
    n = len(dates)
    
    # 1. GHI (Solar) - Sinusoidal with day/night and seasonality
    # Day of year effect (higher in mid-year for northern hemisphere, but let's assume equator/general)
    doy = dates.dayofyear.values
    seasonal_factor = 1 + 0.2 * np.sin(2 * np.pi * (doy - 80) / 365)
    
    # Daily cycle (peak at noon)
    # Convert dates.hour to numpy array explicitly to avoid Index mutability issues
    hours = dates.hour.values
    hour_factor = np.maximum(0, np.sin(np.pi * (hours - 6) / 12)) # 6am to 6pm
    hour_factor[hours < 6] = 0
    hour_factor[hours > 18] = 0
    
    # Random cloud cover
    cloud_cover = np.random.beta(2, 2, n)
    ghi = 1.0 * seasonal_factor * hour_factor * (1 - 0.7 * cloud_cover) # Max ~1.0 kW/m2
    
    # Temperature (correlated with GHI and seasonal)
    base_temp = 25 + 5 * np.sin(2 * np.pi * (doy - 80) / 365) # Seasonal baseline
    daily_temp = 5 * np.sin(2 * np.pi * (hours - 9) / 24) # Daily variation
    temp = base_temp + daily_temp + 2 * ghi + np.random.normal(0, 1, n)
    
    # 2. Wind Speed - Weibull distribution with diurnal variation
    # Higher wind in afternoon
    diurnal_wind = 1 + 0.3 * np.sin(2 * np.pi * (hours - 9) / 24)
    base_wind = np.random.weibull(2.0, n) * 5 # Scale parameter 5
    wind_speed = base_wind * diurnal_wind
    
    # Wind Direction (random walk with drift)
    wind_dir = np.cumsum(np.random.normal(0, 10, n)) % 360
    
    # 3. Calculate Potentials
    # PV: Simple linear model
    pv_capacity_kw = 5.0
    # Temperature coefficient effect (simplified: -0.4% per degC above 25)
    temp_coeff = 1 - 0.004 * (temp - 25)
    pv_potential = ghi * pv_capacity_kw * 0.8 * temp_coeff
    pv_potential[pv_potential < 0] = 0
    
    # WT: Power curve approximation
    # Cut-in: 3, Rated: 12, Cut-out: 25
    wt_capacity_kw = 10.0
    wt_potential = np.zeros(n)
    mask_op = (wind_speed >= 3) & (wind_speed <= 25)
    # Cubic curve between 3 and 12
    wt_potential[mask_op] = wt_capacity_kw * ((wind_speed[mask_op] - 3) / (12 - 3))**3
    wt_potential[wind_speed > 12] = wt_capacity_kw # Rated power
    wt_potential[wind_speed > 25] = 0 # Cut-out
    
    # 4. Total Energy (Load) - Dummy profile
    # Base load + Peak evening + Noise
    base_load = 2.0
    evening_peak = 3.0 * np.exp(-0.5 * ((hours - 19) / 2)**2)
    load = base_load + evening_peak + np.random.normal(0, 0.2, n)
    
    df = pd.DataFrame({
        'timestamp': dates,
        'GHI': ghi,
        'Temp': temp,
        'wind_speed': wind_speed,
        'wind_direction': wind_dir,
        'PV_potential_kWh': pv_potential,
        'WT_potential_kWh': wt_potential,
        'total_energy_kWh': load
    })
    
    return df

def main():
    parser = argparse.ArgumentParser(description="ECO-AIMS Renewable Energy Visualization Suite")
    parser.add_argument("--supply", help="Path to Supply CSV file (S_*.csv)")
    parser.add_argument("--demand", help="Path to Demand CSV file (D_*.csv)")
    parser.add_argument("--output-dir", default="output", help="Directory to save visualizations")
    parser.add_argument("--config", default="plot_config.json", help="Path to plot configuration file")
    parser.add_argument("--demo", action="store_true", help="Run with synthetic demonstration data")
    parser.add_argument("--pv-capacity", type=float, default=1.0, help="PV System Capacity (kW)")
    parser.add_argument("--wt-capacity", type=float, default=1.0, help="WT System Capacity (kW)")
    
    args = parser.parse_args()
    
    # Initialize OutputManager
    output_manager = OutputManager(base_dir=args.output_dir)
    print(f"Output directory set to: {args.output_dir}")
    
    # Load config if exists
    config = None
    if args.config and os.path.exists(args.config):
        try:
            with open(args.config, 'r') as f:
                config = json.load(f)
            print(f"Loaded plot configuration from {args.config}")
        except Exception as e:
            print(f"Warning: Failed to load config: {e}")
            
    # 2. Setup Style
    setup_plot_style(config)
    # OutputManager handles directory creation
    
    # 1. Load Data
    if args.demo:
        print("Running in DEMO mode with synthetic data...")
        df = generate_sample_data()
        # Update args with demo capacities
        args.pv_capacity = 5.0
        args.wt_capacity = 10.0
    elif args.supply and args.demand:
        df = load_and_process_data(args.supply, args.demand, args.pv_capacity, args.wt_capacity)
    else:
        # Try to find default files in current directory
        s_files = [f for f in os.listdir('.') if f.startswith('S_') and f.endswith('.csv')]
        d_files = [f for f in os.listdir('.') if f.startswith('D_') and f.endswith('.csv')]
        
        if s_files and d_files:
            print(f"Found default files: {s_files[0]} and {d_files[0]}")
            df = load_and_process_data(s_files[0], d_files[0], args.pv_capacity, args.wt_capacity)
        else:
            print("Error: Please provide --supply and --demand arguments, or use --demo.")
            parser.print_help()
            sys.exit(1)
    
    print(f"Generating visualizations...")
    plot_dir = output_manager.img_dir
    
    # 3. Generate Plots
    print("- Time Series Analysis...")
    plot_re_timeseries(df, plot_dir)
    
    print("- Distribution Analysis...")
    plot_re_distributions(df, plot_dir)
    
    print("- Validation & Comparison...")
    plot_re_validation(df, plot_dir)
    
    print("- Contribution Analysis...")
    plot_re_contribution(df, plot_dir)
    
    print("- Temporal Patterns...")
    plot_re_temporal_patterns(df, plot_dir)
    
    print("- Weibull Distribution Analysis...")
    plot_weibull_distribution(df, plot_dir)
    
    print("- Wind Rose Analysis...")
    plot_wind_rose(df, plot_dir)
    
    print("- PV Temperature Analysis...")
    plot_pv_temperature_analysis(df, plot_dir)
    
    print("- Correlation Analysis...")
    plot_correlation_analysis(df, plot_dir)
    
    print("- Grid Interaction Analysis...")
    plot_grid_interaction(df, plot_dir)
    
    print("- PV Efficiency Analysis...")
    plot_pv_efficiency_analysis(df, plot_dir, args.pv_capacity)
    
    print("- Stacked Area with SC/SSR...")
    plot_stacked_area_sc_ssr(df, plot_dir)
    
    print("- Granular Heatmap (Plotly)...")
    plot_granular_heatmap_plotly(df, plot_dir)
    
    print("- Seasonal Distribution Analysis...")
    plot_seasonal_distribution(df, plot_dir, args.pv_capacity, args.wt_capacity)

    print(f"All visualizations saved to {plot_dir}")

if __name__ == "__main__":
    main()
