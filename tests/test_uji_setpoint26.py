"""Tes alat analisis uji setpoint 26 °C dan koreksi jam logger (data sintetis, tanpa berkas asli)."""
import json

import numpy as np
import pandas as pd

from shadow import logger_koreksi_jam as kj
from shadow import uji_setpoint26 as u26


def _logger(tmp_path):
    rows = []
    for day in pd.date_range("2026-11-09", "2026-12-06", freq="D"):
        kerja = day.dayofweek < 5
        uji = day >= pd.Timestamp("2026-11-30")
        for k in range(24 * 6):
            ts = day + pd.Timedelta(minutes=10 * k)
            ac = kerja and 6 <= ts.hour < 17
            t = ((25.6 if uji else 26.0) - 0.1 * (day.day % 3)) if ac else 28.0
            rows.append((ts, t, 50.0 if ac else 70.0, 900.0))
    p = tmp_path / "logger.csv"
    pd.DataFrame(rows, columns=["ts", "t", "rh", "co2"]).to_csv(p, index=False)
    return p


def _cuaca(tmp_path, sampai="2026-12-06 23:00"):
    jam = pd.date_range("2026-11-01", sampai, freq="h")
    w = pd.DataFrame({"YEAR": jam.year, "MO": jam.month, "DY": jam.day, "HR": jam.hour,
                      "T2M": 29.0 + 0.1 * (jam.day % 3), "ALLSKY_SFC_SW_DWN": 300.0})
    p = tmp_path / "nasa.csv"
    w.to_csv(p, index=False)
    return p


def test_ringkasan_dan_keluaran(tmp_path):
    res = u26.jalankan(_logger(tmp_path), _cuaca(tmp_path), tmp_path / "out")
    B, U = res["baseline_setpoint_ob"], res["uji_setpoint26"]
    assert B["n_hari"] == 8 and U["n_hari"] == 5          # 10-19 Nov hari kerja, 30 Nov-4 Des
    assert abs(B["t_ruang_c"] - 25.9) < 0.1 and abs(U["t_ruang_c"] - 25.5) < 0.1
    assert U["nyaman_pct"] == 100.0 and B["lebih_kjam_per_hari"] == 0.0
    assert U["t_luar_c"] is not None and U["hari_tanpa_cuaca_lengkap"] == [] and U["n_hari_dengan_cuaca"] == 5
    assert res["koreksi_suhu_luar"]["r"] is not None
    k = res["koreksi_suhu_luar"]
    assert k["tersedia"] and k["pengaruh_setpoint26_c"] < 0
    assert (tmp_path / "out" / "per_hari.csv").exists()
    assert json.loads((tmp_path / "out" / "ringkasan.json").read_text(encoding="utf-8"))["periode"]["uji"][0] == "2026-11-30"


def test_cuaca_belum_lengkap(tmp_path):
    res = u26.jalankan(_logger(tmp_path), _cuaca(tmp_path, "2026-11-21 23:00"), tmp_path / "out")
    assert res["uji_setpoint26"]["t_luar_c"] is None and res["uji_setpoint26"]["selisih_ruang_luar_c"] is None
    assert len(res["uji_setpoint26"]["hari_tanpa_cuaca_lengkap"]) == 5
    assert res["koreksi_suhu_luar"]["tersedia"] is False
    assert res["data_cuaca_sampai"].startswith("2026-11-21T23")


def test_koreksi_jam_logger(tmp_path):
    ts = list(pd.date_range("2026-11-24 05:00", periods=6, freq="10min")) + \
         list(pd.date_range("2026-11-22 03:00", periods=4, freq="10min"))
    df = pd.DataFrame({"ts": ts, "t": 26.0, "rh": 55.0, "co2": [800.0] * 9 + [0.0], "position": range(1, 11)})
    lo = kj.cari_lompatan(df)
    assert len(lo) == 1 and lo[0]["position"] == 7 and lo[0]["jenis"] == "jam mundur"
    d = kj.koreksi(df, from_pos=7, shift_min=2 * 24 * 60 + 3 * 60 + 20)
    assert d["ts"].is_monotonic_increasing and len(d) == 9            # baris CO2 = 0 dibuang
    assert d["ts"].iloc[6] == pd.Timestamp("2026-11-24 06:20")
