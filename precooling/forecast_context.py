"""
precooling/forecast_context.py
==============================
Item 3.2 (revisi 19 Okt 2026, keputusan pembimbing D1/D2): cara blok `ai_forecast` dipakai planner.

Aturan (sengaja sederhana supaya bisa diaudit):
    1. weather[] = data TERUKUR. Titik dengan timestamp <= ai_forecast.issue_time TIDAK PERNAH
       ditimpa ramalan (D1: AI tidak menggantikan data cuaca terukur).
    2. Jam SESUDAH issue_time belum terukur pada saat keputusan dibuat; di weather[] jam-jam itu
       hanya placeholder (mis. persistensi 24 jam dari adaptor). Untuk jam itu planner memakai
       ramalan AI (suhu luar; RH luar bila kelak ada modelnya) supaya prediksi suhu/RH ruangan dan
       kebutuhan energi ke depan memakai informasi terbaik yang tersedia.
    3. Titik ramalan yang timestamp-nya <= issue_time diabaikan (anti-bocor: ramalan tidak boleh
       "meramal" masa lalu yang sudah terukur).
    4. load_kw dibawa apa adanya (>= 0 kW) dan TIDAK dipakai simulator: sah untuk perencanaan
       pasokan (3.18), tidak sah sebagai panas internal karena HIOKI lt2 termasuk AC (3.13).

Zona waktu: timestamp tanpa tz dianggap WIB (UTC+7), sama dengan konvensi adaptor
(ai_forecast/mpc_adapter.py menulis +07:00).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from precooling.contracts import PrecoolingEngineInput, WeatherPoint

WIB = timezone(timedelta(hours=7))


def _key(dt: datetime) -> datetime:
    """Kunci pembanding: UTC naive, dibulatkan ke bawah per jam. Naive dianggap WIB."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=WIB)
    dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt.replace(minute=0, second=0, microsecond=0)


def _exact(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=WIB)
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def apply_ai_forecast(payload: PrecoolingEngineInput) -> tuple[PrecoolingEngineInput, dict[str, Any]]:
    """Kembalikan (payload untuk planner, ringkasan audit). Payload asli tidak diubah."""
    ctx = payload.ai_forecast
    if ctx is None:
        return payload, {"applied": False, "reason": "no_ai_forecast"}
    if not ctx.points:
        return payload, {"applied": False, "reason": "ai_forecast_without_points",
                         "issue_time": ctx.issue_time.isoformat()}

    issue = _exact(ctx.issue_time)
    by_hour: dict[datetime, Any] = {}
    ignored_past = 0
    for p in ctx.points:
        if _exact(p.timestamp) <= issue:
            ignored_past += 1
            continue
        by_hour[_key(p.timestamp)] = p

    new_weather: list[WeatherPoint] = []
    kept, used_temp, used_rh, missing = 0, 0, 0, 0
    for w in payload.weather:
        if _exact(w.timestamp) <= issue:
            new_weather.append(w)
            kept += 1
            continue
        f = by_hour.get(_key(w.timestamp))
        update: dict[str, Any] = {}
        if f is not None and f.outdoor_temp_c is not None:
            update["outdoor_temp_c"] = float(f.outdoor_temp_c)
            used_temp += 1
        if f is not None and f.outdoor_rh_pct is not None:
            update["outdoor_rh_pct"] = float(f.outdoor_rh_pct)
            used_rh += 1
        if not update:
            missing += 1
        new_weather.append(w.model_copy(update=update) if update else w)

    info = {
        "applied": used_temp > 0 or used_rh > 0,
        "issue_time": ctx.issue_time.isoformat(),
        "source": ctx.source,
        "models": dict(ctx.models),
        "task": ctx.task,
        "n_weather": len(payload.weather),
        "n_measured_kept": kept,
        "n_forecast_temp_used": used_temp,
        "n_forecast_rh_used": used_rh,
        "n_future_without_forecast": missing,
        "n_forecast_points_ignored_not_after_issue": ignored_past,
        "load_kw_used_by_simulator": False,
    }
    return payload.model_copy(update={"weather": new_weather}), info
