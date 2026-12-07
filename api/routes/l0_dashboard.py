"""
api/routes/l0_dashboard.py
==========================
Endpoint BE untuk tab FE "L0 Shadow" (hasil tahap bayangan, read-only).

Router tipis di atas shadow/l0_dashboard_data.py. Prefix /api/v1/l0 (ikut middleware auth global /api/*).
    GET /runs                 daftar folder hasil replay di results/
    GET /replay?run=<nama>    ringkasan, statistik, dan baris replay satu run
    GET /finetune-aws         MAE fine-tuning suhu luar ke AWS (raw, MOS, residual, hibrida, pembanding)
    GET /gates?run=<nama>     status gerbang L0 -> L1
    GET /mode                 mode aktif (L0, L1, atau L2 simulasi)
    POST /mode                ganti mode; L1 hanya bila gerbang (a), (b), (c), dan audit lolos;
                              L2 simulasi butuh syarat L1 dan jalur override yang sudah teruji
    GET /advice?run=<nama>    rekomendasi run beserta keputusan operator
    POST /decision            catat keputusan operator (setujui, tolak, ubah)
    GET /decisions            ringkasan jalur override (bukti gerbang c)
    GET /auto?run=<nama>      keputusan otomatis L2 simulasi (lolos pemeriksaan keselamatan, tidak dikirim ke AC)
    GET /data/status          berkas data L0 live (logger, NASA khusus L0, formulir OB) dan rentang tanggalnya
    POST /data/upload         unggah logger, cuaca NASA, atau formulir OB (base64 dari dcc.Upload), divalidasi dulu
    POST /data/run            jalankan penjadwal L0 live sebagai proses terpisah
    POST /data/nasa-update    perbarui cuaca NASA L0 dari NASA POWER (proses terpisah, butuh internet)
    GET /data/job?name=...    status proses run atau nasa-update

Tidak ada endpoint yang mengirim perintah ke AC. Keputusan operator hanya dicatat; AC tetap diatur operator.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from shadow import l0_dashboard_data as ld
from shadow import l0_data_store as store
from shadow import l1_advisory as l1

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/l0", tags=["l0-shadow"])

_HINT_RUN = ("belum ada hasil replay di folder results/ BE; jalankan misalnya "
             "python -m shadow.run_l0 ... --out results\\l0_aws_ft")
_HINT_FT = ("belum ada ai_forecast/artifacts/finetune_aws/finetune_results.json; "
            "jalankan python -m ai_forecast.finetune.aws_finetune ...")


def _call(fn, *args, hint: str = "", **kwargs):
    try:
        return fn(*args, **kwargs)
    except (ld.L0DataError, l1.L1Error) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=hint or f"berkas tidak ditemukan: {e}") from e
    except HTTPException:
        raise
    except Exception as e:  # pragma: no cover
        logger.exception("l0 dashboard gagal")
        raise HTTPException(status_code=500, detail=f"gagal memproses permintaan: {type(e).__name__}") from e


@router.get("/runs")
def get_runs() -> dict:
    runs = _call(ld.list_runs)
    if not runs:
        raise HTTPException(status_code=404, detail=_HINT_RUN)
    return {"runs": runs}


@router.get("/replay")
def get_replay(run: Optional[str] = Query(None, description="nama folder di results/; kosong = terbaru")) -> dict:
    if not run:
        runs = _call(ld.list_runs)
        if not runs:
            raise HTTPException(status_code=404, detail=_HINT_RUN)
        run = runs[0]["run"]
    return _call(ld.run_detail, run, hint=_HINT_RUN)


@router.get("/finetune-aws")
def get_finetune() -> dict:
    return _call(ld.finetune_summary, hint=_HINT_FT)


@router.get("/gates")
def get_gates(run: Optional[str] = Query(None)) -> dict:
    return _call(ld.gates, run, hint=_HINT_RUN)


# ---------------------------------------------------------------- L1 (rekomendasi ke operator)
class ModeIn(BaseModel):
    mode: str = Field(..., description="L0, L1, atau L2 (simulasi)")
    by: str = Field(..., description="nama yang mengubah mode")


class DecisionIn(BaseModel):
    run: str
    t: str = Field(..., description="waktu rekomendasi, ISO 8601")
    aksi: str = Field(..., description="setujui, tolak, atau ubah")
    operator: str
    setpoint: Optional[float] = Field(None, description="wajib untuk aksi ubah, 18-28 °C")
    alasan: str = ""


def _latest_run(run: Optional[str]) -> str:
    if run:
        return run
    runs = _call(ld.list_runs)
    if not runs:
        raise HTTPException(status_code=404, detail=_HINT_RUN)
    return runs[0]["run"]


@router.get("/mode")
def get_mode() -> dict:
    return {**_call(l1.get_mode, ld.RESULTS_DIR), "available": list(l1.MODES)}


@router.post("/mode")
def post_mode(body: ModeIn) -> dict:
    return _call(l1.set_mode, body.mode, body.by, ld.RESULTS_DIR, lambda: ld.gates(None))


@router.get("/advice")
def get_advice(run: Optional[str] = Query(None)) -> dict:
    run = _latest_run(run)
    items = _call(lambda: l1.advice(ld.run_csv(run, ld.RESULTS_DIR), ld.RESULTS_DIR, run), hint=_HINT_RUN)
    return {"run": run, "mode": l1.get_mode(ld.RESULTS_DIR)["mode"], "items": items}


@router.post("/decision")
def post_decision(body: DecisionIn) -> dict:
    row = _call(lambda: l1.decide(body.run, body.t, body.aksi, body.operator, ld.RESULTS_DIR,
                                  ld.run_csv(body.run, ld.RESULTS_DIR), setpoint=body.setpoint, reason=body.alasan),
                hint=_HINT_RUN)
    return {"saved": row, "note": "keputusan dicatat; tidak ada perintah yang dikirim ke AC"}


@router.get("/auto")
def get_auto(run: Optional[str] = Query(None)) -> dict:
    run = _latest_run(run)
    res = _call(lambda: l1.auto_decisions(ld.run_csv(run, ld.RESULTS_DIR), ld.RESULTS_DIR, run), hint=_HINT_RUN)
    return {**res, "mode": l1.get_mode(ld.RESULTS_DIR)["mode"]}


@router.get("/decisions")
def get_decisions() -> dict:
    df = l1.read_decisions(ld.RESULTS_DIR).tail(50)
    rows = [{k: (None if (isinstance(v, float) and v != v) else v) for k, v in r.items()}
            for r in df.to_dict("records")]
    return {"summary": l1.override_summary(ld.RESULTS_DIR), "latest": rows[::-1]}


# ---------------------------------------------------------------- data L0 live: unggah dan jalankan
class UploadIn(BaseModel):
    kind: str = Field(..., description="logger, nasa, atau formulir")
    filename: str = Field(..., max_length=200)
    content: str = Field(..., description="isi berkas base64 (boleh berawalan data:...;base64,)")


@router.get("/data/status")
def get_data_status() -> dict:
    return _call(store.data_status)


@router.post("/data/upload")
def post_upload(body: UploadIn) -> dict:
    try:
        return store.save_upload(body.kind, body.filename, body.content)
    except store.StoreError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


def _job(name: str, argv: list[str]) -> dict:
    try:
        return store.start_job(name, argv, ld.RESULTS_DIR / "_jobs")
    except store.StoreError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


@router.post("/data/run")
def post_run() -> dict:
    return _job("run", store.scheduler_argv(ld.RESULTS_DIR))


@router.post("/data/nasa-update")
def post_nasa_update() -> dict:
    return _job("nasa-update", store.nasa_update_argv())


@router.get("/data/job")
def get_job(name: str = Query(..., pattern="^(run|nasa-update)$")) -> dict:
    return store.job_status(name)
