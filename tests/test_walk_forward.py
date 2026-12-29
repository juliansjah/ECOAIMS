"""Uji fold rolling-origin (walk-forward): urutan waktu, embargo, dan uji tidak tumpang tindih."""
import numpy as np
import pandas as pd

from ai_forecast.compare.walk_forward import folds_load, folds_temp
from ai_forecast.features.forecast_schema import HORIZONS


def _frame(start, end):
    idx = pd.date_range(start, end, freq="1h")
    return pd.DataFrame({"x": np.arange(len(idx), dtype=float)}, index=idx)


def _check(folds, task):
    emb = pd.Timedelta(hours=max(HORIZONS[task]))
    prev_test_end, prev_train_end = None, None
    for name, tr, va, te in folds:
        # latih < valid < uji, dengan jeda embargo antarbagian
        assert tr.index.max() + emb <= va.index.min()
        assert va.index.max() + emb <= te.index.min()
        # jendela latih membesar dan uji bergeser maju tanpa tumpang tindih
        if prev_test_end is not None:
            assert te.index.min() > prev_test_end
            assert tr.index.max() > prev_train_end
        prev_test_end, prev_train_end = te.index.max(), tr.index.max()


def test_folds_temp_tahunan():
    df = _frame("2015-01-01", "2024-12-31 23:00")
    for task in ("nowcast", "dayahead"):
        folds = list(folds_temp(df, task, (2021, 2022, 2023, 2024)))
        assert [f[0] for f in folds] == ["uji 2021", "uji 2022", "uji 2023", "uji 2024"]
        for name, tr, va, te in folds:
            y = int(name.split()[-1])
            assert te.index.min().year == y and te.index.max().year == y
            assert va.index.max().year == y - 1 and tr.index.max().year <= y - 2
        _check(folds, task)


def test_folds_load_fraksi():
    df = _frame("2026-04-21", "2026-06-29 23:00")
    for task in ("nowcast", "dayahead"):
        folds = list(folds_load(df, task))
        assert len(folds) == 3
        _check(folds, task)
        assert folds[-1][3].index.max() == df.index.max()
