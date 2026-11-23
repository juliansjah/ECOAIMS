"""
ECO-AIMS API Package
"""

__version__ = "4.0.0"

# Phase-3 Cache Service
from .cache_service import get_cache_service, CacheService, ZoneSnapshot

# Phase-4 CSV Upload Service
from .csv_upload_service import get_csv_upload_service, CSVUploadService, CSVUploadJob, CSVUploadConfig

# Phase-5 Precooling Read-only Service
from .precooling_readonly_service import (
    get_precooling_service,
    PrecoolingReadOnlyService,
    PrecoolingConfig,
    CircuitBreakerConfig,
    FallbackStrategy,
    PrecoolingData,
    ServiceMetrics,
    CircuitBreakerError,
    InsufficientHistoryError,
    StaleDataError
)

__all__ = [
    # Cache Service
    "get_cache_service",
    "CacheService",
    "ZoneSnapshot",
    # CSV Upload Service
    "get_csv_upload_service",
    "CSVUploadService",
    "CSVUploadJob",
    "CSVUploadConfig",
    # Precooling Read-only Service
    "get_precooling_service",
    "PrecoolingReadOnlyService",
    "PrecoolingConfig",
    "CircuitBreakerConfig",
    "FallbackStrategy",
    "PrecoolingData",
    "ServiceMetrics",
    "CircuitBreakerError",
    "InsufficientHistoryError",
    "StaleDataError"
]
