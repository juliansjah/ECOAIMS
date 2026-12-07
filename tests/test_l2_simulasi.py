"""Tes L2 simulasi: keputusan otomatis ditampilkan di web, tidak dikirim ke AC (tracker 4.39)."""

import json

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from shadow import l0_dashboard_data as ld
from shadow import l1_advisory as l1


def _gates(status=None):
    status = status or {}
    return lambda: {"gates": [{"id": g, "status": status.get(g, "lolos")} for g in ("a", "b", "b2", "c", "audit")]}


def _run(res, rows, name="live1"):
    d = res / name
    d.mkdir(parents=True)
    pd.DataFrame(rows).to_csv(d / "l0_live.csv", index=False)
    (d / "summary_live.json").write_text(json.dumps({
        "generated_at": "2026-12-07T09:00:00", "mode": "live", "zone": "floor2_a", "n_steps": len(rows),
        "logger_gap_pct": 0.02, "safety": {"passes": True, "range_violations": 0, "rate_violations": 0,
                                            "max_rate_c_per_h": 1.5}}))
    return d / "l0_live.csv"


def _row(t, sp, ob=None, obs=None, ac="on", room=26.0):
    return {"t": t, "zone": "floor2_a", "ac_status": ac, "setpoint_aktual": ob, "setpoint_rekomendasi": sp,
            "suhu_ruang_terukur_c": room, "last_obs_time": obs or t}


@pytest.fixture(autouse=True)
def _no_hybrid(tmp_path, monkeypatch):
    monkeypatch.setattr(ld, "HYBRID_LOAD_JSON", tmp_path / "tidak_ada_hybrid.json")


def test_L2_butuh_gerbang_dan_override_teruji(tmp_path):
    res = tmp_path / "results"
    csv = _run(res, [_row("2026-12-01 07:00:00", 26.0, ob=22)])
    with pytest.raises(l1.L1Error, match="gerbang"):
        l1.set_mode("L2", "Harun", res, _gates({"c": "sebagian"}))
    with pytest.raises(l1.L1Error, match="override"):
        l1.set_mode("L2", "Harun", res, _gates())
    l1.decide("live1", "2026-12-01 07:00", "ubah", "Pak OB", res, csv, setpoint=24, reason="uji override")
    m = l1.set_mode("L2", "Harun", res, _gates())
    assert m["mode"] == "L2" and "tidak dikirim" in m["note"]
    assert l1.get_mode(res)["mode"] == "L2"
    # keputusan operator di mode L2 tetap tercatat sebagai override
    row = l1.decide("live1", "2026-12-01 07:00", "tolak", "Pak OB", res, csv, reason="rapat")
    assert row["mode"] == "L2-override"
    assert l1.set_mode("L0", "Harun", res, _gates({"a": "belum"}))["mode"] == "L0"


def test_keputusan_otomatis_aman(tmp_path):
    res = tmp_path / "results"
    csv = _run(res, [
        _row("2026-12-01 06:00:00", 24.0, ob=None, ac="off"),
        _row("2026-12-01 07:00:00", 27.0, ob=22),                                  # naik 3 °C, dibatasi 1,5
        _row("2026-12-01 08:00:00", None, ob=22),                                  # rekomendasi kosong, ditahan
        _row("2026-12-01 09:00:00", 26.0, ob=22, obs="2026-12-01 07:00:00"),       # data logger 2 jam, ditahan
        _row("2026-12-01 10:00:00", 30.0, ob=24),                                  # di atas batas, dipotong lalu dibatasi
        _row("2026-12-02 07:00:00", 26.0, ob=22),                                  # hari baru, mulai lagi
    ])
    r = l1.auto_decisions(csv, res, "live1")
    it = r["items"]
    assert [i["status"].split(":")[0].split(" ")[0] for i in it] == [
        "dipakai", "dibatasi", "ditahan", "ditahan", "dibatasi", "dipakai"]
    assert it[1]["setpoint_otomatis"] == 25.5
    assert it[2]["setpoint_otomatis"] == 25.5 and it[3]["setpoint_otomatis"] == 25.5
    assert it[4]["setpoint_otomatis"] == 27.0                                      # 25,5 + 1,5 dari 28 yang dipotong
    assert it[5]["setpoint_otomatis"] == 26.0
    s = r["summary"]
    assert s["out_of_limit"] == 0 and s["n_ditahan"] == 2 and s["n_dibatasi_laju"] == 2
    assert s["dikirim_ke_ac"] is False and "tidak ada perintah" in r["note"]
    assert (res / "l2" / "auto_live1.csv").exists()
    assert s["n_dibanding_ob"] == 5 and s["n_beda_dengan_ob"] == 5


def test_endpoint_auto(tmp_path, monkeypatch):
    res = tmp_path / "results"
    _run(res, [_row("2026-12-01 07:00:00", 26.0, ob=22), _row("2026-12-01 08:00:00", 26.0, ob=22)])
    monkeypatch.setattr(ld, "RESULTS_DIR", res)
    monkeypatch.setattr(ld.list_runs, "__defaults__", (res,))
    from api.routes.l0_dashboard import router
    app = FastAPI(); app.include_router(router)
    c = TestClient(app)
    a = c.get("/api/v1/l0/auto").json()
    assert a["summary"]["run"] == "live1" and a["summary"]["n_dipakai"] == 2 and a["mode"] == "L0"
    assert c.get("/api/v1/l0/mode").json()["available"] == ["L0", "L1", "L2"]
    assert c.get("/api/v1/l0/auto", params={"run": "../x"}).status_code in (400, 404)
