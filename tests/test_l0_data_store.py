"""Unggah data L0 live dari tab L0 Shadow (shadow/l0_data_store.py dan endpoint /api/v1/l0/data/*)."""
import base64
import sys

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from shadow import l0_data_store as st
from tests.test_shadow_l0 import _logger_text


def _b64(text: str) -> str:
    return "data:text/csv;base64," + base64.b64encode(text.encode()).decode()


def _logger_b64(n=30):
    t = list(pd.date_range("2026-11-25 07:00", periods=n, freq="10min"))
    return _b64(_logger_text(t, [55.0] * n, [26.0 + 0.1 * (i % 3) for i in range(n)], [800] * n))


def _nasa_csv(start, hours):
    t = pd.date_range(start, periods=hours, freq="1h")
    df = pd.DataFrame({"YEAR": t.year, "MO": t.month, "DY": t.day, "HR": t.hour, "T2M": 27.0, "RH2M": 80.0, "PS": 99.0})
    return df.to_csv(index=False)


def test_logger_valid_disimpan_dan_nama_tidak_menimpa(tmp_path):
    a = st.save_logger("CHA01001.XLS", _logger_b64(), base=tmp_path)
    b = st.save_logger("CHA01001.XLS", _logger_b64(), base=tmp_path)
    assert a["n_baris"] == 30 and a["kolom"] == ["temp_c", "rh_pct", "co2_ppm"]
    assert a["berkas"] != b["berkas"] and len(list((tmp_path / "logger_live").iterdir())) == 2


def test_logger_tidak_valid_ditolak(tmp_path):
    with pytest.raises(st.StoreError):
        st.save_logger("data.csv", _b64("a,b\n1,2\n"), base=tmp_path)
    with pytest.raises(st.StoreError):
        st.save_logger("data.pdf", _logger_b64(), base=tmp_path)
    assert not (tmp_path / "logger_live").exists() or not any((tmp_path / "logger_live").iterdir())


def test_nasa_digabung_baris_2024_dibuang_dan_dicadangkan(tmp_path):
    st.save_nasa("lama.csv", _b64(_nasa_csv("2026-11-20 00:00", 48)), base=tmp_path)
    r = st.save_nasa("baru.csv", _b64(_nasa_csv("2024-12-31 22:00", 2) .replace("YEAR", "YEAR", 1)
                                      + _nasa_csv("2026-11-21 00:00", 72).split("\n", 1)[1]), base=tmp_path)
    p = st.paths(tmp_path)["nasa"]
    df = pd.read_csv(p)
    t = pd.to_datetime(dict(year=df.YEAR, month=df.MO, day=df.DY, hour=df.HR))
    assert r["baris_2024_dibuang"] == 2 and t.min() == pd.Timestamp("2026-11-20 00:00")
    assert t.max() == pd.Timestamp("2026-11-23 23:00") and t.is_unique
    assert p.with_suffix(".csv.bak").exists()


def test_nasa_tanpa_kolom_wajib_atau_hanya_2024_ditolak(tmp_path):
    with pytest.raises(st.StoreError, match="kolom NASA"):
        st.save_nasa("x.csv", _b64("YEAR,MO\n2026,11\n"), base=tmp_path)
    with pytest.raises(st.StoreError, match="data model"):
        st.save_nasa("x.csv", _b64(_nasa_csv("2024-06-01 00:00", 24)), base=tmp_path)


def test_formulir_valid_dan_tidak_valid(tmp_path):
    ok = "tanggal,jam,zona,aksi,setpoint_c,mode\n2026-11-26,06:05,floor2_a,nyala,26,cool\n"
    r = st.save_formulir("formulir.csv", _b64(ok), base=tmp_path)
    assert r["n_kejadian"] == 1 and st.paths(tmp_path)["formulir"].exists()
    with pytest.raises(st.StoreError):
        st.save_formulir("formulir.csv", _b64("tanggal,jam\n2026-11-26,06:05\n"), base=tmp_path)


def test_status_dan_argumen_penjadwal(tmp_path):
    st.save_logger("CHA01001.XLS", _logger_b64(), base=tmp_path)
    s = st.data_status(tmp_path)
    assert s["logger"]["berkas_terbaru"] == "CHA01001.XLS" and s["nasa"].get("ada") is False
    argv = st.scheduler_argv(tmp_path / "results", base=tmp_path)
    assert argv[:3] == [sys.executable, "-m", "shadow.l0_scheduler"]
    assert "--temp-forecast" in argv and "nasa_model" in argv and "--ac-log" not in argv


def test_job_berjalan_dan_selesai(tmp_path):
    r = st.start_job("uji", [sys.executable, "-c", "print('halo')"], tmp_path)
    assert r["status"] in ("berjalan", "selesai")
    st._JOBS["uji"]["proc"].wait(timeout=30)
    s = st.job_status("uji")
    assert s["status"] == "selesai" and "halo" in s["log_akhir"]


def test_endpoint_unggah(tmp_path, monkeypatch):
    monkeypatch.setenv("ECOAIMS_L0_DATA_DIR", str(tmp_path))
    from api.routes.l0_dashboard import router
    app = FastAPI(); app.include_router(router)
    c = TestClient(app)
    r = c.post("/api/v1/l0/data/upload", json={"kind": "logger", "filename": "CHA01001.XLS", "content": _logger_b64()})
    assert r.status_code == 200 and r.json()["n_baris"] == 30
    bad = c.post("/api/v1/l0/data/upload", json={"kind": "nasa", "filename": "x.csv", "content": _b64("a\n1\n")})
    assert bad.status_code == 400
    assert c.get("/api/v1/l0/data/status").json()["logger"]["jumlah_berkas"] == 1
