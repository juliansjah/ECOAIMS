"""
API endpoints for Phase-5 Precooling Read-only Service
Features:
- Read-only precooling data access
- Circuit breaker status and control
- Fallback strategy management
- Metrics and health monitoring
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Dict, List, Any, Optional
import logging
from datetime import datetime, timezone

from ..precooling_readonly_service import (
    get_precooling_service, 
    PrecoolingReadOnlyService,
    PrecoolingConfig,
    FallbackStrategy,
    CircuitBreakerConfig,
    InsufficientHistoryError,
    StaleDataError,
    CircuitBreakerError
)

router = APIRouter(prefix="/api/v5/precooling", tags=["precooling-readonly"])
logger = logging.getLogger(__name__)


@router.get("/zone/{zone_id}", summary="Get precooling data for a zone")
async def get_zone_data(
    zone_id: str,
    use_cache: bool = Query(True, description="Use cached data if available"),
    precooling_service: PrecoolingReadOnlyService = Depends(get_precooling_service)
):
    """
    Get precooling data for a specific zone with fallback strategies
    
    Parameters:
    - zone_id: Zone identifier
    - use_cache: Use cached data (default: True)
    
    Returns: Precooling data with metadata
    """
    try:
        data = precooling_service.get_precooling_data(zone_id, use_cache=use_cache)
        
        return {
            "zone_id": zone_id,
            "data": data.to_dict(),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "success": True
        }
        
    except CircuitBreakerError as e:
        raise HTTPException(status_code=503, detail=f"Service unavailable (circuit breaker): {str(e)}")
    except InsufficientHistoryError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except StaleDataError as e:
        raise HTTPException(status_code=206, detail=str(e))  # 206 Partial Content
    except Exception as e:
        logger.error(f"Error getting precooling data for zone {zone_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/zones", summary="Get precooling data for multiple zones")
async def get_zones_data(
    zone_ids: Optional[List[str]] = Query(None, description="List of zone IDs (default: actuation zones)"),
    use_cache: bool = Query(True, description="Use cached data if available"),
    precooling_service: PrecoolingReadOnlyService = Depends(get_precooling_service)
):
    """
    Get precooling data for multiple zones
    
    Parameters:
    - zone_ids: List of zone IDs (optional, uses actuation zones if not provided)
    - use_cache: Use cached data (default: True)
    
    Returns: Dictionary of zone data
    """
    try:
        results = precooling_service.get_zones_data(zone_ids)
        
        return {
            "zones": {
                zone_id: data.to_dict()
                for zone_id, data in results.items()
            },
            "total_zones": len(results),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "success": True
        }
        
    except CircuitBreakerError as e:
        raise HTTPException(status_code=503, detail=f"Service unavailable (circuit breaker): {str(e)}")
    except Exception as e:
        logger.error(f"Error getting precooling data for zones: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/health", summary="Get service health status")
async def get_service_health(
    precooling_service: PrecoolingReadOnlyService = Depends(get_precooling_service)
):
    """
    Get health status of precooling read-only service
    
    Returns: Health status with metrics and circuit breaker state
    """
    try:
        health = precooling_service.get_service_health()
        
        return {
            "health": health,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error getting service health: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/circuit-breaker", summary="Get circuit breaker status")
async def get_circuit_breaker_status(
    precooling_service: PrecoolingReadOnlyService = Depends(get_precooling_service)
):
    """
    Get current circuit breaker status
    
    Returns: Circuit breaker state and configuration
    """
    try:
        circuit_state = precooling_service.circuit_breaker.get_state()
        
        return {
            "circuit_breaker": circuit_state,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error getting circuit breaker status: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.post("/circuit-breaker/reset", summary="Reset circuit breaker")
async def reset_circuit_breaker(
    precooling_service: PrecoolingReadOnlyService = Depends(get_precooling_service)
):
    """
    Reset circuit breaker to closed state
    
    Returns: Reset confirmation
    """
    try:
        precooling_service.reset_circuit_breaker()
        
        return {
            "status": "success",
            "message": "Circuit breaker reset to CLOSED state",
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error resetting circuit breaker: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/metrics", summary="Get service metrics")
async def get_service_metrics(
    precooling_service: PrecoolingReadOnlyService = Depends(get_precooling_service)
):
    """
    Get service performance metrics
    
    Returns: Metrics including error budget
    """
    try:
        metrics = precooling_service.metrics.to_dict()
        
        return {
            "metrics": metrics,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error getting service metrics: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/config", summary="Get service configuration")
async def get_service_config(
    precooling_service: PrecoolingReadOnlyService = Depends(get_precooling_service)
):
    """
    Get current service configuration
    
    Returns: Service configuration
    """
    try:
        config = precooling_service.config
        
        return {
            "config": {
                "fallback_strategy": config.fallback_strategy.value,
                "moving_average_hours": config.moving_average_hours,
                "stale_threshold_minutes": config.stale_threshold_minutes,
                "error_budget_percentage": config.error_budget_percentage,
                "actuation_zones": config.actuation_zones,
                "circuit_breaker": {
                    "failure_threshold": config.circuit_breaker.failure_threshold,
                    "recovery_timeout": config.circuit_breaker.recovery_timeout,
                    "half_open_max_attempts": config.circuit_breaker.half_open_max_attempts,
                    "sliding_window_size": config.circuit_breaker.sliding_window_size
                }
            },
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error getting service config: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.put("/config", summary="Update service configuration")
async def update_service_config(
    config_updates: Dict[str, Any],
    precooling_service: PrecoolingReadOnlyService = Depends(get_precooling_service)
):
    """
    Update service configuration
    
    Request body should contain configuration updates:
    - fallback_strategy: "none", "moving_average", "yesterday", "combined"
    - moving_average_hours: integer
    - stale_threshold_minutes: integer
    - error_budget_percentage: float
    - actuation_zones: list of strings
    - circuit_breaker.failure_threshold: integer
    - circuit_breaker.recovery_timeout: integer
    - etc.
    
    Returns: Updated configuration
    """
    try:
        # Validate fallback strategy if provided
        if "fallback_strategy" in config_updates:
            try:
                config_updates["fallback_strategy"] = FallbackStrategy(
                    config_updates["fallback_strategy"]
                )
            except ValueError:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid fallback_strategy. Must be one of: {[s.value for s in FallbackStrategy]}"
                )
        
        # Update configuration
        precooling_service.update_config(config_updates)
        
        # Get updated config
        config = precooling_service.config
        
        return {
            "status": "success",
            "message": "Configuration updated successfully",
            "config": {
                "fallback_strategy": config.fallback_strategy.value,
                "moving_average_hours": config.moving_average_hours,
                "stale_threshold_minutes": config.stale_threshold_minutes,
                "error_budget_percentage": config.error_budget_percentage,
                "actuation_zones": config.actuation_zones,
                "circuit_breaker": {
                    "failure_threshold": config.circuit_breaker.failure_threshold,
                    "recovery_timeout": config.circuit_breaker.recovery_timeout,
                    "half_open_max_attempts": config.circuit_breaker.half_open_max_attempts,
                    "sliding_window_size": config.circuit_breaker.sliding_window_size
                }
            },
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating service config: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.post("/cache/clear", summary="Clear data cache")
async def clear_cache(
    precooling_service: PrecoolingReadOnlyService = Depends(get_precooling_service)
):
    """
    Clear precooling data cache
    
    Returns: Cache clearance confirmation
    """
    try:
        precooling_service.clear_cache()
        
        return {
            "status": "success",
            "message": "Precooling data cache cleared",
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error clearing cache: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/fallback/test/{zone_id}", summary="Test fallback strategies")
async def test_fallback_strategies(
    zone_id: str,
    strategy: Optional[str] = Query(None, description="Fallback strategy to test"),
    precooling_service: PrecoolingReadOnlyService = Depends(get_precooling_service)
):
    """
    Test different fallback strategies for a zone
    
    Parameters:
    - zone_id: Zone identifier
    - strategy: Fallback strategy to test (optional, tests all if not provided)
    
    Returns: Test results for each strategy
    """
    try:
        results = {}
        
        strategies_to_test = [strategy] if strategy else [
            "moving_average",
            "yesterday_same_hour",
            "combined"
        ]
        
        original_strategy = precooling_service.config.fallback_strategy
        
        for strat in strategies_to_test:
            try:
                # Temporarily set strategy
                precooling_service.config.fallback_strategy = FallbackStrategy(strat)
                
                # Get data using this strategy
                data = precooling_service.get_precooling_data(zone_id, use_cache=False)
                
                results[strat] = {
                    "success": True,
                    "data": data.to_dict(),
                    "is_fallback": data.is_fallback,
                    "fallback_strategy": data.fallback_strategy,
                    "insufficient_history": data.insufficient_history,
                    "is_stale": data.is_stale
                }
                
            except Exception as e:
                results[strat] = {
                    "success": False,
                    "error": str(e),
                    "data": None
                }
        
        # Restore original strategy
        precooling_service.config.fallback_strategy = original_strategy
        
        return {
            "zone_id": zone_id,
            "fallback_tests": results,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error testing fallback strategies for zone {zone_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/actuation-zones", summary="Get actuation zones")
async def get_actuation_zones(
    precooling_service: PrecoolingReadOnlyService = Depends(get_precooling_service)
):
    """
    Get list of actuation zones
    
    Returns: List of actuation zone IDs
    """
    try:
        zones = precooling_service.config.actuation_zones
        
        return {
            "actuation_zones": zones,
            "count": len(zones),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error getting actuation zones: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.put("/actuation-zones", summary="Update actuation zones")
async def update_actuation_zones(
    zones: List[str],
    precooling_service: PrecoolingReadOnlyService = Depends(get_precooling_service)
):
    """
    Update actuation zones
    
    Request body: List of zone IDs
    
    Returns: Updated zones list
    """
    try:
        precooling_service.update_config({"actuation_zones": zones})
        
        return {
            "status": "success",
            "message": f"Actuation zones updated: {len(zones)} zones",
            "actuation_zones": zones,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error updating actuation zones: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")