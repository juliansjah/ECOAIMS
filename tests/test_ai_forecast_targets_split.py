"""Test item 2.7 (targets.py), 2.7A (generate_labels tanpa leakage) dan 2.8 (split.py)."""

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ai_forecast.features import forecast_schema as fs
from ai_forecast.features.split import bounds_by_fraction, split_data
from ai_forecast.features.targets import build_dataset, build_forecast_targets, horizon_mask


def _series(hours, start="2026-05-01"):
    idx = pd.date_range(start, periods=hours, freq="h", name="timestamp")
    return pd.DataFrame({"load_kw": np.arange(hours, dtype=float),
                         "outdoor_temp_c": 20 + np.arange(hours) / 100}, index=idx)


# ---------------------------------------------------------------- 2.7
@pytest.mark.parametrize("task", fs.TASKS)
def test_targets_are_future_actuals(task):
    df = _series(60)
    Y = build_forecast_targets(df, task, "load")
    assert list(Y.columns) == fs.target_columns(task, "load")
    t0 = df.index[10]
    for h in fs.HORIZONS[task]:
        assert Y.loc[t0, fs.target_col("load", h)] == 10 + h
    # ujung data tidak punya masa depan -> NaN
    assert np.isnan(Y.iloc[-1, 0])


def test_targets_use_hours_not_rows_and_keep_nan():
    df = _series(48).drop(pd.Timestamp("2026-05-01 05:00"))
    Y = build_forecast_targets(df, "nowcast", "load")
    assert np.isnan(Y.loc[pd.Timestamp("2026-05-01 04:00"), "y_load_kw_h01"])   # jam 05 hilang -> NaN
    assert Y.loc[pd.Timestamp("2026-05-01 04:00"), "y_load_kw_h02"] == 6         # jam 06 = nilai 6


def test_build_dataset_aligns_features_and_targets():
    df = _series(24 * 9)
    data = build_dataset(df, "dayahead", "load")
    assert set(fs.feature_columns("dayahead", "load")) <= set(data.columns)
    assert set(fs.target_columns("dayahead", "load")) <= set(data.columns)
    t0 = data.index[50]
    assert data.loc[t0, "y_load_kw_h01"] == data.loc[t0, "load_kw_lag0"] + 1
    assert horizon_mask(data, "load", 24).iloc[-1] == False  # noqa: E712
    assert data["y_load_kw_h01"].notna().all()


# ---------------------------------------------------------------- 2.8
def test_split_nasa_years_with_embargo():
    idx = pd.date_range("2006-01-01", "2024-12-31 23:00", freq="h")
    df = pd.DataFrame({"x": 0.0}, index=idx)
    tr, va, te = split_data(df, task="dayahead")
    # arahan pembimbing 24 Nov 2026: latih 2006-2021, validasi 2022, uji 2023-2024
    assert tr.index.max() == pd.Timestamp("2021-12-30 23:00")   # 24 jam embargo
    assert va.index.min() == pd.Timestamp("2022-01-01 00:00")
    assert va.index.max() == pd.Timestamp("2022-12-30 23:00")
    assert te.index.min() == pd.Timestamp("2023-01-01 00:00") and te.index.max().year == 2024


def test_split_short_series_uses_fractions_and_is_chronological():
    df = _series(1656)
    tr, va, te = split_data(df, task="nowcast")
    assert tr.index.max() < va.index.min() < va.index.max() < te.index.min()
    b = bounds_by_fraction(df.index)
    assert va.index.min() > b.train_end
    # embargo: tidak ada target train yang jatuh di periode val
    Ytr = build_forecast_targets(df, "nowcast", "load").loc[tr.index]
    last_target_time = tr.index.max() + pd.Timedelta(hours=max(fs.NOWCAST_HORIZONS))
    assert last_target_time <= b.train_end
    assert Ytr.notna().all().all()


def test_split_no_shuffle_and_no_overlap():
    df = _series(500).sample(frac=1, random_state=0)  # urutan baris diacak
    tr, va, te = split_data(df)
    assert tr.index.is_monotonic_increasing and te.index.is_monotonic_increasing
    assert not (set(tr.index) & set(va.index)) and not (set(va.index) & set(te.index))
    assert len(tr) + len(va) + len(te) == 500  # task None -> embargo 0


# ---------------------------------------------------------------- 2.7A
def _load_train_script():
    pytest.importorskip("xgboost")
    path = Path(__file__).resolve().parents[1] / "precooling" / "scripts" / "train_precooling_ai.py"
    spec = importlib.util.spec_from_file_location("train_precooling_ai", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _label_frame():
    ts = pd.date_range("2006-01-02 06:00", periods=24 * 365 * 19, freq="h")
    ts = ts[(ts.hour >= 6) & (ts.hour < 8)]
    df = pd.DataFrame({"timestamp": ts, "YEAR": ts.year, "is_precooling_window": 1,
                       "suhu_jam": 30.0, "is_workday": 1, "is_holiday": 0})
    # beban naik tajam di periode test (2022+): kalau kuantil dari seluruh data, ambang ikut naik
    df["kWh_per_jam"] = np.where(df["YEAR"] >= 2022, 1000.0, (df.index % 10).astype(float))
    return df


def test_generate_labels_requires_train_thresholds():
    mod = _load_train_script()
    with pytest.raises(ValueError):
        mod.generate_labels(_label_frame(), None)


def test_thresholds_fit_on_train_only():
    mod = _load_train_script()
    df = _label_frame()
    train, val, test = mod.split_data(df)
    thr = mod.fit_setpoint_thresholds(train)
    assert thr["p70"] == pytest.approx(train["kWh_per_jam"].quantile(0.70))
    assert thr["p70"] < 10  # tidak tercemar beban 1000 di 2022-2024
    leaky_p70 = df["kWh_per_jam"].quantile(0.70)
    assert leaky_p70 > thr["p70"]  # bukti versi lama memang bocor

    lab_train = mod.generate_labels(train, thr)
    lab_test = mod.generate_labels(test, thr)
    # label train TIDAK berubah walau data test diganti total
    test2 = test.assign(kWh_per_jam=-5.0)
    thr2 = mod.fit_setpoint_thresholds(mod.split_data(pd.concat([train, val, test2]))[0])
    assert thr2 == thr
    assert lab_test["target_setpoint_c"].eq(22.0).all()  # 1000 > P70 train
    assert set(lab_train["target_setpoint_c"].unique()) <= {22.0, 23.0, 24.0}


def test_generate_labels_same_rule_as_before():
    mod = _load_train_script()
    df = pd.DataFrame({"is_precooling_window": [1, 1, 1, 0, 1], "suhu_jam": [30, 30, 30, 30, 25],
                       "is_workday": 1, "is_holiday": 0, "kWh_per_jam": [8.0, 5.0, 1.0, 9.0, 9.0]})
    out = mod.generate_labels(df, {"p30": 3.0, "p70": 7.0})
    assert out["should_precool"].tolist() == [1, 1, 1, 0, 0]
    assert out["target_setpoint_c"].tolist()[:3] == [22.0, 23.0, 24.0]
    assert out["target_setpoint_c"].iloc[3:].isna().all()
    assert "should_precool" not in df.columns  # input tidak diubah
