"""Test item 3.30 -- perangkat L0/replay (shadow/).

Berkas logger sintetis meniru format CHA01001 asli persis (teks TSV, pemisah baris CR, nilai
ber-nol depan, satuan di tiap baris). Satu test memakai berkas asli bila ada di repo.
"""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from shadow import ac_event_log as ev
from shadow import hashing, indoor_logger as il, l0_dataset as l0

REAL = Path(__file__).resolve().parents[1] / "ai_forecast" / "data" / "raw" / "indoor_logger" / "CHA01001.XLS"
HEADER = "Position\tDate\tTime\tCh1_Value\tCh1_Unit\tCh2_Value\tCh2_unit\tCh3_Value\tCh3_unit"


def _logger_text(times, rh, temp, co2, order=("RH", "T", "CO2")):
    units = {"RH": "       %RH", "T": "  DEGREE C", "CO2": "       PPM"}
    vals = {"RH": [f"  {v:08.1f}" for v in rh], "T": [f"  {v:08.1f}" for v in temp], "CO2": [f"  {int(v):08d}" for v in co2]}
    lines = [HEADER]
    for i, t in enumerate(times):
        parts = [f"{i + 1:05d}", t.strftime("%Y/%m/%d"), t.strftime("%H:%M:%S")]
        for ch in order:
            parts += [vals[ch][i], units[ch]]
        lines.append("\t".join(parts))
    return "\r".join(lines) + "\r"


@pytest.fixture()
def logger_file(tmp_path):
    t1 = list(pd.date_range("2026-10-12 09:23:50", periods=30, freq="10min"))
    t2 = list(pd.date_range(t1[-1] + pd.Timedelta(minutes=60), periods=20, freq="10min"))   # celah 5 sampel
    t3 = list(pd.date_range(t2[-1] + pd.Timedelta(minutes=7), periods=10, freq="10min"))    # restart (7 menit)
    times = t1 + t2 + t3
    rh = [48.0 + 0.1 * (i % 2) for i in range(len(times))]   # variasi kecil: bukan sensor macet (3.9)
    rh[len(t1)] = 62.0                          # lonjakan sesudah celah
    p = tmp_path / "CHA99999.XLS"
    p.write_bytes(_logger_text(times, rh, [26.5] * len(times), [900] * len(times)).encode("ascii"))
    return p


# --- pembaca logger ----------------------------------------------------------------
def test_read_logger_cr_lines_and_units(logger_file):
    df = il.read_logger(logger_file)
    assert len(df) == 60 and list(df.columns[:3]) == ["rh_pct", "temp_c", "co2_ppm"]
    assert df.index[0] == pd.Timestamp("2026-10-12 09:23:50")
    assert df["temp_c"].iloc[0] == 26.5 and df["co2_ppm"].iloc[0] == 900.0


def test_channels_detected_by_unit_not_position(tmp_path):
    times = pd.date_range("2026-10-12", periods=3, freq="10min")
    p = tmp_path / "x.XLS"
    p.write_text(_logger_text(times, [50, 51, 52], [25, 26, 27], [600, 610, 620], order=("CO2", "T", "RH")))
    df = il.read_logger(p)
    assert df["rh_pct"].tolist() == [50, 51, 52] and df["co2_ppm"].tolist() == [600, 610, 620]


def test_unknown_or_mixed_unit_rejected(tmp_path):
    times = pd.date_range("2026-10-12", periods=2, freq="10min")
    txt = _logger_text(times, [50, 51], [25, 26], [600, 610])
    p = tmp_path / "bad.XLS"
    p.write_text(txt.replace("DEGREE C", "KELVIN  ", 1))
    with pytest.raises(il.LoggerFormatError):
        il.read_logger(p)


def test_quality_report_gap_restart_spike(logger_file):
    r = il.quality_report(il.read_logger(logger_file))
    assert len(r["gaps"]) == 1 and r["gaps"][0]["missing_samples"] == 5
    assert r["gap_pct"] == pytest.approx(100 * 5 / 65, abs=0.01)
    assert r["passes_gap_limit"] is False
    assert len(r["restarts"]) == 1 and r["restarts"][0]["interval_min"] == 7.0
    assert r["suspect_after_restart"][0]["value"] == 62.0
    assert r["gaps_without_cause"] == 1
    assert list(il.gaps_table(r).columns)[-1] == "penyebab"


@pytest.mark.skipif(not REAL.exists(), reason="berkas asli CHA01001.XLS tidak ada di repo")
def test_real_cha01001_file():
    df = il.read_logger(REAL)
    r = il.quality_report(df)
    assert r["n_samples"] == 1283 and r["start"] == "2026-10-12T09:23:50"
    assert r["missing_samples"] == 42 and not r["passes_gap_limit"]
    manifest = REAL.parent / "manifest.json"
    if manifest.exists():
        assert hashing.verify_manifest(manifest) == []


# --- hash ----------------------------------------------------------------------------
def test_copy_raw_and_manifest(logger_file, tmp_path):
    rec = hashing.copy_raw(logger_file, tmp_path / "raw")
    copy = tmp_path / "raw" / logger_file.name
    assert copy.read_bytes() == logger_file.read_bytes()
    assert rec["sha256"] == hashing.sha256_file(logger_file)
    hashing.write_manifest([copy], tmp_path / "raw" / "manifest.json")
    assert hashing.verify_manifest(tmp_path / "raw" / "manifest.json") == []
    copy.write_bytes(copy.read_bytes() + b"x")                      # dibuka lalu disimpan ulang
    assert hashing.verify_manifest(tmp_path / "raw" / "manifest.json")
    with pytest.raises(FileExistsError):
        hashing.copy_raw(logger_file, tmp_path / "raw")


# --- formulir OB -----------------------------------------------------------------------
def _events(rows):
    return ev.validate_events(pd.DataFrame(rows, columns=["tanggal", "jam", "zona", "aksi", "setpoint_c", "mode",
                                                          "pencatat", "foto", "catatan"]))


def test_event_validation_messages():
    with pytest.raises(ev.EventLogError) as e:
        _events([["2026-10-20", "06:05", "floor9_x", "nyala", None, "cool", "OB", None, None]])
    assert "zona" in str(e.value) and "setpoint wajib" in str(e.value)


def test_ac_state_uses_only_past_events():
    e = _events([["2026-10-20", "06:05", "floor2_a", "nyala", 25, "cool", "OB", "f1.jpg", None],
                 ["2026-10-20", "10:00", "floor2_a", "ubah_setpoint", 24, "cool", "Budi", None, None],
                 ["2026-10-20", "16:30", "floor2_a", "mati", None, None, "Budi", None, None]])
    t = pd.to_datetime(["2026-10-20 06:00", "2026-10-20 06:05", "2026-10-20 09:59", "2026-10-20 12:00", "2026-10-20 17:00"])
    s = ev.ac_state_at(e, "floor2_a", t)
    assert s["ac_status"].tolist() == ["unknown", "on", "on", "on", "off"]
    assert s["setpoint_aktual"].tolist()[1:4] == [25.0, 25.0, 24.0]
    assert np.isnan(s["setpoint_aktual"].iloc[0]) and np.isnan(s["setpoint_aktual"].iloc[4])
    assert ev.ac_state_at(e, "floor2_c", t)["ac_status"].eq("unknown").all()


def test_template_roundtrip_and_occupancy_must_be_aggregate(tmp_path):
    from openpyxl import load_workbook
    p = ev.write_template(tmp_path / "formulir.xlsx")
    wb = load_workbook(p)
    assert wb.sheetnames == ["Catatan_AC", "Okupansi_Harian", "Petunjuk"]
    wb["Catatan_AC"].append(["2026-10-20", "06:05", "floor2_a", "nyala", 25, "cool", "OB", None, None])
    wb["Okupansi_Harian"].append(["2026-10-20", "floor2_a", 22])
    wb.save(p)
    assert len(ev.read_events(p)) == 1
    assert ev.read_occupancy(p)["jumlah_orang"].tolist() == [22]
    bad = tmp_path / "occ.csv"
    pd.DataFrame({"tanggal": ["2026-10-20"], "zona": ["floor2_a"], "jumlah_orang": [1], "nama": ["X"]}).to_csv(bad, index=False)
    with pytest.raises(ev.EventLogError):
        ev.read_occupancy(bad)


# --- replay & dataset L0 ------------------------------------------------------------------
def test_replay_recommender_never_sees_future(logger_file):
    indoor = il.read_logger(logger_file)
    seen = []

    def rec(t0, obs):
        assert obs.index.max() <= t0
        seen.append(len(obs))
        return {"setpoint_rekomendasi": 25.0, "prediksi_energi_kwh": 1.0, "prediksi_suhu_ruang_c": 26.0}

    times = pd.date_range("2026-10-12 10:00", periods=5, freq="1h")
    df = l0.build_l0_dataset(times, indoor, rec, mode="replay", source_sha256="abc")
    assert seen == sorted(seen) and df["n_obs_used"].tolist() == seen
    assert (pd.to_datetime(df["last_obs_time"]) <= df["t"]).all()
    assert set(df["mode"]) == {"replay"} and list(df.columns) == l0.L0_COLUMNS
    with pytest.raises(ValueError):
        l0.build_l0_dataset(times, indoor, rec, mode="uji")


def test_save_refuses_mixing_modes(tmp_path):
    base = {c: [np.nan] for c in l0.L0_COLUMNS}
    a = pd.DataFrame({**base, "t": [pd.Timestamp("2026-10-20 08:00")], "mode": ["replay"]})
    b = a.assign(mode="live")
    p = tmp_path / "l0.csv"
    l0.save_l0_dataset(a, p)
    with pytest.raises(l0.ModeMixError):
        l0.save_l0_dataset(b, p)
    with pytest.raises(l0.ModeMixError):
        l0.save_l0_dataset(pd.concat([a, b]), tmp_path / "lain.csv")


def test_check_safety_range_and_rate():
    df = pd.DataFrame({"t": pd.date_range("2026-10-20 06:00", periods=4, freq="1h"),
                       "setpoint_rekomendasi": [25.0, 17.5, 24.0, 28.0]})
    r = l0.check_safety(df)
    assert r["range_violations"] == 1 and r["rate_check"] == "tidak_diperiksa" and r["passes"] is False
    r2 = l0.check_safety(df.assign(setpoint_rekomendasi=[25.0, 24.0, 22.0, 22.5]), max_rate_c_per_h=1.5)
    assert r2["rate_violations"] == 1 and r2["range_violations"] == 0


def test_mpc_recommender_refuses_without_weather_and_runs_with_it(logger_file, tmp_path):
    from ai_forecast.mpc_adapter import isolated_precooling_config
    from precooling.service import PrecoolingEngineService

    indoor = il.read_logger(logger_file)
    old = pd.DataFrame({"outdoor_temp_c": 30.0, "outdoor_rh_pct": 70.0},
                       index=pd.date_range("2024-12-01", periods=48, freq="1h"))
    with isolated_precooling_config(tmp_path / "cfg"):
        svc = PrecoolingEngineService(output_dir=str(tmp_path / "out"))
        rec = l0.make_mpc_recommender(old, service=svc)
        df = l0.build_l0_dataset([pd.Timestamp("2026-10-12 12:00")], indoor, rec)
        assert np.isnan(df["setpoint_rekomendasi"].iloc[0]) and "tidak ada rekomendasi" in df["catatan"].iloc[0]
        idx = pd.date_range("2026-10-10", "2026-10-12 12:00", freq="1h")
        fresh = pd.DataFrame({"outdoor_temp_c": 29.0 + 3 * np.sin(idx.hour / 24 * 2 * np.pi),
                              "outdoor_rh_pct": 75.0}, index=idx)
        rec2 = l0.make_mpc_recommender(fresh, service=svc)
        df2 = l0.build_l0_dataset([pd.Timestamp("2026-10-12 12:00")], indoor, rec2)
        sp = df2["setpoint_rekomendasi"].iloc[0]
        assert 18.0 <= sp <= 28.0 and df2["prediksi_energi_kwh"].iloc[0] >= 0
        assert l0.check_safety(df2)["range_violations"] == 0


def test_recommender_uses_temp_forecaster_and_falls_back(tmp_path, logger_file):
    """Ramalan fine-tuning AWS dipakai bila ada; bila peramal gagal, kembali ke persistensi (tercatat)."""
    from ai_forecast.mpc_adapter import isolated_precooling_config
    from precooling.service import PrecoolingEngineService

    indoor = il.read_logger(logger_file)
    idx = pd.date_range("2026-10-10", "2026-10-12 12:00", freq="1h")
    w = pd.DataFrame({"outdoor_temp_c": 29.0 + 3 * np.sin(idx.hour / 24 * 2 * np.pi), "outdoor_rh_pct": 75.0}, index=idx)
    calls = []

    def good(t0, steps):
        calls.append(t0)
        return pd.Series(31.0, index=pd.DatetimeIndex(steps))
    good.name = "peramal uji"

    def bad(t0, steps):
        raise RuntimeError("model hilang")

    t = [pd.Timestamp("2026-10-12 12:00")]
    with isolated_precooling_config(tmp_path / "cfg"):
        svc = PrecoolingEngineService(output_dir=str(tmp_path / "out"))
        d1 = l0.build_l0_dataset(t, indoor, l0.make_mpc_recommender(w, service=svc, temp_forecaster=good))
        d2 = l0.build_l0_dataset(t, indoor, l0.make_mpc_recommender(w, service=svc, temp_forecaster=bad))
    assert calls and "peramal uji" in d1["catatan"].iloc[0]
    assert "peramal gagal" in d2["catatan"].iloc[0] and np.isfinite(d2["setpoint_rekomendasi"].iloc[0])
