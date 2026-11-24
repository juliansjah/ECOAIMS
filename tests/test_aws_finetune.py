"""Fine-tuning AWS: MOS dan residual menurunkan galat bias sistematik; data uji 2026 tidak dipakai menyetel."""
import numpy as np
import pandas as pd
import pytest

from ai_forecast.finetune.aws_finetune import apply_mos, fit_mos, fit_residual


def test_mos_removes_offset_and_scale():
    rng = np.random.default_rng(0)
    pred = rng.uniform(22, 34, 2000)
    hours = rng.integers(0, 24, 2000).astype(float)
    y = 2.5 + 1.1 * pred + rng.normal(0, 0.1, 2000)
    c = fit_mos(pred, y, hours)
    assert np.abs(apply_mos(c, pred, hours) - y).mean() < 0.15


def test_mos_ignores_nan():
    c = fit_mos(np.array([1.0, 2.0, np.nan, 4.0, 5.0]), np.array([2.0, 3.0, 9.0, 5.0, np.nan]), np.zeros(5))
    assert np.all(np.isfinite(c))


def test_residual_learns_hour_dependent_bias():
    pytest.importorskip("lightgbm")
    rng = np.random.default_rng(1)
    n = 3000
    hour = rng.integers(0, 24, n)
    base = rng.uniform(24, 33, n)
    y = base + 2.5 + 1.0 * np.sin(2 * np.pi * hour / 24) + rng.normal(0, 0.2, n)
    X = np.column_stack([hour, base])
    m = fit_residual(X, y - base, np.arange(n) > 2500)
    assert np.abs(base + m.predict(X) - y).mean() < 0.4 < np.abs(base - y).mean()
