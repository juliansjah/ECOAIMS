from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import PlainTextResponse

from utils.contract_meta import CONTRACT_HASH, CONTRACT_VERSION

router = APIRouter(prefix="/api/reports/precooling-impact", tags=["reports"])


def _impact_period_days(period: str) -> int:
    p = str(period or "").strip().lower()
    if p in {"day", "daily", "1d"}:
        return 1
    if p in {"week", "weekly", "7d"}:
        return 7
    if p in {"month", "monthly", "30d"}:
        return 30
    if p in {"quarter", "90d"}:
        return 90
    return 7


def _impact_basis(basis_filter: str | None) -> str:
    b = str(basis_filter or "").strip().lower()
    if not b:
        return "modeled"
    parts = [x.strip() for x in b.split(",") if x.strip()]
    return parts[0] if parts else "modeled"


def _impact_history_rows(period: str, granularity: str, zone: str | None, stream_id: str | None, basis_filter: str | None) -> list[dict[str, Any]]:
    days = _impact_period_days(period)
    gran = str(granularity or "").strip().lower() or "daily"
    n = days if gran == "daily" else max(6, min(24, days))
    z = str(zone or "all")
    sid = str(stream_id or "precooling")
    basis = _impact_basis(basis_filter)
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    rows: list[dict[str, Any]] = []
    for i in range(n):
        ts = now - timedelta(days=(n - 1 - i)) if gran == "daily" else now - timedelta(hours=(n - 1 - i))
        energy_before = 120.0 + (i % 5) * 6.0
        energy_after = energy_before - 12.0
        peak_before = 85.0 + (i % 3) * 2.0
        peak_after = max(0.0, peak_before - 4.0)
        cost_before = energy_before * 1600.0
        cost_after = energy_after * 1600.0
        co2_before = energy_before * 0.68
        co2_after = energy_after * 0.68
        comfort_before = 0.94
        comfort_after = 0.97
        rows.append(
            {
                "row_id": f"{z}-{sid}-{gran}-{i}",
                "date": ts.date().isoformat(),
                "ts": ts.isoformat(),
                "session_window": f"{ts.replace(hour=5).isoformat()}..{ts.replace(hour=10).isoformat()}",
                "basis": basis,
                "stream_id": sid,
                "zone_id": z,
                "energy_before_kwh": energy_before,
                "energy_after_kwh": energy_after,
                "energy_delta_kwh": energy_after - energy_before,
                "cost_before_idr": cost_before,
                "cost_after_idr": cost_after,
                "cost_delta_idr": cost_after - cost_before,
                "co2_before_kg": co2_before,
                "co2_after_kg": co2_after,
                "co2_delta_kg": co2_after - co2_before,
                "comfort_before_ratio": comfort_before,
                "comfort_after_ratio": comfort_after,
                "comfort_delta_ratio": comfort_after - comfort_before,
                "applied_scenario": "optimized",
                "fallback_used": False,
                "event_id": f"evt-{z}-{i}",
                "confidence": 0.65,
                "notes": "generated",
            }
        )
    return rows


@router.get("/filter-options")
def reports_precooling_impact_filter_options():
    return {
        "contract_manifest_id": "reports_precooling_impact_filter_contract",
        "contract_manifest_version": CONTRACT_VERSION,
        "contract_manifest_hash": CONTRACT_HASH,
        "zones": [{"label": z, "value": z} for z in ["zone_a", "zone_b", "zone_c"]],
        "streams": [{"label": "precooling", "value": "precooling"}],
        "basis": [{"label": x, "value": x} for x in ["modeled", "applied", "fallback", "insufficient_data"]],
        "granularities": [{"label": x, "value": x} for x in ["daily", "hourly"]],
    }


@router.get("")
@router.get("/")
def reports_precooling_impact(
    period: str = Query(default="week"),
    zone: str | None = Query(default=None),
    stream_id: str | None = Query(default=None),
    basis: str | None = Query(default=None),
    granularity: str | None = Query(default=None),
):
    z = str(zone or "all")
    sid = str(stream_id or "precooling")
    b = _impact_basis(basis)
    gran = str(granularity or "daily")
    energy_before = 980.0
    energy_after = 920.0
    peak_before = 88.0
    peak_after = 84.0
    cost_before = energy_before * 1600.0
    cost_after = energy_after * 1600.0
    co2_before = energy_before * 0.68
    co2_after = energy_after * 0.68
    comfort_before = 0.94
    comfort_after = 0.97
    scenarios = [
        {"name": "Before", "energy_kwh": energy_before, "peak_kw": peak_before, "cost_idr": cost_before, "co2_kg": co2_before, "comfort_compliance": comfort_before},
        {"name": "After", "energy_kwh": energy_after, "peak_kw": peak_after, "cost_idr": cost_after, "co2_kg": co2_after, "comfort_compliance": comfort_after},
    ]
    return {
        "contract_manifest_id": "reports_precooling_impact_contract",
        "contract_manifest_version": CONTRACT_VERSION,
        "contract_manifest_hash": CONTRACT_HASH,
        "basis": b,
        "note": None,
        "basis_reason": None,
        "confidence": 0.65,
        "summary": {
            "period": str(period),
            "zone": z,
            "stream_id": sid,
            "granularity": gran,
            "energy": {"before_kwh": energy_before, "after_kwh": energy_after, "delta_kwh": energy_after - energy_before},
            "peak": {"before_kw": peak_before, "after_kw": peak_after, "delta_kw": peak_after - peak_before},
            "cost": {"before_idr": cost_before, "after_idr": cost_after, "delta_idr": cost_after - cost_before},
            "co2": {"before_kg": co2_before, "after_kg": co2_after, "delta_kg": co2_after - co2_before},
            "comfort": {"before_ratio": comfort_before, "after_ratio": comfort_after, "delta_ratio": comfort_after - comfort_before},
        },
        "scenarios": scenarios,
        "quality": {"ok": True, "warnings": [], "notes": []},
    }


@router.get("/history")
def reports_precooling_impact_history(
    period: str = Query(default="week"),
    granularity: str = Query(default="daily"),
    basis: str | None = Query(default=None),
    zone: str | None = Query(default=None),
    stream_id: str | None = Query(default=None),
):
    rows = _impact_history_rows(period, granularity, zone, stream_id, basis)
    return {
        "contract_manifest_id": "reports_precooling_impact_history_contract",
        "contract_manifest_version": CONTRACT_VERSION,
        "contract_manifest_hash": CONTRACT_HASH,
        "rows": rows,
    }


@router.get("/session-detail")
def reports_precooling_impact_session_detail(
    row_id: str = Query(...),
    period: str = Query(default="week"),
    zone: str | None = Query(default=None),
    stream_id: str | None = Query(default=None),
):
    z = str(zone or "all")
    sid = str(stream_id or "precooling")
    record = {
        "row_id": row_id,
        "session_window": "2026-03-25T05:00:00+00:00..2026-03-25T10:00:00+00:00",
        "stream_id": sid,
        "zone_id": z,
        "basis": "modeled",
        "applied_scenario": "optimized",
        "fallback_used": False,
        "confidence": 0.65,
        "notes": f"period={period}",
        "energy_before_kwh": 120.0,
        "energy_after_kwh": 108.0,
        "energy_delta_kwh": -12.0,
        "peak_before_kw": 85.0,
        "peak_after_kw": 81.0,
        "peak_delta_kw": -4.0,
        "cost_before_idr": 192000.0,
        "cost_after_idr": 172800.0,
        "cost_delta_idr": -19200.0,
        "co2_before_kg": 81.6,
        "co2_after_kg": 73.44,
        "co2_delta_kg": -8.16,
        "comfort_before_ratio": 0.94,
        "comfort_after_ratio": 0.97,
        "comfort_delta_ratio": 0.03,
    }
    return {
        "contract_manifest_id": "reports_precooling_impact_session_detail_contract",
        "contract_manifest_version": CONTRACT_VERSION,
        "contract_manifest_hash": CONTRACT_HASH,
        "record": record,
        "quality": {"ok": True, "warnings": [], "notes": []},
        "before_fidelity": "modeled",
        "after_fidelity": "modeled",
        "basis_reason_code": None,
        "aggregation_reason_code": None,
        "fallback_reason_code": None,
        "quality_flags": [],
        "telemetry_preview": [],
    }


@router.get("/session-timeseries")
def reports_precooling_impact_session_timeseries(
    row_id: str = Query(...),
    period: str = Query(default="week"),
    zone: str | None = Query(default=None),
    stream_id: str | None = Query(default=None),
):
    _ = (row_id, period, zone, stream_id)
    base = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    ts = [(base - timedelta(minutes=15 * (11 - i))).isoformat() for i in range(12)]
    energy_before = [210.0 + i * 0.5 for i in range(12)]
    energy_after = [198.0 + i * 0.4 for i in range(12)]
    cost_before = [x * 1600.0 for x in energy_before]
    cost_after = [x * 1600.0 for x in energy_after]
    co2_before = [x * 0.68 for x in energy_before]
    co2_after = [x * 0.68 for x in energy_after]
    return {
        "contract_manifest_id": "reports_precooling_impact_session_timeseries_contract",
        "contract_manifest_version": CONTRACT_VERSION,
        "contract_manifest_hash": CONTRACT_HASH,
        "timestamps": ts,
        "series": {
            "energy_kw_before": energy_before,
            "energy_kw_after": energy_after,
            "cost_idr_before": cost_before,
            "cost_idr_after": cost_after,
            "co2_kg_before": co2_before,
            "co2_kg_after": co2_after,
        },
    }


@router.get("/export.csv")
def reports_precooling_impact_export_csv(
    period: str = Query(default="week"),
    granularity: str = Query(default="daily"),
    basis: str | None = Query(default=None),
    zone: str | None = Query(default=None),
    stream_id: str | None = Query(default=None),
):
    rows = _impact_history_rows(period, granularity, zone, stream_id, basis)
    headers = [
        "row_id",
        "date",
        "session_window",
        "basis",
        "stream_id",
        "zone_id",
        "energy_before_kwh",
        "energy_after_kwh",
        "energy_delta_kwh",
        "cost_before_idr",
        "cost_after_idr",
        "cost_delta_idr",
        "co2_before_kg",
        "co2_after_kg",
        "co2_delta_kg",
        "comfort_before_ratio",
        "comfort_after_ratio",
        "comfort_delta_ratio",
        "applied_scenario",
        "fallback_used",
        "event_id",
        "confidence",
        "notes",
    ]
    lines = [",".join(headers)]
    for r in rows:
        line = ",".join([str(r.get(h, "")) for h in headers])
        lines.append(line)
    return PlainTextResponse(content="\n".join(lines), media_type="text/csv; charset=utf-8")

