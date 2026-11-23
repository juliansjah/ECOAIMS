import pytest
import pandas as pd
import numpy as np
import os
import shutil
from preprocessing import (
    plot_weibull_distribution,
    plot_pv_efficiency_analysis,
    plot_stacked_area_sc_ssr,
    plot_seasonal_distribution,
    plot_granular_heatmap_plotly,
    plot_wind_rose
)

@pytest.fixture
def sample_data():
    np.random.seed(42)
    dates = pd.date_range(start='2023-01-01', periods=24*30, freq='h')
    n = len(dates)
    
    df = pd.DataFrame({
        'timestamp': dates,
        'GHI': np.random.uniform(0, 1, n),
        'Temp': np.random.uniform(20, 35, n),
        'wind_speed': np.random.weibull(2, n) * 5,
        'wind_direction': np.random.uniform(0, 360, n),
        'PV_potential_kWh': np.random.uniform(0, 5, n),
        'WT_potential_kWh': np.random.uniform(0, 10, n),
        'total_energy_kWh': np.random.uniform(2, 8, n)
    })
    return df

def test_plot_weibull_distribution(sample_data, tmp_path):
    output_dir = str(tmp_path / "plots")
    os.makedirs(output_dir, exist_ok=True)
    plot_weibull_distribution(sample_data, output_dir)
    assert os.path.exists(os.path.join(output_dir, 'weibull_distribution.png'))

def test_plot_wind_rose(sample_data, tmp_path):
    output_dir = str(tmp_path / "plots")
    os.makedirs(output_dir, exist_ok=True)
    plot_wind_rose(sample_data, output_dir)
    assert os.path.exists(os.path.join(output_dir, 'wind_rose.png'))

def test_plot_pv_efficiency_analysis(sample_data, tmp_path):
    output_dir = str(tmp_path / "plots")
    os.makedirs(output_dir, exist_ok=True)
    plot_pv_efficiency_analysis(sample_data, output_dir, pv_capacity_kw=5.0)
    assert os.path.exists(os.path.join(output_dir, 'pv_efficiency_temp.png'))

def test_plot_stacked_area_sc_ssr(sample_data, tmp_path):
    output_dir = str(tmp_path / "plots")
    os.makedirs(output_dir, exist_ok=True)
    plot_stacked_area_sc_ssr(sample_data, output_dir)
    assert os.path.exists(os.path.join(output_dir, 'stacked_area_sc_ssr.png'))

def test_plot_seasonal_distribution(sample_data, tmp_path):
    output_dir = str(tmp_path / "plots")
    os.makedirs(output_dir, exist_ok=True)
    plot_seasonal_distribution(sample_data, output_dir, pv_capacity_kw=5.0, wt_capacity_kw=10.0)
    assert os.path.exists(os.path.join(output_dir, 'seasonal_distribution_cf.png'))

def test_plot_granular_heatmap_plotly(sample_data, tmp_path):
    output_dir = str(tmp_path / "plots")
    os.makedirs(output_dir, exist_ok=True)
    plot_granular_heatmap_plotly(sample_data, output_dir)
    assert os.path.exists(os.path.join(output_dir, 'mismatch_heatmap.html'))
