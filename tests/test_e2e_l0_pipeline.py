"""Uji end-to-end (tracker 3.8): logger asli -> cuaca terukur -> MPC -> keluaran L0, satu panggilan, tanpa intervensi."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from shadow import hashing, l0_dataset as l0
from shadow.run_l0 import run_l0

REAL = Path(__file__).resolve().parents[1] / "ai_forecast" / "data" / "raw" / "indoor_logger" / "CHA01001.XLS"


def _nasa_csv(path, start="2026-10-05", end="2026-10-21 23:00"):
    idx = pd.date_range(start, end, freq="1h")
    h = idx.hour.to_numpy()
    pd.DataFrame({
        "YEAR": idx.year, "MO": idx.month, "DY": idx.day, "HR": idx.hour,
        "T2M": 27 + 4 * np.sin((h - 9) / 24 * 2 * np.pi), "RH2M": 75 - 10 * np.sin((h - 9) / 24 * 2 * np.pi),
        "ALLSKY_SFC_SW_DWN": np.clip(800 * np.sin((h - 6) / 12 * np.pi), 0, None), "WS10M": 2.0,
    }).to_csv(path, index=False)


@pytest.mark.skipif(not REAL.exists(), reason="CHA01001.XLS tidak ada di repo")
def test_e2e_real_logger_to_l0(tmp_path):
    from ai_forecast.mpc_adapter import _load_nasa, isolated_precooling_config
    from precooling.service import PrecoolingEngineService

    w = tmp_path / "nasa.csv"
    _nasa_csv(w)
    _load_nasa.cache_clear()
    with isolated_precooling_config(tmp_path / "cfg"):
        svc = PrecoolingEngineService(output_dir=str(tmp_path / "out"))
        s = run_l0(REAL, w, "2026-10-13", "2026-10-15", tmp_path / "l0", service=svc, first_hour=6, last_hour=8)
    ds = pd.read_csv(tmp_path / "l0" / "l0_replay.csv", parse_dates=["t", "last_obs_time"])
    assert list(ds.columns) == l0.L0_COLUMNS
    assert s["n_steps"] == 9 and s["n_recommendations"] == 9
    assert set(ds["mode"]) == {"replay"}
    assert (ds["last_obs_time"] <= ds["t"]).all()                       # tidak ada data masa depan
    assert (ds["source_sha256"] == hashing.sha256_file(REAL)).all()      # hash berkas tercatat
    assert ds["setpoint_rekomendasi"].between(18, 28).all()
    assert s["safety"]["range_violations"] == 0 and s["safety"]["rate_check"] == "diperiksa"
    assert json.loads((tmp_path / "l0" / "summary_replay.json").read_text())["logger_sha256"] == s["logger_sha256"]


def test_run_l0_refuses_weekend_only_range(tmp_path):
    w = tmp_path / "nasa.csv"
    _nasa_csv(w)
    with pytest.raises(ValueError):
        run_l0(REAL, w, "2026-10-17", "2026-10-18", tmp_path / "l0")   # Sabtu-Minggu


def test_friday_is_not_a_working_day(tmp_path):
    w = tmp_path / "nasa.csv"
    _nasa_csv(w)
    with pytest.raises(ValueError):
        run_l0(REAL, w, "2026-10-16", "2026-10-18", tmp_path / "l0")   # Jumat-Minggu (Jumat tidak WFO)
