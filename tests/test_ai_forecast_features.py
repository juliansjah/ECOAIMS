"""Test item 2.5A (rh_source.py) dan 2.6 (engineer_features.py) -- ai_forecast/features/."""

import numpy as np
import pandas as pd
import pytest

from ai_forecast.features import forecast_schema as fs
from ai_forecast.features.engineer_features import apply_imputer, engineer_features, fit_imputer
from ai_forecast.features.rh_source import (
    RhUnavailableError,
    build_weather_points,
    clean_rh,
    rh_for_timestamps,
)

WEATHER_COLS = ["RH2M", "T2MDEW", "ALLSKY_SFC_SW_DWN", "CLRSKY_SFC_SW_DWN", "WS10M", "PS", "PRECTOTCORR"]


def _temp_df(hours=24 * 10, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2024-03-01", periods=hours, freq="h", name="timestamp")
    df = pd.DataFrame({"outdoor_temp_c": 25 + 3 * np.sin(2 * np.pi * idx.hour / 24) + rng.normal(0, 0.3, hours)},
                      index=idx)
    for c in WEATHER_COLS:
        df[c] = rng.uniform(0, 100, hours)
    df["tipe_hari"] = "weekday"
    return df


def _load_df(hours=24 * 10):
    idx = pd.date_range("2026-05-01", periods=hours, freq="h", name="timestamp")
    y = pd.Series(5 + 5 * ((idx.hour >= 8) & (idx.hour < 17)), index=idx, dtype=float)
    y[idx.hour.isin([4, 5])] = np.nan  # pola gap lt2
    return pd.DataFrame({"load_kw": y})


# ---------------------------------------------------------------- 2.6
@pytest.mark.parametrize("task", fs.TASKS)
def test_output_matches_schema(task):
    for var, df in (("temp", _temp_df()), ("load", _load_df())):
        out = engineer_features(df, task, var)
        assert list(out.columns) == fs.feature_columns(task, var)
        assert out.index.equals(df.index)


@pytest.mark.parametrize("task", fs.TASKS)
@pytest.mark.parametrize("var", fs.VARIABLES)
def test_no_leakage_future_changes_do_not_affect_past(task, var):
    df = _temp_df() if var == "temp" else _load_df()
    base = engineer_features(df, task, var)
    t0 = df.index[24 * 8]
    shocked = df.copy()
    num = shocked.select_dtypes("number").columns
    shocked.loc[shocked.index > t0, num] = shocked.loc[shocked.index > t0, num] * 10 + 99
    after = engineer_features(shocked, task, var)
    pd.testing.assert_frame_equal(base.loc[:t0], after.loc[:t0])


def test_lag_is_in_hours_even_with_missing_rows():
    df = _temp_df(48)
    gappy = df.drop(df.index[10:13])  # 3 jam hilang dari file
    out = engineer_features(gappy, "nowcast", "temp")
    assert len(out) == 48
    t = df.index[14]
    assert np.isnan(out.loc[t, "outdoor_temp_c_lag2"])  # t-2 = jam ke-12, hilang
    assert np.isnan(out.loc[t, "outdoor_temp_c_lag3"])  # t-3 = jam ke-11, hilang
    assert out.loc[t, "outdoor_temp_c_lag1"] == pytest.approx(df["outdoor_temp_c"].iloc[13])
    assert out.loc[t, "outdoor_temp_c_lag6"] == pytest.approx(df.loc[df.index[8], "outdoor_temp_c"])


def test_values_lag_delta_roll():
    df = _temp_df(48)
    out = engineer_features(df, "nowcast", "temp")
    y = df["outdoor_temp_c"]
    t = df.index[30]
    assert out.loc[t, "outdoor_temp_c_lag0"] == pytest.approx(y.iloc[30])
    assert out.loc[t, "outdoor_temp_c_lag23"] == pytest.approx(y.iloc[7])
    assert out.loc[t, "outdoor_temp_c_delta3"] == pytest.approx(y.iloc[30] - y.iloc[27])
    assert out.loc[t, "outdoor_temp_c_roll6_mean"] == pytest.approx(y.iloc[25:31].mean())
    assert out.loc[t, "outdoor_temp_c_roll24_max"] == pytest.approx(y.iloc[7:31].max())
    assert out.loc[t, "rh_pct"] == pytest.approx(df["RH2M"].iloc[30])


def test_calendar_and_holidays():
    df = _load_df(24 * 7)  # 2026-05-01 (Jumat) .. 05-07
    out = engineer_features(df, "dayahead", "load", holiday_dates=["2026-05-01"])
    fri = pd.Timestamp("2026-05-01 20:00")
    thu = pd.Timestamp("2026-04-30 20:00")
    assert out.loc[fri, "is_holiday"] == 1 and out.loc[fri, "is_workday"] == 0
    assert out.loc[pd.Timestamp("2026-05-03 20:00"), "next_day_is_workday"] == 1   # Minggu -> Senin
    assert out.loc[pd.Timestamp("2026-05-02 20:00"), "next_day_is_workday"] == 0   # Sabtu -> Minggu
    assert thu not in out.index
    now = engineer_features(df, "nowcast", "load")
    assert now.loc[pd.Timestamp("2026-05-02 06:00"), "hours_to_occupancy"] == 2
    assert now.loc[pd.Timestamp("2026-05-02 09:00"), "hours_to_occupancy"] == 23


def test_nasa_tipe_hari_holiday_used():
    df = _temp_df(48)
    df.loc[df.index[:24], "tipe_hari"] = "holiday"
    out = engineer_features(df, "nowcast", "temp")
    assert out["is_holiday"].iloc[:24].eq(1).all() and out["is_holiday"].iloc[24:].eq(0).all()


def test_load_rolling_survives_daily_gap():
    out = engineer_features(_load_df(), "dayahead", "load")
    late = out.iloc[48:]
    assert late["load_kw_roll24_mean"].notna().all()
    assert late["load_kw_missing_24h"].eq(2).all()


def test_missing_weather_column_raises():
    df = _temp_df().drop(columns=["RH2M"])
    with pytest.raises(KeyError):
        engineer_features(df, "nowcast", "temp")


def test_imputer_uses_train_only():
    feats = engineer_features(_load_df(), "nowcast", "load")
    train, test = feats.iloc[:120], feats.iloc[120:]
    imp = fit_imputer(train)
    filled = apply_imputer(test, imp)
    assert not filled.isna().any().any()
    # nilai yang tidak NaN tidak diubah
    m = test.notna()
    pd.testing.assert_frame_equal(filled[m].dropna(how="all"), test[m].dropna(how="all"))


# ---------------------------------------------------------------- 2.5A
def test_clean_rh_saturation_and_invalid():
    s = clean_rh(pd.Series([50.0, 102.9, 106.0, -1.0]))
    assert s.iloc[0] == 50 and s.iloc[1] == 100
    assert np.isnan(s.iloc[2]) and np.isnan(s.iloc[3])


def _obs():
    idx = pd.date_range("2026-04-29 00:00", periods=34, freq="h")
    return pd.Series(np.linspace(60, 93, 34), index=idx)


def test_rh_observed_and_short_gap_interpolated():
    obs = _obs().drop(pd.Timestamp("2026-04-29 05:00"))
    r = rh_for_timestamps(obs, pd.date_range("2026-04-29 04:00", periods=3, freq="h"))
    assert list(r["rh_provenance"]) == ["observed", "interpolated", "observed"]
    assert r["outdoor_rh_pct"].iloc[1] == pytest.approx(65.0)


def test_rh_long_gap_not_interpolated():
    obs = _obs().drop(pd.date_range("2026-04-29 05:00", periods=4, freq="h"))
    with pytest.raises(RhUnavailableError):
        rh_for_timestamps(obs, [pd.Timestamp("2026-04-29 06:00")])


def test_rh_future_requires_official_or_explicit_persistence():
    obs = _obs()  # berakhir 2026-04-30 09:00
    fut = pd.date_range("2026-04-30 10:00", periods=3, freq="h")
    with pytest.raises(RhUnavailableError):
        rh_for_timestamps(obs, fut)
    official = pd.Series([70.0, 71.0, 72.0], index=fut)
    r = rh_for_timestamps(obs, fut, official_forecast=official)
    assert r["rh_provenance"].eq("official_forecast").all()
    r = rh_for_timestamps(obs, fut, allow_persistence=True)
    assert r["rh_provenance"].eq("persistence_24h").all()
    assert r["outdoor_rh_pct"].iloc[0] == pytest.approx(obs[pd.Timestamp("2026-04-29 10:00")])


def test_build_weather_points_valid_for_mpc_contract():
    pytest.importorskip("pydantic")
    obs = _obs()
    idx = pd.date_range("2026-04-30 06:00", periods=4, freq="h")
    rh = rh_for_timestamps(obs, idx)
    pts = build_weather_points(pd.Series(30.0, index=idx), rh, ghi_w_m2=pd.Series(100.0, index=idx))
    assert len(pts) == 4
    assert all(0 <= p["outdoor_rh_pct"] <= 100 for p in pts)
    assert pts[0]["ghi_w_m2"] == 100.0
