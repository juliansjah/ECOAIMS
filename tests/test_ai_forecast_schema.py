"""Test skema forecast item 2.4 (nowcast) & 2.5 (H+24) -- ai_forecast/features/forecast_schema.py."""

import numpy as np
import pandas as pd
import pytest

from ai_forecast.features import forecast_schema as fs


def test_horizons_match_tracker():
    assert fs.NOWCAST_HORIZONS[0] == 1
    assert max(fs.NOWCAST_HORIZONS) < 24
    assert fs.DAYAHEAD_HORIZONS == tuple(range(1, 25))  # y+1 .. y+24 (item 2.7)


def test_targets_are_raw_conditions_only():
    # AI hanya meramal suhu & beban; RH dan keputusan MPC bukan target (2.4, 2.5A)
    assert set(fs.TARGETS) == {"temp", "load"}
    cols = fs.target_columns("dayahead")
    assert not any("rh" in c or "setpoint" in c or "precool" in c for c in cols)


def test_target_column_names():
    assert fs.target_col("temp", 1) == "y_outdoor_temp_c_h01"
    assert fs.target_col("load", 24) == "y_load_kw_h24"
    assert len(fs.target_columns("nowcast")) == 2 * len(fs.NOWCAST_HORIZONS)
    assert fs.target_columns("dayahead", "load")[-1] == "y_load_kw_h24"


@pytest.mark.parametrize("task", fs.TASKS)
@pytest.mark.parametrize("var", fs.VARIABLES)
def test_feature_columns_unique_and_not_targets(task, var):
    cols = fs.feature_columns(task, var)
    assert cols, "setiap task/variabel harus punya fitur"
    assert len(cols) == len(set(cols))
    assert not set(cols) & set(fs.target_columns(task))


@pytest.mark.parametrize("task", fs.TASKS)
@pytest.mark.parametrize("var", fs.VARIABLES)
def test_no_future_observation_features(task, var):
    # anti-leakage: fitur aktif hanya boleh observasi <= t0 atau kalender yang sudah diketahui
    for spec in fs.feature_specs(task, var):
        assert spec.anchor in ("t0", "known_future"), spec.name
        assert spec.lookback_h >= 0


def test_disabled_features_explain_why():
    off = [s for s in fs.FEATURES if not s.enabled]
    assert off
    assert all(s.requires for s in off)
    # prakiraan cuaca eksternal tidak boleh aktif tanpa arsip prakiraan
    assert all(s.anchor != "exog_forecast" for s in fs.FEATURES if s.enabled)


def test_rh_is_input_only_for_temp():
    assert "rh_pct" in fs.feature_columns("nowcast", "temp")
    assert "rh_pct" not in fs.feature_columns("nowcast", "load")


def test_load_temp_series_nasa(tmp_path):
    rows = []
    for hr in range(3):
        rows.append(dict(YEAR=2024, MO=1, DY=1, HR=hr, tipe_hari="holiday", musim="hujan",
                         ALLSKY_SFC_SW_DWN=0.0, CLRSKY_SFC_SW_DWN=0.0, T2M=22.0 + hr, T2MDEW=20.0,
                         RH2M=90.0, PRECTOTCORR=0.1, PS=96.8, WS10M=3.0))
    p = tmp_path / "s.csv"
    pd.DataFrame(rows).to_csv(p, index=False)
    out = fs.load_temp_series_nasa(p)
    assert list(out["outdoor_temp_c"]) == [22.0, 23.0, 24.0]
    assert out.index[1] == pd.Timestamp("2024-01-01 01:00")
    assert "RH2M" in out.columns


def test_load_series_hioki_scale_and_masking(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    from datetime import time

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["HIOKI 3169 ID(Ver1.06)", 1])
    ws.append(["DATE", "TIME", "ETIME", "STATUS", "P_AVE[W]_1", "WP+_INTVL[Wh]_1"])
    # jam 10: 60 sampel x 230.8 Wh/menit -> 13.848 kW
    for m in range(60):
        ws.append([46133, time(10, m), None, 0, 13847000, "+00.2308E+03"])
    # jam 11: hanya 10 sampel -> di bawah ambang -> NaN
    for m in range(10):
        ws.append([46133, time(11, m), None, 0, "+13.847E+03", "+00.2308E+03"])
    p = tmp_path / "lt2_test.xlsx"
    wb.save(p)

    out = fs.load_load_series_hioki(p)
    assert out.loc["2026-04-21 10:00", "load_kw"] == pytest.approx(13.848, abs=1e-3)
    assert out.loc["2026-04-21 10:00", "n_samples"] == 60
    assert np.isnan(out.loc["2026-04-21 11:00", "load_kw"])
