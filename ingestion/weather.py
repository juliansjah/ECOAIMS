
import pandas as pd
import numpy as np
from typing import Any, Dict, List, Optional, Union

def convert_timestamp(df: pd.DataFrame, config: Dict[str, Any]) -> pd.DataFrame:
    """
    Convert timestamp column to datetime with timezone handling.
    
    config:
        column: name of the timestamp column (default 'timestamp')
        format: format string or 'auto' (default 'auto')
        timezone_from: 'UTC', 'Asia/Jakarta', etc. (default 'UTC')
        timezone_to: target timezone (default 'Asia/Jakarta')
    """
    col = config.get("column", "timestamp")
    fmt = config.get("format", None)
    tz_from = config.get("timezone_from", "UTC")
    tz_to = config.get("timezone_to", "Asia/Jakarta")
    
    if col not in df.columns:
        return df
        
    out = df.copy()
    
    # Convert to datetime
    if fmt:
        out[col] = pd.to_datetime(out[col], format=fmt, errors='coerce')
    else:
        out[col] = pd.to_datetime(out[col], errors='coerce')
        
    # Handle timezone
    if out[col].dt.tz is None:
        out[col] = out[col].dt.tz_localize(tz_from)
    else:
        out[col] = out[col].dt.tz_convert(tz_from)
        
    if tz_to and tz_to != tz_from:
        out[col] = out[col].dt.tz_convert(tz_to)
        
    # Extract date components for easier grouping
    out['year'] = out[col].dt.year
    out['month'] = out[col].dt.month
    out['day'] = out[col].dt.day
    out['hour'] = out[col].dt.hour
    
    return out

def interpolate_weather_data(df: pd.DataFrame, config: Dict[str, Any]) -> pd.DataFrame:
    """
    Interpolate missing weather data.
    
    config:
        method: 'linear', 'time', 'index', 'pad' (default 'linear')
        limit: max number of consecutive NaNs to fill
        columns: list of columns to interpolate
    """
    method = config.get("method", "linear")
    limit = config.get("limit", None)
    cols = config.get("columns", df.select_dtypes(include=[np.number]).columns.tolist())
    
    out = df.copy()
    
    # Sort by time if possible
    if 'timestamp' in out.columns:
        out = out.sort_values('timestamp')
        
    out[cols] = out[cols].interpolate(method=method, limit=limit)
    
    return out

def aggregate_weather_data(df: pd.DataFrame, config: Dict[str, Any]) -> pd.DataFrame:
    """
    Aggregate weather data by day or month.
    
    config:
        freq: 'D' (daily), 'M' (monthly), 'H' (hourly)
        agg_funcs: dict mapping column names to aggregation functions (mean, sum, max, min)
    """
    freq = config.get("freq", "D")
    agg_funcs = config.get("agg_funcs", {})
    
    if 'timestamp' not in df.columns:
        return df
        
    out = df.copy()
    out = out.set_index('timestamp')
    
    # Default aggregation is mean for numeric columns if not specified
    if not agg_funcs:
        numeric_cols = out.select_dtypes(include=[np.number]).columns.tolist()
        agg_funcs = {c: 'mean' for c in numeric_cols}
        
    resampled = out.resample(freq).agg(agg_funcs)
    
    return resampled.reset_index()

def add_statistical_features(df: pd.DataFrame, config: Dict[str, Any]) -> pd.DataFrame:
    """
    Add rolling statistics or other derived features.
    
    config:
        window: rolling window size (e.g., 24 for 24 hours)
        columns: list of columns to compute stats for
        stats: list of stats to compute ('mean', 'std', 'min', 'max')
    """
    window = config.get("window", 24)
    cols = config.get("columns", [])
    stats = config.get("stats", ['mean', 'std'])
    
    out = df.copy()
    
    for col in cols:
        if col not in out.columns:
            continue
            
        rolling = out[col].rolling(window=window)
        
        if 'mean' in stats:
            out[f'{col}_roll_mean_{window}'] = rolling.mean()
        if 'std' in stats:
            out[f'{col}_roll_std_{window}'] = rolling.std()
        if 'min' in stats:
            out[f'{col}_roll_min_{window}'] = rolling.min()
        if 'max' in stats:
            out[f'{col}_roll_max_{window}'] = rolling.max()
            
    return out

def estimate_pv_wt_potential(
    df: pd.DataFrame,
    config: Dict[str, Any] | None = None,
    *,
    pv_area_m2: float = 10.0,
    pv_efficiency: float = 0.20,
    wind_rotor_m2: float = 50.0,
    wind_cp: float = 0.35,
) -> pd.DataFrame:
    """
    Estimate Solar (PV) and Wind (WT) potential energy.
    Ideally run on hourly data before aggregation.
    
    Args:
        df: Hourly weather dataframe.
        config: Dictionary with parameters.
            pv_params:
                ghi_col: Column name for Global Horizontal Irradiance (kW/m2). Default 'GHI'.
                panel_area: Total panel area in m2. Default 10.
                efficiency: Panel efficiency (0-1). Default 0.20 (20%).
                pr: Performance Ratio (0-1). Default 0.75.
            wt_params:
                wind_speed_col: Column name for wind speed (m/s). Default 'wind_speed'.
                rotor_area: Swept area of rotor in m2. Default 50.
                cp: Power Coefficient (efficiency, max ~0.59). Default 0.35.
                air_density: Air density in kg/m3. Default 1.225.
                cut_in: Cut-in wind speed (m/s). Default 3.0.
                cut_out: Cut-out wind speed (m/s). Default 25.0.
                rated_speed: Rated wind speed (m/s). Default 12.0.
    
    Returns:
        DataFrame with new columns: 'PV_potential_kWh', 'WT_potential_kWh'
    """
    if config is None:
        config = {
            "pv_params": {"panel_area": pv_area_m2, "efficiency": pv_efficiency},
            "wt_params": {"rotor_area": wind_rotor_m2, "cp": wind_cp},
        }

    out = df.copy()
    
    # --- PV Potential Calculation ---
    pv_cfg = config.get("pv_params", {})
    ghi_col = pv_cfg.get("ghi_col", "GHI")
    area_pv = pv_cfg.get("panel_area", 10.0)
    eff_pv = pv_cfg.get("efficiency", 0.20)
    pr_pv = pv_cfg.get("pr", 0.75)
    
    if ghi_col in out.columns:
        # P (kW) = Irradiance (kW/m2) * Area * Efficiency * PR
        # Assuming GHI is in W/m2 usually, need to check unit. 
        # Standard NASA POWER data often provides kWh/m2/day or similar.
        # If hourly data, it might be W/m2. Let's assume input is adjusted or is W/m2 -> need /1000 for kW.
        # User prompt says "GHI". Let's assume config handles unit conversion or input is consistent.
        # Let's assume input GHI is in kW/m^2 for simplicity or W/m^2. 
        # Most datasets give W/m^2. Let's default to dividing by 1000 if values are large (>2).
        
        # Heuristic check for unit: if mean > 2, likely W/m2. If < 2, likely kW/m2.
        # For safety, we'll calculate based on raw and let user ensure unit, 
        # OR we add a 'unit_factor' parameter. Default 0.001 (W -> kW).
        unit_factor = pv_cfg.get("unit_factor", 0.001) 
        
        # Energy (kWh) per hour = Power (kW) * 1 hour
        out['PV_potential_kWh'] = out[ghi_col] * unit_factor * area_pv * eff_pv * pr_pv
        
        # Ensure non-negative
        out['PV_potential_kWh'] = out['PV_potential_kWh'].clip(lower=0)
    else:
        # Create dummy if missing, or warn? 
        # For modularity, better to just not create it or create 0.
        pass

    # --- WT Potential Calculation ---
    wt_cfg = config.get("wt_params", {})
    ws_col = wt_cfg.get("wind_speed_col", "wind_speed")
    area_wt = wt_cfg.get("rotor_area", 50.0)
    cp_wt = wt_cfg.get("cp", 0.35)
    rho = wt_cfg.get("air_density", 1.225)
    
    cut_in = wt_cfg.get("cut_in", 3.0)
    cut_out = wt_cfg.get("cut_out", 25.0)
    rated = wt_cfg.get("rated_speed", 12.0)
    
    if ws_col in out.columns:
        # P (Watts) = 0.5 * rho * Area * Cp * v^3
        # P (kW) = P (Watts) / 1000
        
        v = out[ws_col]
        
        # Basic cubic curve
        p_watts = 0.5 * rho * area_wt * cp_wt * (v ** 3)
        p_kw = p_watts / 1000.0
        
        # Apply operational limits (Cut-in, Cut-out, Rated)
        # 1. Below cut-in: 0
        p_kw = np.where(v < cut_in, 0, p_kw)
        # 2. Above cut-out: 0
        p_kw = np.where(v > cut_out, 0, p_kw)
        # 3. Above rated: constant rated power? Or continue cubic? 
        # Usually pitch control limits to rated power.
        # Calculate rated power
        rated_watts = 0.5 * rho * area_wt * cp_wt * (rated ** 3)
        rated_kw = rated_watts / 1000.0
        p_kw = np.where((v >= rated) & (v <= cut_out), rated_kw, p_kw)
        
        out['WT_potential_kWh'] = p_kw # * 1 hour
    
    return out
