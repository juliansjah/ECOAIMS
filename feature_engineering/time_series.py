
import pandas as pd
import numpy as np
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from pandas.tseries.holiday import USFederalHolidayCalendar

logger = logging.getLogger(__name__)

class FeatureEngineer:
    """
    Kelas Feature Engineering untuk time series forecasting.
    Menangani lag features, rolling statistics, dan transformasi variabel.
    """
    
    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}

    def generate_lag_features(self, df: pd.DataFrame, columns: List[str], lags: List[int]) -> pd.DataFrame:
        """
        Menambahkan fitur lag untuk forecasting (y(t-1), y(t-2), etc).
        """
        logger.info(f"Generating lag features for {columns} with lags {lags}")
        df_new = df.copy()
        
        for col in columns:
            if col not in df_new.columns:
                continue
                
            for lag in lags:
                col_name = f"{col}_lag_{lag}"
                df_new[col_name] = df_new[col].shift(lag)
                
        return df_new

    def generate_rolling_features(self, df: pd.DataFrame, columns: List[str], windows: List[int], stats: List[str] = ['mean', 'std']) -> pd.DataFrame:
        """
        Menambahkan fitur rolling statistics (Moving Average, Rolling Std Dev).
        """
        logger.info(f"Generating rolling features for {columns} with windows {windows}")
        df_new = df.copy()
        
        for col in columns:
            if col not in df_new.columns:
                continue
                
            for window in windows:
                for stat in stats:
                    col_name = f"{col}_rolling_{stat}_{window}"
                    if stat == 'mean':
                        df_new[col_name] = df_new[col].rolling(window=window).mean()
                    elif stat == 'std':
                        df_new[col_name] = df_new[col].rolling(window=window).std()
                    elif stat == 'min':
                        df_new[col_name] = df_new[col].rolling(window=window).min()
                    elif stat == 'max':
                        df_new[col_name] = df_new[col].rolling(window=window).max()
                        
        return df_new

    def generate_temporal_features(self, df: pd.DataFrame, timestamp_col: str = 'timestamp') -> pd.DataFrame:
        """
        Menambahkan fitur temporal dari timestamp (hour, dayofweek, month, is_weekend, is_holiday).
        """
        logger.info(f"Generating temporal features from {timestamp_col}")
        df_new = df.copy()
        
        if timestamp_col not in df_new.columns:
            logger.warning(f"Timestamp column {timestamp_col} not found")
            return df_new
            
        ts = df_new[timestamp_col].dt
        
        df_new['hour'] = ts.hour
        df_new['day_of_week'] = ts.dayofweek
        df_new['month'] = ts.month
        df_new['quarter'] = ts.quarter
        df_new['is_weekend'] = df_new['day_of_week'].isin([5, 6]).astype(int)
        
        # Simple cyclic encoding for hour/month (important for Neural Networks)
        df_new['hour_sin'] = np.sin(2 * np.pi * df_new['hour'] / 24)
        df_new['hour_cos'] = np.cos(2 * np.pi * df_new['hour'] / 24)
        df_new['month_sin'] = np.sin(2 * np.pi * df_new['month'] / 12)
        df_new['month_cos'] = np.cos(2 * np.pi * df_new['month'] / 12)
        
        return df_new

    def generate_synthetic_load_profile(self, monthly_load: pd.DataFrame, target_freq: str = 'h') -> pd.DataFrame:
        """
        Konversi data beban bulanan (PLN) menjadi profil beban per jam sintetis.
        Menggunakan pola beban harian tipikal (pagi rendah, siang naik, malam puncak).
        """
        logger.info(f"Generating synthetic load profile from monthly data to {target_freq}")
        
        # Asumsi monthly_load memiliki index datetime atau kolom 'timestamp' bulanan
        # Dan kolom 'load_kwh'
        
        synthetic_data = []
        
        # Pola Beban Harian Tipikal (Normalized 0-1)
        # 0-6 (malam/pagi): rendah
        # 7-17 (siang/sore): aktivitas kerja
        # 18-22 (malam): puncak penerangan
        daily_pattern = np.array([
            0.4, 0.35, 0.3, 0.3, 0.35, 0.45,  # 00-05
            0.6, 0.7, 0.8, 0.85, 0.9, 0.8,   # 06-11
            0.75, 0.8, 0.85, 0.9, 0.95, 0.9, # 12-17
            1.0, 0.95, 0.9, 0.8, 0.6, 0.5    # 18-23
        ])
        
        # Normalize pattern to sum to 1 (untuk distribusi harian)
        daily_pattern_norm = daily_pattern / daily_pattern.sum()
        
        for idx, row in monthly_load.iterrows():
            # Get month start and end
            month_start = row['timestamp'] if 'timestamp' in row else idx
            # Hitung jumlah hari dalam bulan ini
            days_in_month = pd.Period(month_start, freq='M').days_in_month
            
            # Total energi bulan ini
            total_energy = row['load_kwh'] if 'load_kwh' in row else row.iloc[0] # Asumsi kolom pertama jika nama tak diketahui
            
            # Energi rata-rata per hari
            daily_energy = total_energy / days_in_month
            
            # Generate hourly profile for each day in month
            for day in range(days_in_month):
                # Variasi random harian +/- 10%
                daily_variation = np.random.uniform(0.9, 1.1)
                adjusted_daily_energy = daily_energy * daily_variation
                
                hourly_load = adjusted_daily_energy * daily_pattern_norm
                
                # Create timestamps
                current_day = month_start + pd.Timedelta(days=day)
                hourly_timestamps = [current_day + pd.Timedelta(hours=h) for h in range(24)]
                
                for t, load in zip(hourly_timestamps, hourly_load):
                    synthetic_data.append({'timestamp': t, 'synthetic_load_kwh': load})
                    
        return pd.DataFrame(synthetic_data)

    def normalize_features(self, df: pd.DataFrame, method: str = 'minmax', columns: List[str] = None) -> pd.DataFrame:
        """
        Scaling fitur numerik (MinMax atau StandardScaler).
        """
        logger.info(f"Normalizing features using {method}")
        df_scaled = df.copy()
        
        cols_to_scale = columns if columns else df.select_dtypes(include=[np.number]).columns
        
        if method == 'minmax':
            for col in cols_to_scale:
                min_val = df[col].min()
                max_val = df[col].max()
                if max_val - min_val != 0:
                    df_scaled[col] = (df[col] - min_val) / (max_val - min_val)
                else:
                    df_scaled[col] = 0.0
                    
        elif method == 'zscore':
            for col in cols_to_scale:
                mean_val = df[col].mean()
                std_val = df[col].std()
                if std_val != 0:
                    df_scaled[col] = (df[col] - mean_val) / std_val
                else:
                    df_scaled[col] = 0.0
                    
        return df_scaled

    def create_pv_features(self, df: pd.DataFrame, ghi_col: str = 'GHI', temp_col: Optional[str] = None) -> pd.DataFrame:
        """
        Fitur PV siap pakai:
        - Lag untuk GHI (1 jam, 24 jam)
        - Rolling mean GHI (24 jam)
        - Peak irradiance harian (max GHI per hari)
        - Temperatur modul (opsional, propagate/rename)
        """
        logger.info("Creating PV features")
        out = df.copy()
        if ghi_col in out.columns:
            out[f'{ghi_col}_lag_1'] = out[ghi_col].shift(1)
            out[f'{ghi_col}_lag_24'] = out[ghi_col].shift(24)
            out[f'{ghi_col}_roll_mean_24'] = out[ghi_col].rolling(window=24).mean()
            if 'timestamp' in out.columns:
                daily_peak = out.set_index('timestamp')[ghi_col].resample('D').max().rename('daily_peak_ghi')
                out = out.set_index('timestamp')
                out = out.join(daily_peak)
                out = out.reset_index()
            else:
                out['daily_peak_ghi'] = np.nan
        if temp_col and temp_col in out.columns:
            out['module_temperature'] = out[temp_col]
        return out

    def create_wt_features(self, df: pd.DataFrame, wind_col: str = 'wind_speed') -> pd.DataFrame:
        """
        Fitur WT siap pakai:
        - Lag wind speed (1 jam, 24 jam)
        - Cubic wind term (v^3)
        - Rolling std wind (24 jam)
        """
        logger.info("Creating WT features")
        out = df.copy()
        if wind_col in out.columns:
            out[f'{wind_col}_lag_1'] = out[wind_col].shift(1)
            out[f'{wind_col}_lag_24'] = out[wind_col].shift(24)
            out[f'{wind_col}_cubic'] = (out[wind_col] ** 3)
            out[f'{wind_col}_roll_std_24'] = out[wind_col].rolling(window=24).std()
        return out

    def create_demand_features(self, df: pd.DataFrame, load_col: str = 'total_energy_kWh', holiday_dates: Optional[List[str]] = None) -> pd.DataFrame:
        """
        Fitur Demand siap pakai:
        - Lag load (1 jam, 24 jam)
        - Rolling mean (24 jam)
        - Day-of-week
        - Holiday indicator (berbasis daftar tanggal 'YYYY-MM-DD' yang diberikan)
        """
        logger.info("Creating Demand features")
        out = df.copy()
        if load_col in out.columns:
            out[f'{load_col}_lag_1'] = out[load_col].shift(1)
            out[f'{load_col}_lag_24'] = out[load_col].shift(24)
            out[f'{load_col}_roll_mean_24'] = out[load_col].rolling(window=24).mean()
        if 'timestamp' in out.columns:
            ts = out['timestamp'].dt
            out['day_of_week'] = ts.dayofweek
            out['is_weekend'] = out['day_of_week'].isin([5, 6]).astype(int)
            if holiday_dates:
                holidays_set = set(holiday_dates)
                out['is_holiday'] = out['timestamp'].dt.strftime('%Y-%m-%d').isin(holidays_set).astype(int)
            else:
                out['is_holiday'] = 0
        return out

    def aggregate_data(self, df: pd.DataFrame, freq: str = 'D', agg_funcs: Optional[Dict[str, str]] = None) -> pd.DataFrame:
        """
        Agregasi fleksibel: per jam → harian → bulanan.
        freq: 'H'|'D'|'M'
        """
        logger.info(f"Aggregating data to frequency: {freq}")
        if 'timestamp' not in df.columns:
            return df
        out = df.copy().set_index('timestamp')
        if agg_funcs is None:
            numeric_cols = out.select_dtypes(include=[np.number]).columns.tolist()
            agg_funcs = {c: 'mean' for c in numeric_cols}
        res = out.resample(freq).agg(agg_funcs).reset_index()
        return res
