"""
API endpoints for Phase-3 cache operations
Features:
- Dual-write ingestion endpoint
- Snapshot retrieval
- Reconciliation triggers
- Metrics exposure (Prometheus format with cache_hit, cache_mismatch_count)
- Health checks
"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session
from typing import Dict, Any, List, Optional
import logging
from datetime import datetime, timezone

from ..database import get_db
from ..cache_service import get_cache_service, CacheService
from ..models import IndoorReading

router = APIRouter(prefix="/api/v3/cache", tags=["cache"])
logger = logging.getLogger(__name__)


@router.post("/ingest", summary="Dual-write ingestion endpoint")
async def ingest_reading(
    reading_data: Dict[str, Any],
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    cache_service: CacheService = Depends(get_cache_service)
):
    """
    Ingest a reading with dual-write to database and cache
    
    Request body should contain:
    - zone_id: string
    - timestamp_utc: ISO datetime string
    - zone_temp_c: float
    - zone_rh_pct: float
    - co2_ppm: float (optional)
    - source: string (optional)
    - ingest_key: string (optional)
    """
    try:
        # Validate required fields
        required_fields = ["zone_id", "timestamp_utc", "zone_temp_c", "zone_rh_pct"]
        for field in required_fields:
            if field not in reading_data:
                raise HTTPException(status_code=400, detail=f"Missing required field: {field}")
        
        # Parse timestamp
        try:
            timestamp = datetime.fromisoformat(reading_data["timestamp_utc"].replace("Z", "+00:00"))
            reading_data["timestamp_utc"] = timestamp
        except (ValueError, TypeError):
            raise HTTPException(status_code=400, detail="Invalid timestamp format. Use ISO 8601")
        
        # Perform dual-write
        db_success, cache_success = await cache_service.dual_write_reading(reading_data, db_session=db)
        
        # Trigger snapshot creation in background if both writes successful
        if db_success and cache_success:
            background_tasks.add_task(
                cache_service.create_zone_snapshot,
                reading_data["zone_id"],
                db
            )
        
        return {
            "status": "success",
            "db_write": "success" if db_success else "failed",
            "cache_write": "success" if cache_success else "failed",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "message": "Reading ingested with dual-write"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in ingest endpoint: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/snapshot/{zone_id}", summary="Get zone snapshot")
async def get_snapshot(
    zone_id: str,
    version: Optional[int] = None,
    cache_service: CacheService = Depends(get_cache_service)
):
    """
    Get snapshot for a specific zone
    
    Parameters:
    - zone_id: Zone identifier
    - version: Snapshot version (optional, returns latest if not specified)
    """
    try:
        snapshot = await cache_service.get_zone_snapshot(zone_id, version)
        
        if not snapshot:
            raise HTTPException(status_code=404, detail=f"No snapshot found for zone {zone_id}")
        
        return {
            "zone_id": zone_id,
            "snapshot": snapshot,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting snapshot for zone {zone_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.post("/reconcile/{zone_id}", summary="Trigger reconciliation for a zone")
async def trigger_reconciliation(
    zone_id: str,
    cache_service: CacheService = Depends(get_cache_service)
):
    """
    Manually trigger reconciliation for a specific zone
    """
    try:
        report = await cache_service.reconcile_zone(zone_id)
        
        return {
            "zone_id": zone_id,
            "reconciliation_report": report,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error reconciling zone {zone_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.post("/reconcile/all", summary="Trigger reconciliation for all zones")
async def trigger_reconciliation_all(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    cache_service: CacheService = Depends(get_cache_service)
):
    """
    Trigger reconciliation for all zones (runs in background)
    """
    try:
        # Get all zones
        zones = db.query(IndoorReading.zone_id).distinct().all()
        zone_ids = [zone[0] for zone in zones]
        
        # Start reconciliation in background for each zone
        for zone_id in zone_ids:
            background_tasks.add_task(cache_service.reconcile_zone, zone_id)
        
        return {
            "status": "started",
            "zones_count": len(zone_ids),
            "zones": zone_ids,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "message": f"Reconciliation started for {len(zone_ids)} zones in background"
        }
        
    except Exception as e:
        logger.error(f"Error triggering reconciliation for all zones: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/metrics", summary="Get cache metrics (JSON format)")
async def get_metrics(
    cache_service: CacheService = Depends(get_cache_service)
):
    """
    Get current cache metrics in JSON format
    """
    try:
        metrics = cache_service.get_metrics()
        
        return {
            "metrics": metrics,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error getting cache metrics: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/metrics/prometheus", summary="Get cache metrics (Prometheus format)")
async def get_metrics_prometheus(
    cache_service: CacheService = Depends(get_cache_service)
):
    """
    Get cache metrics in Prometheus text format.
    Exposes cache_hit and cache_mismatch_count as required.
    
    Returns: Plain text Prometheus metrics
    """
    try:
        prometheus_metrics = cache_service.get_prometheus_metrics()
        return PlainTextResponse(
            content=prometheus_metrics,
            media_type="text/plain; version=0.0.4"
        )
        
    except Exception as e:
        logger.error(f"Error getting Prometheus metrics: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/health", summary="Cache health check")
async def health_check(
    cache_service: CacheService = Depends(get_cache_service)
):
    """
    Health check for cache service
    """
    try:
        # Check Redis connection
        redis_ok = False
        try:
            cache_service.redis_client.ping()
            redis_ok = True
        except Exception as e:
            redis_error = str(e)
        
        # Get basic metrics
        metrics = cache_service.get_metrics()
        
        health_status = {
            "status": "healthy" if redis_ok else "unhealthy",
            "redis": "connected" if redis_ok else f"disconnected: {redis_error}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "uptime_seconds": metrics.get("uptime_seconds", 0),
            "operations": {
                "snapshots_created": metrics.get("snapshots_created", 0),
                "dual_writes": metrics.get("dual_writes", 0),
                "cache_hits": metrics.get("cache_hits", 0),
                "cache_misses": metrics.get("cache_misses", 0)
            }
        }
        
        return health_status
        
    except Exception as e:
        logger.error(f"Error in health check: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.post("/snapshot/create/{zone_id}", summary="Create snapshot for a zone")
async def create_snapshot(
    zone_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    cache_service: CacheService = Depends(get_cache_service)
):
    """
    Manually create snapshot for a specific zone
    """
    try:
        # Run in background
        background_tasks.add_task(cache_service.create_zone_snapshot, zone_id, db)
        
        return {
            "zone_id": zone_id,
            "status": "started",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "message": f"Snapshot creation started for zone {zone_id} in background"
        }
        
    except Exception as e:
        logger.error(f"Error triggering snapshot creation for zone {zone_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.post("/cleanup", summary="Trigger cleanup of old snapshots")
async def trigger_cleanup(
    older_than_hours: int = 48,
    cache_service: CacheService = Depends(get_cache_service)
):
    """
    Trigger cleanup of snapshots older than specified hours
    """
    try:
        report = await cache_service.cleanup_old_snapshots(older_than_hours)
        
        return {
            "cleanup_report": report,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error triggering cleanup: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/zones", summary="Get all zones with cache data")
async def get_zones(
    db: Session = Depends(get_db),
    cache_service: CacheService = Depends(get_cache_service)
):
    """
    Get list of all zones with cache status
    """
    try:
        # Get zones from database
        zones_db = db.query(IndoorReading.zone_id).distinct().all()
        zone_ids = [zone[0] for zone in zones_db]
        
        # Get cache status for each zone
        zones_with_status = []
        for zone_id in zone_ids:
            # Check if zone has latest snapshot
            latest_key = cache_service._make_key(zone_id, "latest")
            has_snapshot = cache_service.redis_client.exists(latest_key) > 0
            
            # Count cache entries for this zone
            pattern = cache_service._make_key(zone_id, "reading:*")
            cache_count = len(cache_service.redis_client.keys(pattern))
            
            zones_with_status.append({
                "zone_id": zone_id,
                "has_snapshot": has_snapshot,
                "cache_entries": cache_count,
                "in_database": True
            })
        
        return {
            "zones": zones_with_status,
            "total_zones": len(zones_with_status),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error getting zones: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")