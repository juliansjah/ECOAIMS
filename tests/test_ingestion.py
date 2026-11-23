import pytest
import pandas as pd
from ingestion.weather import estimate_pv_wt_potential

def test_estimate_pv():
    df = pd.DataFrame({"GHI": [800, 1000], "wind_speed": [3, 5]})
    df = estimate_pv_wt_potential(df, pv_area_m2=10, pv_efficiency=0.2, wind_rotor_m2=50, wind_cp=0.4)
    assert "PV_potential_kWh" in df.columns
    assert "WT_potential_kWh" in df.columns
    assert df["PV_potential_kWh"].iloc[0] >= 0
    assert df["WT_potential_kWh"].iloc[0] >= 0