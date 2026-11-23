"""Test item 2.14 -- Model #3 LSTM/GRU PyTorch (ai_forecast/models/model3_lstm.py).

Butuh torch (sudah ada di requirements.txt utama). Di lingkungan tanpa torch test ini di-skip.
"""

import json

import numpy as np
import pandas as pd
import pytest

try:
    import torch  # noqa: F401
except Exception as _e:  # ImportError, atau OSError (DLL torch rusak di Windows, WinError 1114)
    pytest.skip(f"torch tidak bisa dimuat: {_e}", allow_module_level=True)

from ai_forecast.features import forecast_schema as fs  # noqa: E402
from ai_forecast.features.datasets import prepare_splits  # noqa: E402
from ai_forecast.models import model3_lstm as m3  # noqa: E402

# kecil & cepat: hanya untuk menguji alur, bukan akurasi
FAST = dict(max_epochs=3, patience=2, hidden_size=8, num_layers=1, batch_size=64)


def _load_df(days=40):
    idx = pd.date_range("2026-04-21", periods=24 * days, freq="h", name="timestamp")
    rng = np.random.default_rng(0)
    y = 3 + 8 * ((idx.hour >= 8) & (idx.hour < 17) & (idx.dayofweek < 5)) + rng.normal(0, 0.3, len(idx))
    s = pd.Series(y, index=idx)
    s[idx.hour.isin([4, 5])] = np.nan  # pola gap lt2
    return pd.DataFrame({"load_kw": s})


@pytest.fixture(scope="module")
def ds():
    with pytest.warns(UserWarning):  # peringatan libur 2026 belum diisi
        return prepare_splits("nowcast", "load", source_df=_load_df())


def test_multi_output_bundle_and_masking(ds):
    b = m3.train_lstm(ds, params=FAST, verbose=False)
    assert b["model_name"] == "model3_lstm" and b["window"] == 24
    assert b["horizons"] == list(fs.NOWCAST_HORIZONS)            # satu model, semua horizon sekaligus
    assert b["feature_cols"] == fs.feature_columns("nowcast", "load")
    assert b["target_cols"] == fs.target_columns("nowcast", "load")
    for h, v in b["val_metrics"].items():
        col = fs.target_col("load", h)
        assert v["n_train"] == int(ds.train[col].notna().sum())  # target NaN di-mask per horizon
        assert v["n"] == int(ds.val[col].notna().sum())
    assert 1 <= b["best_epoch"] <= b["epochs_run"] <= FAST["max_epochs"]
    assert len(b["history"]) == b["epochs_run"]
    assert all(isinstance(v, np.ndarray) for v in b["state_dict"].values())  # bobot numpy (portabel)
    assert b["n_parameters"] > 0 and b["notes"]


def test_model_learns_pattern(ds):
    # pola jam kerja jelas -> R2 validasi harus tinggi untuk h=1 (sama seperti test Model #1/#2)
    b = m3.train_lstm(ds, params=dict(max_epochs=80, patience=15, hidden_size=16, num_layers=1,
                                      batch_size=32, lr=5e-3), verbose=False)
    assert b["val_metrics"][1]["r2"] > 0.8


def test_predict_shape_columns_and_order(ds):
    b = m3.train_lstm(ds, params=FAST, verbose=False)
    hist = pd.concat([ds.train, ds.val])
    pred = m3.predict(b, ds.test, history=hist)
    assert list(pred.columns) == fs.target_columns("nowcast", "load")
    assert pred.index.equals(ds.test.index)
    assert np.isfinite(pred.values).all()
    # boleh tanpa kolom target (pemakaian operasional untuk MPC nanti) & tanpa history
    p2 = m3.predict(b, ds.test[ds.feature_cols])
    assert p2.shape == pred.shape and np.isfinite(p2.values).all()
    # urutan index acak -> baris tetap sejajar dengan index masukan
    shuf = ds.test.sample(frac=1, random_state=1)
    p3 = m3.predict(b, shuf)
    assert p3.index.equals(shuf.index)
    np.testing.assert_allclose(p3.sort_index().values, p2.values, rtol=1e-5, atol=1e-5)


def test_deterministic_with_seed(ds):
    b1 = m3.train_lstm(ds, params=FAST, verbose=False, seed=7)
    b2 = m3.train_lstm(ds, params=FAST, verbose=False, seed=7)
    assert b1["val_metrics"][1]["mae"] == pytest.approx(b2["val_metrics"][1]["mae"], rel=1e-5)


def test_test_fold_not_used(ds):
    # merusak fold test tidak boleh mengubah hasil training sedikit pun
    b1 = m3.train_lstm(ds, params=FAST, verbose=False)
    saved = ds.test.copy()
    try:
        ds.test.loc[:, :] = 1e6
        b2 = m3.train_lstm(ds, params=FAST, verbose=False)
    finally:
        ds.test.loc[:, :] = saved
    assert b1["val_metrics"][1]["mae"] == pytest.approx(b2["val_metrics"][1]["mae"], rel=1e-5)


def test_gru_variant(ds):
    b = m3.train_lstm(ds, params={**FAST, "cell": "gru"}, verbose=False)
    assert b["params"]["cell"] == "gru"
    assert any(k.startswith("rnn.") for k in b["state_dict"])
    with pytest.raises(ValueError, match="cell"):
        m3.build_model(3, 2, cell="rnn_tidak_ada")


def test_save_load_roundtrip(ds, tmp_path):
    b = m3.train_lstm(ds, params=FAST, verbose=False)
    jpath, ppath = m3.save_bundle(b, tmp_path)
    assert jpath.suffix == ".joblib" and ppath.suffix == ".pt" and ppath.exists()
    bb = m3.load_bundle(jpath)
    hist = pd.concat([ds.train, ds.val])
    np.testing.assert_allclose(m3.predict(bb, ds.test, history=hist).values,
                               m3.predict(b, ds.test, history=hist).values, rtol=1e-6, atol=1e-6)
    import torch
    sd = torch.load(ppath)
    assert set(sd) == set(b["state_dict"])


def test_cli_writes_artifacts(tmp_path, monkeypatch):
    def fake_prepare(task, variable, holiday_dates=None):
        return prepare_splits(task, variable, source_df=_load_df())
    monkeypatch.setattr(m3, "prepare_splits", fake_prepare)
    monkeypatch.setitem(m3.PARAMS, "load", {**m3.PARAMS["load"], **FAST})
    with pytest.warns(UserWarning):
        assert m3.main(["--task", "nowcast", "--variable", "load", "--out", str(tmp_path),
                        "--epochs", "2", "--threads", "1"]) == 0
    assert (tmp_path / "nowcast_load.joblib").exists() and (tmp_path / "nowcast_load.pt").exists()
    summary = json.loads((tmp_path / "train_summary.json").read_text())
    row = summary["nowcast_load"]
    assert "h01" in row["val_per_horizon"] and row["window"] == 24 and row["epochs_run"] <= 2
    assert set(row["val_mean_over_horizons"]) == {"mae", "rmse", "r2"}


def test_same_data_as_model1_and_2(ds):
    # tracker: fitur, target, dan data train HARUS sama persis dengan Model #1/#2 (prepare_splits)
    b = m3.train_lstm(ds, params=FAST, verbose=False)
    assert b["feature_cols"] == ds.feature_cols and b["target_cols"] == ds.target_cols
    assert b["train_period"] == ds.period("train") and b["val_period"] == ds.period("val")
    assert {h: v["n_train"] for h, v in b["val_metrics"].items()} == \
        {h: int(ds.train[fs.target_col("load", h)].notna().sum()) for h in fs.NOWCAST_HORIZONS}
