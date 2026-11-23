
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
import os
from scipy import stats
from typing import List, Optional
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from utils.output_manager import OutputManager

# Try importing windrose, but don't fail if missing
try:
    from windrose import WindroseAxes
    HAS_WINDROSE = True
except ImportError:
    HAS_WINDROSE = False

def setup_plot_style(config: Optional[dict] = None):
    """Set up academic-quality plot style with optional config."""
    sns.set_theme(style="whitegrid", context="paper", font_scale=1.2)
    
    # Default settings
    params = {
        'figure.dpi': 300,
        'savefig.dpi': 300,
        'axes.titlesize': 14,
        'axes.labelsize': 12,
        'xtick.labelsize': 10,
        'ytick.labelsize': 10,
        'legend.fontsize': 10,
        'lines.linewidth': 1.5
    }
    
    # Override with config if provided
    if config:
        for key, value in config.items():
            if key in plt.rcParams:
                params[key] = value
                
    plt.rcParams.update(params)

def check_columns(df: pd.DataFrame, required: List[str]) -> bool:
    """Check if required columns exist in DataFrame."""
    missing = [col for col in required if col not in df.columns]
    if missing:
        print(f"Error: Missing required columns: {missing}")
        return False
    return True

def plot_re_timeseries(df: pd.DataFrame, output_manager: OutputManager):
    """
    Generate Time Series plots for PV, WT, and Total Renewable Potential.
    """
    required = ['timestamp', 'PV_potential_kWh', 'WT_potential_kWh']
    if not check_columns(df, required):
        return

    # Ensure timestamp is datetime
    if not pd.api.types.is_datetime64_any_dtype(df['timestamp']):
        df['timestamp'] = pd.to_datetime(df['timestamp'])

    # Calculate Total if not exists (though usually passed in, we can recompute for plot safety)
    if 'total_renewable_kWh' not in df.columns:
        df['total_renewable_kWh'] = df['PV_potential_kWh'] + df['WT_potential_kWh']

    # 1. PV Potential vs Timestamp
    plt.figure(figsize=(12, 6))
    sns.lineplot(data=df, x='timestamp', y='PV_potential_kWh', color='orange', label='PV Potential')
    plt.title('PV Potential Energy over Time')
    plt.xlabel('Timestamp')
    plt.ylabel('Energy (kWh)')
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    output_manager.save_plot('pv_timeseries.png')

    # 2. WT Potential vs Timestamp
    plt.figure(figsize=(12, 6))
    sns.lineplot(data=df, x='timestamp', y='WT_potential_kWh', color='skyblue', label='WT Potential')
    plt.title('Wind Turbine Potential Energy over Time')
    plt.xlabel('Timestamp')
    plt.ylabel('Energy (kWh)')
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    output_manager.save_plot('wt_timeseries.png')

    # 3. Total Renewable Potential vs Timestamp
    plt.figure(figsize=(12, 6))
    sns.lineplot(data=df, x='timestamp', y='total_renewable_kWh', color='green', label='Total Renewable (PV+WT)')
    plt.title('Total Renewable Potential Energy over Time')
    plt.xlabel('Timestamp')
    plt.ylabel('Energy (kWh)')
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    output_manager.save_plot('total_re_timeseries.png')

def plot_re_distributions(df: pd.DataFrame, output_manager: OutputManager):
    """
    Generate histograms and boxplots for PV and WT distributions.
    """
    required = ['PV_potential_kWh', 'WT_potential_kWh']
    if not check_columns(df, required):
        return

    # 1. Histograms
    plt.figure(figsize=(10, 6))
    sns.histplot(df['PV_potential_kWh'], color='orange', kde=True, label='PV', alpha=0.6, bins=30)
    sns.histplot(df['WT_potential_kWh'], color='skyblue', kde=True, label='WT', alpha=0.6, bins=30)
    plt.title('Distribution of PV and WT Potential Energy')
    plt.xlabel('Energy (kWh)')
    plt.ylabel('Frequency')
    plt.legend()
    plt.tight_layout()
    output_manager.save_plot('pv_wt_histogram.png')

    # 2. Comparative Boxplots
    plt.figure(figsize=(8, 6))
    melted = df[['PV_potential_kWh', 'WT_potential_kWh']].melt(var_name='Source', value_name='Energy (kWh)')
    sns.boxplot(x='Source', y='Energy (kWh)', hue='Source', data=melted, palette=['orange', 'skyblue'], legend=False)
    plt.title('Boxplot Comparison: PV vs WT Potential')
    plt.grid(True, axis='y', alpha=0.3)
    plt.tight_layout()
    output_manager.save_plot('pv_wt_boxplot.png')

def plot_re_validation(df: pd.DataFrame, output_manager: OutputManager):
    """
    Generate validation scatter plots (PV vs GHI, WT vs Wind Speed) and comparison with total energy.
    """
    # Check basics
    required = ['GHI', 'wind_speed', 'PV_potential_kWh', 'WT_potential_kWh']
    if not check_columns(df, required):
        return

    # 1. PV vs GHI Scatter
    plt.figure(figsize=(8, 6))
    sns.scatterplot(data=df, x='GHI', y='PV_potential_kWh', alpha=0.5, color='orange')
    # Add trendline
    if len(df) > 1:
        sns.regplot(data=df, x='GHI', y='PV_potential_kWh', scatter=False, color='red', line_kws={'linestyle':'--'})
        corr = df['GHI'].corr(df['PV_potential_kWh'])
        plt.text(0.05, 0.95, f'Corr: {corr:.2f}', transform=plt.gca().transAxes, fontsize=12,
                 verticalalignment='top', bbox=dict(boxstyle='round', facecolor='white', alpha=0.5))
    plt.title('Validation: PV Potential vs GHI')
    plt.xlabel('GHI (kW/m²)')
    plt.ylabel('PV Potential (kWh)')
    plt.tight_layout()
    output_manager.save_plot('validation_pv_ghi.png')

    # 2. WT vs Wind Speed Scatter
    plt.figure(figsize=(8, 6))
    sns.scatterplot(data=df, x='wind_speed', y='WT_potential_kWh', alpha=0.5, color='skyblue')
    if len(df) > 1:
        # Simple polynomial trend for wind (cubic) is hard with regplot linear, but we can just use lowess or linear for trend indication
        sns.regplot(data=df, x='wind_speed', y='WT_potential_kWh', scatter=False, lowess=True, color='blue', line_kws={'linestyle':'--'})
        corr = df['wind_speed'].corr(df['WT_potential_kWh'])
        plt.text(0.05, 0.95, f'Corr: {corr:.2f}', transform=plt.gca().transAxes, fontsize=12,
                 verticalalignment='top', bbox=dict(boxstyle='round', facecolor='white', alpha=0.5))
    plt.title('Validation: WT Potential vs Wind Speed')
    plt.xlabel('Wind Speed (m/s)')
    plt.ylabel('WT Potential (kWh)')
    plt.tight_layout()
    output_manager.save_plot('validation_wt_wind.png')

    # 3. Optional: PV+WT vs Total Energy (Self-consumption / Coverage)
    if 'total_energy_kWh' in df.columns:
        df['total_renewable'] = df['PV_potential_kWh'] + df['WT_potential_kWh']
        plt.figure(figsize=(12, 6))
        # Plot a subset if too large for line plot clarity, e.g., first 168 hours (1 week) or resampled
        plot_df = df.iloc[:168] if len(df) > 300 else df  # Show first week for clarity if long
        
        sns.lineplot(data=plot_df, x='timestamp', y='total_energy_kWh', label='Total Load', color='red', linestyle='--')
        sns.lineplot(data=plot_df, x='timestamp', y='total_renewable', label='RE Generation', color='green', alpha=0.7)
        plt.fill_between(plot_df['timestamp'], plot_df['total_renewable'], alpha=0.2, color='green')
        
        plt.title('Comparison: Renewable Generation vs Total Load (Sample Period)')
        plt.xlabel('Timestamp')
        plt.ylabel('Energy (kWh)')
        plt.legend()
        plt.tight_layout()
        output_manager.save_plot('comparison_re_vs_load.png')

def plot_re_contribution(df: pd.DataFrame, output_manager: OutputManager):
    """
    Generate stacked area/bar charts for PV vs WT contribution with demand overlay.
    Includes surplus/deficit analysis.
    """
    required = ['timestamp', 'PV_potential_kWh', 'WT_potential_kWh']
    if not check_columns(df, required):
        return
        
    # Ensure timestamp index
    temp_df = df.set_index('timestamp').copy()
    
    # Resample to monthly sum for clarity
    monthly = temp_df[['PV_potential_kWh', 'WT_potential_kWh']].resample('ME').sum()
    if monthly.empty:
        # Fallback to daily if data is short
        monthly = temp_df[['PV_potential_kWh', 'WT_potential_kWh']].resample('D').sum()
        period_label = "Daily"
    else:
        period_label = "Monthly"

    # 1. Stacked Bar Chart
    ax = monthly.plot(kind='bar', stacked=True, color=['orange', 'skyblue'], figsize=(12, 6))
    plt.title(f'{period_label} Contribution of PV and WT')
    plt.xlabel('Time Period')
    plt.ylabel('Total Energy (kWh)')
    plt.xticks(rotation=45)
    plt.tight_layout()
    output_manager.save_plot('contribution_stacked_bar.png')
    
    # 2. Stacked Area Chart with Demand Overlay (if available)
    if 'total_energy_kWh' in temp_df.columns:
        daily = temp_df[['PV_potential_kWh', 'WT_potential_kWh', 'total_energy_kWh']].resample('D').sum()
        
        plt.figure(figsize=(14, 7))
        plt.stackplot(daily.index, daily['PV_potential_kWh'], daily['WT_potential_kWh'], 
                      labels=['PV Generation', 'WT Generation'], colors=['orange', 'skyblue'], alpha=0.7)
        
        plt.plot(daily.index, daily['total_energy_kWh'], label='Total Demand', color='red', linestyle='--', linewidth=2)
        
        # Highlight deficit/surplus areas conceptually (hard to fill_between on top of stackplot easily, so we just show lines)
        
        plt.title('Cumulative Renewable Energy Generation vs Demand (Daily)')
        plt.xlabel('Date')
        plt.ylabel('Energy (kWh)')
        plt.legend(loc='upper left')
        plt.grid(True, alpha=0.3)
        plt.tight_layout()
        output_manager.save_plot('contribution_stacked_area_demand.png')

def plot_re_temporal_patterns(df: pd.DataFrame, output_manager: OutputManager):
    """
    Generate granular heatmaps (Hour vs Month/Day) for PV and WT.
    """
    required = ['timestamp', 'PV_potential_kWh', 'WT_potential_kWh']
    if not check_columns(df, required):
        return

    df['hour'] = df['timestamp'].dt.hour
    df['month'] = df['timestamp'].dt.month_name().str[:3]  # Jan, Feb...
    df['day_name'] = df['timestamp'].dt.day_name().str[:3] # Mon, Tue...
    
    # Pivot for Heatmap: Hour vs Month (Average Energy)
    # PV
    pv_pivot = df.pivot_table(index='hour', columns='month', values='PV_potential_kWh', aggfunc='mean')
    # Sort columns by month order
    month_order = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    existing_months = [m for m in month_order if m in pv_pivot.columns]
    pv_pivot = pv_pivot[existing_months]
    
    plt.figure(figsize=(10, 8))
    sns.heatmap(pv_pivot, cmap='YlOrRd', annot=False, cbar_kws={'label': 'Avg kWh'})
    plt.title('PV Potential Heatmap: Hour vs Month')
    plt.tight_layout()
    output_manager.save_plot('heatmap_pv_hour_month.png')
    
    # WT
    wt_pivot = df.pivot_table(index='hour', columns='month', values='WT_potential_kWh', aggfunc='mean')
    wt_pivot = wt_pivot[existing_months]
    
    plt.figure(figsize=(10, 8))
    sns.heatmap(wt_pivot, cmap='Blues', annot=False, cbar_kws={'label': 'Avg kWh'})
    plt.title('WT Potential Heatmap: Hour vs Month')
    plt.tight_layout()
    output_manager.save_plot('heatmap_wt_hour_month.png')

def plot_weibull_distribution(df: pd.DataFrame, output_manager: OutputManager):
    """
    Analyze Wind Speed distribution and fit Weibull parameters.
    """
    if 'wind_speed' not in df.columns:
        print("Error: 'wind_speed' column missing for Weibull analysis")
        return

    data = df['wind_speed'].dropna()
    if len(data) == 0:
        return

    # Fit Weibull function
    # scipy.stats.weibull_min.fit returns (shape, loc, scale)
    # In wind energy: k = shape, c = scale (loc usually fixed at 0)
    params = stats.weibull_min.fit(data, floc=0)
    shape, loc, scale = params
    
    plt.figure(figsize=(10, 6))
    
    # Histogram of actual data
    sns.histplot(data, stat="density", bins=30, label="Observed Wind Speed", color='skyblue', alpha=0.6)
    
    # Plot PDF
    x = np.linspace(0, data.max() + 5, 100)
    pdf = stats.weibull_min.pdf(x, *params)
    plt.plot(x, pdf, 'r-', linewidth=2, label=f'Weibull Fit (k={shape:.2f}, c={scale:.2f})')
    
    plt.title('Wind Speed Distribution & Weibull Fit')
    plt.xlabel('Wind Speed (m/s)')
    plt.ylabel('Probability Density')
    plt.legend()
    plt.grid(True, alpha=0.3)
    
    # Goodness of fit (KS Test)
    d_stat, p_val = stats.kstest(data, 'weibull_min', args=params)
    plt.text(0.95, 0.85, f'KS Test:\nD={d_stat:.3f}\np={p_val:.3e}', 
             transform=plt.gca().transAxes, ha='right', 
             bbox=dict(boxstyle='round', facecolor='white', alpha=0.5))
             
    plt.tight_layout()
    output_manager.save_plot('weibull_distribution.png')

def plot_wind_rose(df: pd.DataFrame, output_manager: OutputManager):
    """
    Generate Wind Rose plot if direction data exists.
    """
    if 'wind_speed' not in df.columns:
        return
        
    # Check for direction column (could be 'wind_direction', 'wd', 'dir')
    dir_col = None
    for col in ['wind_direction', 'wd', 'dir', 'Wind_Direction']:
        if col in df.columns:
            dir_col = col
            break
            
    if not dir_col:
        print("Warning: No wind direction column found. Skipping Wind Rose.")
        return

    ws = df['wind_speed'].values
    wd = df[dir_col].values
    
    # Filter out NaNs
    mask = ~np.isnan(ws) & ~np.isnan(wd)
    ws = ws[mask]
    wd = wd[mask]

    if HAS_WINDROSE:
        ax = WindroseAxes.from_ax()
        ax.bar(wd, ws, normed=True, opening=0.8, edgecolor='white')
        ax.set_title("Wind Rose (Speed vs Direction)")
        ax.set_legend()
        output_manager.save_plot('wind_rose.png')
    else:
        # Simple polar scatter fallback
        plt.figure(figsize=(8, 8))
        ax = plt.subplot(111, polar=True)
        # Convert degrees to radians
        wd_rad = np.deg2rad(wd)
        sc = ax.scatter(wd_rad, ws, c=ws, cmap='viridis', alpha=0.75)
        ax.set_theta_zero_location('N')
        ax.set_theta_direction(-1)
        plt.colorbar(sc, label='Wind Speed (m/s)')
        plt.title("Wind Rose Scatter (Direction vs Speed)")
        plt.tight_layout()
        output_manager.save_plot('wind_rose_scatter.png')

def plot_pv_temperature_analysis(df: pd.DataFrame, output_manager: OutputManager):
    """
    Analyze PV performance vs Module Temperature.
    """
    # Check for Temp column
    temp_col = None
    for col in ['Temp', 'temperature', 'temp', 'T_module']:
        if col in df.columns:
            temp_col = col
            break
            
    if not temp_col or 'PV_potential_kWh' not in df.columns:
        print("Warning: Missing Temperature or PV Potential column. Skipping Temp Analysis.")
        return
        
    # Scatter with regression
    plt.figure(figsize=(10, 6))
    
    # Filter daylight hours only to avoid 0 PV noise at night
    daylight_mask = df['PV_potential_kWh'] > 0.01
    plot_data = df[daylight_mask]
    
    if len(plot_data) < 10:
        return

    x = plot_data[temp_col]
    y = plot_data['PV_potential_kWh']
    
    # Calculate regression stats
    slope, intercept, r_value, p_value, std_err = stats.linregress(x, y)
    
    sns.scatterplot(data=plot_data, x=temp_col, y='PV_potential_kWh', alpha=0.5, hue='GHI' if 'GHI' in df.columns else None)
    
    # Plot regression line
    plt.plot(x, slope*x + intercept, color='red', linestyle='--', label=f'Trend (R²={r_value**2:.2f})')
    
    plt.title(f'PV Potential vs Module Temperature')
    plt.xlabel(f'Temperature ({temp_col}) [°C]')
    plt.ylabel('PV Potential (kWh)')
    plt.legend()
    plt.grid(True, alpha=0.3)
    
    # Annotation
    stats_text = f"Slope: {slope:.4f}\nR²: {r_value**2:.3f}\nP-val: {p_value:.3e}"
    plt.text(0.05, 0.95, stats_text, transform=plt.gca().transAxes, va='top', 
             bbox=dict(boxstyle='round', facecolor='white', alpha=0.8))
             
    plt.tight_layout()
    output_manager.save_plot('pv_temp_analysis.png')

def plot_correlation_analysis(df: pd.DataFrame, output_manager: OutputManager):
    """
    Multi-variate correlation matrix and clustering.
    """
    # Select numeric columns
    cols = ['GHI', 'wind_speed', 'PV_potential_kWh', 'WT_potential_kWh', 'total_energy_kWh']
    # Add optional ones
    for c in ['Temp', 'temp', 'wind_direction']:
        if c in df.columns:
            cols.append(c)
            
    # Filter existing
    cols = [c for c in cols if c in df.columns]
    
    corr_df = df[cols].corr(method='pearson')
    
    # 1. Heatmap
    plt.figure(figsize=(10, 8))
    sns.heatmap(corr_df, annot=True, cmap='coolwarm', fmt=".2f", vmin=-1, vmax=1)
    plt.title('Multi-Variate Correlation Matrix')
    plt.tight_layout()
    output_manager.save_plot('correlation_matrix.png')
    
    # 2. Clustermap (Hierarchical Clustering)
    try:
        g = sns.clustermap(corr_df, cmap='coolwarm', annot=True, fmt=".2f", vmin=-1, vmax=1, figsize=(10, 10))
        g.fig.suptitle('Hierarchical Clustering of Variables', y=1.02)
        output_manager.save_plot('correlation_clustering.png')
    except Exception as e:
        print(f"Warning: Could not create clustermap: {e}")

def plot_grid_interaction(df: pd.DataFrame, output_manager: OutputManager):
    """
    Advanced Grid Interaction Analysis:
    - Cumulative Generation vs Demand
    - Penetration Percentage
    - Surplus/Deficit Identification
    - Capacity Factor Analysis
    """
    required = ['timestamp', 'PV_potential_kWh', 'WT_potential_kWh', 'total_energy_kWh']
    if not check_columns(df, required):
        return

    # Ensure timestamp index
    temp_df = df.set_index('timestamp').copy()
    temp_df['RE_generation'] = temp_df['PV_potential_kWh'] + temp_df['WT_potential_kWh']
    
    # 1. Penetration Percentage (RE / Demand)
    # Avoid division by zero
    temp_df['penetration_pct'] = (temp_df['RE_generation'] / temp_df['total_energy_kWh'].replace(0, np.nan)) * 100
    
    # 2. Surplus/Deficit
    temp_df['net_load'] = temp_df['total_energy_kWh'] - temp_df['RE_generation']
    temp_df['status'] = temp_df['net_load'].apply(lambda x: 'Deficit' if x > 0 else 'Surplus')
    
    # Plot 1: Duration Curve (Load vs Net Load)
    plt.figure(figsize=(10, 6))
    sorted_load = np.sort(temp_df['total_energy_kWh'].values)[::-1]
    sorted_net_load = np.sort(temp_df['net_load'].values)[::-1]
    x = np.arange(len(sorted_load))
    
    plt.plot(x, sorted_load, label='Original Load Duration', color='black', linewidth=2)
    plt.plot(x, sorted_net_load, label='Net Load Duration (Load - RE)', color='green', linewidth=2)
    plt.fill_between(x, sorted_load, sorted_net_load, alpha=0.1, color='green', label='RE Contribution')
    
    plt.title('Load Duration Curve with RE Impact')
    plt.xlabel('Hours')
    plt.ylabel('Power (kW) / Energy (kWh)')
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    output_manager.save_plot('grid_duration_curve.png')
    
    # Plot 2: Surplus/Deficit Time Series (Daily Aggregation for clarity)
    daily = temp_df[['RE_generation', 'total_energy_kWh']].resample('D').sum()
    daily['net'] = daily['total_energy_kWh'] - daily['RE_generation']
    
    plt.figure(figsize=(12, 6))
    plt.fill_between(daily.index, daily['net'], 0, where=(daily['net'] > 0), 
                     color='red', alpha=0.5, label='Deficit (Grid Import Needed)')
    plt.fill_between(daily.index, daily['net'], 0, where=(daily['net'] <= 0), 
                     color='green', alpha=0.5, label='Surplus (Grid Export/Curtailment)')
    
    plt.plot(daily.index, daily['net'], color='gray', linewidth=0.5, alpha=0.5)
    plt.axhline(0, color='black', linestyle='--', linewidth=1)
    
    plt.title('Daily Net Energy Balance (Surplus vs Deficit)')
    plt.xlabel('Date')
    plt.ylabel('Net Energy (kWh) [Load - RE]')
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    output_manager.save_plot('grid_surplus_deficit.png')

    # Plot 3: Penetration Heatmap (Hour vs Month) if long enough
    if len(temp_df) > 24 * 30:
        temp_df['hour'] = temp_df.index.hour
        temp_df['month'] = temp_df.index.month_name().str[:3]
        
        pivot_pen = temp_df.pivot_table(index='hour', columns='month', values='penetration_pct', aggfunc='mean')
        month_order = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
        existing_months = [m for m in month_order if m in pivot_pen.columns]
        pivot_pen = pivot_pen[existing_months]
        
        plt.figure(figsize=(10, 8))
        sns.heatmap(pivot_pen, cmap='RdYlGn', annot=False, cbar_kws={'label': 'RE Penetration %'})
        plt.title('Average RE Penetration % (Hour vs Month)')
        plt.tight_layout()
        output_manager.save_plot('grid_penetration_heatmap.png')

def plot_pv_efficiency_analysis(df: pd.DataFrame, output_manager: OutputManager, pv_capacity_kw: float = 1.0):
    """
    Scatter plot of PV Module Temp vs Efficiency (Performance Ratio).
    Efficiency = (PV_Output / Capacity) / (GHI / 1 kW/m^2)
    """
    required = ['GHI', 'PV_potential_kWh']
    # Check for temp col
    temp_col = None
    for col in ['Temp', 'temperature', 'temp', 'T_module']:
        if col in df.columns:
            temp_col = col
            break
            
    if not check_columns(df, required) or not temp_col:
        print("Missing columns for PV Efficiency Analysis.")
        return

    # Filter valid data (GHI > 50 W/m^2 to avoid low-light noise)
    mask = (df['GHI'] > 0.05) & (df['PV_potential_kWh'] > 0)
    plot_df = df[mask].copy()
    
    if len(plot_df) < 10:
        return

    # Calculate Performance Ratio (PR) or Efficiency Proxy
    # PR = (Energy / Capacity) / (Irradiance / Ref_Irradiance)
    # Ref_Irradiance = 1 kW/m^2
    plot_df['PR'] = (plot_df['PV_potential_kWh'] / pv_capacity_kw) / plot_df['GHI'] * 100
    
    # Clip PR to reasonable range (0-120%) to remove outliers
    plot_df = plot_df[(plot_df['PR'] > 0) & (plot_df['PR'] < 120)]
    
    # Add season/month for color
    plot_df['Month'] = plot_df['timestamp'].dt.month_name().str[:3]
    
    # Calculate Trend
    slope, intercept, r_value, p_value, std_err = stats.linregress(plot_df[temp_col], plot_df['PR'])
    
    plt.figure(figsize=(10, 6))
    sns.scatterplot(data=plot_df, x=temp_col, y='PR', hue='Month', alpha=0.6, palette='viridis')
    
    # Trend line
    x_vals = np.array([plot_df[temp_col].min(), plot_df[temp_col].max()])
    y_vals = slope * x_vals + intercept
    plt.plot(x_vals, y_vals, 'r--', linewidth=2, label=f'Trend (Slope={slope:.3f}%/°C)')
    
    plt.title(f'PV Efficiency (PR) vs Module Temperature\nTemp Coeff: {slope:.3f} %/°C')
    plt.xlabel(f'Module Temperature ({temp_col}) [°C]')
    plt.ylabel('Performance Ratio / Efficiency (%)')
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    output_manager.save_plot('pv_efficiency_temp.png')

def plot_stacked_area_sc_ssr(df: pd.DataFrame, output_manager: OutputManager):
    """
    Stacked Area Chart (PV, WT, Demand) with SCR and SSR metrics.
    """
    required = ['timestamp', 'PV_potential_kWh', 'WT_potential_kWh', 'total_energy_kWh']
    if not check_columns(df, required):
        return
        
    df = df.set_index('timestamp').sort_index()
    
    # Calculate metrics
    df['RE_gen'] = df['PV_potential_kWh'] + df['WT_potential_kWh']
    df['Self_Consumed'] = np.minimum(df['RE_gen'], df['total_energy_kWh'])
    
    total_gen = df['RE_gen'].sum()
    total_load = df['total_energy_kWh'].sum()
    total_consumed = df['Self_Consumed'].sum()
    
    scr = (total_consumed / total_gen * 100) if total_gen > 0 else 0
    ssr = (total_consumed / total_load * 100) if total_load > 0 else 0
    
    # Resample for plotting (Daily Average Power or Total Energy)
    # Stacked Area usually looks better with Daily totals
    daily = df[['PV_potential_kWh', 'WT_potential_kWh', 'total_energy_kWh']].resample('D').sum()
    
    plt.figure(figsize=(12, 6))
    plt.stackplot(daily.index, daily['PV_potential_kWh'], daily['WT_potential_kWh'],
                  labels=['PV Generation', 'WT Generation'], colors=['orange', 'skyblue'], alpha=0.8)
    
    plt.plot(daily.index, daily['total_energy_kWh'], color='red', linestyle='-', linewidth=2, label='Grid Demand')
    
    # Add Metrics to Title or Text Box
    stats_text = f"SCR: {scr:.1f}% (Self-Consumption)\nSSR: {ssr:.1f}% (Self-Sufficiency)"
    plt.text(0.02, 0.95, stats_text, transform=plt.gca().transAxes, 
             bbox=dict(boxstyle='round', facecolor='white', alpha=0.8), va='top')
             
    plt.title('Renewable Generation vs Demand (Stacked Area)')
    plt.xlabel('Date')
    plt.ylabel('Energy (kWh)')
    plt.legend(loc='upper right')
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    output_manager.save_plot('stacked_area_sc_ssr.png')

def plot_granular_heatmap_plotly(df: pd.DataFrame, output_manager: OutputManager):
    """
    Interactive Heatmap for Mismatch (Gen - Demand) using Plotly.
    """
    required = ['timestamp', 'PV_potential_kWh', 'WT_potential_kWh', 'total_energy_kWh']
    if not check_columns(df, required):
        return

    df['RE_gen'] = df['PV_potential_kWh'] + df['WT_potential_kWh']
    df['Mismatch'] = df['RE_gen'] - df['total_energy_kWh']
    
    # Prepare matrix for Heatmap (Day of Year vs Hour)
    # Or Date vs Hour
    df['Date'] = df['timestamp'].dt.date
    df['Hour'] = df['timestamp'].dt.hour
    
    pivot_mismatch = df.pivot_table(index='Hour', columns='Date', values='Mismatch', aggfunc='mean')
    
    # Plotly Heatmap
    fig = go.Figure(data=go.Heatmap(
        z=pivot_mismatch.values,
        x=pivot_mismatch.columns,
        y=pivot_mismatch.index,
        colorscale='RdBu', # Diverging: Red (Deficit) to Blue (Surplus)
        zmid=0,
        colorbar=dict(title='Mismatch (kWh)')
    ))
    
    fig.update_layout(
        title='Granular Heatmap: Renewable Generation vs Demand Mismatch',
        xaxis_title='Date',
        yaxis_title='Hour of Day',
        template='plotly_white'
    )
    
    output_manager.save_html(fig.to_html(), 'mismatch_heatmap.html')

def plot_seasonal_distribution(df: pd.DataFrame, output_dir: str = "output/images", pv_capacity_kw: float = 1.0, wt_capacity_kw: float = 1.0):
    """
    Seasonal Distribution Boxplots for Capacity Factor, Energy Yield, Peak Power.
    """
    os.makedirs(output_dir, exist_ok=True)
    required = ['timestamp', 'PV_potential_kWh', 'WT_potential_kWh']
    if not check_columns(df, required):
        return
        
    # Define Seasons
    def get_season(month):
        if month in [12, 1, 2]: return 'DJF'
        elif month in [3, 4, 5]: return 'MAM'
        elif month in [6, 7, 8]: return 'JJA'
        else: return 'SON'
        
    df['Season'] = df['timestamp'].dt.month.apply(get_season)
    
    # Metrics Calculation (Daily aggregation)
    daily = df.groupby([df['timestamp'].dt.date, 'Season']).agg({
        'PV_potential_kWh': 'sum',
        'WT_potential_kWh': 'sum'
    }).reset_index()
    
    # Capacity Factor (Daily Energy / (Capacity * 24))
    daily['PV_CF'] = daily['PV_potential_kWh'] / (pv_capacity_kw * 24) * 100
    daily['WT_CF'] = daily['WT_potential_kWh'] / (wt_capacity_kw * 24) * 100
    
    # Plot Boxplots
    fig, axes = plt.subplots(1, 2, figsize=(14, 6))
    
    sns.boxplot(data=daily, x='Season', y='PV_CF', hue='Season', legend=False, order=['DJF', 'MAM', 'JJA', 'SON'], ax=axes[0], palette='Oranges')
    axes[0].set_title('PV Capacity Factor Distribution by Season')
    axes[0].set_ylabel('Capacity Factor (%)')
    
    sns.boxplot(data=daily, x='Season', y='WT_CF', hue='Season', legend=False, order=['DJF', 'MAM', 'JJA', 'SON'], ax=axes[1], palette='Blues')
    axes[1].set_title('WT Capacity Factor Distribution by Season')
    axes[1].set_ylabel('Capacity Factor (%)')
    
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, 'seasonal_distribution_cf.png'))
    plt.close()


