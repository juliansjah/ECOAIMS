"""
Tests for supply baseline read-only API endpoints.

Directly patches module-level path variables in the baseline router
before creating a minimal FastAPI app for testing.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from typing import Iterator

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

# Import *after* patching — use a function to defer
import api.routes.supply_baseline as bl_mod


# ── Helpers ──────────────────────────────────────────────────────────────────


def _stub_artifacts(tmpdir: Path) -> None:
    """Populate *tmpdir* with realistic-looking stub artifacts."""
    (tmpdir / "model_artifacts").mkdir(parents=True, exist_ok=True)

    # leaderboard
    pd.DataFrame(
        {
            "model_name": ["Ridge", "RandomForest"],
            "target_name": ["pv_physical_kWh_day", "pv_physical_kWh_day"],
            "mae": [100.0, 90.0],
            "rmse": [150.0, 140.0],
            "nrmse": [0.3, 0.28],
            "smape": [8.0, 7.5],
            "r2": [0.75, 0.78],
            "bias": [5.0, -2.0],
            "dataset": ["test", "test"],
        }
    ).to_csv(tmpdir / "baseline_model_leaderboard.csv", index=False)

    # test predictions
    pd.DataFrame(
        {
            "date": ["2022-01-01", "2022-01-02"],
            "ridge_pv_pred": [1000.0, 1100.0],
            "ridge_wt_pred": [500.0, 550.0],
            "ridge_total_pred": [1500.0, 1650.0],
            "rf_pv_pred": [950.0, 1050.0],
            "rf_wt_pred": [480.0, 530.0],
            "rf_total_pred": [1430.0, 1580.0],
        }
    ).to_csv(tmpdir / "test_predictions_baseline.csv", index=False)

    # manifest
    (tmpdir / "baseline_training_manifest.json").write_text(
        json.dumps(
            {
                "metadata": {
                    "target_type": "physical_estimate",
                    "leakage_guard": "passed",
                    "created_at": "2026-05-14T00:00:00",
                },
                "splits": {
                    "train": {"start": "2006-01-01", "end": "2018-12-31"},
                    "validation": {"start": "2019-01-01", "end": "2021-12-31"},
                    "test": {"start": "2022-01-01", "end": "2024-12-31"},
                },
                "features": ["ghi_daily", "ghi_mean", "day_of_year_sin", "day_of_year_cos"],
                "models": ["Ridge", "RandomForest"],
            }
        )
    )

    # stub model files
    for name in ["ridge_pv.joblib", "ridge_wt.joblib",
                  "random_forest_pv.joblib", "random_forest_wt.joblib"]:
        (tmpdir / "model_artifacts" / name).write_text("stub_model")


def _build_test_client(tmpdir: Path) -> TestClient:
    """Point baseline module paths at *tmpdir* and return a TestClient.

    We directly overwrite the module-level path variables in bl_mod
    so that all endpoint logic resolves to *tmpdir*.
    """
    bl_mod.ARTIFACT_DIR = tmpdir
    bl_mod.LEADERBOARD_PATH = tmpdir / "baseline_model_leaderboard.csv"
    bl_mod.TEST_PRED_PATH = tmpdir / "test_predictions_baseline.csv"
    bl_mod.MANIFEST_PATH = tmpdir / "baseline_training_manifest.json"
    bl_mod.REQUIRED_ARTIFACTS = [
        ("leaderboard", bl_mod.LEADERBOARD_PATH),
        ("test_predictions", bl_mod.TEST_PRED_PATH),
        ("manifest", bl_mod.MANIFEST_PATH),
        ("ridge_pv", tmpdir / "model_artifacts" / "ridge_pv.joblib"),
        ("ridge_wt", tmpdir / "model_artifacts" / "ridge_wt.joblib"),
        ("random_forest_pv", tmpdir / "model_artifacts" / "random_forest_pv.joblib"),
        ("random_forest_wt", tmpdir / "model_artifacts" / "random_forest_wt.joblib"),
    ]

    app = FastAPI(title="test-baseline")
    app.include_router(bl_mod.router)
    return TestClient(app)


@pytest.fixture
def empty_server() -> Iterator[TestClient]:
    tmpdir = Path(tempfile.mkdtemp(prefix="ecoaims_test_empty_"))
    (tmpdir / "model_artifacts").mkdir(parents=True, exist_ok=True)
    yield _build_test_client(tmpdir)
    shutil.rmtree(tmpdir, ignore_errors=True)


@pytest.fixture
def filled_server() -> Iterator[TestClient]:
    tmpdir = Path(tempfile.mkdtemp(prefix="ecoaims_test_filled_"))
    _stub_artifacts(tmpdir)
    yield _build_test_client(tmpdir)
    shutil.rmtree(tmpdir, ignore_errors=True)


# ═══════════════════════════════════════════════════════════════════════════
# Tests – Status
# ═══════════════════════════════════════════════════════════════════════════


class TestStatusEndpoint:
    def test_status_returns_200(self, empty_server: TestClient) -> None:
        resp = empty_server.get("/api/v1/forecast/supply/baseline/status")
        assert resp.status_code == 200
        data = resp.json()
        assert "artifacts_available" in data
        assert "missing_artifacts" in data

    def test_status_reports_no_artifacts(self, empty_server: TestClient) -> None:
        resp = empty_server.get("/api/v1/forecast/supply/baseline/status")
        data = resp.json()
        assert data["artifacts_available"] == 0
        assert "ridge_pv" in data["missing_artifacts"]
        assert "leaderboard" in data["missing_artifacts"]

    def test_status_with_all_artifacts(self, filled_server: TestClient) -> None:
        resp = filled_server.get("/api/v1/forecast/supply/baseline/status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["artifacts_available"] == 7
        assert len(data["missing_artifacts"]) == 0
        assert data["manifest_available"] is True
        assert data["target_type"] == "physical_estimate"
        assert data["leakage_guard"] == "passed"

    def test_status_warning_includes_disclaimer(self, empty_server: TestClient) -> None:
        resp = empty_server.get("/api/v1/forecast/supply/baseline/status")
        data = resp.json()
        assert "physical estimate" in data["warning"]


# ═══════════════════════════════════════════════════════════════════════════
# Tests – Leaderboard
# ═══════════════════════════════════════════════════════════════════════════


class TestLeaderboardEndpoint:
    def test_leaderboard_404_when_not_available(self, empty_server: TestClient) -> None:
        resp = empty_server.get("/api/v1/forecast/supply/baseline/leaderboard")
        assert resp.status_code == 404
        assert resp.json()["detail"]["code"] == "ARTIFACT_NOT_FOUND"

    def test_leaderboard_returns_data(self, filled_server: TestClient) -> None:
        resp = filled_server.get("/api/v1/forecast/supply/baseline/leaderboard")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        models = {row["model_name"] for row in data}
        assert "Ridge" in models
        assert "RandomForest" in models

    def test_leaderboard_has_required_keys(self, filled_server: TestClient) -> None:
        resp = filled_server.get("/api/v1/forecast/supply/baseline/leaderboard")
        data = resp.json()
        required = {"model_name", "target_name", "mae", "rmse", "nrmse", "smape", "r2", "bias", "dataset"}
        for row in data:
            assert required.issubset(row.keys()), f"Missing keys in {row}"


# ═══════════════════════════════════════════════════════════════════════════
# Tests – Test Predictions
# ═══════════════════════════════════════════════════════════════════════════


class TestPredictionsEndpoint:
    def test_predictions_404_when_not_available(self, empty_server: TestClient) -> None:
        resp = empty_server.get("/api/v1/forecast/supply/baseline/predictions/test")
        assert resp.status_code == 404
        assert resp.json()["detail"]["code"] == "ARTIFACT_NOT_FOUND"

    def test_predictions_returns_data(self, filled_server: TestClient) -> None:
        resp = filled_server.get("/api/v1/forecast/supply/baseline/predictions/test")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 2
        row = data[0]
        assert "date" in row
        assert "ridge_pv_pred" in row
        assert "ridge_total_pred" in row
        assert row["ridge_total_pred"] == row["ridge_pv_pred"] + row["ridge_wt_pred"]


# ═══════════════════════════════════════════════════════════════════════════
# Tests – Manifest
# ═══════════════════════════════════════════════════════════════════════════


class TestManifestEndpoint:
    def test_manifest_404_when_not_available(self, empty_server: TestClient) -> None:
        resp = empty_server.get("/api/v1/forecast/supply/baseline/manifest")
        assert resp.status_code == 404
        assert resp.json()["detail"]["code"] == "ARTIFACT_NOT_FOUND"

    def test_manifest_returns_data(self, filled_server: TestClient) -> None:
        resp = filled_server.get("/api/v1/forecast/supply/baseline/manifest")
        assert resp.status_code == 200
        data = resp.json()
        assert "metadata" in data
        assert data["metadata"]["target_type"] == "physical_estimate"
        assert data["metadata"]["leakage_guard"] == "passed"
        assert "splits" in data
        assert "features" in data
        assert "models" in data

    def test_manifest_contains_splits(self, filled_server: TestClient) -> None:
        resp = filled_server.get("/api/v1/forecast/supply/baseline/manifest")
        data = resp.json()
        splits = data["splits"]
        assert "train" in splits
        assert "validation" in splits
        assert "test" in splits
        assert splits["test"]["start"] == "2022-01-01"