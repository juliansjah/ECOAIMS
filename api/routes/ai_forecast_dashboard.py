"""
api/routes/ai_forecast_dashboard.py
===================================
Item 2.21 tracker: endpoint BE untuk tab FE "AI Forecast (5 Model)".

Router tipis di atas ai_forecast/dashboard_data.py (semua logika & perhitungan ada di sana,
diuji tanpa FastAPI). Tidak ada angka yang dihitung ulang: semuanya dibaca dari artefak 2.9-2.21
(artifacts/metrics_model*.json, artifacts/predictions/predictions_<model>.csv.gz).

Endpoint (prefix /api/v1/ai-forecast, ikut middleware auth global /api/* di app_factory):
    GET /summary                                    tabel metrik 5 model + baseline (TEST)
    GET /selection?strategy=per_variable|single     hasil pemilihan otomatis 2.21
    GET /per-horizon?task=&variable=&metric=        metrik per horizon
    GET /predictions?task=&variable=&horizon=&models=a,b&start=&end=
                                                    ramalan vs aktual di fold TEST (jendela tampilan)

Catatan: dashboard hanya menampilkan BACKTEST (fold TEST), bukan ramalan "besok".

Kode HTTP: parameter salah -> 400; artefak belum ada -> 404 (pesan menyebut perintah yang harus
dijalankan); error lain -> 500.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Query

from ai_forecast import dashboard_data as dd
from ai_forecast.compare import select_best_model as sb

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/ai-forecast", tags=["ai-forecast"])

_HINT_METRICS = ("belum ada artifacts/metrics_model*.json di BE; jalankan evaluasi model "
                 "(python -m ai_forecast.models.evaluate_model1_xgboost, dst.)")


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except dd.DashboardDataError as e:
        msg = str(e)
        if "belum ada metrics" in msg:
            raise HTTPException(status_code=404, detail=_HINT_METRICS) from e
        raise HTTPException(status_code=400, detail=msg) from e
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=f"artefak tidak ditemukan: {e}") from e
    except ValueError as e:  # mis. tanggal start/end tidak bisa dibaca
        raise HTTPException(status_code=400, detail=f"parameter tidak valid: {e}") from e
    except HTTPException:
        raise
    except Exception as e:  # pragma: no cover - dicatat supaya mudah dilacak
        logger.exception("ai-forecast dashboard gagal")
        raise HTTPException(status_code=500, detail=f"gagal memproses permintaan: {type(e).__name__}") from e


@router.get("/summary")
def get_summary() -> dict:
    if not _call(dd.model_names):
        raise HTTPException(status_code=404, detail=_HINT_METRICS)
    return _call(dd.summary)


@router.get("/selection")
def get_selection(strategy: str = Query(sb.DEFAULT_STRATEGY, description="per_variable | single")) -> dict:
    if strategy not in sb.STRATEGIES:
        raise HTTPException(status_code=400, detail=f"strategy harus salah satu {sb.STRATEGIES}")
    return _call(dd.selection, strategy)


@router.get("/per-horizon")
def get_per_horizon(task: str = Query("dayahead"), variable: str = Query("temp"),
                    metric: str = Query("mae")) -> dict:
    return _call(dd.per_horizon, task, variable, metric)


@router.get("/predictions")
def get_predictions(task: str = Query("dayahead"), variable: str = Query("temp"),
                    horizon: int = Query(24, ge=1),
                    models: str | None = Query(None, description="daftar model dipisah koma; kosong = semua"),
                    start: str | None = Query(None, description="awal jendela tampilan (ISO)"),
                    end: str | None = Query(None, description="akhir jendela tampilan (ISO)")) -> dict:
    names = [m.strip() for m in models.split(",") if m.strip()] if models else None
    return _call(dd.predictions, task, variable, horizon, names, start, end)
