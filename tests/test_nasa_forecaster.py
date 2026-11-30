"""Peramal suhu luar dari model NASA (L0/L1 setelah AWS berhenti)."""
import numpy as np
import pandas as pd
import pytest

from ai_forecast.nasa_forecaster import ARTIFACTS, NASAForecaster

NASA = ARTIFACTS.parent / "data" / "S_2006_2024.csv"
pytestmark = pytest.mark.skipif(not (ARTIFACTS / "model5_mlp" / "dayahead_temp.joblib").exists() or not NASA.exists(),
                                reason="artefak model5_mlp atau data NASA tidak ada")


@pytest.fixture(scope="module")
def nasa_csv(tmp_path_factory):
    raw = pd.read_csv(NASA).tail(24 * 40).copy()
    raw.loc[raw.index[-24 * 10:], ["ALLSKY_SFC_SW_DWN", "CLRSKY_SFC_SW_DWN"]] = np.nan   # radiasi tertunda
    p = tmp_path_factory.mktemp("nasa") / "nasa.csv"
    raw.to_csv(p, index=False)
    return p, raw


def _t0(raw, back_h=72):
    r = raw.iloc[-back_h]
    return pd.Timestamp(year=int(r.YEAR), month=int(r.MO), day=int(r.DY), hour=int(r.HR))


def test_ramalan_24_jam_terisi_walau_radiasi_kosong(nasa_csv):
    p, raw = nasa_csv
    f = NASAForecaster(p)
    t0 = _t0(raw)
    s = f.forecast_from(t0)
    assert len(s) == 24 and s.index[0] == t0 + pd.Timedelta(hours=1)
    assert np.isfinite(s.to_numpy()).all() and s.between(15, 40).all()
    assert "NASA" in f.name


def test_hanya_memakai_data_sampai_t0(nasa_csv, tmp_path):
    p, raw = nasa_csv
    t0 = _t0(raw)
    a = NASAForecaster(p).forecast_from(t0)
    ts = pd.to_datetime(dict(year=raw.YEAR, month=raw.MO, day=raw.DY, hour=raw.HR))
    ubah = raw.copy()
    ubah.loc[(ts > t0).to_numpy(), "T2M"] += 10.0          # masa depan diubah, ramalan tidak boleh berubah
    q = tmp_path / "ubah.csv"
    ubah.to_csv(q, index=False)
    b = NASAForecaster(q).forecast_from(t0)
    assert np.allclose(a.to_numpy(), b.to_numpy())


def test_call_mengikuti_langkah(nasa_csv):
    p, raw = nasa_csv
    t0 = _t0(raw)
    steps = pd.date_range(t0 + pd.Timedelta(hours=1), periods=8, freq="1h")
    out = NASAForecaster(p)(t0, steps)
    assert list(out.index) == list(steps) and out.notna().all()
