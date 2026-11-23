"""
Response enhancer untuk Precooling API
Memastikan semua response memiliki data valid dan tidak ada null value
yang akan confusing di frontend
"""

from typing import Any, Dict, Optional
from datetime import datetime, timezone
import logging

logger = logging.getLogger(__name__)


def _safe_dict_or_empty(value: Any, default_key: str = "value") -> Dict[str, Any]:
    """Convert potentially null value to safe dict dengan default"""
    if isinstance(value, dict):
        return value
    if value is None or (isinstance(value, dict) and not value):
        return {"status": "unavailable", "message": "Data belum tersedia"}
    return {default_key: value}


def enhance_precooling_status_response(raw_response: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Enhance precooling status response untuk memastikan tidak ada null values
    dan memberikan fallback defaults yang informative
    
    Args:
        raw_response: Response mentah dari backend API
        
    Returns:
        Enhanced response dengan safe defaults
    """
    if not isinstance(raw_response, dict):
        return {
            "status": "error",
            "data_health": "unavailable",
            "message": "Backend tidak responsif atau data format tidak valid",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "schedule": None,
            "thermal_state": {"status": "unknown"},
            "zones": [],
            "last_update": None
        }
    
    timestamp = raw_response.get("timestamp") or raw_response.get("last_update") or datetime.now(timezone.utc).isoformat()
    
    # Handle schedule - bisa null, empty dict, atau valid data
    schedule = raw_response.get("schedule")
    if schedule is None or (isinstance(schedule, dict) and not schedule):
        schedule_safe = {
            "status": "no_schedule",
            "message": "Jadwal precooling belum tersedia. Tunggu data sync dari backend.",
            "next_available": None
        }
    else:
        schedule_safe = schedule
    
    # Handle thermal_state - bisa null, empty dict, atau valid data
    thermal_state = raw_response.get("thermal_state")
    if thermal_state is None or (isinstance(thermal_state, dict) and not thermal_state):
        thermal_state_safe = {
            "status": "unknown",
            "zones": [],
            "message": "Status thermal belum tersedia",
            "average_temp_c": None,
            "average_humidity_pct": None
        }
    else:
        thermal_state_safe = thermal_state
    
    # Handle data_health
    data_health = raw_response.get("data_health", "unknown")
    if data_health in ["degraded", "unavailable", "unknown"]:
        data_health_message = {
            "degraded": "Data kurang lengkap - beberapa sensor mungkin offline",
            "unavailable": "Data thermal tidak tersedia - mohon cek konektivitas sensor",
            "unknown": "Status data tidak jelas - silakan refresh atau hubungi administrator"
        }.get(data_health, "Status data tidak diketahui")
    else:
        data_health_message = "Semua data thermal ready"
    
    # Handle zones
    zones = raw_response.get("zones")
    if zones is None:
        zones_safe = []
    elif isinstance(zones, list):
        zones_safe = zones
    else:
        zones_safe = []
    
    return {
        "status": raw_response.get("status", "operational"),
        "data_health": data_health,
        "data_health_message": data_health_message,
        "message": raw_response.get("message", "Status precooling normal"),
        "timestamp": timestamp,
        "schedule": schedule_safe,
        "thermal_state": thermal_state_safe,
        "zones": zones_safe,
        "total_zones": len(zones_safe) if zones_safe else 0,
        "last_update": raw_response.get("last_update"),
        "circuit_breaker_status": raw_response.get("circuit_breaker_status", "closed"),
        "recommendations": _generate_recommendations(data_health, schedule_safe, zones_safe)
    }


def enhance_precooling_schedule_response(raw_response: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Enhance schedule response untuk memastikan valid data
    """
    if not isinstance(raw_response, dict) or not raw_response.get("schedule"):
        return {
            "status": "no_schedule",
            "schedule": None,
            "message": "Belum ada jadwal precooling. Sistem akan generate jadwal otomatis saat diperlukan.",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "zones": []
        }
    
    return {
        "status": "scheduled",
        "schedule": raw_response.get("schedule"),
        "message": "Jadwal precooling aktif",
        "timestamp": raw_response.get("timestamp", datetime.now(timezone.utc).isoformat()),
        "zones": raw_response.get("zones", []),
        "estimated_savings_kwh": raw_response.get("estimated_savings_kwh"),
        "estimated_cost_reduction": raw_response.get("estimated_cost_reduction")
    }


def enhance_precooling_zones_response(raw_response: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Enhance zones response untuk memastikan all zones punya data complete
    """
    if not isinstance(raw_response, dict):
        return {
            "zones": [],
            "total_zones": 0,
            "status": "unavailable",
            "message": "Data zona tidak tersedia",
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
    
    zones = raw_response.get("zones", [])
    if not isinstance(zones, list):
        zones = []
    
    # Ensure all zones have required fields
    enhanced_zones = []
    for zone in zones:
        if isinstance(zone, dict):
            enhanced_zones.append({
                "zone_id": zone.get("zone_id", "unknown"),
                "name": zone.get("name", zone.get("zone_id", "Unknown Zone")),
                "temperature_c": zone.get("temperature_c"),
                "setpoint_c": zone.get("setpoint_c"),
                "humidity_pct": zone.get("humidity_pct"),
                "status": zone.get("status", "unknown"),
                "occupancy": zone.get("occupancy"),
                "last_update": zone.get("last_update"),
                "data_available": zone.get("temperature_c") is not None and zone.get("setpoint_c") is not None
            })
    
    return {
        "zones": enhanced_zones,
        "total_zones": len(enhanced_zones),
        "status": "operational" if enhanced_zones else "no_zones",
        "message": f"Ditemukan {len(enhanced_zones)} zone" if enhanced_zones else "Belum ada zone terdefinisi",
        "timestamp": raw_response.get("timestamp", datetime.now(timezone.utc).isoformat()),
        "availability": {
            "total": len(enhanced_zones),
            "with_data": len([z for z in enhanced_zones if z.get("data_available")])
        }
    }


def _generate_recommendations(
    data_health: str, 
    schedule: Dict[str, Any],
    zones: list
) -> list:
    """Generate actionable recommendations based on current state"""
    recommendations = []
    
    if data_health == "degraded":
        recommendations.append({
            "level": "warning",
            "title": "Beberapa Sensor Offline",
            "description": "Beberapa sensor tidak merespons. Cek konektivitas dan power supply.",
            "action": "Lihat status sensor di panel diagnostik"
        })
    
    if data_health == "unavailable":
        recommendations.append({
            "level": "critical",
            "title": "Thermal Data Tidak Tersedia",
            "description": "Tidak ada data thermal dari sensor. Precooling tidak bisa berjalan.",
            "action": "Hubungi technical support"
        })
    
    if not zones:
        recommendations.append({
            "level": "info",
            "title": "Belum Ada Zone",
            "description": "Sistem belum mendeteksi zona. Setup zone untuk aktivasi precooling.",
            "action": "Buka Settings > Precooling untuk tambah zone"
        })
    
    if schedule and schedule.get("status") == "no_schedule":
        recommendations.append({
            "level": "info",
            "title": "Buat Jadwal Precooling",
            "description": "Anda belum membuat jadwal. Sistem bisa membuat otomatis atau manual.",
            "action": "Klik 'Create Schedule' di Schedule Panel"
        })
    
    return recommendations
