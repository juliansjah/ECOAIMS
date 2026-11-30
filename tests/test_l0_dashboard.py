"""Tes shadow/l0_dashboard_data.py dan api/routes/l0_dashboard.py (tab FE L0 Shadow)."""

import json

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from shadow import l0_dashboard_data as ld


def _make_run(root, name, rows, passes=True, gap=0.02, gen="2026-11-24T11:47:06"):
    d = root / name
    d.mkdir(parents=True)
    pd.DataFrame(rows).to_csv(d / "l0_replay.csv", index=False)
    (d / "summary_replay.json").write_text(json.dumps({
        "generated_at": gen, "mode": "replay", "zone": "floor2_a", "n_steps": len(rows),
        "logger_gap_pct": gap, "temp_forecast": "model5_mlp fine-tuning AWS",
        "safety": {"passes": passes, "range_violations": 0, "rate_violations": 0, "max_rate_c_per_h": 1.5}}))
    return d


ROWS = [
    {"t": "2026-11-02 04:00:00", "setpoint_rekomendasi": 26.0, "prediksi_suhu_ruang_c": 26.0, "suhu_ruang_terukur_c": 28.2},
    {"t": "2026-11-02 05:00:00", "setpoint_rekomendasi": 26.0, "prediksi_suhu_ruang_c": 26.5, "suhu_ruang_terukur_c": 27.0},
    {"t": "2026-11-02 06:00:00", "setpoint_rekomendasi": 25.0, "prediksi_suhu_ruang_c": 25.8, "suhu_ruang_terukur_c": 26.0},
    {"t": "2026-11-03 04:00:00", "setpoint_rekomendasi": 26.0, "prediksi_suhu_ruang_c": 26.0, "suhu_ruang_terukur_c": 25.5},
]


@pytest.fixture(autouse=True)
def _no_hybrid(tmp_path, monkeypatch):
    """Tes tidak boleh membaca hybrid_load.json asli milik repo."""
    monkeypatch.setattr(ld, "HYBRID_LOAD_JSON", tmp_path / "tidak_ada_hybrid.json")


@pytest.fixture
def art(tmp_path):
    res = tmp_path / "results"
    _make_run(res, "l0_lama", ROWS[:2], gen="2026-11-23T10:00:00")
    _make_run(res, "l0_aws_ft", ROWS)
    (res / "bukan_run").mkdir()
    ft = tmp_path / "finetune_results.json"
    ft.write_text(json.dumps({"generated_at": "x", "fine_tune_year": 2025, "test_year": 2026, "models": {
        "model5_mlp": {"nowcast": {"raw": {"mae": 1.14}, "fine_tuned_mos": {"mae": 1.05},
                                   "fine_tuned_residual": {"mae": 0.94}, "hybrid_per_horizon": {"mae": 0.94},
                                   "baseline_seasonal_naive": {"mae": 1.128}, "hybrid_beats_baseline": True,
                                   "hybrid_choice": {"y_outdoor_temp_c_h01": "model", "y_outdoor_temp_c_h06": "baseline"}}},
        "model3_lstm": {"dayahead": {"raw": {"mae": 1.86}, "hybrid_per_horizon": {"mae": 1.21},
                                     "baseline_seasonal_naive": {"mae": 1.128}, "hybrid_beats_baseline": False}}}}))
    sel = tmp_path / "model_selection.json"
    sel.write_text(json.dumps({"winners_per_variable": {"load": {
        "model_name": "model1_xgboost", "beats_baseline": False, "mae_on_baseline_pairs": 1.697,
        "baseline_seasonal_naive_mae": 1.325}}}))
    return {"res": res, "ft": ft, "sel": sel}


def test_list_runs_terbaru_dulu_dan_abaikan_folder_lain(art):
    runs = ld.list_runs(art["res"])
    assert [r["run"] for r in runs] == ["l0_aws_ft", "l0_lama"]
    assert runs[0]["passes"] is True


def test_run_detail_statistik(art):
    d = ld.run_detail("l0_aws_ft", art["res"])
    st = d["stats"]
    assert st["n_rows"] == 4 and st["setpoint_counts"] == {"25": 1, "26": 3}
    # galat 1 jam hanya pasangan berurutan di hari yang sama: |26-27| dan |26.5-26| -> 0.75
    assert st["pred_1h_n"] == 2 and st["pred_1h_mae_c"] == pytest.approx(0.75)
    assert st["measured_in_comfort_pct"] == 50.0
    assert d["rows"][0]["t"].startswith("2026-11-02T04")


def test_nama_run_aneh_ditolak(art):
    with pytest.raises(ld.L0DataError):
        ld.run_detail("../etc", art["res"])
    with pytest.raises(FileNotFoundError):
        ld.run_detail("tidak_ada", art["res"])


def test_finetune_dan_gerbang(art):
    ft = ld.finetune_summary(art["ft"])
    mlp = [r for r in ft["rows"] if r["model"] == "model5_mlp"][0]
    assert mlp["label"] == "MLP" and mlp["horizons_model"] == ["h01"]
    g = {x["id"]: x for x in ld.gates(None, art["res"], art["ft"], art["sel"], art["res"] / "x.json")["gates"]}
    assert g["a"]["status"] == "lolos" and "1 ruangan" in g["a"]["detail"]
    assert g["b"]["status"] == "lolos" and "MLP 0.940" in g["b"]["detail"]
    assert g["b2"]["status"] == "belum" and "1.697 kW" in g["b2"]["detail"]
    assert g["c"]["status"] == "sebagian"
    assert g["audit"]["status"] == "belum"


def test_gerbang_c_belum_bila_ada_pelanggaran(tmp_path):
    _make_run(tmp_path, "r", ROWS, passes=False)
    (tmp_path / "audit.json").write_text(json.dumps([{"status": "LULUS"}, {"status": "LEWAT"}]))
    g = {x["id"]: x for x in ld.gates("r", tmp_path, tmp_path / "x.json", tmp_path / "y.json",
                                      tmp_path / "audit.json")["gates"]}
    assert g["c"]["status"] == "belum"
    assert g["b"]["status"] == "belum" and g["b2"]["status"] == "belum"
    assert g["audit"]["status"] == "lolos" and "1 lulus" in g["audit"]["detail"]


def test_endpoint(art, monkeypatch):
    monkeypatch.setattr(ld, "RESULTS_DIR", art["res"])
    monkeypatch.setattr(ld, "FINETUNE_JSON", art["ft"])
    monkeypatch.setattr(ld, "SELECTION_JSON", art["sel"])
    monkeypatch.setattr(ld.list_runs, "__defaults__", (art["res"],))
    monkeypatch.setattr(ld.run_detail, "__defaults__", (art["res"],))
    monkeypatch.setattr(ld.finetune_summary, "__defaults__", (art["ft"],))
    monkeypatch.setattr(ld.gates, "__defaults__", (None, art["res"], art["ft"], art["sel"], art["res"] / "x.json", None))
    from api.routes.l0_dashboard import router
    app = FastAPI(); app.include_router(router)
    c = TestClient(app)
    assert c.get("/api/v1/l0/runs").json()["runs"][0]["run"] == "l0_aws_ft"
    assert c.get("/api/v1/l0/replay").json()["run"] == "l0_aws_ft"
    assert c.get("/api/v1/l0/replay", params={"run": "l0_lama"}).json()["stats"]["n_rows"] == 2
    assert c.get("/api/v1/l0/replay", params={"run": "..%2F"}).status_code == 400
    assert c.get("/api/v1/l0/replay", params={"run": "tidak_ada"}).status_code == 404
    assert len(c.get("/api/v1/l0/finetune-aws").json()["rows"]) == 2
    assert len(c.get("/api/v1/l0/gates").json()["gates"]) == 5


def test_endpoint_tanpa_hasil(tmp_path, monkeypatch):
    monkeypatch.setattr(ld.list_runs, "__defaults__", (tmp_path / "kosong",))
    from api.routes.l0_dashboard import router
    app = FastAPI(); app.include_router(router)
    r = TestClient(app).get("/api/v1/l0/runs")
    assert r.status_code == 404 and "run_l0" in r.json()["detail"]


def test_gerbang_b2_dari_hibrida_beban(art, tmp_path):
    hl = tmp_path / "hybrid_load.json"
    best = {"nowcast": {"model": "model1_xgboost", "hybrid_mae": 1.07, "baseline_mae": 1.314, "hybrid_beats_baseline": True},
            "dayahead": {"model": "model1_xgboost", "hybrid_mae": 1.60, "baseline_mae": 1.325, "hybrid_beats_baseline": False}}
    hl.write_text(json.dumps({"best": best}))
    g = {x["id"]: x for x in ld.gates(None, art["res"], art["ft"], art["sel"], art["res"] / "x.json", hl)["gates"]}
    assert g["b2"]["status"] == "sebagian" and "nowcast hibrida XGBoost 1.070" in g["b2"]["detail"]
    best["dayahead"].update(hybrid_mae=1.30, hybrid_beats_baseline=True)
    hl.write_text(json.dumps({"best": best}))
    g = {x["id"]: x for x in ld.gates(None, art["res"], art["ft"], art["sel"], art["res"] / "x.json", hl)["gates"]}
    assert g["b2"]["status"] == "lolos"



def test_statistik_rh_co2_dan_saran_ventilasi():
    from shadow import l0_dashboard_data as dd
    t = pd.date_range("2026-11-18 07:00", periods=3, freq="1h")
    df = pd.DataFrame({"t": t, "suhu_ruang_terukur_c": [26.5, 26.0, 26.0],
                       "rh_terukur_pct": [62.0, 55.0, 50.0], "prediksi_rh_pct": [56.0, 50.0, 49.0],
                       "prediksi_rh_saran_pct": [55.0, 55.0, 55.0],
                       "co2_terukur_ppm": [700.0, 950.0, 1100.0], "prediksi_co2_ppm": [900.0, 1050.0, 1000.0],
                       "saran_ventilasi": ["", "ventilasi: CO2 diprediksi 1050 ppm pukul 09.00 (> 1000 ppm)", ""]})
    st = dd._rh_co2_stats(df)
    assert st["rh_real_1h_mae_pct"] == pytest.approx(0.5) and st["rh_real_1h_n"] == 2
    assert st["rh_persist_1h_mae_pct"] == pytest.approx(6.0)
    assert st["rh_in_band_pct"] == pytest.approx(66.7)
    assert st["co2_real_1h_mae_ppm"] == pytest.approx(50.0) and st["co2_persist_1h_mae_ppm"] == pytest.approx(200.0)
    assert st["co2_over_limit_pct"] == pytest.approx(33.3) and st["n_saran_ventilasi"] == 1
