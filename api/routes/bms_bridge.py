"""
api/routes/bms_bridge.py — BMS Demo Presentation Bridge (READ-ONLY).

Memberikan endpoint /api/bms/summary di main API (port 8008) untuk keperluan demo.
Tidak mengirim perintah ke BMS runtime atau optimizer.
Tidak membuat control loop baru.
Semua data bersifat read-only, bersumber dari battery/config.py (canonical config).
"""

import logging
from datetime import datetime, timezone

from fastapi import APIRouter

from battery.config import get_physical_bms_spec, get_default_site_bess_spec

logger = logging.getLogger(__name__)

router = APIRouter(tags=["bms-bridge"])

# Cache spec instances (frozen, thread-safe)
_PHYSICAL_SPEC = get_physical_bms_spec()
_SITE_SPEC = get_default_site_bess_spec()


def _try_get_bms_live_state() -> dict | None:
    """
    Coba ambil live state dari BMS runtime (api.bms_api).

    Returns:
        Dict dengan live state jika BMS API tersedia, None jika tidak.

    Catatan:
        - Fungsi ini READ-ONLY, tidak mengirim perintah ke BMS.
        - Jika BMS runtime tidak berjalan, fallback graceful ke None.
        - Tidak meng-import bms_backend langsung untuk menghindari
          side effect pada main API.
    """
    try:
        from api.bms_api import bms as bms_instance

        return {
            "soc": bms_instance.get_soc(),
            "protection": bms_instance.check_protection(),
            "update_count": len(bms_instance.log),
            "alert_count": len(bms_instance.alerts),
        }
    except Exception:
        logger.debug("BMS runtime not available — returning None")
        return None


@router.get("/api/bms/summary")
def bms_summary():
    """
    READ-ONLY. Kembalikan ringkasan status BMS + spesifikasi dual-scale.

    Endpoint ini untuk keperluan demo ECOAIMS:
      - Menampilkan status baterai (live jika BMS API berjalan).
      - Menampilkan spesifikasi BMS fisik (48V, 100Ah, 4.8 kWh).
      - Menampilkan spesifikasi site BESS (80 kWh, 30 kW).
      - Tidak mengirim perintah ke BMS atau optimizer.
      - Tidak membuat control loop.
    """
    live = _try_get_bms_live_state()

    payload = {
        "status": "ok",
        "mode": "demo_bridge",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "bms_live_available": live is not None,
        "live_state": live,
        "physical_bms_spec": {
            "voltage_v": _PHYSICAL_SPEC.voltage_v,
            "capacity_ah": _PHYSICAL_SPEC.capacity_ah,
            "capacity_kwh": _PHYSICAL_SPEC.capacity_kwh,
            "cell_count": _PHYSICAL_SPEC.cell_count,
            "cell_voltage_range": [
                _PHYSICAL_SPEC.cell_voltage_min,
                _PHYSICAL_SPEC.cell_voltage_max,
            ],
            "max_current_a": _PHYSICAL_SPEC.pack_current_max_a,
            "max_charge_kw": _PHYSICAL_SPEC.max_charge_kw,
            "max_discharge_kw": _PHYSICAL_SPEC.max_discharge_kw,
            "temperature_range_c": [
                _PHYSICAL_SPEC.temperature_min_c,
                _PHYSICAL_SPEC.temperature_max_c,
            ],
            "soc_range": [_PHYSICAL_SPEC.soc_min, _PHYSICAL_SPEC.soc_max],
        },
        "site_bess_spec": {
            "capacity_kwh": _SITE_SPEC.capacity_kwh,
            "max_charge_kw": _SITE_SPEC.max_charge_kw,
            "max_discharge_kw": _SITE_SPEC.max_discharge_kw,
            "charge_efficiency": _SITE_SPEC.charge_efficiency,
            "discharge_efficiency": _SITE_SPEC.discharge_efficiency,
            "soc_range": [_SITE_SPEC.soc_min, _SITE_SPEC.soc_max],
            "cycle_cost_per_kwh": _SITE_SPEC.cycle_cost_per_kwh,
            "label": _SITE_SPEC.label,
        },
        "scale_model": "multi_scale",
        "dispatch_coupled": False,
        "notes": {
            "bms_is_standalone_microservice": True,
            "bms_port": 8009,
            "optimizer_port": 8008,
            "unit_adapter_ready": True,
            "config_reconciled": True,
            "live_bms_runtime": live is not None,
            "recommended_demo": "Separate — BMS shows cell-level monitoring, Optimizer shows system dispatch",
        },
    }

    return payload