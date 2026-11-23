"""
Supply Forecasting Diagnostics — Artifact & Manifest Status Checker.
====================================================================
Provides diagnostic information about Supply Forecasting artifacts,
manifest files, and leakage guard configuration for monitoring and
audit purposes from the Supply Forecasting dashboard tab.

Approach: ADDITIVE-ONLY. No modification to existing logic.
"""

from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

# ── Constants ──────────────────────────────────────────────────────────────
CACHE_TTL = 60  # seconds
_cache: dict = {"data": None, "ts": 0.0}

# Expected critical artifacts for Supply Forecasting operations
EXPECTED_ARTIFACTS = [
    "ensemble_metrics.json",
    "best_model_config.json",
    "supply_data_manifest.json",
    "ridge_metrics.json",
    "random_forest_metrics.json",
    "xgboost_metrics.json",
]


# ── Pydantic Schema ────────────────────────────────────────────────────────
class SupplyDiagnostics(BaseModel):
    """Diagnostic information for Supply Forecasting artifacts and configuration.
    
    Attributes:
        artifacts_available: Whether all expected artifacts are present
        total_artifacts: Total number of JSON artifacts found in directory
        missing_artifacts: List of expected artifacts that are missing
        artifact_directory: Relative path to artifact directory (security: no absolute paths)
        target_type: Type of forecasting target (hardcoded to "supply")
        manifest_available: Whether manifest files are available
        leakage_guard: Status of leakage guard (enabled/disabled/unknown)
    """
    
    artifacts_available: bool = Field(
        description="Whether all expected artifacts are present"
    )
    total_artifacts: int = Field(
        description="Total number of JSON artifacts found in directory"
    )
    missing_artifacts: list[str] = Field(
        description="List of expected artifacts that are missing"
    )
    artifact_directory: str = Field(
        description="Relative path to artifact directory (no absolute paths for security)"
    )
    target_type: str = Field(
        default="supply",
        description="Type of forecasting target"
    )
    manifest_available: bool = Field(
        description="Whether manifest files are available"
    )
    leakage_guard: Literal["enabled", "disabled", "unknown"] = Field(
        description="Status of leakage guard configuration"
    )


# ── Helper Functions ───────────────────────────────────────────────────────
def _compute_diagnostics() -> SupplyDiagnostics:
    """Compute diagnostic information by scanning artifacts directory.
    
    This function:
    - Scans supply_forecasting/artifacts/ for JSON files
    - Checks for expected critical artifacts
    - Verifies manifest file availability
    - Reads leakage guard configuration from environment
    
    Returns:
        SupplyDiagnostics: Complete diagnostic information
        
    Raises:
        No exceptions raised - returns degraded state on errors
    """
    # Step a: Determine base directory and artifact directory
    BASE_DIR = Path(__file__).resolve().parents[2]
    ARTIFACT_DIR = BASE_DIR / "supply_forecasting" / "artifacts"
    
    # Initialize default values for degraded state
    total_artifacts = 0
    missing_artifacts = list(EXPECTED_ARTIFACTS)
    artifacts_available = False
    manifest_available = False
    
    try:
        # Step b: Check if artifact directory exists
        if not ARTIFACT_DIR.exists():
            logger.warning(f"Artifact directory not found: {ARTIFACT_DIR}")
            missing_artifacts = ["ARTIFACT_DIR not found"]
        else:
            # Step c: Scan artifact directory for JSON files
            try:
                actual_files = {f.name for f in ARTIFACT_DIR.glob("*.json")}
                total_artifacts = len(actual_files)
                logger.debug(f"Found {total_artifacts} JSON artifacts in {ARTIFACT_DIR}")
            except Exception as exc:
                logger.error(f"Error scanning artifact directory: {exc}")
                actual_files = set()
                missing_artifacts = ["ARTIFACT_DIR scan error"]
            
            # Step d: Calculate missing artifacts
            if actual_files:
                missing_artifacts = [
                    f for f in EXPECTED_ARTIFACTS 
                    if f not in actual_files
                ]
                
                # Artifacts available if all expected files are present and we have some files
                artifacts_available = len(missing_artifacts) == 0 and total_artifacts > 0
            
            # Step e: Check manifest availability
            manifest_available = any([
                (ARTIFACT_DIR / "supply_data_manifest.json").exists(),
                (ARTIFACT_DIR / "best_model_config.json").exists(),
            ])
    
    except Exception as exc:
        logger.exception(f"Unexpected error computing diagnostics: {exc}")
        # Return degraded state on any exception
        missing_artifacts = ["diagnostics_computation_error"]
    
    # Step f: Read leakage guard from environment
    guard_raw = os.getenv("LEAKAGE_GUARD_ENABLED", "").strip().lower()
    
    if guard_raw in ("1", "true", "yes"):
        leakage_guard = "enabled"
    elif guard_raw in ("0", "false", "no"):
        leakage_guard = "disabled"
    else:
        leakage_guard = "unknown"
    
    # Step g: Build and return diagnostics object
    return SupplyDiagnostics(
        artifacts_available=artifacts_available,
        total_artifacts=total_artifacts,
        missing_artifacts=missing_artifacts,
        artifact_directory="supply_forecasting/artifacts/",  # Relative path for security
        target_type="supply",
        manifest_available=manifest_available,
        leakage_guard=leakage_guard,
    )


def get_supply_diagnostics() -> SupplyDiagnostics:
    """Get Supply Forecasting diagnostics with TTL caching.
    
    Uses a simple in-memory cache with 60-second TTL to avoid
    repeated filesystem scans on every request.
    
    Returns:
        SupplyDiagnostics: Cached or freshly computed diagnostics
        
    Example:
        >>> diag = get_supply_diagnostics()
        >>> print(f"Artifacts available: {diag.artifacts_available}")
        >>> print(f"Total artifacts: {diag.total_artifacts}")
    """
    now = time.monotonic()
    
    # Check if cache is valid
    if _cache["data"] is None or now - _cache["ts"] > CACHE_TTL:
        logger.debug("Cache miss or expired, recomputing diagnostics")
        _cache["data"] = _compute_diagnostics()
        _cache["ts"] = now
    else:
        logger.debug("Cache hit, returning cached diagnostics")
    
    return _cache["data"]


# ── Manual Testing Entry Point ────────────────────────────────────────────
if __name__ == "__main__":
    # Configure logging for standalone execution
    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )
    
    print("=" * 70)
    print("  Supply Forecasting Diagnostics — Manual Test")
    print("=" * 70)
    print()
    
    # Get diagnostics
    diag = get_supply_diagnostics()
    
    # Display as JSON
    print("Diagnostics JSON:")
    print(json.dumps(diag.model_dump(), indent=2))
    print()
    
    # Display summary
    print("Summary:")
    print(f"  ✓ Artifacts available  : {diag.artifacts_available}")
    print(f"  ✓ Total artifacts      : {diag.total_artifacts}")
    print(f"  ✓ Missing artifacts    : {len(diag.missing_artifacts)}")
    if diag.missing_artifacts:
        for artifact in diag.missing_artifacts:
            print(f"    - {artifact}")
    print(f"  ✓ Manifest available   : {diag.manifest_available}")
    print(f"  ✓ Leakage guard        : {diag.leakage_guard}")
    print()
