from __future__ import annotations

import gzip
import json

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, ValidationError

from api.rate_limit import limiter
from utils.contract_meta import CONTRACT_HASH, CONTRACT_VERSION


class OptimizationPayload(BaseModel):
    renewable_energy_avail: float
    demand_energy: float
    battery_SOC: float
    grid_energy_avail: float
    priority: str = "renewable"
    solar_avail: float | None = None
    wind_avail: float | None = None

    @property
    def solar_component(self) -> float:
        if self.solar_avail is not None:
            return self.solar_avail
        return self.renewable_energy_avail * 0.7

    @property
    def wind_component(self) -> float:
        if self.wind_avail is not None:
            return self.wind_avail
        return self.renewable_energy_avail * 0.3


def register_optimize_simple_route(app: FastAPI) -> None:
    @app.post("/optimize")
    @limiter.limit("120/minute")
    async def optimize_energy_distribution(request: Request):
        try:
            raw = await request.body()
            if request.headers.get("content-encoding", "").lower() == "gzip":
                raw = gzip.decompress(raw)
            data = json.loads(raw.decode("utf-8"))
            payload = OptimizationPayload(**data)

            solar_avail = payload.solar_component
            wind_avail = payload.wind_component

            energy_from_solar = 0.0
            energy_from_wind = 0.0
            energy_from_battery = 0.0
            energy_from_grid = 0.0
            remaining_demand = payload.demand_energy

            if payload.priority == "renewable":
                energy_from_solar = min(solar_avail, remaining_demand)
                remaining_demand -= energy_from_solar
                energy_from_wind = min(wind_avail, remaining_demand)
                remaining_demand -= energy_from_wind
                if remaining_demand > 0:
                    battery_capacity_kwh = 100.0
                    available_battery_kwh = max(0.0, (payload.battery_SOC - 0.2) * battery_capacity_kwh)
                    energy_from_battery = min(available_battery_kwh, remaining_demand)
                    remaining_demand -= energy_from_battery
                if remaining_demand > 0:
                    energy_from_grid = min(payload.grid_energy_avail, remaining_demand)
                    remaining_demand -= energy_from_grid
            elif payload.priority == "battery":
                battery_capacity_kwh = 100.0
                available_battery_kwh = max(0.0, (payload.battery_SOC - 0.2) * battery_capacity_kwh)
                energy_from_battery = min(available_battery_kwh, remaining_demand)
                remaining_demand -= energy_from_battery
                if remaining_demand > 0:
                    energy_from_solar = min(solar_avail, remaining_demand)
                    remaining_demand -= energy_from_solar
                    energy_from_wind = min(wind_avail, remaining_demand)
                    remaining_demand -= energy_from_wind
                if remaining_demand > 0:
                    energy_from_grid = min(payload.grid_energy_avail, remaining_demand)
                    remaining_demand -= energy_from_grid
            elif payload.priority == "grid":
                energy_from_grid = min(payload.grid_energy_avail, remaining_demand)
                remaining_demand -= energy_from_grid
                if remaining_demand > 0:
                    energy_from_solar = min(solar_avail, remaining_demand)
                    remaining_demand -= energy_from_solar
                    energy_from_wind = min(wind_avail, remaining_demand)
                    remaining_demand -= energy_from_wind
                if remaining_demand > 0:
                    battery_capacity_kwh = 100.0
                    available_battery_kwh = max(0.0, (payload.battery_SOC - 0.2) * battery_capacity_kwh)
                    energy_from_battery = min(available_battery_kwh, remaining_demand)
                    remaining_demand -= energy_from_battery
            else:
                raise HTTPException(status_code=400, detail="priority must be renewable, battery, or grid")

            return {
                "contract_manifest_id": "optimize_contract",
                "contract_manifest_version": CONTRACT_VERSION,
                "contract_manifest_hash": CONTRACT_HASH,
                "status": "success",
                "energy_distribution": {
                    "solar": energy_from_solar,
                    "wind": energy_from_wind,
                    "battery": energy_from_battery,
                    "grid": energy_from_grid,
                    "unmet": remaining_demand,
                },
                "input": payload.dict(),
            }
        except HTTPException:
            raise
        except ValidationError as e:
            raise HTTPException(status_code=422, detail=e.errors())
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))
