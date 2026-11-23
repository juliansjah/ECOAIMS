import pandas as pd
import numpy as np
import argparse
import os
import sys
import json

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Import modul yang baru dibuat
from battery.simulation import Battery, simulate_battery_system
from visualization.battery import (
    setup_plot_style,
    plot_battery_soc,
    plot_battery_operations,
    plot_energy_balance_stacked,
    plot_battery_stats,
    plot_soc_heatmap
)
from utils.output_manager import OutputManager

# Coba import fungsi load data dari script visualisasi RE yang sudah ada
try:
    from scripts.re_visualization import load_and_process_data
except ImportError:
    # Fallback jika gagal import (misal karena path)
    print("Warning: Tidak dapat mengimpor 'load_and_process_data' dari scripts.re_visualization.py. Menggunakan definisi lokal.")
    
    def load_and_process_data(supply_path: str, demand_path: str, pv_capacity_kw: float, wt_capacity_kw: float) -> pd.DataFrame:
        # Definisi ulang sederhana untuk fallback
        sdf = pd.read_csv(supply_path)
        ddf = pd.read_csv(demand_path)
        
        # Merge logic minimal
        sdf['timestamp'] = pd.to_datetime(sdf[['YEAR', 'MO', 'DY', 'HR']].rename(columns={'YEAR': 'year', 'MO': 'month', 'DY': 'day', 'HR': 'hour'}))
        ddf['timestamp'] = pd.to_datetime(ddf[['YEAR', 'MO', 'DY', 'HR']].rename(columns={'YEAR': 'year', 'MO': 'month', 'DY': 'day', 'HR': 'hour'}))
        
        df = pd.merge(sdf, ddf[['timestamp', 'kWh_per_jam']], on='timestamp', how='inner')
        
        if 'ALLSKY_SFC_SW_DWN' in df.columns:
            df.rename(columns={'ALLSKY_SFC_SW_DWN': 'GHI'}, inplace=True)
            if df['GHI'].max() > 2.0: df['GHI'] /= 1000.0
            
        if 'T2M' in df.columns: df.rename(columns={'T2M': 'Temp'}, inplace=True)
        
        if 'WS50M' in df.columns: df['wind_speed'] = df['WS50M']
        elif 'WS10M' in df.columns: df['wind_speed'] = df['WS10M']
        
        if 'kWh_per_jam' in df.columns: df.rename(columns={'kWh_per_jam': 'total_energy_kWh'}, inplace=True)
        
        # PV Calculation
        t_cell = df['Temp'] + 0.025 * (df['GHI'] * 1000)
        temp_coeff = 1 - 0.004 * (t_cell - 25)
        df['PV_potential_kWh'] = pv_capacity_kw * df['GHI'] * 0.8 * temp_coeff
        df.loc[df['PV_potential_kWh'] < 0, 'PV_potential_kWh'] = 0
        
        # WT Calculation
        conditions = [
            (df['wind_speed'] < 3) | (df['wind_speed'] > 25),
            (df['wind_speed'] >= 3) & (df['wind_speed'] < 12),
            (df['wind_speed'] >= 12) & (df['wind_speed'] <= 25)
        ]
        choices = [0, wt_capacity_kw * ((df['wind_speed'] - 3) / 9)**3, wt_capacity_kw]
        df['WT_potential_kWh'] = np.select(conditions, choices, default=0)
        
        return df

def main():
    parser = argparse.ArgumentParser(description="ECO-AIMS Battery Simulation & Dispatch Module")
    
    # Input Data
    parser.add_argument("--supply", help="Path to Supply CSV (S_*.csv)")
    parser.add_argument("--demand", help="Path to Demand CSV (D_*.csv)")
    parser.add_argument("--output-dir", default="output/battery_sim", help="Directory for results")
    
    # RE System Parameters
    parser.add_argument("--pv-capacity", type=float, default=5.0, help="PV System Capacity (kW)")
    parser.add_argument("--wt-capacity", type=float, default=10.0, help="WT System Capacity (kW)")
    
    # Battery Parameters
    parser.add_argument("--battery-capacity", type=float, default=20.0, help="Battery Capacity (kWh)")
    parser.add_argument("--max-charge", type=float, default=5.0, help="Max Charge Power (kW)")
    parser.add_argument("--max-discharge", type=float, default=5.0, help="Max Discharge Power (kW)")
    parser.add_argument("--eff-charge", type=float, default=0.95, help="Charging Efficiency (0-1)")
    parser.add_argument("--eff-discharge", type=float, default=0.95, help="Discharging Efficiency (0-1)")
    parser.add_argument("--initial-soc", type=float, default=0.5, help="Initial SoC (0-1)")
    parser.add_argument("--soc-min", type=float, default=0.2, help="Min SoC (0-1)")
    parser.add_argument("--soc-max", type=float, default=0.8, help="Max SoC (0-1)")
    
    # AI/Dispatch Integration
    parser.add_argument("--dispatch-file", help="Path to CSV containing 'dispatch_signal' column (optional)")
    
    args = parser.parse_args()
    
    # Setup Output
    output_manager = OutputManager(base_dir=args.output_dir)
    print(f"Output directory set to: {args.output_dir}")
    
    setup_plot_style()
    
    # 1. Load Data
    print("--- Loading Data ---")
    if not args.supply or not args.demand:
        # Try default files in current dir
        s_files = [f for f in os.listdir('.') if f.startswith('S_') and f.endswith('.csv')]
        d_files = [f for f in os.listdir('.') if f.startswith('D_') and f.endswith('.csv')]
        if s_files and d_files:
            print(f"Using default files: {s_files[0]}, {d_files[0]}")
            supply_path = s_files[0]
            demand_path = d_files[0]
        else:
            print("Error: Please provide --supply and --demand arguments.")
            sys.exit(1)
    else:
        supply_path = args.supply
        demand_path = args.demand
        
    df = load_and_process_data(supply_path, demand_path, args.pv_capacity, args.wt_capacity)
    
    # 2. Calculate Net Load
    # Net Load = Demand - (PV + WT)
    # Positive = Deficit (Need Battery/Grid)
    # Negative = Surplus (Charge Battery/Export)
    df['total_re_generation'] = df['PV_potential_kWh'] + df['WT_potential_kWh']
    df['net_load_kw'] = df['total_energy_kWh'] - df['total_re_generation']
    
    # Load Dispatch Signal if provided
    col_dispatch = None
    if args.dispatch_file:
        print(f"Loading dispatch signal from {args.dispatch_file}...")
        try:
            dispatch_df = pd.read_csv(args.dispatch_file)
            # Assume alignment for now or merge on timestamp
            if 'timestamp' in dispatch_df.columns:
                 # Convert to datetime for merging
                 dispatch_df['timestamp'] = pd.to_datetime(dispatch_df['timestamp'])
                 df = pd.merge(df, dispatch_df[['timestamp', 'dispatch_signal']], on='timestamp', how='left')
                 col_dispatch = 'dispatch_signal'
            else:
                 print("Warning: Dispatch file missing 'timestamp'. Assuming row-by-row alignment.")
                 df['dispatch_signal'] = dispatch_df['dispatch_signal']
                 col_dispatch = 'dispatch_signal'
        except Exception as e:
            print(f"Error loading dispatch file: {e}")
            
    # 3. Initialize Battery Model
    print(f"--- Initializing Battery ---")
    print(f"Capacity: {args.battery_capacity} kWh")
    print(f"Max Power: {args.max_charge}/{args.max_discharge} kW (Chg/Dis)")
    
    battery = Battery(
        capacity_kwh=args.battery_capacity,
        max_charge_kw=args.max_charge,
        max_discharge_kw=args.max_discharge,
        efficiency_charge=args.eff_charge,
        efficiency_discharge=args.eff_discharge,
        soc_min=args.soc_min,
        soc_max=args.soc_max,
        initial_soc=args.initial_soc
    )
    
    # 4. Run Simulation
    print("--- Running Simulation ---")
    sim_results = simulate_battery_system(
        df, 
        battery, 
        col_net_load='net_load_kw', 
        dt_hours=1.0, # Assuming hourly data
        col_dispatch=col_dispatch
    )
    
    # Merge results back to main dataframe for visualization
    # sim_results has the same index as df if no rows dropped
    result_df = pd.concat([df.reset_index(drop=True), sim_results.reset_index(drop=True)], axis=1)
    
    # Handle duplicate timestamp columns if any
    result_df = result_df.loc[:, ~result_df.columns.duplicated()]
    
    # 5. Save Results
    output_manager.save_csv(result_df, "battery_simulation_results.csv", index=False)
    
    # 6. Generate Visualizations
    print("--- Generating Visualizations ---")
    plot_dir = output_manager.img_dir
    
    print("1. SoC Time Series...")
    plot_battery_soc(result_df, plot_dir)
    
    print("2. Battery Operations (Charge/Discharge)...")
    plot_battery_operations(result_df, plot_dir)
    
    print("3. Energy Balance (Stacked Area)...")
    plot_energy_balance_stacked(result_df, plot_dir)
    
    print("4. Battery Statistics...")
    plot_battery_stats(result_df, plot_dir)
    
    print("5. SoC Heatmap...")
    plot_soc_heatmap(result_df, plot_dir)
    
    print("--- Simulation Completed Successfully ---")

if __name__ == "__main__":
    main()
