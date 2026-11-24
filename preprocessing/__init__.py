
# Preprocessing Package - ECO-AIMS Upgrade
# Menggabungkan modul lama dan struktur baru untuk kompatibilitas

# Import modul lama (Legacy Support mapped to new locations)
from validation.cleaning import *
from feature_engineering.legacy import *
from ingestion.integration import *
from ai_models.modeling import *
from ingestion.weather import *
from ingestion.billing import *
from battery.simulation import Battery, simulate_battery_system
from visualization.battery import plot_battery_soc, plot_battery_operations, plot_energy_balance_stacked, plot_battery_stats, plot_soc_heatmap
import os
import matplotlib.pyplot as plt
class _LocalOutputManager:
    def __init__(self, base_dir: str):
        self.base_dir = base_dir
        os.makedirs(self.base_dir, exist_ok=True)
    def save_plot(self, filename: str, dpi: int = 300, close: bool = True, **kwargs) -> str:
        path = os.path.join(self.base_dir, filename)
        plt.savefig(path, dpi=dpi, bbox_inches='tight', **kwargs)
        if close:
            plt.close()
        return path
    def save_html(self, content: str, filename: str) -> str:
        path = os.path.join(self.base_dir, filename)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)
        return path
from visualization.renewable import (
    plot_weibull_distribution as _re_plot_weibull_distribution,
    plot_pv_temperature_analysis as _re_plot_pv_temperature_analysis,
    plot_wind_rose as _re_plot_wind_rose,
    plot_pv_efficiency_analysis as _re_plot_pv_efficiency_analysis,
    plot_stacked_area_sc_ssr as _re_plot_stacked_area_sc_ssr,
    plot_granular_heatmap_plotly as _re_plot_granular_heatmap_plotly,
    plot_seasonal_distribution as _re_plot_seasonal_distribution,
    plot_re_timeseries as _re_plot_re_timeseries,
    plot_re_distributions as _re_plot_re_distributions,
    plot_re_validation as _re_plot_re_validation,
    plot_re_contribution as _re_plot_re_contribution,
    plot_re_temporal_patterns as _re_plot_re_temporal_patterns,
    plot_correlation_analysis as _re_plot_correlation_analysis,
    plot_grid_interaction as _re_plot_grid_interaction,
    setup_plot_style as _re_setup_plot_style
)

# Import modul baru (Upgrade)
from ingestion.loader import DataIngestor
from validation.quality_check import DataValidator
from feature_engineering.time_series import FeatureEngineer
from ai_models.forecasting import MultiEndUseForecaster, simulate_multi_end_use_dataset, run_forecasting_demo
from optimizer.adaptive_control import AdaptiveDispatchOptimizer, OptimizerConfig, simulate_optimizer_forecasts, run_optimizer_demo
def plot_weibull_distribution(df, output_dir):
    om = _LocalOutputManager(output_dir)
    return _re_plot_weibull_distribution(df, om)
def plot_wind_rose(df, output_dir):
    om = _LocalOutputManager(output_dir)
    return _re_plot_wind_rose(df, om)
def plot_pv_efficiency_analysis(df, output_dir, pv_capacity_kw=1.0):
    om = _LocalOutputManager(output_dir)
    return _re_plot_pv_efficiency_analysis(df, om, pv_capacity_kw)
def plot_stacked_area_sc_ssr(df, output_dir):
    om = _LocalOutputManager(output_dir)
    return _re_plot_stacked_area_sc_ssr(df, om)
def plot_seasonal_distribution(df, output_dir, pv_capacity_kw=1.0, wt_capacity_kw=1.0):
    return _re_plot_seasonal_distribution(df, output_dir, pv_capacity_kw, wt_capacity_kw)
def plot_granular_heatmap_plotly(df, output_dir):
    om = _LocalOutputManager(output_dir)
    return _re_plot_granular_heatmap_plotly(df, om)

__all__ = [
    # Legacy
    'clean_dataframe', 'impute_missing_values', 'remove_outliers',
    'create_time_features', 'create_lag_features', 'create_rolling_features',
    'integrate_datasets',
    'train_xgboost_model', 'evaluate_model',
    'process_weather_data',
    'process_billing_data',
    'Battery', 'simulate_battery_system',
    'plot_battery_soc', 'plot_battery_operations', 'plot_energy_balance_stacked', 'plot_battery_stats', 'plot_soc_heatmap',
    'plot_weibull_distribution', 'plot_pv_temperature_analysis', 'plot_wind_rose',
    'plot_pv_efficiency_analysis', 'plot_stacked_area_sc_ssr', 'plot_granular_heatmap_plotly',
    'plot_seasonal_distribution', 'plot_re_timeseries', 'plot_re_distributions', 'plot_re_validation',
    'plot_re_contribution', 'plot_re_temporal_patterns', 'plot_correlation_analysis', 'plot_grid_interaction',
    'setup_plot_style',
    
    # New Upgrade
    'DataIngestor',
    'DataValidator',
    'FeatureEngineer',
    'MultiEndUseForecaster',
    'simulate_multi_end_use_dataset',
    'run_forecasting_demo',
    'AdaptiveDispatchOptimizer',
    'OptimizerConfig',
    'simulate_optimizer_forecasts',
    'run_optimizer_demo'
]
