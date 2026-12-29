"""Uji fungsi ringkasan KPI MPC dan evaluasi model ruang (data sintetis, tanpa menjalankan MPC)."""
import numpy as np
import pandas as pd
import pytest

from shadow import evaluasi_kpi_mpc as ek
from shadow import evaluasi_model_ruang as em


def test_acceptance_dan_ramp(tmp_path):
    p = tmp_path / "d.csv"
    pd.DataFrame({"aksi": ["setujui"] * 3 + ["ubah"] * 5 + ["tolak"] * 2}).to_csv(p, index=False)
    a = ek.acceptance(str(p))
    assert a["n"] == 10 and a["setujui"]["k"] == 3 and a["setujui_saat_ac_menyala"]["n"] == 8
    lo, hi = a["setujui"]["ci95_pct"]
    assert lo < 30 < hi
    t = pd.date_range("2026-11-10 04:00", periods=6, freq="1h")
    df = pd.DataFrame({"t": t, "setpoint_rekomendasi": [26, 26, 25, 24.5, 26, 26]})
    r = ek.ramp_stats(df)
    assert r["maks_c_per_jam"] == pytest.approx(1.5) and r["pelanggaran"] == 0 and r["n"] == 5


def test_compare_memakai_setpoint_ob_terdekat():
    t = pd.date_range("2026-11-10 07:00", periods=4, freq="1h").append(pd.date_range("2026-11-11 07:00", periods=4, freq="1h"))
    df = pd.DataFrame({"t": t, "setpoint_aktual": [22.0] * 8})
    for k in ("energi_kwh", "puncak_kw", "biaya_rp", "langgar_kjam"):
        df[f"mpc_{k}"] = 1.0
        for s in (20, 22, 24, 26):
            df[f"sp{s}_{k}"] = 3.0 if s == 22 else 9.0
    c = ek.compare(df)
    assert c["energi_kwh"]["ob_rata"] == 3.0 and c["energi_kwh"]["selisih_rata"] == -2.0


def test_room_forecast_l0_terhadap_persistensi(tmp_path):
    t = pd.date_range("2026-11-10 04:00", periods=13, freq="1h").append(pd.date_range("2026-11-11 04:00", periods=13, freq="1h"))
    rng = np.random.default_rng(0)
    temp = 26 + np.sin(np.arange(len(t)) / 3)
    nxt = np.r_[temp[1:], np.nan]
    pd.DataFrame({"t": t, "suhu_ruang_terukur_c": temp, "prediksi_suhu_c": nxt + rng.normal(0, 0.02, len(t))}).to_csv(
        tmp_path / "l0.csv", index=False)
    r = em.room_forecast_l0(str(tmp_path / "l0.csv"))["suhu_c"]
    assert r["model"]["mae"] < r["persistensi"]["mae"]
    assert r["n_pasangan"] == 24 and r["n_hari"] == 2
