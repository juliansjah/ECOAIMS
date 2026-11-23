"""
Indoor Climate CSV Upload API
Endpoint yang lebih user-friendly untuk upload CSV data cuaca dalam ruangan
"""

from fastapi import APIRouter, UploadFile, File, HTTPException, Depends
from sqlalchemy.orm import Session
from typing import List, Dict, Any, Optional
import csv
import io
import logging
from datetime import datetime, timezone
import uuid

from api.database import get_db
from api.models import IndoorReading

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/indoor", tags=["indoor-climate"])


@router.post("/csv-upload", summary="Upload CSV file untuk Indoor Climate data")
async def upload_indoor_csv(
    file: UploadFile = File(...),
    zone_id: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Upload CSV file berisi data cuaca dalam ruangan
    
    Expected CSV format:
    ```
    timestamp_utc,zone_id,zone_temp_c,zone_rh_pct,co2_ppm
    2024-01-15T10:00:00Z,ZONE_A,22.5,45.2,450
    2024-01-15T10:15:00Z,ZONE_A,22.6,45.1,455
    ```
    
    Or dengan header alternatif:
    - timestamp atau ts (instead of timestamp_utc)
    - temp_c atau temperature (instead of zone_temp_c)
    - rh_pct atau humidity (instead of zone_rh_pct)
    - co2 (instead of co2_ppm) - optional
    
    Parameters:
    - file: CSV file
    - zone_id: Optional - jika semua data untuk zone yang sama
    
    Returns:
    - Upload summary dengan jumlah rows yang accepted/rejected
    """
    if not file.filename.lower().endswith('.csv'):
        raise HTTPException(
            status_code=400,
            detail="File harus berekstensi .csv"
        )
    
    try:
        # Read file content
        content = await file.read()
        
        # Decode CSV
        text = content.decode('utf-8')
        csv_reader = csv.DictReader(io.StringIO(text))
        
        if not csv_reader.fieldnames:
            raise HTTPException(
                status_code=400,
                detail="CSV file kosong atau format tidak valid"
            )
        
        # Validate headers
        headers = {h.lower().strip() for h in (csv_reader.fieldnames or [])}
        required = {'timestamp_utc', 'zone_id', 'zone_temp_c', 'zone_rh_pct'}
        required_alt = {
            'timestamp': 'timestamp_utc',
            'ts': 'timestamp_utc',
            'temp_c': 'zone_temp_c',
            'temperature': 'zone_temp_c',
            'temp': 'zone_temp_c',
            'rh_pct': 'zone_rh_pct',
            'rh': 'zone_rh_pct',
            'humidity': 'zone_rh_pct',
            'humidity_pct': 'zone_rh_pct',
            'co2_ppm': 'co2_ppm',
            'co2': 'co2_ppm'
        }
        
        # Map header alternatives
        header_map = {}
        for alt, canonical in required_alt.items():
            if alt in headers and canonical not in headers:
                header_map[alt] = canonical
        
        # Check required fields
        available_headers = set(headers) | set(header_map.keys())
        if not {'timestamp_utc', 'ts', 'timestamp'} & available_headers:
            raise HTTPException(
                status_code=400,
                detail="CSV harus memiliki kolom timestamp (atau timestamp_utc/ts)"
            )
        if not {'zone_id'} & available_headers:
            if not zone_id:
                raise HTTPException(
                    status_code=400,
                    detail="CSV harus memiliki kolom zone_id atau berikan zone_id parameter"
                )
        if not {'zone_temp_c', 'temp_c', 'temperature', 'temp'} & available_headers:
            raise HTTPException(
                status_code=400,
                detail="CSV harus memiliki kolom temperature (zone_temp_c/temp_c/temperature/temp)"
            )
        if not {'zone_rh_pct', 'rh_pct', 'rh', 'humidity', 'humidity_pct'} & available_headers:
            raise HTTPException(
                status_code=400,
                detail="CSV harus memiliki kolom humidity (zone_rh_pct/rh_pct/rh/humidity/humidity_pct)"
            )
        
        # Parse data
        accepted = 0
        rejected = 0
        errors = []
        records = []
        
        for row_num, row in enumerate(csv_reader, start=2):  # Start at 2 (header is row 1)
            try:
                # Extract fields with mapping
                ts_str = None
                for ts_key in ['timestamp_utc', 'timestamp', 'ts']:
                    if ts_key in row:
                        ts_str = row[ts_key]
                        break
                
                if not ts_str:
                    raise ValueError(f"timestamp tidak ditemukan")
                
                # Parse timestamp
                ts_str = ts_str.strip()
                if ts_str.endswith('Z'):
                    ts_str = ts_str[:-1] + '+00:00'
                timestamp_utc = datetime.fromisoformat(ts_str)
                if timestamp_utc.tzinfo is None:
                    timestamp_utc = timestamp_utc.replace(tzinfo=timezone.utc)
                else:
                    timestamp_utc = timestamp_utc.astimezone(timezone.utc)
                
                # Zone ID
                zone_id_val = row.get('zone_id', '').strip() or zone_id
                if not zone_id_val:
                    raise ValueError("zone_id tidak ditemukan dan tidak ada default")
                
                # Temperature
                temp_str = None
                for temp_key in ['zone_temp_c', 'temp_c', 'temperature', 'temp']:
                    if temp_key in row and row[temp_key].strip():
                        temp_str = row[temp_key].strip()
                        break
                if not temp_str:
                    raise ValueError("temperature tidak ditemukan")
                zone_temp_c = float(temp_str)
                if not (-50.0 <= zone_temp_c <= 80.0):
                    raise ValueError(f"temperature out of range: {zone_temp_c}")
                
                # Humidity
                rh_str = None
                for rh_key in ['zone_rh_pct', 'rh_pct', 'rh', 'humidity', 'humidity_pct']:
                    if rh_key in row and row[rh_key].strip():
                        rh_str = row[rh_key].strip()
                        break
                if not rh_str:
                    raise ValueError("humidity tidak ditemukan")
                zone_rh_pct = float(rh_str)
                if not (0.0 <= zone_rh_pct <= 100.0):
                    raise ValueError(f"humidity out of range: {zone_rh_pct}")
                
                # CO2 (optional)
                co2_str = row.get('co2_ppm') or row.get('co2', '')
                co2_ppm = None
                if co2_str and co2_str.strip():
                    try:
                        co2_ppm = float(co2_str.strip())
                        if not (200.0 <= co2_ppm <= 20000.0):
                            raise ValueError(f"co2 out of range: {co2_ppm}")
                    except ValueError:
                        pass  # Skip invalid CO2
                
                # Create record
                record = IndoorReading(
                    zone_id=zone_id_val,
                    timestamp_utc=timestamp_utc,
                    zone_temp_c=zone_temp_c,
                    zone_rh_pct=zone_rh_pct,
                    co2_ppm=co2_ppm,
                    source="csv_upload"
                )
                db.add(record)
                records.append(record)
                accepted += 1
                
            except Exception as e:
                rejected += 1
                errors.append({
                    "row": row_num,
                    "error": str(e),
                    "data": row
                })
        
        # Commit all records
        try:
            db.commit()
        except Exception as e:
            db.rollback()
            raise HTTPException(
                status_code=500,
                detail=f"Error saving to database: {str(e)}"
            )
        
        return {
            "status": "success",
            "filename": file.filename,
            "summary": {
                "total_rows": accepted + rejected,
                "accepted": accepted,
                "rejected": rejected,
                "success_rate": f"{100.0 * accepted / (accepted + rejected) if (accepted + rejected) > 0 else 0:.1f}%"
            },
            "zones_affected": list(set(r.zone_id for r in records)) if records else [],
            "timestamp_range": {
                "start": min([r.timestamp_utc for r in records]).isoformat() if records else None,
                "end": max([r.timestamp_utc for r in records]).isoformat() if records else None
            },
            "errors": errors if errors else None,
            "message": f"Upload selesai: {accepted} data diterima" + (f", {rejected} ditolak" if rejected > 0 else ""),
            "next_step": "Lihat data di tab Monitoring > Indoor Climate"
        }
    
    except Exception as e:
        logger.error(f"Error uploading indoor CSV: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Error processing CSV: {str(e)}"
        )


@router.get("/status", summary="Get status dan stats data Indoor Climate")
async def get_indoor_status(
    zone_id: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Get current status dan statistics untuk Indoor Climate data
    """
    try:
        # Query latest data
        if zone_id:
            latest = db.query(IndoorReading).filter(
                IndoorReading.zone_id == zone_id
            ).order_by(IndoorReading.timestamp_utc.desc()).first()
        else:
            latest = db.query(IndoorReading).order_by(
                IndoorReading.timestamp_utc.desc()
            ).first()
        
        if not latest:
            return {
                "status": "no_data",
                "message": "Belum ada data Indoor Climate. Upload CSV untuk memulai.",
                "zones": [],
                "latest_reading": None,
                "data_points": 0
            }
        
        # Get all zones
        all_zones = db.query(IndoorReading.zone_id).distinct().all()
        zones = [z[0] for z in all_zones]
        
        # Count data points
        total_count = db.query(IndoorReading).count()
        
        return {
            "status": "operational",
            "message": f"Data Indoor Climate aktif dengan {len(zones)} zone",
            "zones": zones,
            "total_data_points": total_count,
            "latest_reading": {
                "zone_id": latest.zone_id,
                "timestamp_utc": latest.timestamp_utc.isoformat() if latest.timestamp_utc else None,
                "temperature_c": latest.zone_temp_c,
                "humidity_pct": latest.zone_rh_pct,
                "co2_ppm": latest.co2_ppm
            },
            "data_age_minutes": (datetime.now(timezone.utc) - latest.timestamp_utc).total_seconds() / 60 if latest.timestamp_utc else None
        }
    
    except Exception as e:
        logger.error(f"Error getting indoor status: {e}")
        return {
            "status": "error",
            "message": f"Error: {str(e)}",
            "zones": [],
            "latest_reading": None
        }


@router.get("/zones", summary="Get list of zones dengan data Indoor Climate")
async def get_indoor_zones(
    db: Session = Depends(get_db)
):
    """
    Get list zones yang punya data Indoor Climate
    """
    try:
        zones = db.query(IndoorReading.zone_id).distinct().all()
        zone_list = [z[0] for z in zones]
        
        return {
            "zones": zone_list,
            "total_zones": len(zone_list),
            "status": "operational" if zone_list else "no_zones",
            "message": f"Ditemukan {len(zone_list)} zone" if zone_list else "Belum ada data zone"
        }
    
    except Exception as e:
        logger.error(f"Error getting indoor zones: {e}")
        return {
            "zones": [],
            "total_zones": 0,
            "status": "error",
            "message": f"Error: {str(e)}"
        }
