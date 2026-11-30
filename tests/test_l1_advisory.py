"""Tes shadow/l1_advisory.py dan endpoint L1 (rekomendasi ke operator, tracker 3.4, 3.6, 3.8)."""

import json

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from shadow import l0_dashboard_data as ld
from shadow import l1_advisory as l1

ROWS = [
    {"t": "2026-11-02 04:00:00", "zone": "floor2_a", "setpoint_rekomendasi": 26.0, "suhu_ruang_terukur_c": 28.2},
    {"t": "2026-11-02 05:00:00", "zone": "floor2_a", "setpoint_rekomendasi": 26.0, "suhu_ruang_terukur_c": 27.0},
    {"t": "2026-11-02 06:00:00", "zone": "floor2_a", "setpoint_rekomendasi": None, "suhu_ruang_terukur_c": 26.0},
]


def _run(res, name="r1", mode="replay", passes=True):
    d = res / name
    d.mkdir(parents=True)
    pd.DataFrame(ROWS).to_csv(d / f"l0_{mode}.csv", index=False)
    (d / f"summary_{mode}.json").write_text(json.dumps({
        "generated_at": "2026-11-24T16:00:00", "mode": mode, "zone": "floor2_a", "n_steps": 3,
        "logger_gap_pct": 0.02, "safety": {"passes": passes, "range_violations": 0, "rate_violations": 0,
                                            "max_rate_c_per_h": 1.5}}))
    return d


@pytest.fixture(autouse=True)
def _no_hybrid(tmp_path, monkeypatch):
    """Tes tidak boleh membaca hybrid_load.json asli milik repo."""
    monkeypatch.setattr(ld, "HYBRID_LOAD_JSON", tmp_path / "tidak_ada_hybrid.json")


@pytest.fixture
def res(tmp_path):
    r = tmp_path / "results"
    _run(r)
    return r


def _gates(status):
    return lambda: {"gates": [{"id": g, "status": status.get(g, "lolos")} for g in ("a", "b", "b2", "c", "audit")]}


def test_mode_bawaan_L0_dan_L2_ditolak(res):
    assert l1.get_mode(res)["mode"] == "L0"
    with pytest.raises(l1.L1Error, match="L2"):
        l1.set_mode("L2", "Harun", res, _gates({}))


def test_naik_L1_hanya_bila_gerbang_lolos(res):
    with pytest.raises(l1.L1Error, match="c"):
        l1.set_mode("L1", "Harun", res, _gates({"c": "sebagian", "b2": "belum"}))
    assert l1.get_mode(res)["mode"] == "L0"
    # b2 (beban) tidak menghalangi keputusan AC
    assert l1.set_mode("L1", "Harun", res, _gates({"b2": "belum"}))["mode"] == "L1"
    assert l1.set_mode("L0", "Harun", res, _gates({"a": "belum"}))["mode"] == "L0"   # turun selalu boleh


def test_rekomendasi_tanpa_setpoint_tidak_ditampilkan(res):
    items = l1.advice(res / "r1" / "l0_replay.csv", res, "r1")
    assert [i["t"] for i in items] == ["2026-11-02T04:00:00", "2026-11-02T05:00:00"]
    assert items[0]["keputusan"] is None


def test_keputusan_setujui_tolak_ubah(res):
    csv = res / "r1" / "l0_replay.csv"
    a = l1.decide("r1", "2026-11-02 04:00", "setujui", "Pak OB", res, csv)
    assert a["setpoint_final"] == 26.0 and a["mode"] == "L0-uji"
    b = l1.decide("r1", "2026-11-02T05:00:00", "ubah", "Pak OB", res, csv, setpoint=25, reason="rapat siang")
    assert b["setpoint_final"] == 25
    items = {i["t"]: i for i in l1.advice(csv, res, "r1")}
    assert items["2026-11-02T05:00:00"]["keputusan"]["aksi"] == "ubah"
    # keputusan terakhir yang berlaku
    l1.decide("r1", "2026-11-02T05:00:00", "tolak", "Pak OB", res, csv, reason="AC sudah 25")
    items = {i["t"]: i for i in l1.advice(csv, res, "r1")}
    assert items["2026-11-02T05:00:00"]["keputusan"]["aksi"] == "tolak"
    ov = l1.override_summary(res)
    assert ov["n_total"] == 3 and ov["n_override"] == 2 and ov["tested"] and ov["operators"] == ["Pak OB"]


@pytest.mark.parametrize("kw,msg", [
    ({"action": "ubah", "setpoint": 17.5, "reason": "x"}, "18-28"),
    ({"action": "ubah", "setpoint": None, "reason": "x"}, "18-28"),
    ({"action": "ubah", "setpoint": 25, "reason": ""}, "alasan"),
    ({"action": "tolak", "reason": ""}, "alasan"),
    ({"action": "kirim_ke_ac"}, "aksi"),
    ({"action": "setujui", "operator": ""}, "operator"),
    ({"action": "setujui", "t": "2026-11-02 06:00"}, "tidak ada"),
    ({"action": "setujui", "t": "bukan-waktu"}, "tidak valid"),
])
def test_keputusan_tidak_sah_ditolak(res, kw, msg):
    args = {"run": "r1", "t": "2026-11-02 04:00", "action": "setujui", "operator": "Pak OB", "setpoint": None,
            "reason": ""}
    args.update(kw)
    with pytest.raises(l1.L1Error, match=msg):
        l1.decide(args["run"], args["t"], args["action"], args["operator"], res, res / "r1" / "l0_replay.csv",
                  setpoint=args["setpoint"], reason=args["reason"])
    assert l1.override_summary(res)["n_total"] == 0


def test_gerbang_c_lolos_setelah_override_teruji(res, tmp_path):
    g = {x["id"]: x for x in ld.gates("r1", res, tmp_path / "x", tmp_path / "y", tmp_path / "z")["gates"]}
    assert g["c"]["status"] == "sebagian" and "menunggu uji" in g["c"]["detail"]
    l1.decide("r1", "2026-11-02 04:00", "ubah", "Pak OB", res, res / "r1" / "l0_replay.csv", setpoint=25.5,
              reason="uji jalur override")
    g = {x["id"]: x for x in ld.gates("r1", res, tmp_path / "x", tmp_path / "y", tmp_path / "z")["gates"]}
    assert g["c"]["status"] == "lolos" and "teruji" in g["c"]["detail"]


def test_run_live_terbaca(tmp_path):
    r = tmp_path / "results"
    _run(r, "live_krke", mode="live")
    assert ld.list_runs(r)[0]["mode"] == "live"
    assert ld.run_csv("live_krke", r).name == "l0_live.csv"
    assert ld.run_detail("live_krke", r)["stats"]["n_rows"] == 3


def test_endpoint_L1(res, monkeypatch, tmp_path):
    monkeypatch.setattr(ld, "RESULTS_DIR", res)
    monkeypatch.setattr(ld.list_runs, "__defaults__", (res,))
    monkeypatch.setattr(ld.gates, "__defaults__", (None, res, tmp_path / "x", tmp_path / "y", tmp_path / "z", None))
    from api.routes.l0_dashboard import router
    app = FastAPI(); app.include_router(router)
    c = TestClient(app)
    assert c.get("/api/v1/l0/mode").json()["mode"] == "L0"
    r = c.post("/api/v1/l0/mode", json={"mode": "L1", "by": "Harun"})
    assert r.status_code == 400 and "gerbang" in r.json()["detail"]
    assert c.post("/api/v1/l0/mode", json={"mode": "L2", "by": "Harun"}).status_code == 400
    adv = c.get("/api/v1/l0/advice").json()
    assert adv["run"] == "r1" and len(adv["items"]) == 2
    bad = c.post("/api/v1/l0/decision", json={"run": "r1", "t": adv["items"][0]["t"], "aksi": "ubah",
                                               "operator": "Pak OB", "setpoint": 30, "alasan": "panas"})
    assert bad.status_code == 400
    ok = c.post("/api/v1/l0/decision", json={"run": "r1", "t": adv["items"][0]["t"], "aksi": "ubah",
                                              "operator": "Pak OB", "setpoint": 25, "alasan": "panas"})
    assert ok.status_code == 200 and "tidak ada perintah" in ok.json()["note"]
    d = c.get("/api/v1/l0/decisions").json()
    assert d["summary"]["tested"] and d["latest"][0]["aksi"] == "ubah"
    assert c.post("/api/v1/l0/decision", json={"run": "../x", "t": "2026-11-02T04:00:00", "aksi": "setujui",
                                                "operator": "Pak OB"}).status_code == 400
