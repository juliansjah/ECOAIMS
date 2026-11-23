from datetime import datetime, timedelta, timezone
import logging

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
import pandas as pd
import numpy as np
import io
import json
from pathlib import Path

from api.http_middleware import add_request_id_middleware


logger = logging.getLogger(__name__)

app = FastAPI(title="ECO-AIMS Report API", version="1.0")
add_request_id_middleware(app, skip_paths={"/health"}, logger=logger)

class ReportRequest(BaseModel):
    start_date: str
    end_date: str
    report_type: str  # "energy", "battery", "summary", "efficiency"
    format: str = "csv"  # "csv" or "pdf"

@app.post("/reports/generate")
def generate_report(request: ReportRequest):
    """Generate energy report based on date range and type."""
    try:
        start_dt = datetime.fromisoformat(request.start_date)
        end_dt = datetime.fromisoformat(request.end_date)
        
        # Simulate data generation (in real implementation, fetch from database)
        date_range = pd.date_range(start_dt, end_dt, freq="h")
        
        if request.report_type == "energy":
            data = {
                "timestamp": date_range,
                "pv_generation_kwh": [max(0, 40 + 20 * np.sin(i * 0.1)) for i in range(len(date_range))],
                "wind_generation_kwh": [20 + 10 * np.cos(i * 0.15) for i in range(len(date_range))],
                "load_consumption_kwh": [40 + 10 * np.cos(i * 0.12) for i in range(len(date_range))],
                "grid_import_kwh": [max(0, 20 - 10 * np.sin(i * 0.1)) for i in range(len(date_range))],
                "grid_export_kwh": [max(0, 30 * np.sin(i * 0.1) - 10) for i in range(len(date_range))],
                "battery_soc": [0.5 + 0.3 * np.sin(i * 0.05) for i in range(len(date_range))]
            }
            df = pd.DataFrame(data)
            filename = f"energy_report_{start_dt.strftime('%Y%m%d')}_{end_dt.strftime('%Y%m%d')}"
            
        elif request.report_type == "battery":
            data = {
                "timestamp": date_range,
                "battery_voltage": [48.0 + 2 * np.sin(i * 0.1) for i in range(len(date_range))],
                "battery_current": [10 * np.sin(i * 0.08) for i in range(len(date_range))],
                "battery_temperature": [25 + 5 * np.sin(i * 0.06) for i in range(len(date_range))],
                "battery_soc": [0.5 + 0.3 * np.sin(i * 0.05) for i in range(len(date_range))],
                "charge_cycles": [i * 0.01 for i in range(len(date_range))]
            }
            df = pd.DataFrame(data)
            filename = f"battery_report_{start_dt.strftime('%Y%m%d')}_{end_dt.strftime('%Y%m%d')}"
            
        elif request.report_type == "summary":
            # Summary statistics
            total_hours = len(date_range)
            total_pv = sum(max(0, 40 + 20 * np.sin(i * 0.1)) for i in range(total_hours))
            total_wind = sum(20 + 10 * np.cos(i * 0.15) for i in range(total_hours))
            total_load = sum(40 + 10 * np.cos(i * 0.12) for i in range(total_hours))
            total_grid_import = sum(max(0, 20 - 10 * np.sin(i * 0.1)) for i in range(total_hours))
            total_grid_export = sum(max(0, 30 * np.sin(i * 0.1) - 10) for i in range(total_hours))
            
            data = {
                "Metric": ["Total PV Generation (kWh)", "Total Wind Generation (kWh)", "Total Load (kWh)", 
                          "Grid Import (kWh)", "Grid Export (kWh)", "Self-Consumption Ratio (%)", 
                          "Self-Sufficiency Ratio (%)", "CO2 Avoided (kg)"],
                "Value": [f"{total_pv:.2f}", f"{total_wind:.2f}", f"{total_load:.2f}", 
                           f"{total_grid_import:.2f}", f"{total_grid_export:.2f}", 
                           f"{((total_pv + total_wind - total_grid_export) / (total_pv + total_wind) * 100):.2f}",
                           f"{((total_pv + total_wind - total_grid_export) / total_load * 100):.2f}",
                           f"{(total_pv + total_wind) * 0.68:.2f}"]
            }
            df = pd.DataFrame(data)
            filename = f"summary_report_{start_dt.strftime('%Y%m%d')}_{end_dt.strftime('%Y%m%d')}"
            
        elif request.report_type == "efficiency":
            # Efficiency metrics
            efficiencies = [85 + 10 * np.sin(i * 0.1) for i in range(len(date_range))]
            data = {
                "timestamp": date_range,
                "pv_efficiency": efficiencies,
                "wind_efficiency": [88 + 5 * np.cos(i * 0.08) for i in range(len(date_range))],
                "battery_efficiency": [92 + 3 * np.sin(i * 0.06) for i in range(len(date_range))],
                "system_efficiency": [90 + 5 * np.sin(i * 0.05) for i in range(len(date_range))]
            }
            df = pd.DataFrame(data)
            filename = f"efficiency_report_{start_dt.strftime('%Y%m%d')}_{end_dt.strftime('%Y%m%d')}"
            
        else:
            raise HTTPException(status_code=400, detail="Invalid report type")
        
        # Save to file
        output_dir = Path("output/reports")
        output_dir.mkdir(parents=True, exist_ok=True)
        
        if request.format == "csv":
            file_path = output_dir / f"{filename}.csv"
            df.to_csv(file_path, index=False)
            media_type = "text/csv"
        elif request.format == "json":
            file_path = output_dir / f"{filename}.json"
            df.to_json(file_path, orient="records", date_format="iso")
            media_type = "application/json"
        else:
            raise HTTPException(status_code=400, detail="Invalid format. Use 'csv' or 'json'")
        
        return {
            "status": "success",
            "file_path": str(file_path),
            "filename": f"{filename}.{request.format}",
            "rows": len(df),
            "start_date": request.start_date,
            "end_date": request.end_date,
            "report_type": request.report_type
        }
        
    except ValueError:
        raise HTTPException(status_code=400, detail="start_date/end_date must be ISO8601")
    except Exception as e:
        logger.exception("report_generate_error")
        raise HTTPException(status_code=500, detail=f"Error generating report: {str(e)}")

@app.get("/reports/download/{filename}")
def download_report(filename: str):
    """Download generated report file."""
    file_path = Path(f"output/reports/{filename}")
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Report file not found")
    
    if filename.endswith(".csv"):
        media_type = "text/csv"
    elif filename.endswith(".json"):
        media_type = "application/json"
    else:
        media_type = "application/octet-stream"
    
    return FileResponse(path=file_path, media_type=media_type, filename=filename)

@app.get("/reports/list")
def list_reports():
    """List all available reports."""
    reports_dir = Path("output/reports")
    if not reports_dir.exists():
        return {"reports": [], "count": 0}
    
    reports = []
    for file_path in reports_dir.glob("*"):
        if file_path.is_file():
            stat = file_path.stat()
            reports.append({
                "filename": file_path.name,
                "size": stat.st_size,
                "created": datetime.fromtimestamp(stat.st_ctime).isoformat(),
                "modified": datetime.fromtimestamp(stat.st_mtime).isoformat()
            })
    
    return {"reports": sorted(reports, key=lambda x: x["modified"], reverse=True), "count": len(reports)}

@app.get("/reports/templates")
def get_report_templates():
    """Get available report templates."""
    return {
        "templates": [
            {
                "id": "energy",
                "name": "Energy Generation & Consumption",
                "description": "Detailed hourly energy data including PV, wind, load, and grid exchange"
            },
            {
                "id": "battery", 
                "name": "Battery Performance",
                "description": "Battery metrics including SOC, voltage, current, temperature, and cycles"
            },
            {
                "id": "summary",
                "name": "System Summary",
                "description": "High-level system performance metrics and efficiency ratios"
            },
            {
                "id": "efficiency",
                "name": "System Efficiency",
                "description": "Component and system efficiency trends over time"
            }
        ]
    }


@app.get("/health")
def health():
    return {"status": "ok", "time": datetime.now(timezone.utc).isoformat()}
