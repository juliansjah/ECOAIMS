"""
Precooling Read-only Service for Phase-5
Features:
- Read-only precooling data access
- Circuit breaker pattern for resilience
- Fallback strategies (MA last N hours, yesterday same hour)
- Insufficient history flag
- Stale threshold detection
- Metrics for error budget tracking
- Actuation zones default empty
"""

import time
import statistics
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Tuple, Any, Callable
from dataclasses import dataclass, asdict
from enum import Enum
import logging
from functools import wraps

from .database import SessionLocal
from .models import IndoorReading

logger = logging.getLogger(__name__)


def circuit_breaker(func):
    """
    Circuit breaker decorator that delegates to the instance's circuit breaker.
    
    The CircuitBreaker class (defined below) has a __call__ method that implements
    the actual circuit breaker pattern. This module-level decorator is needed
    because @self.circuit_breaker syntax is not valid at method definition time.
    """
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        return self.circuit_breaker(func)(self, *args, **kwargs)
    return wrapper


class CircuitState(Enum):
    """Circuit breaker states"""
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Circuit open, failing fast
    HALF_OPEN = "half_open" # Testing if service recovered


class FallbackStrategy(Enum):
    """Fallback strategies for precooling data"""
    NONE = "none"                     # No fallback, return error
    MOVING_AVERAGE = "moving_average" # Moving average of last N hours
    YESTERDAY_SAME_HOUR = "yesterday" # Same hour from yesterday
    COMBINED = "combined"             # Try MA, then yesterday


@dataclass
class CircuitBreakerConfig:
    """Configuration for circuit breaker"""
    failure_threshold: int = 5        # Failures before opening circuit
    recovery_timeout: int = 30        # Seconds before trying half-open
    half_open_max_attempts: int = 3   # Max attempts in half-open state
    sliding_window_size: int = 10     # Window for failure rate calculation


@dataclass
class PrecoolingConfig:
    """Configuration for precooling read-only service"""
    # Fallback configuration
    fallback_strategy: FallbackStrategy = FallbackStrategy.COMBINED
    moving_average_hours: int = 7     # Default: last 7 hours
    stale_threshold_minutes: int = 15 # Data older than this is stale
    
    # Circuit breaker configuration
    circuit_breaker: CircuitBreakerConfig = None
    
    # Metrics configuration
    error_budget_percentage: float = 5.0  # 5% error budget
    metrics_window_hours: int = 24
    
    # Zones configuration
    actuation_zones: List[str] = None     # Default empty
    
    def __post_init__(self):
        if self.circuit_breaker is None:
            self.circuit_breaker = CircuitBreakerConfig()
        if self.actuation_zones is None:
            self.actuation_zones = []


def _as_utc(dt: datetime) -> datetime:
    """SQLite mengembalikan datetime tanpa zona waktu; anggap UTC supaya bisa dikurangi dengan now(UTC)."""
    if isinstance(dt, datetime) and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


@dataclass
class PrecoolingData:
    """Precooling data for a zone"""
    zone_id: str
    timestamp: datetime
    temperature_c: float
    humidity_pct: float
    co2_ppm: Optional[float] = None
    is_fallback: bool = False
    fallback_strategy: Optional[str] = None
    insufficient_history: bool = False
    is_stale: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "zone_id": self.zone_id,
            "timestamp": self.timestamp.isoformat(),
            "temperature_c": self.temperature_c,
            "humidity_pct": self.humidity_pct,
            "co2_ppm": self.co2_ppm,
            "is_fallback": self.is_fallback,
            "fallback_strategy": self.fallback_strategy,
            "insufficient_history": self.insufficient_history,
            "is_stale": self.is_stale,
            "data_age_seconds": (datetime.now(timezone.utc) - _as_utc(self.timestamp)).total_seconds()
        }


@dataclass
class ServiceMetrics:
    """Metrics for precooling service"""
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    circuit_breaker_trips: int = 0
    fallback_used: int = 0
    stale_data_returned: int = 0
    insufficient_history_count: int = 0
    error_budget_remaining: float = 100.0
    
    def record_success(self):
        self.total_requests += 1
        self.successful_requests += 1
        self._update_error_budget()
    
    def record_failure(self):
        self.total_requests += 1
        self.failed_requests += 1
        self._update_error_budget()
    
    def record_fallback(self):
        self.fallback_used += 1
    
    def record_stale(self):
        self.stale_data_returned += 1
    
    def record_insufficient_history(self):
        self.insufficient_history_count += 1
    
    def record_circuit_trip(self):
        self.circuit_breaker_trips += 1
    
    def _update_error_budget(self):
        if self.total_requests > 0:
            error_rate = (self.failed_requests / self.total_requests) * 100
            self.error_budget_remaining = max(0.0, 100.0 - error_rate)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "success_rate": (self.successful_requests / self.total_requests * 100) if self.total_requests > 0 else 100.0,
            "circuit_breaker_trips": self.circuit_breaker_trips,
            "fallback_used": self.fallback_used,
            "stale_data_returned": self.stale_data_returned,
            "insufficient_history_count": self.insufficient_history_count,
            "error_budget_remaining": self.error_budget_remaining,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }


class CircuitBreaker:
    """Circuit breaker implementation"""
    
    def __init__(self, config: CircuitBreakerConfig):
        self.config = config
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time = None
        self.half_open_attempts = 0
        
    def __call__(self, func: Callable) -> Callable:
        """Decorator for circuit breaker pattern"""
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Check circuit state
            if self.state == CircuitState.OPEN:
                # Check if recovery timeout has passed
                if self.last_failure_time:
                    time_since_failure = time.time() - self.last_failure_time
                    if time_since_failure >= self.config.recovery_timeout:
                        self.state = CircuitState.HALF_OPEN
                        self.half_open_attempts = 0
                    else:
                        raise CircuitBreakerOpenError(
                            f"Circuit is OPEN. Retry in {self.config.recovery_timeout - int(time_since_failure)}s"
                        )
                else:
                    raise CircuitBreakerOpenError("Circuit is OPEN")
            
            try:
                # Execute function
                result = func(*args, **kwargs)
                
                # Success - reset circuit if in half-open state
                if self.state == CircuitState.HALF_OPEN:
                    self.state = CircuitState.CLOSED
                    self.failure_count = 0
                    self.half_open_attempts = 0
                
                return result
                
            except Exception as e:
                # Failure - update circuit state
                self.failure_count += 1
                self.last_failure_time = time.time()
                
                if self.state == CircuitState.HALF_OPEN:
                    self.half_open_attempts += 1
                    if self.half_open_attempts >= self.config.half_open_max_attempts:
                        self.state = CircuitState.OPEN
                
                elif self.state == CircuitState.CLOSED:
                    if self.failure_count >= self.config.failure_threshold:
                        self.state = CircuitState.OPEN
                        logger.warning(f"Circuit breaker OPEN after {self.failure_count} failures")
                
                raise CircuitBreakerError(f"Circuit breaker recorded failure: {str(e)}") from e
        
        return wrapper
    
    def get_state(self) -> Dict[str, Any]:
        """Get current circuit state"""
        return {
            "state": self.state.value,
            "failure_count": self.failure_count,
            "last_failure_time": self.last_failure_time,
            "half_open_attempts": self.half_open_attempts,
            "config": asdict(self.config)
        }
    
    def reset(self):
        """Reset circuit breaker to closed state"""
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time = None
        self.half_open_attempts = 0
        logger.info("Circuit breaker reset to CLOSED state")


class CircuitBreakerError(Exception):
    """Circuit breaker related error"""
    pass


class CircuitBreakerOpenError(CircuitBreakerError):
    """Circuit is open error"""
    pass


class InsufficientHistoryError(Exception):
    """Insufficient historical data for fallback"""
    pass


class StaleDataError(Exception):
    """Data is too stale"""
    pass


class PrecoolingReadOnlyService:
    """Precooling read-only service with circuit breaker and fallbacks"""
    
    def __init__(self, config: PrecoolingConfig = None):
        self.config = config or PrecoolingConfig()
        self.circuit_breaker = CircuitBreaker(self.config.circuit_breaker)
        self.metrics = ServiceMetrics()
        self._cache: Dict[str, Tuple[datetime, PrecoolingData]] = {}
        self._cache_ttl = 60  # 1 minute cache TTL
        
    def _get_current_data(self, zone_id: str) -> Optional[PrecoolingData]:
        """
        Get current precooling data for a zone (primary method)
        """
        try:
            db = SessionLocal()
            try:
                # Get latest reading for zone
                reading = db.query(IndoorReading).filter(
                    IndoorReading.zone_id == zone_id
                ).order_by(IndoorReading.timestamp_utc.desc()).first()
                
                if not reading:
                    raise ValueError(f"No data found for zone {zone_id}")
                
                # Check if data is stale
                data_age = datetime.now(timezone.utc) - _as_utc(reading.timestamp_utc)
                is_stale = data_age.total_seconds() > (self.config.stale_threshold_minutes * 60)
                
                if is_stale:
                    self.metrics.record_stale()
                    logger.warning(f"Stale data for zone {zone_id}: {data_age.total_seconds():.0f}s old")
                
                return PrecoolingData(
                    zone_id=zone_id,
                    timestamp=_as_utc(reading.timestamp_utc),
                    temperature_c=reading.zone_temp_c,
                    humidity_pct=reading.zone_rh_pct,
                    co2_ppm=reading.co2_ppm,
                    is_fallback=False,
                    is_stale=is_stale
                )
                
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"Error getting current data for zone {zone_id}: {e}")
            raise
    
    def _get_moving_average_fallback(self, zone_id: str, hours: int = None) -> PrecoolingData:
        """
        Fallback: Moving average of last N hours
        """
        if hours is None:
            hours = self.config.moving_average_hours
        
        try:
            db = SessionLocal()
            try:
                cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
                
                readings = db.query(IndoorReading).filter(
                    IndoorReading.zone_id == zone_id,
                    IndoorReading.timestamp_utc >= cutoff
                ).all()
                
                if len(readings) < 3:  # Need at least 3 readings for meaningful average
                    raise InsufficientHistoryError(
                        f"Insufficient history for MA fallback: {len(readings)} readings in last {hours}h"
                    )
                
                # Calculate averages
                temps = [r.zone_temp_c for r in readings]
                humidities = [r.zone_rh_pct for r in readings]
                co2_values = [r.co2_ppm for r in readings if r.co2_ppm is not None]
                
                avg_temp = statistics.mean(temps)
                avg_humidity = statistics.mean(humidities)
                avg_co2 = statistics.mean(co2_values) if co2_values else None
                
                # Use most recent timestamp
                latest_timestamp = max(_as_utc(r.timestamp_utc) for r in readings)
                
                return PrecoolingData(
                    zone_id=zone_id,
                    timestamp=latest_timestamp,
                    temperature_c=avg_temp,
                    humidity_pct=avg_humidity,
                    co2_ppm=avg_co2,
                    is_fallback=True,
                    fallback_strategy=f"moving_average_{hours}h",
                    insufficient_history=False
                )
                
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"Error in MA fallback for zone {zone_id}: {e}")
            raise
    
    def _get_yesterday_same_hour_fallback(self, zone_id: str) -> PrecoolingData:
        """
        Fallback: Same hour from yesterday
        """
        try:
            db = SessionLocal()
            try:
                now = datetime.now(timezone.utc)
                yesterday = now - timedelta(days=1)
                
                # Define time window (same hour ± 30 minutes)
                window_start = yesterday.replace(
                    hour=now.hour,
                    minute=0,
                    second=0,
                    microsecond=0
                ) - timedelta(minutes=30)
                
                window_end = window_start + timedelta(hours=1)
                
                readings = db.query(IndoorReading).filter(
                    IndoorReading.zone_id == zone_id,
                    IndoorReading.timestamp_utc >= window_start,
                    IndoorReading.timestamp_utc <= window_end
                ).all()
                
                if not readings:
                    raise InsufficientHistoryError(
                        f"No data for yesterday same hour ({now.hour}:00 ±30min)"
                    )
                
                # Calculate averages for the window
                temps = [r.zone_temp_c for r in readings]
                humidities = [r.zone_rh_pct for r in readings]
                co2_values = [r.co2_ppm for r in readings if r.co2_ppm is not None]
                
                avg_temp = statistics.mean(temps)
                avg_humidity = statistics.mean(humidities)
                avg_co2 = statistics.mean(co2_values) if co2_values else None
                
                # Use midpoint of window as timestamp
                midpoint = window_start + (window_end - window_start) / 2
                
                return PrecoolingData(
                    zone_id=zone_id,
                    timestamp=midpoint,
                    temperature_c=avg_temp,
                    humidity_pct=avg_humidity,
                    co2_ppm=avg_co2,
                    is_fallback=True,
                    fallback_strategy="yesterday_same_hour",
                    insufficient_history=False
                )
                
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"Error in yesterday fallback for zone {zone_id}: {e}")
            raise
    
    @circuit_breaker
    def get_precooling_data(self, zone_id: str, use_cache: bool = True) -> PrecoolingData:
        """
        Get precooling data for a zone with fallback strategies
        """
        # Check cache first
        cache_key = f"precooling:{zone_id}"
        if use_cache and cache_key in self._cache:
            cached_time, cached_data = self._cache[cache_key]
            if (datetime.now(timezone.utc) - cached_time).total_seconds() < self._cache_ttl:
                logger.debug(f"Using cached data for zone {zone_id}")
                return cached_data
        
        try:
            # Try to get current data
            data = self._get_current_data(zone_id)
            self.metrics.record_success()
            
        except Exception as primary_error:
            logger.warning(f"Primary data fetch failed for zone {zone_id}: {primary_error}")
            
            # Apply fallback strategy
            if self.config.fallback_strategy == FallbackStrategy.NONE:
                self.metrics.record_failure()
                raise
            
            try:
                self.metrics.record_fallback()
                
                if self.config.fallback_strategy == FallbackStrategy.MOVING_AVERAGE:
                    data = self._get_moving_average_fallback(zone_id)
                    
                elif self.config.fallback_strategy == FallbackStrategy.YESTERDAY_SAME_HOUR:
                    data = self._get_yesterday_same_hour_fallback(zone_id)
                    
                elif self.config.fallback_strategy == FallbackStrategy.COMBINED:
                    # Try MA first, then yesterday
                    try:
                        data = self._get_moving_average_fallback(zone_id)
                    except InsufficientHistoryError:
                        data = self._get_yesterday_same_hour_fallback(zone_id)
                
                data.insufficient_history = False
                self.metrics.record_success()
                
            except InsufficientHistoryError as e:
                # Even fallback failed due to insufficient history
                data = PrecoolingData(
                    zone_id=zone_id,
                    timestamp=datetime.now(timezone.utc),
                    temperature_c=22.0,  # Default safe temperature
                    humidity_pct=50.0,   # Default safe humidity
                    is_fallback=True,
                    fallback_strategy="default_values",
                    insufficient_history=True,
                    is_stale=True
                )
                self.metrics.record_insufficient_history()
                self.metrics.record_success()
                logger.error(f"Insufficient history for zone {zone_id}: {e}. Using default values.")
                
            except Exception as fallback_error:
                # All strategies failed
                self.metrics.record_failure()
                raise CircuitBreakerError(
                    f"All data strategies failed for zone {zone_id}. "
                    f"Primary: {primary_error}, Fallback: {fallback_error}"
                )
        
        # Update cache
        self._cache[cache_key] = (datetime.now(timezone.utc), data)
        
        return data
    
    def get_zones_data(self, zone_ids: List[str] = None) -> Dict[str, PrecoolingData]:
        """
        Get precooling data for multiple zones
        """
        if zone_ids is None:
            zone_ids = self.config.actuation_zones
        
        results = {}
        errors = []
        
        for zone_id in zone_ids:
            try:
                data = self.get_precooling_data(zone_id)
                results[zone_id] = data
            except Exception as e:
                errors.append(f"Zone {zone_id}: {str(e)}")
                logger.error(f"Error getting data for zone {zone_id}: {e}")
        
        if errors and not results:
            raise CircuitBreakerError(f"Failed to get data for any zones: {', '.join(errors)}")
        
        return results
    
    def get_service_health(self) -> Dict[str, Any]:
        """
        Get service health status
        """
        circuit_state = self.circuit_breaker.get_state()
        metrics = self.metrics.to_dict()
        
        # Calculate health score
        health_score = 100.0
        
        if circuit_state["state"] == "open":
            health_score -= 30
        
        if metrics["error_budget_remaining"] < self.config.error_budget_percentage:
            health_score -= 20
        
        if metrics["stale_data_returned"] > metrics["total_requests"] * 0.1:  # >10% stale
            health_score -= 10
        
        health_status = "healthy" if health_score >= 80 else "degraded" if health_score >= 60 else "unhealthy"
        
        return {
            "status": health_status,
            "health_score": health_score,
            "circuit_breaker": circuit_state,
            "metrics": metrics,
            "config": {
                "fallback_strategy": self.config.fallback_strategy.value,
                "moving_average_hours": self.config.moving_average_hours,
                "stale_threshold_minutes": self.config.stale_threshold_minutes,
                "error_budget_percentage": self.config.error_budget_percentage,
                "actuation_zones": self.config.actuation_zones
            },
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
    
    def reset_circuit_breaker(self):
        """Reset circuit breaker"""
        self.circuit_breaker.reset()
        self.metrics.record_circuit_trip()
    
    def clear_cache(self):
        """Clear data cache"""
        self._cache.clear()
        logger.info("Precooling data cache cleared")
    
    def update_config(self, config_updates: Dict[str, Any]):
        """Update service configuration"""
        for key, value in config_updates.items():
            if hasattr(self.config, key):
                setattr(self.config, key, value)
            elif hasattr(self.config.circuit_breaker, key):
                setattr(self.config.circuit_breaker, key, value)
        
        logger.info(f"Updated precooling service config: {config_updates}")


# Global service instance
_precooling_service: Optional[PrecoolingReadOnlyService] = None

def get_precooling_service() -> PrecoolingReadOnlyService:
    """Get or create global precooling service instance"""
    global _precooling_service
    if _precooling_service is None:
        config = PrecoolingConfig()
        _precooling_service = PrecoolingReadOnlyService(config)
    return _precooling_service