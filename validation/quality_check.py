
import pandas as pd
import numpy as np
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
import seaborn as sns
import matplotlib.pyplot as plt
from utils.output_manager import OutputManager

logger = logging.getLogger(__name__)

class DataValidator:
    """
    Kelas validasi dan quality assurance data.
    Menangani missing value, outlier, dan deteksi anomali.
    """
    
    def __init__(self, thresholds: Dict[str, Any] = None):
        self.thresholds = thresholds or {}
        self.report = {}

    def generate_quality_report(self, df: pd.DataFrame, dataset_name: str = "dataset") -> Dict[str, Any]:
        """
        Membuat laporan kualitas data otomatis: % missing, distribusi, tipe data.
        """
        logger.info(f"Generating quality report for {dataset_name}")
        
        report = {
            "dataset": dataset_name,
            "timestamp": datetime.now().isoformat(),
            "row_count": len(df),
            "column_count": len(df.columns),
            "columns": {}
        }
        
        for col in df.columns:
            col_stats = {
                "dtype": str(df[col].dtype),
                "missing_count": int(df[col].isnull().sum()),
                "missing_pct": float(df[col].isnull().mean() * 100),
                "unique_count": int(df[col].nunique())
            }
            
            if pd.api.types.is_numeric_dtype(df[col]):
                desc = df[col].describe()
                col_stats.update({
                    "min": float(desc['min']),
                    "max": float(desc['max']),
                    "mean": float(desc['mean']),
                    "std": float(desc['std']),
                    "zeros_pct": float((df[col] == 0).mean() * 100)
                })
                
            report["columns"][col] = col_stats
            
        self.report[dataset_name] = report
        return report

    def handle_missing_values(self, df: pd.DataFrame, strategy: str = 'auto', columns: List[str] = None) -> pd.DataFrame:
        """
        Menangani missing value dengan berbagai strategi:
        - ffill/bfill: Time series continuity
        - interpolate: Linear/Polynomial
        - mean/median: Simple imputation
        """
        logger.info(f"Handling missing values using strategy: {strategy}")
        df_clean = df.copy()
        
        cols_to_process = columns if columns else df_clean.columns
        
        for col in cols_to_process:
            if df_clean[col].isnull().sum() == 0:
                continue
                
            if strategy == 'auto':
                # Auto strategy:
                # Numeric -> Interpolate Linear (bagus untuk time series cuaca/energi)
                # Categorical -> FFill (bagus untuk status/mode operasi)
                if pd.api.types.is_numeric_dtype(df_clean[col]):
                    df_clean[col] = df_clean[col].interpolate(method='linear', limit_direction='both')
                else:
                    df_clean[col] = df_clean[col].ffill().bfill()
                    
            elif strategy == 'ffill':
                df_clean[col] = df_clean[col].ffill()
            elif strategy == 'bfill':
                df_clean[col] = df_clean[col].bfill()
            elif strategy == 'mean':
                df_clean[col] = df_clean[col].fillna(df_clean[col].mean())
            elif strategy == 'zero':
                df_clean[col] = df_clean[col].fillna(0)
                
        return df_clean

    def detect_outliers(self, df: pd.DataFrame, method: str = 'iqr', columns: List[str] = None) -> pd.DataFrame:
        """
        Mendeteksi dan menandai outlier menggunakan beberapa metode:
        - 'iqr': Interquartile Range
        - 'zscore': Z-Score (>|3|)
        - 'mad': Median Absolute Deviation (robust)
        - 'combined': Union dari ketiga metode di atas
        Returns: DataFrame boolean mask (True = Outlier).
        """
        logger.info(f"Detecting outliers using method: {method}")
        mask = pd.DataFrame(False, index=df.index, columns=df.columns)
        
        cols_to_process = columns if columns else df.select_dtypes(include=[np.number]).columns
        
        for col in cols_to_process:
            if method in ('iqr', 'combined'):
                Q1 = df[col].quantile(0.25)
                Q3 = df[col].quantile(0.75)
                IQR = Q3 - Q1
                lower_bound = Q1 - 1.5 * IQR
                upper_bound = Q3 + 1.5 * IQR
                iqr_mask = (df[col] < lower_bound) | (df[col] > upper_bound)
                if method == 'iqr':
                    mask[col] = iqr_mask
                else:
                    mask[col] = mask[col] | iqr_mask
                
            if method in ('zscore', 'combined'):
                z_scores = np.abs((df[col] - df[col].mean()) / df[col].std())
                z_mask = z_scores > 3
                if method == 'zscore':
                    mask[col] = z_mask
                else:
                    mask[col] = mask[col] | z_mask
            
            if method in ('mad', 'combined'):
                median = df[col].median()
                mad = np.median(np.abs(df[col] - median))
                if mad == 0:
                    mad_mask = pd.Series(False, index=df.index)
                else:
                    modified_z = 0.6745 * (df[col] - median) / mad
                    mad_mask = np.abs(modified_z) > 3.5
                if method == 'mad':
                    mask[col] = mad_mask
                else:
                    mask[col] = mask[col] | mad_mask
                
        return mask

    def detect_spikes(self, df: pd.DataFrame, columns: List[str] = None, window: int = 24, threshold_sigma: float = 4.0) -> pd.DataFrame:
        """
        Mendeteksi sudden spikes berbasis perubahan berturut (diff) dibandingkan rolling std.
        Spike jika |diff| > threshold_sigma * rolling_std.
        """
        logger.info(f"Detecting sudden spikes with window={window}, threshold_sigma={threshold_sigma}")
        cols = columns if columns else df.select_dtypes(include=[np.number]).columns
        spike_mask = pd.DataFrame(False, index=df.index, columns=cols)
        for col in cols:
            series = df[col].astype(float)
            diff = series.diff()
            rolling_std = series.rolling(window=window, min_periods=max(2, window//4)).std()
            spikes = diff.abs() > (threshold_sigma * rolling_std)
            spike_mask[col] = spikes.fillna(False)
        return spike_mask

    def check_drift(self, df_reference: pd.DataFrame, df_current: pd.DataFrame, columns: List[str] = None) -> Dict[str, Any]:
        """
        Mendeteksi sensor drift dengan membandingkan distribusi data baru vs referensi (baseline).
        Menggunakan KS-Test (Kolmogorov-Smirnov) untuk mendeteksi perubahan distribusi.
        """
        from scipy.stats import ks_2samp
        
        logger.info("Checking for data drift...")
        drift_report = {}
        cols_to_process = columns if columns else df_current.select_dtypes(include=[np.number]).columns
        
        for col in cols_to_process:
            if col not in df_reference.columns:
                continue
                
            # Perform KS Test
            stat, p_value = ks_2samp(df_reference[col].dropna(), df_current[col].dropna())
            
            is_drift = p_value < 0.05 # Tolak H0 (distribusi sama) jika p < 0.05
            
            drift_report[col] = {
                "ks_stat": stat,
                "p_value": p_value,
                "drift_detected": bool(is_drift),
                "message": "Significant drift detected" if is_drift else "No significant drift"
            }
            
            if is_drift:
                logger.warning(f"Drift detected in column {col} (p-value: {p_value:.4f})")
                
        return drift_report

    def generate_batch_summary(self, df: pd.DataFrame, dataset_name: str, output_manager: Optional[OutputManager] = None) -> Dict[str, Any]:
        """
        Membuat ringkasan otomatis per batch:
        - Persentase missing per kolom
        - Outlier mask (combined) dan metrik
        - Distribusi (histogram & boxplot) disimpan ke output/images
        - Korelasi awal (heatmap) disimpan ke output/images
        Mengembalikan dict laporan ringkasan.
        """
        logger.info(f"Generating batch summary for {dataset_name}")
        report = self.generate_quality_report(df, dataset_name=dataset_name)
        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        outlier_mask = self.detect_outliers(df, method='combined', columns=numeric_cols) if len(numeric_cols) else pd.DataFrame()
        report["outliers"] = {c: int(outlier_mask[c].sum()) for c in outlier_mask.columns} if not outlier_mask.empty else {}
        report["missing_pct"] = {c: float(df[c].isnull().mean() * 100) for c in df.columns}
        if output_manager:
            for col in numeric_cols:
                plt.figure(figsize=(8, 4))
                sns.histplot(df[col].dropna(), kde=True, bins=30)
                plt.title(f'Distribusi {col}')
                output_manager.save_plot(f'{dataset_name}_dist_{col}.png')
                plt.close()
                plt.figure(figsize=(6, 4))
                sns.boxplot(x=df[col].dropna(), color='skyblue')
                plt.title(f'Boxplot {col}')
                output_manager.save_plot(f'{dataset_name}_box_{col}.png')
                plt.close()
            if len(numeric_cols) >= 2:
                corr = df[numeric_cols].corr()
                plt.figure(figsize=(10, 8))
                sns.heatmap(corr, annot=False, cmap='coolwarm', vmin=-1, vmax=1)
                plt.title(f'Correlation Matrix: {dataset_name}')
                output_manager.save_plot(f'{dataset_name}_correlation.png')
                plt.close()
        return report

def generate_quality_report(df: pd.DataFrame, dataset_name: str = "dataset") -> Dict[str, Any]:
    validator = DataValidator()
    return validator.generate_quality_report(df, dataset_name=dataset_name)
