from datetime import datetime, timezone
import logging

from fastapi import FastAPI
from pydantic import BaseModel
from pathlib import Path
from battery.bms_backend import BatteryManagementSystem

from api.http_middleware import add_request_id_middleware
logger = logging.getLogger(__name__)

app = FastAPI(title="ECO-AIMS BMS Backend", version="1.0")
add_request_id_middleware(app, skip_paths={"/health"}, logger=logger)
bms = BatteryManagementSystem()


class MeasurementIn(BaseModel):
    pack_voltage: float
    pack_current: float
    pack_temp: float
    cell_voltages: list[float]
    cell_temps: list[float]

class RenewableIn(BaseModel):
    pv_power: float
    wind_power: float
    load_power: float

@app.post("/bms/measurement")
def post_measurement(data: MeasurementIn):
    """Terima data pengukuran paket dan sel."""
    bms.update_pack_measurement(data.pack_voltage, data.pack_current, data.pack_temp)
    bms.update_cell_measurement(data.cell_voltages, data.cell_temps)
    return {"status": "ok", "alerts": bms.alerts}

@app.post("/bms/integrate-renewable")
def integrate_renewable(data: RenewableIn):
    """Integrasi energi terbarukan dan kembalikan arus rencana."""
    result = bms.integrate_renewable(data.pv_power, data.wind_power, data.load_power)
    return {"status": "ok", "result": result}

@app.get("/bms/status")
def get_status():
    """Status lengkap BMS."""
    return {
        "soc": bms.get_soc(),
        "protection": bms.check_protection(),
        "balance": bms.balance_cells(),
        "alerts": bms.alerts,
    }

@app.post("/bms/log-event")
def log_event(event: str, data: dict | None = None):
    """Catat event ke log BMS."""
    bms.log_event(event, data)
    return {"status": "logged"}

@app.get("/bms/export-log")
def export_log():
    """Unduh log sebagai JSON."""
    path = Path("output") / "bms_log.json"
    bms.save_log(path)
    return {"log_file": str(path), "entries": len(bms.log)}


@app.get("/health")
def health():
    return {"status": "ok", "time": datetime.now(timezone.utc).isoformat()}
