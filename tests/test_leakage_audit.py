"""Tes audit kebocoran (ai_forecast/audit/leakage_audit.py), termasuk KONTROL POSITIF:
kebocoran yang sengaja disisipkan harus terdeteksi, supaya hasil LULUS bisa dipercaya."""

import numpy as np
import pandas as pd
import pytest

from ai_forecast.audit import leakage_audit as la


def _load_src(days=70, seed=1):
    idx = pd.date_range("2026-04-21 00:00", periods=24 * days, freq="h")
    rng = np.random.default_rng(seed)
    base = np.where((idx.hour >= 7) & (idx.hour < 16) & (idx.dayofweek < 4), 12.0, 3.0)
    return pd.DataFrame({"load_kw": base + rng.normal(0, 1, len(idx)), "n_samples": 60.0}, index=idx)


def _status(au, layer):
    return {c.status for c in au.checks if c.layer == layer}


def test_dataset_bersih_lulus_L1_L2_L3():
    au = la.Audit()
    la.audit_dataset(au, "dayahead", "load", source_df=_load_src(), n_cuts=2)
    assert _status(au, "L1") == {la.LULUS}
    assert _status(au, "L2") == {la.LULUS}
    assert _status(au, "L3") == {la.LULUS}


def test_kontrol_positif_fitur_bocor_terdeteksi(monkeypatch):
    """Satu fitur diganti nilai 1 jam ke depan -> L3 harus GAGAL."""
    import ai_forecast.features.targets as tg
    from ai_forecast.features.forecast_schema import feature_columns
    real = tg.engineer_features
    col = feature_columns("dayahead", "load")[0]

    def leaky(df, task, variable, **kw):
        X = real(df, task, variable, **kw)
        y = df["load_kw"].reindex(X.index)
        X[col] = y.shift(-1)          # masa depan!
        return X
    monkeypatch.setattr(tg, "engineer_features", leaky)
    au = la.Audit()
    la.audit_dataset(au, "dayahead", "load", source_df=_load_src(), n_cuts=2)
    assert _status(au, "L3") == {la.GAGAL}


def test_kontrol_positif_tanpa_embargo_terdeteksi(monkeypatch):
    import ai_forecast.features.datasets as dsm
    real = dsm.split_data
    monkeypatch.setattr(dsm, "split_data", lambda data, task=None: real(data, task=task, embargo_h=0))
    au = la.Audit()
    la.audit_dataset(au, "dayahead", "load", source_df=_load_src(), n_cuts=1)
    l1 = [c for c in au.checks if c.layer == "L1" and "embargo" in c.name]
    assert l1 and l1[0].status == la.GAGAL


def test_fold_finetune_berembargo():
    from ai_forecast.finetune.aws_finetune import finetune_folds
    idx = pd.date_range("2025-01-01", "2026-03-01", freq="h")
    data = pd.DataFrame({"x": 1.0}, index=idx)
    f = finetune_folds(data, "dayahead")
    H = pd.Timedelta(hours=24)
    assert f["train"].index.max() + H < f["val"].index.min()
    assert f["val"].index.max() + H < f["select"].index.min()
    assert f["select"].index.max() + H < f["test"].index.min()
    assert f["test"].index.min() == pd.Timestamp("2026-01-01")
    assert len(f["fine_tune"]) == len(f["train"]) + len(f["val"]) + len(f["select"])


def test_l7_deteksi_pembacaan_masa_depan(tmp_path):
    run = tmp_path / "r1"
    run.mkdir()
    pd.DataFrame({"t": ["2026-11-02 04:00:00", "2026-11-02 05:00:00"],
                  "last_obs_time": ["2026-11-02 03:54:00", "2026-11-02 05:04:00"]}).to_csv(run / "l0_replay.csv", index=False)
    au = la.Audit()
    la.audit_l0(au, results_dir=tmp_path)
    assert [c.status for c in au.checks] == [la.GAGAL]


def test_perturb_hanya_sesudah_T():
    df = _load_src(5)
    T = df.index[50]
    p = la._perturb_after(df, T)
    assert df.loc[:T].equals(p.loc[:T])
    assert not np.allclose(df.loc[df.index > T, "load_kw"], p.loc[p.index > T, "load_kw"])


def test_markdown_dan_main_tanpa_berkas(tmp_path, monkeypatch):
    au = la.Audit()
    au.add("L1", "contoh", True, "ok")
    assert "| L1 | contoh | LULUS | ok |" in la.to_markdown(au)
