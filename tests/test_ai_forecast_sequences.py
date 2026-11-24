"""Test item 2.13 -- windowing time-series untuk Model #3 (ai_forecast/features/sequences.py)."""

import numpy as np
import pandas as pd
import pytest

from ai_forecast.features import forecast_schema as fs
from ai_forecast.features import sequences as sq
from ai_forecast.features.datasets import prepare_splits


def _load_df(days=40, seed=0):
    idx = pd.date_range("2026-04-21", periods=24 * days, freq="h", name="timestamp")
    rng = np.random.default_rng(seed)
    y = 3 + 8 * ((idx.hour >= 8) & (idx.hour < 17) & (idx.dayofweek < 5)) + rng.normal(0, 0.3, len(idx))
    s = pd.Series(y, index=idx)
    s[idx.hour.isin([4, 5])] = np.nan  # pola gap lt2
    return pd.DataFrame({"load_kw": s})


@pytest.fixture(scope="module")
def ds():
    with pytest.warns(UserWarning):  # libur 2026 belum diisi
        return prepare_splits("nowcast", "load", source_df=_load_df())


@pytest.fixture(scope="module")
def scaler(ds):
    return sq.fit_sequence_scaler(ds.train, ds.feature_cols, ds.target_cols)


def test_shape_is_3d_samples_timesteps_features(ds, scaler):
    seq = sq.build_sequences(ds.train, ds.feature_cols, ds.target_cols, window=24, scaler=scaler)
    X = seq.X
    assert X.ndim == 3
    assert X.shape == (len(ds.train), 24, len(ds.feature_cols)) == seq.shape
    assert X.dtype == np.float32 and np.isfinite(X).all()           # LSTM tidak menerima NaN
    assert seq.Y.shape == (len(ds.train), len(fs.NOWCAST_HORIZONS))
    assert seq.mask.shape == seq.Y.shape
    assert seq.t0.equals(ds.train.index)
    assert seq.feature_cols == fs.feature_columns("nowcast", "load")


def test_alias_name_from_tracker():
    assert sq.buat_sequence is sq.build_sequences


def test_window_is_hours_not_rows():
    # data dgn gap malam ~12 jam (seperti lt2 asli): baris t0 yang semua 6 targetnya NaN dibuang
    # di build_dataset -> fold punya jam yang hilang. Jendela harus tetap 24 JAM berurutan,
    # bukan 24 baris terakhir yang kebetulan ada di fold.
    df = _load_df()
    df.loc[df.index.hour.isin(range(19, 24)) | df.index.hour.isin(range(0, 7)), "load_kw"] = np.nan
    with pytest.warns(UserWarning):
        d = prepare_splits("nowcast", "load", source_df=df)
    assert len(d.train) < len(pd.date_range(d.train.index.min(), d.train.index.max(), freq="h"))
    sc = sq.fit_sequence_scaler(d.train, d.feature_cols, d.target_cols)
    seq = sq.build_sequences(d.train, d.feature_cols, d.target_cols, window=24, scaler=sc)
    assert seq.shape == (len(d.train), 24, len(d.feature_cols))
    for i in (0, len(seq) // 2, len(seq) - 1):
        t0 = seq.t0[i]
        rows = seq.pos[i] + np.arange(-23, 1)
        assert (seq.times[rows] == pd.date_range(t0 - pd.Timedelta(hours=23), t0, freq="h")).all()
    assert np.isfinite(seq.X).all()  # jam yang hilang sudah diimputasi


def test_last_timestep_equals_row_features_of_t0(ds, scaler):
    # timestep terakhir jendela = fitur baris t0 itu sendiri (setelah imputasi+skala)
    seq = sq.build_sequences(ds.train, ds.feature_cols, ds.target_cols, window=6, scaler=scaler)
    expect = scaler.transform_features(ds.train[ds.feature_cols])
    np.testing.assert_allclose(seq.X[:, -1, :], expect, rtol=1e-6, atol=1e-6)


def test_batch_matches_full_materialisation(ds, scaler):
    seq = sq.build_sequences(ds.val, ds.feature_cols, ds.target_cols, window=12, scaler=scaler,
                             history=ds.train)
    idx = np.array([0, 3, len(seq) - 1])
    np.testing.assert_array_equal(seq.batch(idx), seq.X[idx])
    assert seq.batch(idx).shape == (3, 12, seq.n_features)


def test_no_future_in_window(ds, scaler):
    # anti-leakage: mengubah data SETELAH t0 tidak boleh mengubah jendela sampel t0
    seq_a = sq.build_sequences(ds.train, ds.feature_cols, ds.target_cols, window=24, scaler=scaler)
    i = 100
    t0 = seq_a.t0[i]
    corrupted = ds.train.copy()
    corrupted.loc[corrupted.index > t0, ds.feature_cols] = 1e6
    seq_b = sq.build_sequences(corrupted, ds.feature_cols, ds.target_cols, window=24, scaler=scaler)
    np.testing.assert_array_equal(seq_a.batch([i]), seq_b.batch([i]))
    assert not np.array_equal(seq_a.batch([i + 30]), seq_b.batch([i + 30]))  # yang sesudahnya memang berubah


def test_history_fills_leading_windows_and_must_be_in_the_past(ds, scaler):
    no_hist = sq.build_sequences(ds.val, ds.feature_cols, ds.target_cols, window=24, scaler=scaler)
    with_hist = sq.build_sequences(ds.val, ds.feature_cols, ds.target_cols, window=24, scaler=scaler,
                                   history=ds.train)
    assert no_hist.n_padded > 0 and with_hist.n_padded == 0
    # sampel pertama val: tanpa history jendelanya imputasi, dengan history berisi observasi train
    assert not np.array_equal(no_hist.batch([0]), with_hist.batch([0]))
    # sampel yang jauh dari awal fold tidak terpengaruh
    j = len(ds.val) - 1
    np.testing.assert_array_equal(no_hist.batch([j]), with_hist.batch([j]))
    # history yang tumpang-tindih / di masa depan ditolak
    with pytest.raises(ValueError, match="anti-leakage"):
        sq.build_sequences(ds.train, ds.feature_cols, ds.target_cols, window=24, scaler=scaler,
                           history=ds.val)


def test_scaler_fit_on_train_only(ds):
    s1 = sq.fit_sequence_scaler(ds.train, ds.feature_cols, ds.target_cols)
    bad_test = ds.test.copy()
    bad_test.loc[:, :] = 1e6
    s2 = sq.fit_sequence_scaler(ds.train, ds.feature_cols, ds.target_cols)
    np.testing.assert_array_equal(s1.x_mean, s2.x_mean)
    assert s1.y_mean == s2.y_mean and s1.y_std == s2.y_std
    # fitur train ter-standardisasi: rata-rata ~0, std ~1 (kecuali kolom konstan)
    Z = s1.transform_features(ds.train[ds.feature_cols])
    assert np.abs(Z.mean(axis=0)).max() < 1e-4
    nonconst = s1.x_std != 1.0
    np.testing.assert_allclose(Z[:, nonconst].std(axis=0), 1.0, atol=1e-4)
    # kolom konstan -> std dipaksa 1 (tidak dibagi nol). is_holiday kini terisi dari SKB 2026, jadi
    # periksa kolom yang memang konstan di data latih.
    import pandas as pd
    const = [i for i, c in enumerate(ds.feature_cols) if pd.Series(ds.train[c]).nunique(dropna=True) <= 1]
    assert all(s1.x_std[i] == 1.0 for i in const)


def test_targets_scaled_nan_kept_and_inverse(ds, scaler):
    seq = sq.build_sequences(ds.train, ds.feature_cols, ds.target_cols, window=24, scaler=scaler)
    assert np.isnan(seq.Y).sum() == (~seq.mask).sum() > 0        # NaN target tetap NaN (mask per horizon)
    np.testing.assert_array_equal(np.isfinite(seq.Y), seq.mask)
    back = scaler.inverse_transform_targets(seq.Y)
    np.testing.assert_allclose(back[seq.mask], seq.Y_raw[seq.mask], rtol=1e-5)
    np.testing.assert_allclose(seq.Y_raw, ds.train[ds.target_cols].to_numpy(), equal_nan=True)
    # target train ter-skala: rata-rata ~0, std ~1
    assert abs(np.nanmean(seq.Y)) < 1e-4 and abs(np.nanstd(seq.Y) - 1) < 1e-4


def test_without_scaler_keeps_nan(ds):
    seq = sq.build_sequences(ds.train, ds.feature_cols, ds.target_cols, window=24)
    assert np.isnan(seq.X).any()  # jam 04-05 hilang -> NaN (hanya untuk inspeksi)


def test_build_all_sequences(ds):
    scaler, seqs = sq.build_all_sequences(ds, window=24)
    assert set(seqs) == {"train", "val", "test"}
    assert seqs["val"].n_padded == 0 and seqs["test"].n_padded == 0
    assert seqs["train"].n_padded > 0  # awal data memang tidak punya riwayat
    for name, s in seqs.items():
        assert len(s) == len(getattr(ds, name)) and s.shape[1:] == (24, len(ds.feature_cols))
    assert "sampel" in seqs["train"].describe()


def test_validation_errors(ds, scaler):
    with pytest.raises(ValueError, match="window"):
        sq.build_sequences(ds.train, ds.feature_cols, ds.target_cols, window=0)
    with pytest.raises(KeyError):
        sq.build_sequences(ds.train, ds.feature_cols + ["tidak_ada"], ds.target_cols)
    with pytest.raises(ValueError, match="scaler"):
        sq.build_sequences(ds.train, list(reversed(ds.feature_cols)), ds.target_cols, scaler=scaler)
