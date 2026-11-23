"""
Supply Baseline Forecast Endpoints — FastAPI router for ML baseline artifacts.

Read-only API for serving baseline model artifacts (Ridge, Random Forest)
trained on physical-estimate targets.

Endpoints
---------
GET  /api/v1/forecast/supply/baseline/status
GET  /api/v1/forecast/supply/baseline/leaderboard
GET  /api/v1/forecast/supply/baseline/predictions/test
GET  /api/v1/forecast/supply/baseline/manifest
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import APIRouter, HTTPException

from supply_forecasting.config import DEFAULT_CONFIG

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/forecast/supply/baseline",
    tags=["forecast-supply-baseline"],
)

# ── Artifact paths ─────────────────────────────────────────────────────
ARTIFACT_DIR = DEFAULT_CONFIG.output_path  # artifacts/supply/
LEADERBOARD_PATH = ARTIFACT_DIR / "baseline_model_leaderboard.csv"
TEST_PRED_PATH = ARTIFACT_DIR / "test_predictions_baseline.csv"
MANIFEST_PATH = ARTIFACT_DIR / "baseline_training_manifest.json"

REQUIRED_ARTIFACTS: list[tuple[str, Path]] = [
    ("leaderboard", LEADERBOARD_PATH),
    ("test_predictions", TEST_PRED_PATH),
    ("manifest", MANIFEST_PATH),
    ("ridge_pv", ARTIFACT_DIR / "model_artifacts" / "ridge_pv.joblib"),
    ("ridge_wt", ARTIFACT_DIR / "model_artifacts" / "ridge_wt.joblib"),
    ("random_forest_pv", ARTIFACT_DIR / "model_artifacts" / "random_forest_pv.joblib"),
    ("random_forest_wt", ARTIFACT_DIR / "model_artifacts" / "random_forest_wt.joblib"),
]

PHYSICAL_ESTIMATE_WARNING = (
    "Target saat ini masih physical estimate (irradiance-based PV dan wind-based WT), "
    "bukan actual production. Semua output model adalah estimated/physical-target forecast, "
    "bukan actual production forecast. Gunakan dengan hati-hati untuk keputusan operasional."
)


# ═══════════════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════════════


def _check_artifact(artifact_name: str, path: Path) -> bool:
    """Cek apakah artifact file ada di filesystem.

    Parameters
    ----------
    artifact_name : str
        Nama artifact untuk logging.
    path : Path
        Path ke file.

    Returns
    -------
    bool
        True jika file ada.
    """
    exists = path.is_file()
    logger.debug("Artifact '%s' at %s: %s", artifact_name, path, "found" if exists else "missing")
    return exists


def _load_manifest() -> dict[str, Any] | None:
    """Load manifest JSON jika tersedia.

    Returns
    -------
    dict[str, Any] | None
        Dictionary manifest, atau None jika file tidak ada / corrupt.
    """
    if not MANIFEST_PATH.is_file():
        return None
    try:
        with open(MANIFEST_PATH) as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Failed to load manifest: %s", exc)
        return None


# ═══════════════════════════════════════════════════════════════════════════
# Endpoints
# ═══════════════════════════════════════════════════════════════════════════


@router.get(
    "/status",
    summary="Check availability of baseline artifacts",
    description=(
        "Returns the availability status of all baseline model artifacts. "
        "Always returns 200 even if no artifacts exist yet."
    ),
)
def get_baseline_status() -> dict[str, Any]:
    """Check status ketersediaan artifact baseline.

    Returns
    -------
    dict
        - artifacts_available: jumlah artifact yang tersedia
        - total_artifacts: total artifact yang dicek
        - missing_artifacts: daftar artifact yang belum tersedia
        - artifact_dir: path direktori artifact
        - target_type: type target (jika manifest tersedia)
        - leakage_guard: status leakage guard (jika manifest tersedia)
        - warning: catatan bahwa target masih physical estimate
        - manifest_available: apakah manifest tersedia
    """
    available_count = 0
    missing: list[str] = []

    for name, path in REQUIRED_ARTIFACTS:
        if _check_artifact(name, path):
            available_count += 1
        else:
            missing.append(name)

    manifest = _load_manifest()

    response: dict[str, Any] = {
        "artifacts_available": available_count,
        "total_artifacts": len(REQUIRED_ARTIFACTS),
        "missing_artifacts": missing,
        "artifact_dir": str(ARTIFACT_DIR),
        "target_type": "physical_estimate",
        "warning": PHYSICAL_ESTIMATE_WARNING,
        "manifest_available": manifest is not None,
    }

    if manifest is not None:
        response["target_type"] = manifest.get("metadata", {}).get(
            "target_type", "physical_estimate"
        )
        response["leakage_guard"] = manifest.get("metadata", {}).get(
            "leakage_guard", "unknown"
        )

    return response


@router.get(
    "/leaderboard",
    summary="Return baseline model leaderboard",
    description=(
        "Returns the model comparison leaderboard as JSON. "
        "Returns 404 if the leaderboard CSV does not exist."
    ),
)
def get_baseline_leaderboard() -> list[dict[str, Any]]:
    """Return leaderboard data from CSV.

    Returns
    -------
    list[dict]
        List of rows dari leaderboard CSV.

    Raises
    ------
    HTTPException 404
        Jika file leaderboard belum tersedia.
    """
    if not LEADERBOARD_PATH.is_file():
        raise HTTPException(
            status_code=404,
            detail={
                "code": "ARTIFACT_NOT_FOUND",
                "message": "Baseline leaderboard CSV belum tersedia. Jalankan training baseline terlebih dahulu.",
                "details": {"artifact_path": str(LEADERBOARD_PATH)},
            },
        )

    try:
        df = pd.read_csv(LEADERBOARD_PATH)
        return df.to_dict(orient="records")
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "READ_ERROR",
                "message": f"Gagal membaca leaderboard CSV: {exc}",
                "details": {"artifact_path": str(LEADERBOARD_PATH)},
            },
        ) from exc


@router.get(
    "/predictions/test",
    summary="Return baseline test predictions",
    description=(
        "Returns test-set predictions for all baseline models as JSON. "
        "Returns 404 if the predictions CSV does not exist."
    ),
)
def get_baseline_test_predictions() -> list[dict[str, Any]]:
    """Return test predictions data from CSV.

    Returns
    -------
    list[dict]
        List of rows dari test predictions CSV.

    Raises
    ------
    HTTPException 404
        Jika file predictions belum tersedia.
    """
    if not TEST_PRED_PATH.is_file():
        raise HTTPException(
            status_code=404,
            detail={
                "code": "ARTIFACT_NOT_FOUND",
                "message": "Baseline test predictions CSV belum tersedia. Jalankan training baseline terlebih dahulu.",
                "details": {"artifact_path": str(TEST_PRED_PATH)},
            },
        )

    try:
        df = pd.read_csv(TEST_PRED_PATH)
        return df.to_dict(orient="records")
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "READ_ERROR",
                "message": f"Gagal membaca test predictions CSV: {exc}",
                "details": {"artifact_path": str(TEST_PRED_PATH)},
            },
        ) from exc


@router.get(
    "/manifest",
    summary="Return baseline training manifest",
    description=(
        "Returns the training manifest as JSON. "
        "Returns 404 if the manifest JSON does not exist."
    ),
)
def get_baseline_manifest() -> dict[str, Any]:
    """Return training manifest.

    Returns
    -------
    dict
        Training manifest dengan metadata, splits, features, models.

    Raises
    ------
    HTTPException 404
        Jika manifest belum tersedia.
    """
    manifest = _load_manifest()
    if manifest is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "ARTIFACT_NOT_FOUND",
                "message": "Baseline training manifest belum tersedia. Jalankan training baseline terlebih dahulu.",
                "details": {"artifact_path": str(MANIFEST_PATH)},
            },
        )

    return manifest