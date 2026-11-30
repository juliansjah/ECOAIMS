"""Tes shadow/l0_scheduler.py (penjadwal L0 live, tracker 3.5)."""

import json
import os
import time

import pandas as pd
import pytest

from shadow import l0_scheduler as sch


@pytest.fixture
def folders(tmp_path, monkeypatch):
    lg = tmp_path / "logger"
    lg.mkdir()
    (lg / "CHA01001_lama.XLS").write_text("lama")
    os.utime(lg / "CHA01001_lama.XLS", (time.time() - 3600, time.time() - 3600))
    (lg / "CHA01001_baru.XLS").write_text("baru")
    (lg / "~$CHA01001_kunci.XLS").write_text("berkas kunci Excel")
    wx = tmp_path / "aws.csv"
    wx.write_text("YEAR,MO,DY,HR,T2M\n")
    idx = pd.date_range("2026-11-10 00:00", "2026-11-30 16:00", freq="10min")
    monkeypatch.setattr(sch.il, "read_logger", lambda p: pd.DataFrame({"temp_c": 26.0}, index=idx))
    return {"lg": lg, "wx": wx, "out": tmp_path / "results" / "l0_live_krke"}


def _fake_runner(calls, passes=True, rc=0):
    def run(argv):
        calls.append(argv)
        out = argv[argv.index("--out") + 1]
        json.dump({"n_steps": 130, "n_recommendations": 128, "safety": {"passes": passes}},
                  open(os.path.join(out, "summary_live.json"), "w"))
        return rc
    return run


def test_berkas_terbaru_dipilih_dan_berkas_kunci_diabaikan(folders):
    assert sch.newest_file(folders["lg"], sch.LOGGER_PATTERNS).name == "CHA01001_baru.XLS"
    assert sch.newest_file(folders["wx"], sch.WEATHER_PATTERNS) == folders["wx"]
    with pytest.raises(FileNotFoundError):
        sch.newest_file(folders["lg"] / "tidak_ada", sch.LOGGER_PATTERNS)


def test_jendela_14_hari_terakhir(folders):
    assert sch.window_from_logger(folders["lg"] / "CHA01001_baru.XLS", 14) == ("2026-11-17", "2026-11-30")
    assert sch.window_from_logger(folders["lg"] / "CHA01001_baru.XLS", 60) == ("2026-11-10", "2026-11-30")


def test_run_mode_live_lalu_dilewati_bila_berkas_sama(folders):
    calls = []
    r = sch.run_once(folders["lg"], folders["wx"], folders["out"], 14, ["--params", "krke_aws"],
                     runner=_fake_runner(calls))
    assert r["status"] == "ran" and r["n_recommendations"] == 128 and r["passes"] is True
    argv = calls[0]
    assert argv[argv.index("--mode") + 1] == "live" and argv[-2:] == ["--params", "krke_aws"]
    assert argv[argv.index("--logger") + 1].endswith("CHA01001_baru.XLS")
    r2 = sch.run_once(folders["lg"], folders["wx"], folders["out"], 14, runner=_fake_runner(calls))
    assert r2["status"] == "skipped" and len(calls) == 1
    r3 = sch.run_once(folders["lg"], folders["wx"], folders["out"], 14, force=True, runner=_fake_runner(calls))
    assert r3["status"] == "ran" and len(calls) == 2
    # berkas logger berubah -> dihitung ulang
    (folders["lg"] / "CHA01001_baru.XLS").write_text("baru + data hari ini")
    assert sch.run_once(folders["lg"], folders["wx"], folders["out"], 14, runner=_fake_runner(calls))["status"] == "ran"
    log = pd.read_csv(folders["out"] / "scheduler_log.csv")
    assert list(log["status"]) == ["ran", "skipped", "ran", "ran"]


def test_galat_dicatat_tanpa_menghentikan(folders, tmp_path):
    r = sch.run_once(tmp_path / "kosong", folders["wx"], folders["out"], runner=_fake_runner([]))
    assert r["status"] == "error" and "FileNotFoundError" in r["catatan"]
    def boom(argv):
        raise RuntimeError("engine mati")
    r = sch.run_once(folders["lg"], folders["wx"], folders["out"], runner=boom)
    assert r["status"] == "error" and "engine mati" in r["catatan"]


def test_main_berulang(folders, monkeypatch):
    calls, sleeps = [], []
    monkeypatch.setattr(sch, "run_once", lambda *a, **k: calls.append(k.get("force")) or {"status": "ran"})
    rc = sch.main(["--logger-dir", str(folders["lg"]), "--weather", str(folders["wx"]), "--out",
                   str(folders["out"]), "--every-minutes", "60", "--force", "--params", "krke_aws"],
                  sleep=sleeps.append, max_loops=3)
    assert rc == 0 and calls == [True, False, False] and sleeps == [3600, 3600]


def test_hari_tanpa_cuaca_nasa_dilewati(folders, tmp_path):
    nasa = tmp_path / "nasa.csv"
    rows = [[2026, 11, d, h, 26.0] for d in range(1, 28) for h in range(24)] + [[2026, 11, 28, h, 26.0] for h in range(10)]
    pd.DataFrame(rows, columns=["YEAR", "MO", "DY", "HR", "T2M"]).to_csv(nasa, index=False)
    assert sch.weather_last_day(nasa) == "2026-11-27"
    calls = []
    r = sch.run_once(folders["lg"], nasa, folders["out"], 14, runner=_fake_runner(calls))
    assert (r["start"], r["end"]) == ("2026-11-17", "2026-11-27")
    assert sch.weather_last_day(folders["wx"]) is None              # format lain: tidak dipotong
