"""
backend/optimization_adapter.py — Optimization Advisory Input Aggregator.

Mengambil dan merangkum input dari sumber yang sudah ada:
- Supply forecast summary
- Demand forecast summary
- BMS summary / battery state
- Precooling AI advisory output
- Weather / actual state
- Occupancy / schedule

Semua melalui internal HTTP calls (tidak mengubah runtime logic).
Semua fallback aman jika endpoint tidak tersedia.
Advisory-only — tidak ada control command.
"""

from __future__ import annotations

import asyncio
import logging
import math
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger("backend.optimization_adapter")

# ---------------------------------------------------------------------------
# Konfigurasi Internal HTTP
# ---------------------------------------------------------------------------
_BASE_URL = "http://127.0.0.1:8008"
_HTTP_TIMEOUT_S = 10.0

# ---------------------------------------------------------------------------
# Default statis (fallback jika endpoint tidak tersedia)
# ---------------------------------------------------------------------------
_DEFAULT_BATTERY_SPEC = {
    "capacity_kwh": 80.0,
    "charge_power_kw": 30.0,
    "discharge_power_kw": 30.0,
    "soc_min_pct": 20.0,
    "soc_max_pct": 80.0,
    "efficiency_pct": 95.0,
    "cycle_cost_rp_per_kwh": 250.0,
}

_DEFAULT_OCCUPANCY = {
    "start_hour": 8,
    "end_hour": 17,
    "type": "office",
}

_TARIFF_RP_PER_KWH = 1500.0
_GRID_EMISSION_KGCO2_PER_KWH = 0.85


# ═══════════════════════════════════════════════════════════════════════════
# Aggregator
# ═══════════════════════════════════════════════════════════════════════════

class OptimizationInputAggregator:
    """
    Mengumpulkan data dari endpoint yang sudah ada via internal HTTP calls.

    Setiap metode memiliki try/except sehingga satu kegagalan sumber data
    tidak menggagalkan seluruh aggregasi. Data yang gagal akan diisi fallback.
    """

    def __init__(self, base_url: str = _BASE_URL):
        self._base_url = base_url.rstrip("/")

    # ------------------------------------------------------------------
    # 1. Supply Forecast Summary
    # ------------------------------------------------------------------
    async def _get_supply_summary(self) -> dict[str, Any]:
        """Ambil ringkasan supply (PV + Wind) dari endpoint production predictions."""
        try:
            import httpx
            async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT_S) as client:
                resp = await client.get(
                    f"{self._base_url}/api/v1/forecast/supply/predictions/production"
                )
                if resp.status_code != 200:
                    logger.warning("Supply endpoint returned %s", resp.status_code)
                    return self._supply_fallback()
                data = resp.json()
                predictions = data.get("predictions", [])
                if not predictions:
                    return self._supply_fallback()

                pv = [float(p.get("pv_kw", 0.0)) for p in predictions]
                wt = [float(p.get("wt_kw", 0.0)) for p in predictions]
                timestamps = [p.get("timestamp", "") for p in predictions]

                total_re = [p + w for p, w in zip(pv, wt)]
                mean_re = sum(total_re) / max(len(total_re), 1)
                if mean_re > 0:
                    variance = sum((x - mean_re) ** 2 for x in total_re) / len(total_re)
                    std_re = math.sqrt(variance)
                    re_confidence = max(0.0, min(1.0, 1.0 - (std_re / max(mean_re, 1.0))))
                else:
                    re_confidence = 0.5

                return {
                    "available": True,
                    "total_pv_kwh": round(sum(pv), 2),
                    "total_wt_kwh": round(sum(wt), 2),
                    "total_re_kwh": round(sum(total_re), 2),
                    "re_confidence": round(re_confidence, 4),
                    "hourly_pv_kw": [round(x, 2) for x in pv],
                    "hourly_wt_kw": [round(x, 2) for x in wt],
                    "timestamps": timestamps,
                    "source": "supply_predictions_production",
                }
        except Exception as exc:
            logger.warning("Supply fetch failed: %s", exc)
            return self._supply_fallback()

    @staticmethod
    def _supply_fallback() -> dict[str, Any]:
        return {
            "available": False,
            "total_pv_kwh": 0.0,
            "total_wt_kwh": 0.0,
            "total_re_kwh": 0.0,
            "re_confidence": 0.0,
            "hourly_pv_kw": [],
            "hourly_wt_kw": [],
            "timestamps": [],
            "source": "fallback",
        }

    # ------------------------------------------------------------------
    # 2. Demand Forecast Summary
    # ------------------------------------------------------------------
    async def _get_demand_summary(self) -> dict[str, Any]:
        """Ambil ringkasan demand dari multi-step forecast."""
        try:
            import httpx
            now = datetime.now(timezone.utc)
            payload = {
                "end_use_cols": ["HVAC", "Lighting", "Pump"],
                "sequence_length": 24,
                "forecast_horizon": 24,
                "timestamp": now.isoformat(),
            }
            async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT_S) as client:
                resp = await client.post(
                    f"{self._base_url}/ai/forecast/multi-end-use/multi-step",
                    json=payload,
                )
                if resp.status_code == 404:
                    # Try batch endpoint as fallback
                    return await self._get_demand_batch_summary()
                if resp.status_code != 200:
                    logger.warning("Demand multi-step returned %s", resp.status_code)
                    return self._demand_fallback()

                data = resp.json()
                predictions = data.get("predictions", [])
                if not predictions:
                    return self._demand_fallback()

                hvac = []
                lighting = []
                pump = []
                timestamps = []
                for p in predictions:
                    hvac.append(float(p.get("HVAC", 0.0)))
                    lighting.append(float(p.get("Lighting", 0.0)))
                    pump.append(float(p.get("Pump", 0.0)))
                    timestamps.append(p.get("timestamp", ""))

                other = [lt + pu for lt, pu in zip(lighting, pump)]
                total = [h + o for h, o in zip(hvac, other)]

                return {
                    "available": True,
                    "total_hvac_kwh": round(sum(hvac), 2),
                    "total_other_kwh": round(sum(other), 2),
                    "total_demand_kwh": round(sum(total), 2),
                    "demand_confidence": 0.85,
                    "hourly_hvac_kw": [round(x, 2) for x in hvac],
                    "hourly_other_kw": [round(x, 2) for x in other],
                    "hourly_total_kw": [round(x, 2) for x in total],
                    "timestamps": timestamps,
                    "source": "demand_multi_step",
                }
        except Exception as exc:
            logger.warning("Demand fetch failed: %s", exc)
            return self._demand_fallback()

    async def _get_demand_batch_summary(self) -> dict[str, Any]:
        """Fallback: ambil demand dari batch endpoint."""
        try:
            import httpx
            payload = {
                "end_use_cols": ["HVAC", "Lighting", "Pump"],
                "sequence_length": 24,
                "forecast_horizon": 24,
            }
            async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT_S) as client:
                resp = await client.post(
                    f"{self._base_url}/ai/forecast/batch",
                    json=payload,
                )
                if resp.status_code != 200:
                    return self._demand_fallback()
                data = resp.json()
                return {
                    "available": True,
                    "total_hvac_kwh": 0.0,
                    "total_other_kwh": 0.0,
                    "total_demand_kwh": float(data.get("total", 0.0)),
                    "demand_confidence": 0.80,
                    "hourly_hvac_kw": [],
                    "hourly_other_kw": [],
                    "hourly_total_kw": [float(data.get("total", 0.0))],
                    "timestamps": [data.get("timestamp", "")],
                    "source": "demand_batch_fallback",
                }
        except Exception as exc:
            logger.warning("Demand batch fallback failed: %s", exc)
            return self._demand_fallback()

    @staticmethod
    def _demand_fallback() -> dict[str, Any]:
        return {
            "available": False,
            "total_hvac_kwh": 0.0,
            "total_other_kwh": 0.0,
            "total_demand_kwh": 0.0,
            "demand_confidence": 0.0,
            "hourly_hvac_kw": [],
            "hourly_other_kw": [],
            "hourly_total_kw": [],
            "timestamps": [],
            "source": "fallback",
        }

    # ------------------------------------------------------------------
    # 3. BMS Summary / Battery State
    # ------------------------------------------------------------------
    async def _get_battery_summary(self) -> dict[str, Any]:
        """Ambil state baterai dari BMS bridge + static spec."""
        battery = dict(_DEFAULT_BATTERY_SPEC)  # start dengan fallback
        battery["available"] = False
        battery["source"] = "static_fallback"

        try:
            import httpx
            async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT_S) as client:
                resp = await client.get(f"{self._base_url}/api/bms/summary")
                if resp.status_code == 200:
                    data = resp.json()
                    # SOC dari endpoint (0-1), konversi ke persen
                    soc_raw = data.get("soc", 0.5)
                    battery["soc_pct"] = round(float(soc_raw) * 100, 1)
                    battery["available"] = True
                    battery["source"] = "bms_bridge"
        except Exception as exc:
            logger.warning("BMS fetch failed: %s", exc)
            battery["soc_pct"] = 50.0  # fallback SOC 50%

        return battery

    # ------------------------------------------------------------------
    # 4. Weather / Actual State
    # ------------------------------------------------------------------
    async def _get_weather_summary(self) -> dict[str, Any]:
        """Ambil kondisi cuaca terkini dari AWS endpoint."""
        try:
            import httpx
            async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT_S) as client:
                resp = await client.get(
                    f"{self._base_url}/api/v1/weather/aws/latest?station=AWS_GEDUNG&limit=1"
                )
                if resp.status_code != 200:
                    return self._weather_fallback()
                data = resp.json()
                obs = data[0] if isinstance(data, list) and data else data
                if not obs:
                    return self._weather_fallback()

                return {
                    "available": True,
                    "suhu_c": float(obs.get("suhu", 30.0)),
                    "rh_pct": float(obs.get("rh", 70.0)),
                    "ghi_w_m2": float(obs.get("ghi", 0.0)),
                    "wind_speed_ms": float(obs.get("wind_speed_avg", 0.0)),
                    "timestamp": str(obs.get("timestamp", "")),
                    "source": "weather_aws",
                }
        except Exception as exc:
            logger.warning("Weather fetch failed: %s", exc)
            return self._weather_fallback()

    @staticmethod
    def _weather_fallback() -> dict[str, Any]:
        return {
            "available": False,
            "suhu_c": 30.0,
            "rh_pct": 70.0,
            "ghi_w_m2": 0.0,
            "wind_speed_ms": 0.0,
            "timestamp": "",
            "source": "fallback",
        }

    # ------------------------------------------------------------------
    # 5. Precooling AI Advisory
    # ------------------------------------------------------------------
    async def _get_precooling_advisory(self) -> dict[str, Any]:
        """Ambil rekomendasi precooling AI dari endpoint advisory."""
        try:
            import httpx
            now = datetime.now(timezone.utc)
            # Cari suhu dari weather (gunakan fallback jika weather belum di-fetch)
            suhu = 30.0
            payload = {
                "timestamp": now.isoformat(),
                "suhu_jam": suhu,
                "kWh_per_jam": 500.0,
                "tipe_hari": "weekday",
                "musim": "kemarau",
            }
            async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT_S) as client:
                resp = await client.post(
                    f"{self._base_url}/api/v5/precooling/ai-decision",
                    json=payload,
                )
                if resp.status_code != 200:
                    return self._precooling_fallback()
                data = resp.json()
                return {
                    "available": True,
                    "should_precool": bool(data.get("should_precool", False)),
                    "target_setpoint_c": data.get("target_setpoint_c"),
                    "confidence": float(data.get("confidence", 0.0)),
                    "is_precooling_window": bool(data.get("is_precooling_window", False)),
                    "advisory_note": str(data.get("advisory_note", "")),
                    "fallback_used": bool(data.get("fallback_used", False)),
                    "source": "precooling_ai",
                }
        except Exception as exc:
            logger.warning("Precooling advisory fetch failed: %s", exc)
            return self._precooling_fallback()

    @staticmethod
    def _precooling_fallback() -> dict[str, Any]:
        return {
            "available": False,
            "should_precool": False,
            "target_setpoint_c": None,
            "confidence": 0.0,
            "is_precooling_window": False,
            "advisory_note": "Precooling AI tidak tersedia.",
            "fallback_used": False,
            "source": "fallback",
        }

    # ------------------------------------------------------------------
    # 6. Check komponen status (dengan HEAD / GET ringan)
    # ------------------------------------------------------------------
    async def check_component_status(self) -> dict[str, Any]:
        """Cek ketersediaan semua endpoint sumber data."""
        supply, demand, battery, weather, precooling = await asyncio.gather(
            self._check_supply_status(),
            self._check_demand_status(),
            self._check_battery_status(),
            self._check_weather_status(),
            self._check_precooling_status(),
        )
        return {
            "supply_forecast": supply,
            "demand_forecast": demand,
            "battery_state": battery,
            "weather": weather,
            "precooling_advisory": precooling,
        }

    async def _check_supply_status(self) -> dict:
        try:
            import httpx
            async with httpx.AsyncClient(timeout=5) as c:
                r = await c.get(f"{self._base_url}/api/v1/forecast/supply/predictions/production")
                return {"available": r.status_code == 200}
        except Exception:
            return {"available": False}

    async def _check_demand_status(self) -> dict:
        try:
            import httpx
            async with httpx.AsyncClient(timeout=5) as c:
                r = await c.get(f"{self._base_url}/health")
                return {"available": r.status_code == 200}
        except Exception:
            return {"available": False}

    async def _check_battery_status(self) -> dict:
        try:
            import httpx
            async with httpx.AsyncClient(timeout=5) as c:
                r = await c.get(f"{self._base_url}/api/bms/summary")
                return {"available": r.status_code == 200}
        except Exception:
            return {"available": False}

    async def _check_weather_status(self) -> dict:
        try:
            import httpx
            async with httpx.AsyncClient(timeout=5) as c:
                r = await c.get(f"{self._base_url}/api/v1/weather/aws/latest?limit=1")
                return {"available": r.status_code == 200}
        except Exception:
            return {"available": False}

    async def _check_precooling_status(self) -> dict:
        try:
            import httpx
            async with httpx.AsyncClient(timeout=5) as c:
                r = await c.get(f"{self._base_url}/api/v5/precooling/ai-decision/status")
                return {"available": r.status_code == 200}
        except Exception:
            return {"available": False}

    # ------------------------------------------------------------------
    # 7. Aggregasi Utama
    # ------------------------------------------------------------------
    async def aggregate_all(self) -> dict[str, Any]:
        """
        Ambil semua data dari 5 sumber secara paralel.
        Return dict yang siap dikonsumsi endpoint advisory.
        """
        supply, demand, battery, weather, precooling = await asyncio.gather(
            self._get_supply_summary(),
            self._get_demand_summary(),
            self._get_battery_summary(),
            self._get_weather_summary(),
            self._get_precooling_advisory(),
        )
        return {
            "supply": supply,
            "demand": demand,
            "battery": battery,
            "weather": weather,
            "precooling": precooling,
        }

    # ------------------------------------------------------------------
    # 8. Generate Advisory Recommendation
    # ------------------------------------------------------------------
    async def generate_advisory(self) -> dict[str, Any]:
        """
        Generate advisory recommendation berdasarkan aggregated data.
        Menggunakan logika rule-based sederhana (tidak memanggil optimizer).
        """
        agg = await self.aggregate_all()
        supply = agg["supply"]
        demand = agg["demand"]
        battery = agg["battery"]
        weather = agg["weather"]
        precooling = agg["precooling"]

        # Hitung indikator
        re_available = supply.get("available", False) and supply.get("total_re_kwh", 0.0) > 50.0
        demand_high = demand.get("total_demand_kwh", 0.0) > 500.0
        battery_ready = battery.get("available", False) and battery.get("soc_pct", 0.0) > 30.0
        precooling_active = precooling.get("available", False) and precooling.get("should_precool", False)

        # Skor optimasi (0-1)
        optimization_score = 0.5
        reasons = []

        if re_available:
            optimization_score += 0.2
            reasons.append("Renewable energy tersedia")
        if demand_high and battery_ready:
            optimization_score += 0.2
            reasons.append("Baterai siap untuk peak shaving")
        if precooling_active:
            optimization_score += 0.1
            reasons.append("Precooling aktif — thermal storage")
        if not demand_high:
            optimization_score -= 0.1
            reasons.append("Demand rendah — optimasi kurang berdampak")

        optimization_score = max(0.0, min(1.0, optimization_score))
        should_optimize = optimization_score >= 0.5

        # Hitung expected RE utilization
        total_demand = demand.get("total_demand_kwh", 0.0)
        total_re = supply.get("total_re_kwh", 0.0)
        if total_demand > 0:
            re_util_pct = round(min(100.0, (total_re / total_demand) * 100), 1)
        else:
            re_util_pct = 0.0

        # Expected cost
        grid_import = max(0.0, total_demand - total_re - battery.get("capacity_kwh", 80.0) * 0.5)
        expected_cost = round(grid_import * _TARIFF_RP_PER_KWH, 0)
        expected_emissions = round(grid_import * _GRID_EMISSION_KGCO2_PER_KWH, 2)

        # Risk assessment
        comfort_risk = "low"
        health_risk = "low_seasonal"
        battery_risk = "low"
        risk_explanations = []

        if precooling_active and precooling.get("confidence", 0.0) < 0.7:
            comfort_risk = "medium"
            risk_explanations.append("Precooling confidence rendah")

        if not battery_ready:
            battery_risk = "medium"
            risk_explanations.append("Baterai SOC rendah atau tidak tersedia")

        if weather.get("suhu_c", 30.0) > 35.0:
            comfort_risk = "high"
            health_risk = "medium_heat_stress"
            risk_explanations.append("Suhu ekstrem >35°C — risiko heat stress")

        # Decision explanation
        explanation = "; ".join(reasons) if reasons else "Data tidak mencukupi untuk optimasi."

        # Fallback detection
        fallback_used = any(
            not agg[k].get("available", True)
            for k in ["supply", "demand", "battery", "weather", "precooling"]
        )

        # Planning recommendation
        if should_optimize:
            # Rekomendasi penggunaan baterai
            if battery.get("soc_pct", 50.0) > 60.0:
                battery_use = "discharge_during_peak: Gunakan baterai pada jam sibuk (12:00-14:00)."
            elif battery.get("soc_pct", 50.0) > 30.0:
                battery_use = "partial_discharge: Baterai siap untuk peak shaving terbatas."
            else:
                battery_use = "charge_from_re: Isi baterai dari RE jika tersedia."
        else:
            battery_use = "idle: Tidak perlu dispatch baterai saat ini."

        # Energy plan
        energy_plan_parts = []
        if re_available:
            energy_plan_parts.append(f"Utilisasi RE: {re_util_pct}% dari total demand")
        if battery_ready and should_optimize:
            energy_plan_parts.append(
                f"Baterai: discharge {battery.get('soc_pct', 50.0):.0f}% SOC → "
                f"~{battery.get('capacity_kwh', 80.0) * battery.get('soc_pct', 50.0) / 100:.0f} kWh tersedia"
            )
        if grid_import > 0:
            energy_plan_parts.append(f"Grid import: {grid_import:.0f} kWh (estimated cost Rp{expected_cost:,.0f})")
        else:
            energy_plan_parts.append("Grid import minimal — net-zero mendekati tercapai")

        energy_plan = "; ".join(energy_plan_parts)

        # Precooling window recommendation
        precooling_window = None
        if precooling.get("should_precool", False):
            precooling_window = "06:00-08:00 (pre-occupancy)"
        elif re_available and supply.get("total_re_kwh", 0.0) > 100.0:
            precooling_window = "recommended_if_needed: RE melimpah, precooling bisa diaktifkan manual."
        else:
            precooling_window = "not_recommended"

        # Risk summary
        risk_summary = "; ".join(risk_explanations) if risk_explanations else "No significant risks detected."

        return {
            "recommended_energy_plan": energy_plan,
            "recommended_precooling_window": precooling_window,
            "battery_use_recommendation": battery_use,
            "expected_RE_utilization_pct": re_util_pct,
            "expected_cost_rp": expected_cost,
            "expected_emissions_kgco2": expected_emissions,
            "comfort_risk": comfort_risk,
            "health_risk": health_risk,
            "battery_risk": battery_risk,
            "risk_explanation": risk_summary,
            "fallback_needed": fallback_used,
            "decision_explanation": explanation,
            "mode": "advisory_only",
            "human_approval_required": True,
            "policy": "cost_opt",
            "optimization_score": round(optimization_score, 4),
            "should_optimize": should_optimize,
            "component_data": agg,
        }
