"""
api/routes/optimization_advisory_api.py — Optimization Advisory Endpoint.

GET  /api/v5/optimization/advisory/status  → status semua komponen input
POST /api/v5/optimization/advisory         → advisory recommendation (rule-based)

ADVISORY-ONLY — tidak mengontrol equipment.
HUMAN-IN-THE-LOOP — semua rekomendasi butuh persetujuan manual.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter

from backend.optimization_adapter import OptimizationInputAggregator

logger = logging.getLogger("api.optimization_advisory_api")

# ═══════════════════════════════════════════════════════════════════════════
# Global aggregator instance (lazy init via endpoint call)
# ═══════════════════════════════════════════════════════════════════════════
_aggregator: OptimizationInputAggregator | None = None
_last_advisory_at: str | None = None


def _get_aggregator() -> OptimizationInputAggregator:
    global _aggregator
    if _aggregator is None:
        _aggregator = OptimizationInputAggregator()
    return _aggregator


# ═══════════════════════════════════════════════════════════════════════════
# Router
# ═══════════════════════════════════════════════════════════════════════════
router = APIRouter(prefix="/api/v5/optimization/advisory", tags=["optimization-advisory"])


@router.get("/status")
async def get_optimization_advisory_status():
    """
    Cek status semua komponen input yang dibutuhkan.
    Returns:
      - status: overall health
      - data_sources: per-komponen status (available, source)
      - adapter_ready: apakah aggregator siap
      - last_advisory_at: timestamp advisory terakhir
      - fallback_active: apakah ada komponen dalam fallback
      - advisory_only: true (selalu)
    """
    agg = _get_aggregator()
    try:
        component_status = await agg.check_component_status()
    except Exception as exc:
        logger.warning("Component status check failed: %s", exc)
        component_status = {
            "supply_forecast": {"available": False, "error": str(exc)},
            "demand_forecast": {"available": False, "error": str(exc)},
            "battery_state": {"available": False, "error": str(exc)},
            "weather": {"available": False, "error": str(exc)},
            "precooling_advisory": {"available": False, "error": str(exc)},
        }

    all_available = all(
        v.get("available", False) for v in component_status.values()
    )
    fallback_active = not all_available

    return {
        "status": "ok" if not fallback_active else "degraded",
        "data_sources": component_status,
        "adapter_ready": True,
        "last_advisory_at": _last_advisory_at,
        "fallback_active": fallback_active,
        "advisory_only": True,
        "message": "Optimization Advisory: human-in-the-loop, no autonomous control."
        if fallback_active
        else "Semua sumber data tersedia.",
    }


@router.post("/advisory")
async def post_optimization_advisory():
    """
    Dapatkan rekomendasi optimization advisory.

    Mengumpulkan data dari 5 sumber secara paralel:
      1. Supply forecast (PV + Wind)
      2. Demand forecast (HVAC + others)
      3. BMS / Battery state
      4. Weather (AWS)
      5. Precooling AI advisory

    Kemudian menghasilkan rekomendasi rule-based.

    ADVISORY-ONLY — tidak mengontrol equipment.
    HUMAN APPROVAL REQUIRED — semua rekomendasi butuh persetujuan manual.

    Returns:
      - recommended_energy_plan: rencana energi yang direkomendasikan
      - recommended_precooling_window: rekomendasi window precooling
      - battery_use_recommendation: rekomendasi penggunaan baterai
      - expected_RE_utilization: persentase utilisasi RE
      - expected_cost: estimasi biaya (Rp)
      - comfort_risk: risiko kenyamanan
      - health_risk: risiko kesehatan
      - battery_risk: risiko baterai
      - risk_explanation: penjelasan risiko
      - fallback_needed: apakah fallback digunakan
      - decision_explanation: alasan di balik rekomendasi
      - mode: "advisory_only"
      - human_approval_required: true
    """
    global _last_advisory_at
    agg = _get_aggregator()
    try:
        result = await agg.generate_advisory()
        _last_advisory_at = datetime.now(timezone.utc).isoformat()
        result["timestamp_utc"] = _last_advisory_at
        return result
    except Exception as exc:
        logger.error("Advisory generation failed: %s", exc)
        _last_advisory_at = datetime.now(timezone.utc).isoformat()
        return {
            "recommended_energy_plan": "Tidak tersedia — error aggregasi data.",
            "recommended_precooling_window": "not_recommended",
            "battery_use_recommendation": "idle",
            "expected_RE_utilization_pct": 0.0,
            "expected_cost_rp": 0.0,
            "expected_emissions_kgco2": 0.0,
            "comfort_risk": "unknown",
            "health_risk": "unknown",
            "battery_risk": "unknown",
            "risk_explanation": f"Error: {exc}",
            "fallback_needed": True,
            "decision_explanation": "System error — human operator must decide manually.",
            "mode": "advisory_only",
            "human_approval_required": True,
            "policy": "cost_opt",
            "optimization_score": 0.0,
            "should_optimize": False,
            "timestamp_utc": _last_advisory_at,
        }


# Also expose at "/advisory" without trailing path for flexibility
@router.post("")
async def post_optimization_advisory_root(payload: dict | None = None):
    """POST /api/v5/optimization/advisory — alias for /advisory."""
    return await post_optimization_advisory()
