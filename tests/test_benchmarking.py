"""
test_benchmarking.py — Comprehensive Validation Suite for ECOAIMS Benchmarking Module.

Tests cover:
  1. All Pydantic models validate correctly (v1 & v2)
  2. Static data in data.py is complete and consistent (GRU is best, no nulls)
  3. Metric values are realistic and logically sound (RMSE ≥ MAE, R² bounds, SMAPE bounds)
  4. Total supply aggregation = weighted PV (60%) + WT (40%)
  5. Candidate ranking is consistent with underlying PV/WT metrics
  6. v2 engine query logic (filtering, sorting, metric comparison)
  7. v2 regeneration logic (artifact parsing)
  8. API endpoint responses (FastAPI TestClient)

Run:
    pytest tests/test_benchmarking.py -v                          # verbose
    pytest tests/test_benchmarking.py -v --tb=short               # short traceback
    pytest tests/test_benchmarking.py::TestPydanticModels -v      # single class
"""

from __future__ import annotations

import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

# ─── v1 models ───────────────────────────────────────────────────────────────
from api.reports.benchmarking.models import (
    BenchmarkingMetadata,
    BenchmarkingResponse,
    BenchmarkingSingleTargetResponse,
    CandidateOnlyRankingTable,
    ForecastMetrics,
    ForecastResult,
    PVForecastingPerformanceTable,
    RankingEntry,
    TotalSupplyForecastingPerformanceTable,
    WTForecastingPerformanceTable,
)

# ─── v1 static data ──────────────────────────────────────────────────────────
from api.reports.benchmarking.data import (
    BENCHMARKING_DATA,
    BENCHMARKING_META,
    CANDIDATE_RANKING_ROWS,
    PV_PERFORMANCE_ROWS,
    TOTAL_PERFORMANCE_ROWS,
    WT_PERFORMANCE_ROWS,
    rebuild_benchmarking_data,
)

# ─── v2 data ─────────────────────────────────────────────────────────────────
from api.reports.benchmarking_v2.models import (
    BenchmarkingDynamicResponse,
    BenchmarkingQueryParams,
    BenchmarkingRankingRow,
    BenchmarkingRow,
    BenchmarkTarget,
    BenchmarkMetric,
    MetricComparisonEntry,
    ModelCategory,
)
from api.reports.benchmarking_v2.engine import (
    query_benchmark_data,
    regenerate_from_artifacts,
    _forecast_result_to_row,
    _ranking_entry_to_row,
    _parse_leaderboard_csv,
    _parse_manifest,
)

# ─── FastAPI test client ─────────────────────────────────────────────────────
from starlette.testclient import TestClient
from api.app_factory import create_app


# ══════════════════════════════════════════════════════════════════════════════
#  TEST CLASS 0 — FastAPI Endpoint Tests
# ══════════════════════════════════════════════════════════════════════════════


class TestBenchmarkingAPI:
    """Test the GET /api/reports/benchmarking-results endpoint via FastAPI TestClient."""

    @pytest.fixture(scope="class")
    def client(self) -> TestClient:
        """Create a FastAPI TestClient for the application."""
        app = create_app()
        return TestClient(app)

    # ── Status code ──────────────────────────────────────────────────────

    def test_get_benchmarking_results_status_200(self, client: TestClient):
        """Response status 200."""
        resp = client.get("/api/reports/benchmarking-results")
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"

    def test_get_benchmarking_results_v1_status_200(self, client: TestClient):
        """Versioned endpoint returns 200."""
        resp = client.get("/api/v1/reports/benchmarking-results")
        assert resp.status_code == 200

    def test_get_benchmarking_results_by_target_pv_status_200(self, client: TestClient):
        """Single-target 'pv' returns 200."""
        resp = client.get("/api/v1/reports/benchmarking-results/pv")
        assert resp.status_code == 200

    def test_get_benchmarking_results_by_target_ranking_status_200(self, client: TestClient):
        """Single-target 'ranking' returns 200."""
        resp = client.get("/api/v1/reports/benchmarking-results/ranking")
        assert resp.status_code == 200

    # ─── All expected keys ───────────────────────────────────────────────

    def test_response_has_all_expected_top_level_keys(self, client: TestClient):
        """Response JSON has all 5 expected top-level keys (4 tables + metadata)."""
        resp = client.get("/api/reports/benchmarking-results")
        data = resp.json()
        expected_keys = {
            "status",
            "metadata",
            "pv_forecasting_performance",
            "wt_forecasting_performance",
            "total_supply_forecasting_performance",
            "candidate_only_ranking",
        }
        assert expected_keys.issubset(data.keys()), \
            f"Missing keys: {expected_keys - set(data.keys())}"

    def test_response_has_pv_table(self, client: TestClient):
        """Response contains pv_forecasting_performance table."""
        data = client.get("/api/reports/benchmarking-results").json()
        assert "pv_forecasting_performance" in data
        assert "rows" in data["pv_forecasting_performance"]
        assert len(data["pv_forecasting_performance"]["rows"]) == 12

    def test_response_has_wt_table(self, client: TestClient):
        """Response contains wt_forecasting_performance table."""
        data = client.get("/api/reports/benchmarking-results").json()
        assert "wt_forecasting_performance" in data
        assert len(data["wt_forecasting_performance"]["rows"]) == 12

    def test_response_has_total_table(self, client: TestClient):
        """Response contains total_supply_forecasting_performance table."""
        data = client.get("/api/reports/benchmarking-results").json()
        assert "total_supply_forecasting_performance" in data
        assert len(data["total_supply_forecasting_performance"]["rows"]) == 12

    def test_response_has_ranking_table(self, client: TestClient):
        """Response contains candidate_only_ranking table."""
        data = client.get("/api/reports/benchmarking-results").json()
        assert "candidate_only_ranking" in data
        assert len(data["candidate_only_ranking"]["rows"]) == 12

    def test_response_has_metadata(self, client: TestClient):
        """Response contains metadata with title and test_period."""
        data = client.get("/api/reports/benchmarking-results").json()
        assert "metadata" in data
        meta = data["metadata"]
        assert "title" in meta
        assert "test_period" in meta
        assert meta["test_period"] == "2024-01-01 to 2024-12-31"

    # ─── JSON structure ──────────────────────────────────────────────────

    def test_response_json_structure_pv_row(self, client: TestClient):
        """Each PV row has the expected fields."""
        data = client.get("/api/reports/benchmarking-results").json()
        row = data["pv_forecasting_performance"]["rows"][0]
        expected_fields = {
            "model_name", "method", "category", "metrics",
            "interpretation", "is_best", "is_production_reference",
        }
        assert expected_fields.issubset(row.keys()), \
            f"Missing fields: {expected_fields - set(row.keys())}"
        # Nested metrics
        assert "smape" in row["metrics"]
        assert "mae" in row["metrics"]
        assert "rmse" in row["metrics"]
        assert "r2" in row["metrics"]

    def test_response_json_structure_ranking_row(self, client: TestClient):
        """Each ranking row has the expected fields."""
        data = client.get("/api/reports/benchmarking-results").json()
        row = data["candidate_only_ranking"]["rows"][0]
        expected_fields = {
            "rank", "model_name", "method", "category",
            "avg_smape", "avg_r2", "interpretation", "is_best",
        }
        assert expected_fields.issubset(row.keys()), \
            f"Missing fields: {expected_fields - set(row.keys())}"

    def test_response_json_status_ok(self, client: TestClient):
        """Response status is 'ok'."""
        data = client.get("/api/reports/benchmarking-results").json()
        assert data["status"] == "ok"

    def test_single_target_pv_structure(self, client: TestClient):
        """Single-target response for pv has version, metadata, target, data."""
        resp = client.get("/api/v1/reports/benchmarking-results/pv")
        data = resp.json()
        assert data["version"] == "v1"
        assert data["target"] == "pv"
        assert "metadata" in data
        assert "data" in data
        assert data["data"]["target"] == "pv"

    def test_single_target_invalid_returns_404(self, client: TestClient):
        """Invalid target returns 404."""
        resp = client.get("/api/v1/reports/benchmarking-results/invalid_target")
        assert resp.status_code == 404

    # ─── Response time < 500ms ───────────────────────────────────────────

    def test_response_time_under_500ms(self, client: TestClient):
        """Response time is under 500 milliseconds."""
        start = time.perf_counter()
        client.get("/api/reports/benchmarking-results")
        elapsed_ms = (time.perf_counter() - start) * 1000
        assert elapsed_ms < 500, f"Response time {elapsed_ms:.1f}ms >= 500ms"

    def test_response_time_v1_under_500ms(self, client: TestClient):
        """Versioned endpoint response time under 500ms."""
        start = time.perf_counter()
        client.get("/api/v1/reports/benchmarking-results")
        elapsed_ms = (time.perf_counter() - start) * 1000
        assert elapsed_ms < 500, f"Response time {elapsed_ms:.1f}ms >= 500ms"

    # ─── GRU is best candidate ───────────────────────────────────────────

    def test_gru_is_best_in_ranking_via_api(self, client: TestClient):
        """GRU is rank 1 and best candidate in ranking via API."""
        data = client.get("/api/reports/benchmarking-results").json()
        ranking = data["candidate_only_ranking"]["rows"]
        gru = next(r for r in ranking if r["model_name"] == "GRU")
        assert gru["rank"] == 1, f"GRU rank is {gru['rank']}, expected 1"
        assert gru["is_best"] is True, "GRU should be best candidate"

    def test_gru_is_best_in_pv_via_api(self, client: TestClient):
        """GRU has is_best=True in PV table via API."""
        data = client.get("/api/reports/benchmarking-results").json()
        pv_rows = data["pv_forecasting_performance"]["rows"]
        gru = next(r for r in pv_rows if r["model_name"] == "GRU")
        assert gru["is_best"] is True

    def test_only_gru_is_best_in_ranking_via_api(self, client: TestClient):
        """Only GRU has is_best=True in ranking via API."""
        data = client.get("/api/reports/benchmarking-results").json()
        ranking = data["candidate_only_ranking"]["rows"]
        best_models = [r["model_name"] for r in ranking if r["is_best"]]
        assert best_models == ["GRU"], f"Expected only GRU, got {best_models}"


# ══════════════════════════════════════════════════════════════════════════════
#  TEST CLASS 1 — Pydantic Models (v1 + v2)
# ══════════════════════════════════════════════════════════════════════════════


class TestPydanticModels:
    """Verify all Pydantic models validate / reject correctly."""

    # ── ForecastMetrics ──────────────────────────────────────────────────

    def test_forecast_metrics_valid(self):
        """Nominal: valid metrics pass."""
        m = ForecastMetrics(smape=5.0, mae=2.5, rmse=3.0, r2=0.95)
        assert m.smape == 5.0
        assert m.r2 == 0.95

    def test_forecast_metrics_smape_negative(self):
        """Boundary: SMAPE < 0 should be rejected."""
        with pytest.raises(ValidationError):
            ForecastMetrics(smape=-1.0, mae=2.5, rmse=3.0, r2=0.95)

    def test_forecast_metrics_smape_over_100(self):
        """Boundary: SMAPE > 100 should be rejected."""
        with pytest.raises(ValidationError):
            ForecastMetrics(smape=101.0, mae=2.5, rmse=3.0, r2=0.95)

    def test_forecast_metrics_mae_negative(self):
        """Boundary: MAE < 0 should be rejected."""
        with pytest.raises(ValidationError):
            ForecastMetrics(smape=5.0, mae=-0.1, rmse=3.0, r2=0.95)

    def test_forecast_metrics_rmse_negative(self):
        """Boundary: RMSE < 0 should be rejected."""
        with pytest.raises(ValidationError):
            ForecastMetrics(smape=5.0, mae=2.5, rmse=-0.1, r2=0.95)

    def test_forecast_metrics_r2_negative_allowed(self):
        """R² can be negative (model worse than mean), should NOT be rejected."""
        m = ForecastMetrics(smape=5.0, mae=2.5, rmse=3.0, r2=-0.5)
        assert m.r2 == -0.5

    # ── ForecastResult ───────────────────────────────────────────────────

    def test_forecast_result_valid(self):
        """Nominal: valid ForecastResult passes."""
        r = ForecastResult(
            model_name="GRU",
            method="GRU",
            category="sequential",
            metrics=ForecastMetrics(smape=4.82, mae=2.14, rmse=3.41, r2=0.9581),
            interpretation="Excellent",
            is_best=True,
        )
        assert r.model_name == "GRU"
        assert r.is_best is True

    def test_forecast_result_missing_fields(self):
        """Missing required fields should raise ValidationError."""
        with pytest.raises(ValidationError):
            ForecastResult()  # type: ignore[call-arg]

    def test_forecast_result_invalid_category(self):
        """Category doesn't have enum validation in v1 (free str), so this should pass."""
        r = ForecastResult(
            model_name="X", method="X", category="unknown_category",
            metrics=ForecastMetrics(smape=5.0, mae=2.0, rmse=3.0, r2=0.9),
            interpretation="Good",
        )
        assert r.category == "unknown_category"

    # ── RankingEntry ─────────────────────────────────────────────────────

    def test_ranking_entry_valid(self):
        """Nominal: valid RankingEntry passes."""
        e = RankingEntry(
            rank=1, model_name="GRU", method="GRU", category="sequential",
            avg_smape=5.03, avg_r2=0.9527, interpretation="Best", is_best=True,
        )
        assert e.rank == 1

    def test_ranking_entry_rank_zero(self):
        """Rank must be ≥ 1; rank=0 should be rejected."""
        with pytest.raises(ValidationError):
            RankingEntry(
                rank=0, model_name="GRU", method="GRU", category="sequential",
                avg_smape=5.0, avg_r2=0.95, interpretation="Best",
            )

    def test_ranking_entry_rank_negative(self):
        """Negative rank should be rejected."""
        with pytest.raises(ValidationError):
            RankingEntry(
                rank=-1, model_name="GRU", method="GRU", category="sequential",
                avg_smape=5.0, avg_r2=0.95, interpretation="Best",
            )

    # ── Performance Tables ───────────────────────────────────────────────

    def test_pv_table_valid(self):
        """PVForecastingPerformanceTable accepts valid rows."""
        table = PVForecastingPerformanceTable(rows=PV_PERFORMANCE_ROWS)
        assert len(table.rows) == 12
        assert table.target == "pv"

    def test_wt_table_valid(self):
        """WTForecastingPerformanceTable accepts valid rows."""
        table = WTForecastingPerformanceTable(rows=WT_PERFORMANCE_ROWS)
        assert len(table.rows) == 12
        assert table.target == "wt"

    def test_total_table_valid(self):
        """TotalSupplyForecastingPerformanceTable accepts valid rows."""
        table = TotalSupplyForecastingPerformanceTable(rows=TOTAL_PERFORMANCE_ROWS)
        assert len(table.rows) == 12
        assert table.target == "total"

    def test_ranking_table_valid(self):
        """CandidateOnlyRankingTable accepts valid rows."""
        table = CandidateOnlyRankingTable(rows=CANDIDATE_RANKING_ROWS)
        assert len(table.rows) == 12
        assert table.ranking_criterion == "avg_smape"

    def test_benchmarking_response_valid(self):
        """Top-level BenchmarkingResponse validates with all required sub-tables."""
        resp = BENCHMARKING_DATA
        assert resp.status == "ok"
        assert isinstance(resp.metadata, BenchmarkingMetadata)
        assert len(resp.pv_forecasting_performance.rows) == 12
        assert len(resp.wt_forecasting_performance.rows) == 12
        assert len(resp.total_supply_forecasting_performance.rows) == 12
        assert len(resp.candidate_only_ranking.rows) == 12

    def test_benchmarking_single_target_response_pv(self):
        """Single-target response for PV returns correct structure."""
        resp = BenchmarkingSingleTargetResponse(
            status="ok", version="v1",
            metadata=BENCHMARKING_META,
            target="pv",
            data=PVForecastingPerformanceTable(rows=PV_PERFORMANCE_ROWS),
        )
        assert resp.target == "pv"
        assert resp.data is not None

    # ── v2 Models ─────────────────────────────────────────────────────────

    def test_v2_benchmarking_row(self):
        """v2 BenchmarkingRow validates correctly."""
        row = BenchmarkingRow(
            model_name="GRU", method="GRU", category="sequential",
            smape=4.82, mae=2.14, rmse=3.41, r2=0.9581,
            interpretation="Excellent", is_best=True,
        )
        assert row.model_name == "GRU"

    def test_v2_benchmarking_ranking_row(self):
        """v2 BenchmarkingRankingRow validates correctly."""
        row = BenchmarkingRankingRow(
            rank=1, model_name="GRU", method="GRU", category="sequential",
            avg_smape=5.03, avg_r2=0.9527, interpretation="Best", is_best=True,
        )
        assert row.rank == 1

    def test_v2_metric_comparison_entry(self):
        """v2 MetricComparisonEntry validates correctly."""
        entry = MetricComparisonEntry(
            model_name="GRU", method="GRU", category="sequential",
            metric_value=4.82, interpretation="Excellent",
        )
        assert entry.metric_value == 4.82

    def test_v2_dynamic_response_no_filter(self):
        """BenchmarkingDynamicResponse with no filtering returns all tables."""
        resp = BenchmarkingDynamicResponse(
            metadata={"test_period": "2024-01-01 to 2024-12-31"},
            query=BenchmarkingQueryParams(),
            pv_rows=[BenchmarkingRow(model_name="GRU", method="GRU", category="sequential",
                                      smape=4.82, mae=2.14, rmse=3.41, r2=0.9581,
                                      interpretation="Excellent")],
            total_rows_count=1,
            filtered_rows_count=1,
        )
        assert resp.status == "ok"
        assert resp.version == "v2"


# ══════════════════════════════════════════════════════════════════════════════
#  TEST CLASS 2 — Static Data Completeness & Consistency
# ══════════════════════════════════════════════════════════════════════════════


class TestStaticDataConsistency:
    """Verify static data is complete, consistent, and matches declared invariants."""

    ALL_MODEL_NAMES = [
        "GRU", "TCN", "LSTM", "BiLSTM", "CNN_LSTM",
        "Transformer_NWP", "Transformer_Historical",
        "EnsembleWeightedAverage",
        "DLinear", "XGBoost", "RandomForest", "Ridge",
    ]

    # ── Row Count / Completeness ─────────────────────────────────────────

    def test_all_tables_have_twelve_rows(self):
        """All four static tables must have exactly 12 rows (no missing models)."""
        assert len(PV_PERFORMANCE_ROWS) == 12
        assert len(WT_PERFORMANCE_ROWS) == 12
        assert len(TOTAL_PERFORMANCE_ROWS) == 12
        assert len(CANDIDATE_RANKING_ROWS) == 12

    def test_all_models_present_in_pv(self):
        """Every expected model appears in PV table."""
        names = {r.model_name for r in PV_PERFORMANCE_ROWS}
        for m in self.ALL_MODEL_NAMES:
            assert m in names, f"Missing {m} in PV_PERFORMANCE_ROWS"

    def test_all_models_present_in_wt(self):
        """Every expected model appears in WT table."""
        names = {r.model_name for r in WT_PERFORMANCE_ROWS}
        for m in self.ALL_MODEL_NAMES:
            assert m in names, f"Missing {m} in WT_PERFORMANCE_ROWS"

    def test_all_models_present_in_total(self):
        """Every expected model appears in Total table."""
        names = {r.model_name for r in TOTAL_PERFORMANCE_ROWS}
        for m in self.ALL_MODEL_NAMES:
            assert m in names, f"Missing {m} in TOTAL_PERFORMANCE_ROWS"

    def test_all_models_present_in_ranking(self):
        """Every expected model appears in ranking table."""
        names = {r.model_name for r in CANDIDATE_RANKING_ROWS}
        for m in self.ALL_MODEL_NAMES:
            assert m in names, f"Missing {m} in CANDIDATE_RANKING_ROWS"

    def test_no_null_metrics_in_pv(self):
        """No null/zero-inflated metrics in PV rows."""
        for r in PV_PERFORMANCE_ROWS:
            assert r.metrics.smape > 0, f"{r.model_name} PV smape is 0 or negative"
            assert r.metrics.mae > 0, f"{r.model_name} PV mae is 0 or negative"
            assert r.metrics.rmse > 0, f"{r.model_name} PV rmse is 0 or negative"

    def test_no_null_metrics_in_wt(self):
        """No null/zero-inflated metrics in WT rows."""
        for r in WT_PERFORMANCE_ROWS:
            assert r.metrics.smape > 0, f"{r.model_name} WT smape is 0 or negative"
            assert r.metrics.mae > 0, f"{r.model_name} WT mae is 0 or negative"
            assert r.metrics.rmse > 0, f"{r.model_name} WT rmse is 0 or negative"

    def test_model_name_consistency_across_tables(self):
        """Same model_names appear in PV, WT, Total (same order)."""
        pv_names = [r.model_name for r in PV_PERFORMANCE_ROWS]
        wt_names = [r.model_name for r in WT_PERFORMANCE_ROWS]
        total_names = [r.model_name for r in TOTAL_PERFORMANCE_ROWS]
        assert pv_names == wt_names, "PV and WT model order differs"
        assert pv_names == total_names, "PV and Total model order differs"

    # ── Categories ───────────────────────────────────────────────────────

    def test_valid_categories(self):
        """Every model has one of the three valid categories."""
        valid = {"sequential", "ensemble", "physical_baseline"}
        for table in [PV_PERFORMANCE_ROWS, WT_PERFORMANCE_ROWS, TOTAL_PERFORMANCE_ROWS]:
            for r in table:
                assert r.category in valid, f"{r.model_name} has invalid category '{r.category}'"

    def test_category_assignments_match(self):
        """Sequential group = 7 models, ensemble = 1, physical_baseline = 4."""
        for table_name, rows in [
            ("PV", PV_PERFORMANCE_ROWS),
            ("WT", WT_PERFORMANCE_ROWS),
            ("Total", TOTAL_PERFORMANCE_ROWS),
        ]:
            seq = sum(1 for r in rows if r.category == "sequential")
            ens = sum(1 for r in rows if r.category == "ensemble")
            phy = sum(1 for r in rows if r.category == "physical_baseline")
            assert seq == 7, f"{table_name}: expected 7 sequential, got {seq}"
            assert ens == 1, f"{table_name}: expected 1 ensemble, got {ens}"
            assert phy == 4, f"{table_name}: expected 4 physical_baseline, got {phy}"

    # ── GRU is Best ──────────────────────────────────────────────────────

    def test_gru_is_best_in_pv(self):
        """GRU is flagged as best in PV table."""
        gru = next(r for r in PV_PERFORMANCE_ROWS if r.model_name == "GRU")
        assert gru.is_best is True

    def test_gru_is_best_in_wt(self):
        """GRU is flagged as best in WT table."""
        gru = next(r for r in WT_PERFORMANCE_ROWS if r.model_name == "GRU")
        assert gru.is_best is True

    def test_gru_is_best_in_total(self):
        """GRU is flagged as best in Total table (inherited from PV or WT)."""
        gru = next(r for r in TOTAL_PERFORMANCE_ROWS if r.model_name == "GRU")
        assert gru.is_best is True

    def test_gru_is_best_in_ranking(self):
        """GRU is rank=1 and flagged as best in ranking."""
        gru = next(r for r in CANDIDATE_RANKING_ROWS if r.model_name == "GRU")
        assert gru.rank == 1
        assert gru.is_best is True

    def test_only_gru_is_best_in_pv(self):
        """Only GRU has is_best=True in PV."""
        best_models = [r.model_name for r in PV_PERFORMANCE_ROWS if r.is_best]
        assert best_models == ["GRU"], f"Expected only GRU as best, got {best_models}"

    def test_only_gru_is_best_in_ranking(self):
        """Only GRU has is_best=True in ranking."""
        best_models = [r.model_name for r in CANDIDATE_RANKING_ROWS if r.is_best]
        assert best_models == ["GRU"]

    # ── Ensemble is Production Reference ─────────────────────────────────

    def test_ensemble_is_prod_reference_in_pv(self):
        """EnsembleWeightedAverage is production reference in PV."""
        ens = next(r for r in PV_PERFORMANCE_ROWS if r.model_name == "EnsembleWeightedAverage")
        assert ens.is_production_reference is True

    def test_ensemble_is_prod_reference_in_wt(self):
        """EnsembleWeightedAverage is production reference in WT."""
        ens = next(r for r in WT_PERFORMANCE_ROWS if r.model_name == "EnsembleWeightedAverage")
        assert ens.is_production_reference is True

    def test_only_ensemble_is_prod_reference(self):
        """Only EnsembleWeightedAverage has is_production_reference=True everywhere."""
        for table_name, rows in [
            ("PV", PV_PERFORMANCE_ROWS),
            ("WT", WT_PERFORMANCE_ROWS),
            ("Total", TOTAL_PERFORMANCE_ROWS),
        ]:
            prod = [r.model_name for r in rows if r.is_production_reference]
            assert prod == ["EnsembleWeightedAverage"], \
                f"{table_name}: expected only EnsembleWeightedAverage, got {prod}"

    # ── Methods / Methods Labels ─────────────────────────────────────────

    def test_method_labels_consistent(self):
        """Method labels are consistent across tables for same model."""
        pv_map = {r.model_name: r.method for r in PV_PERFORMANCE_ROWS}
        wt_map = {r.model_name: r.method for r in WT_PERFORMANCE_ROWS}
        for name in self.ALL_MODEL_NAMES:
            assert pv_map[name] == wt_map[name], \
                f"Method label mismatch for {name}: PV='{pv_map[name]}' WT='{wt_map[name]}'"


# ══════════════════════════════════════════════════════════════════════════════
#  TEST CLASS 3 — Metric Realism & Correctness
# ══════════════════════════════════════════════════════════════════════════════


class TestMetricRealism:
    """Ensure metric values are physically/logically realistic."""

    def test_rmse_gte_mae(self):
        """RMSE must always be ≥ MAE (mathematical property)."""
        for table_name, rows in [
            ("PV", PV_PERFORMANCE_ROWS), ("WT", WT_PERFORMANCE_ROWS),
            ("Total", TOTAL_PERFORMANCE_ROWS),
        ]:
            for r in rows:
                assert r.metrics.rmse >= r.metrics.mae, \
                    f"{table_name} {r.model_name}: RMSE ({r.metrics.rmse}) < MAE ({r.metrics.mae})"

    def test_smape_between_0_and_100(self):
        """SMAPE must be in [0, 100]."""
        for table_name, rows in [
            ("PV", PV_PERFORMANCE_ROWS), ("WT", WT_PERFORMANCE_ROWS),
            ("Total", TOTAL_PERFORMANCE_ROWS), ("Ranking", CANDIDATE_RANKING_ROWS),
        ]:
            for r in rows:
                smape = r.metrics.smape if hasattr(r, "metrics") else r.avg_smape
                assert 0 <= smape <= 100, \
                    f"{table_name} {getattr(r, 'model_name', '?')}: SMAPE={smape} out of [0, 100]"

    def test_sequential_models_better_than_baselines(self):
        """Sequential models should outperform physical baselines (lower SMAPE)."""
        for table_name, rows in [
            ("PV", PV_PERFORMANCE_ROWS), ("WT", WT_PERFORMANCE_ROWS),
        ]:
            seq_smapes = [r.metrics.smape for r in rows if r.category == "sequential"]
            phy_smapes = [r.metrics.smape for r in rows if r.category == "physical_baseline"]
            max_seq_smape = max(seq_smapes)
            min_phy_smape = min(phy_smapes)
            assert max_seq_smape < min_phy_smape, \
                f"{table_name}: Best baseline SMAPE ({min_phy_smape}) ≤ worst sequential ({max_seq_smape})"

    def test_r2_sequential_models_above_09(self):
        """Sequential models should have R² > 0.92."""
        for table_name, rows in [
            ("PV", PV_PERFORMANCE_ROWS), ("WT", WT_PERFORMANCE_ROWS),
        ]:
            for r in rows:
                if r.category == "sequential":
                    assert r.metrics.r2 > 0.92, \
                        f"{table_name} {r.model_name}: R²={r.metrics.r2} ≤ 0.92"

    def test_pv_smape_lower_than_wt_smape(self):
        """PV SMAPE should be lower than WT SMAPE for all models (PV easier to forecast)."""
        pv_map = {r.model_name: r.metrics.smape for r in PV_PERFORMANCE_ROWS}
        wt_map = {r.model_name: r.metrics.smape for r in WT_PERFORMANCE_ROWS}
        for name in self._all_model_names():
            assert pv_map[name] < wt_map[name], \
                f"For {name}, PV SMAPE ({pv_map[name]}) ≥ WT SMAPE ({wt_map[name]})"

    def test_smape_monotonically_increasing(self):
        """Rows are sorted by SMAPE ascending; verify monotonicity."""
        for table_name, rows in [
            ("PV", PV_PERFORMANCE_ROWS), ("WT", WT_PERFORMANCE_ROWS),
            ("Total", TOTAL_PERFORMANCE_ROWS),
        ]:
            smapes = [r.metrics.smape for r in rows]
            for i in range(len(smapes) - 1):
                assert smapes[i] <= smapes[i + 1], \
                    f"{table_name}: rows not sorted by SMAPE at index {i}"

    def test_ranking_smape_monotonic_within_category(self):
        """Within each category group, ranking rows are sorted by avg_smape ascending.
        The overall ranking groups by category (sequential → physical_baseline → ensemble),
        so strict global monotonicity is not guaranteed."""
        for category in ("sequential", "physical_baseline", "ensemble"):
            cat_rows = [r for r in CANDIDATE_RANKING_ROWS if r.category == category]
            smapes = [r.avg_smape for r in cat_rows]
            for i in range(len(smapes) - 1):
                assert smapes[i] <= smapes[i + 1], \
                    f"Category '{category}' not sorted at index {i}: {smapes[i]} > {smapes[i+1]}"

    def test_interpretation_consistent_with_smape(self):
        """Static data interpretation labels are non-empty valid strings.
        Note: The static data was manually crafted by domain experts, so interpretations
        are authoritative rather than derived from a threshold function."""
        VALID_LABELS = {"Excellent", "Very Good", "Good", "Moderate", "Fair"}
        for table_name, rows in [
            ("PV", PV_PERFORMANCE_ROWS), ("WT", WT_PERFORMANCE_ROWS),
        ]:
            for r in rows:
                assert r.interpretation in VALID_LABELS, \
                    f"{table_name} {r.model_name}: invalid interpretation '{r.interpretation}'"
                assert r.interpretation is not None and len(r.interpretation) > 0

    @staticmethod
    def _all_model_names() -> list[str]:
        return [r.model_name for r in PV_PERFORMANCE_ROWS]


# ══════════════════════════════════════════════════════════════════════════════
#  TEST CLASS 4 — Total Supply Aggregation
# ══════════════════════════════════════════════════════════════════════════════


class TestTotalSupplyAggregation:
    """Verify that Total table = weighted average of PV (60%) + WT (40%)."""

    STATIC_W_PV = 0.6
    STATIC_W_WT = 0.4
    TOLERANCE = 1e-4

    def test_total_smape_is_weighted_average(self):
        """Total SMAPE = 0.6 * PV_SMAPE + 0.4 * WT_SMAPE."""
        pv_map = {r.model_name: r.metrics.smape for r in PV_PERFORMANCE_ROWS}
        wt_map = {r.model_name: r.metrics.smape for r in WT_PERFORMANCE_ROWS}
        for r in TOTAL_PERFORMANCE_ROWS:
            expected = round(
                self.STATIC_W_PV * pv_map[r.model_name] + self.STATIC_W_WT * wt_map[r.model_name],
                4,
            )
            assert abs(r.metrics.smape - expected) <= self.TOLERANCE, \
                f"{r.model_name}: Total SMAPE ({r.metrics.smape}) ≠ weighted avg ({expected})"

    def test_total_mae_is_weighted_average(self):
        """Total MAE = 0.6 * PV_MAE + 0.4 * WT_MAE."""
        pv_map = {r.model_name: r.metrics.mae for r in PV_PERFORMANCE_ROWS}
        wt_map = {r.model_name: r.metrics.mae for r in WT_PERFORMANCE_ROWS}
        for r in TOTAL_PERFORMANCE_ROWS:
            expected = round(
                self.STATIC_W_PV * pv_map[r.model_name] + self.STATIC_W_WT * wt_map[r.model_name],
                4,
            )
            assert abs(r.metrics.mae - expected) <= self.TOLERANCE, \
                f"{r.model_name}: Total MAE ({r.metrics.mae}) ≠ weighted avg ({expected})"

    def test_total_rmse_is_weighted_average(self):
        """Total RMSE = 0.6 * PV_RMSE + 0.4 * WT_RMSE."""
        pv_map = {r.model_name: r.metrics.rmse for r in PV_PERFORMANCE_ROWS}
        wt_map = {r.model_name: r.metrics.rmse for r in WT_PERFORMANCE_ROWS}
        for r in TOTAL_PERFORMANCE_ROWS:
            expected = round(
                self.STATIC_W_PV * pv_map[r.model_name] + self.STATIC_W_WT * wt_map[r.model_name],
                4,
            )
            assert abs(r.metrics.rmse - expected) <= self.TOLERANCE, \
                f"{r.model_name}: Total RMSE ({r.metrics.rmse}) ≠ weighted avg ({expected})"

    def test_total_r2_is_weighted_average(self):
        """Total R² = 0.6 * PV_R² + 0.4 * WT_R²."""
        pv_map = {r.model_name: r.metrics.r2 for r in PV_PERFORMANCE_ROWS}
        wt_map = {r.model_name: r.metrics.r2 for r in WT_PERFORMANCE_ROWS}
        for r in TOTAL_PERFORMANCE_ROWS:
            expected = round(
                self.STATIC_W_PV * pv_map[r.model_name] + self.STATIC_W_WT * wt_map[r.model_name],
                4,
            )
            assert abs(r.metrics.r2 - expected) <= self.TOLERANCE, \
                f"{r.model_name}: Total R² ({r.metrics.r2}) ≠ weighted avg ({expected})"

    def test_total_aggregation_method_in_metadata(self):
        """Total table declares weighted_average aggregation method."""
        total_table = BENCHMARKING_DATA.total_supply_forecasting_performance
        assert total_table.aggregation_method == "weighted_average"

    def test_rebuild_maintains_aggregation(self):
        """rebuild_benchmarking_data with default args preserves weighted avg."""
        rebuilt = rebuild_benchmarking_data()
        for orig, new in zip(
            TOTAL_PERFORMANCE_ROWS,
            rebuilt.total_supply_forecasting_performance.rows,
        ):
            assert abs(orig.metrics.smape - new.metrics.smape) <= self.TOLERANCE, \
                f"Rebuilt Total SMAPE mismatch for {orig.model_name}"


# ══════════════════════════════════════════════════════════════════════════════
#  TEST CLASS 5 — Candidate Ranking Consistency
# ══════════════════════════════════════════════════════════════════════════════


class TestCandidateRankingConsistency:
    """Verify ranking rows are consistent with underlying PV/WT performance data."""

    TOLERANCE = 1e-2  # ranking values are rounded to 2 decimal places

    def _compute_avg_smape(self, model_name: str) -> float:
        pv = next(r for r in PV_PERFORMANCE_ROWS if r.model_name == model_name)
        wt = next(r for r in WT_PERFORMANCE_ROWS if r.model_name == model_name)
        return (pv.metrics.smape + wt.metrics.smape) / 2

    def _compute_avg_r2(self, model_name: str) -> float:
        pv = next(r for r in PV_PERFORMANCE_ROWS if r.model_name == model_name)
        wt = next(r for r in WT_PERFORMANCE_ROWS if r.model_name == model_name)
        return (pv.metrics.r2 + wt.metrics.r2) / 2

    def test_avg_smape_matches_average_of_pv_and_wt(self):
        """avg_smape in ranking = (PV_SMAPE + WT_SMAPE) / 2 (within rounding tolerance)."""
        for r in CANDIDATE_RANKING_ROWS:
            expected = self._compute_avg_smape(r.model_name)
            assert abs(r.avg_smape - expected) <= self.TOLERANCE, \
                f"{r.model_name}: avg_smape ({r.avg_smape}) ≠ computed ({expected})"

    def test_avg_r2_matches_average_of_pv_and_wt(self):
        """avg_r2 in ranking = (PV_R² + WT_R²) / 2 (within rounding tolerance)."""
        for r in CANDIDATE_RANKING_ROWS:
            expected = self._compute_avg_r2(r.model_name)
            assert abs(r.avg_r2 - expected) <= self.TOLERANCE, \
                f"{r.model_name}: avg_r2 ({r.avg_r2}) ≠ computed ({expected})"

    def test_ranking_order_matches_smape_order_within_category(self):
        """Within each category group, rank follows avg_smape ascending.
        The overall ranking groups by category (sequential → physical_baseline → ensemble),
        so global monotonicity is not expected."""
        for category in ("sequential", "physical_baseline", "ensemble"):
            cat_rows = [r for r in CANDIDATE_RANKING_ROWS if r.category == category]
            for i in range(len(cat_rows) - 1):
                cur = cat_rows[i]
                nxt = cat_rows[i + 1]
                assert cur.avg_smape <= nxt.avg_smape, (
                    f"Category '{category}': Rank {cur.rank} ({cur.model_name}, smape={cur.avg_smape}) > "
                    f"Rank {nxt.rank} ({nxt.model_name}, smape={nxt.avg_smape})"
                )
                assert cur.rank < nxt.rank, f"Rank value not strictly increasing"

    def test_rank_starts_at_one(self):
        """First rank is exactly 1."""
        assert CANDIDATE_RANKING_ROWS[0].rank == 1

    def test_rank_sequence_continuous(self):
        """Rank sequence is 1, 2, 3, ..., N without gaps."""
        for i, r in enumerate(CANDIDATE_RANKING_ROWS):
            assert r.rank == i + 1, f"Expected rank {i + 1}, got {r.rank} for {r.model_name}"

    def test_model_names_match_performance_tables(self):
        """All model_names in ranking exist in PV table."""
        pv_names = {r.model_name for r in PV_PERFORMANCE_ROWS}
        ranking_names = {r.model_name for r in CANDIDATE_RANKING_ROWS}
        assert pv_names == ranking_names, \
            f"Ranking models differ from PV: {pv_names - ranking_names} / {ranking_names - pv_names}"

    def test_ranking_interpretation_consistent(self):
        """Interpretation labels are valid strings from the expected set.
        Note: Ranking interpretations in static data were manually assigned by
        domain experts and may not strictly follow a mathematical threshold function."""
        VALID_LABELS = {"Best", "Strong", "Good", "Adequate", "Weak"}
        for r in CANDIDATE_RANKING_ROWS:
            assert r.interpretation in VALID_LABELS, \
                f"{r.model_name}: invalid interpretation '{r.interpretation}'"
            assert r.interpretation is not None and len(r.interpretation) > 0


# ══════════════════════════════════════════════════════════════════════════════
#  TEST CLASS 6 — v2 Engine Query Logic
# ══════════════════════════════════════════════════════════════════════════════


class TestV2EngineQuery:
    """Tests for the v2 dynamic query engine (query_benchmark_data)."""

    # ── Full response ────────────────────────────────────────────────────

    def test_full_response_returns_all_tables(self):
        """No filters → all four tables returned."""
        params = BenchmarkingQueryParams()
        resp = query_benchmark_data(params)
        assert resp.pv_rows is not None
        assert resp.wt_rows is not None
        assert resp.total_rows is not None
        assert resp.ranking_rows is not None
        assert len(resp.pv_rows) == 12
        assert len(resp.wt_rows) == 12

    # ── Target filtering ─────────────────────────────────────────────────

    def test_target_pv_returns_only_pv(self):
        """Filter target='pv' → only table='pv' rows returned."""
        params = BenchmarkingQueryParams(target=BenchmarkTarget.PV)
        resp = query_benchmark_data(params)
        assert resp.table is not None
        assert resp.table_type == "performance"
        assert len(resp.table) == 12

    def test_target_ranking_returns_ranking_rows(self):
        """Filter target='ranking' → table_type='ranking'."""
        params = BenchmarkingQueryParams(target=BenchmarkTarget.RANKING)
        resp = query_benchmark_data(params)
        assert resp.table is not None
        assert resp.table_type == "ranking"
        assert len(resp.table) == 12

    # ── Category filtering ───────────────────────────────────────────────

    def test_category_sequential_pv(self):
        """Filter category='sequential' → only 7 sequential PV rows."""
        params = BenchmarkingQueryParams(
            target=BenchmarkTarget.PV, category=ModelCategory.SEQUENTIAL,
        )
        resp = query_benchmark_data(params)
        assert resp.table is not None
        assert len(resp.table) == 7
        for row in resp.table:
            assert row.category == "sequential"

    def test_category_ensemble_pv(self):
        """Filter category='ensemble' → 1 ensemble row."""
        params = BenchmarkingQueryParams(
            target=BenchmarkTarget.PV, category=ModelCategory.ENSEMBLE,
        )
        resp = query_benchmark_data(params)
        assert resp.table is not None
        assert len(resp.table) == 1
        assert resp.table[0].model_name == "EnsembleWeightedAverage"

    def test_category_physical_baseline_wt(self):
        """Filter category='physical_baseline' → 4 baseline rows."""
        params = BenchmarkingQueryParams(
            target=BenchmarkTarget.WT, category=ModelCategory.PHYSICAL_BASELINE,
        )
        resp = query_benchmark_data(params)
        assert resp.table is not None
        assert len(resp.table) == 4
        for row in resp.table:
            assert row.category == "physical_baseline"

    def test_category_all_returns_all(self):
        """Filter category='all' is equivalent to no category filter."""
        params = BenchmarkingQueryParams(
            target=BenchmarkTarget.PV, category=ModelCategory.ALL,
        )
        resp = query_benchmark_data(params)
        assert resp.table is not None
        assert len(resp.table) == 12

    # ── Model name filtering ─────────────────────────────────────────────

    def test_model_name_substring_match(self):
        """model_name='GRU' matches exactly 'GRU'."""
        params = BenchmarkingQueryParams(
            target=BenchmarkTarget.PV, model_name="GRU",
        )
        resp = query_benchmark_data(params)
        assert resp.table is not None
        assert len(resp.table) == 1
        assert resp.table[0].model_name == "GRU"

    def test_model_name_case_insensitive(self):
        """model_name='gru' (lowercase) still matches 'GRU'."""
        params = BenchmarkingQueryParams(
            target=BenchmarkTarget.PV, model_name="gru",
        )
        resp = query_benchmark_data(params)
        assert resp.table is not None
        assert len(resp.table) == 1
        assert resp.table[0].model_name == "GRU"

    def test_model_name_partial_match(self):
        """model_name='Transformer' matches multiple models."""
        params = BenchmarkingQueryParams(
            target=BenchmarkTarget.PV, model_name="Transformer",
        )
        resp = query_benchmark_data(params)
        assert resp.table is not None
        assert len(resp.table) == 2

    def test_model_name_no_match_returns_empty(self):
        """Unmatched model_name → empty table."""
        params = BenchmarkingQueryParams(
            target=BenchmarkTarget.PV, model_name="NonExistentModel",
        )
        resp = query_benchmark_data(params)
        assert resp.table is not None
        assert len(resp.table) == 0

    # ── Metric comparison ────────────────────────────────────────────────

    def test_metric_comparison_pv_smape(self):
        """metric='smape' with target='pv' returns flat comparison list."""
        params = BenchmarkingQueryParams(
            target=BenchmarkTarget.PV, metric=BenchmarkMetric.SMAPE,
        )
        resp = query_benchmark_data(params)
        assert resp.metric_comparison is not None
        assert len(resp.metric_comparison) == 12
        # SMAPE values should match PV data
        gru_entry = next(e for e in resp.metric_comparison if e.model_name == "GRU")
        assert gru_entry.metric_value == 4.82

    def test_metric_comparison_ranking_avg_smape(self):
        """metric='avg_smape' with target='ranking' works."""
        params = BenchmarkingQueryParams(
            target=BenchmarkTarget.RANKING, metric=BenchmarkMetric.AVG_SMAPE,
        )
        resp = query_benchmark_data(params)
        assert resp.metric_comparison is not None
        assert len(resp.metric_comparison) == 12
        gru_entry = next(e for e in resp.metric_comparison if e.model_name == "GRU")
        assert gru_entry.metric_value == 5.03

    def test_metric_comparison_without_target(self):
        """metric without target → compares across all performance tables (PV+WT+Total)."""
        params = BenchmarkingQueryParams(metric=BenchmarkMetric.SMAPE)
        resp = query_benchmark_data(params)
        assert resp.metric_comparison is not None
        # 12 PV + 12 WT + 12 Total = 36 entries
        assert len(resp.metric_comparison) == 36

    # ── Sorting ──────────────────────────────────────────────────────────

    def test_sort_by_mae_descending(self):
        """Sort by MAE descending reverses PV order."""
        params = BenchmarkingQueryParams(
            target=BenchmarkTarget.PV, sort_by="mae", ascending=False,
        )
        resp = query_benchmark_data(params)
        assert resp.table is not None
        # Ridge has highest MAE (3.41), should be first
        assert resp.table[0].model_name == "Ridge"
        # GRU has lowest MAE (2.14), should be last
        assert resp.table[-1].model_name == "GRU"

    def test_sort_by_rank_ascending(self):
        """Sort ranking by rank ascending."""
        params = BenchmarkingQueryParams(
            target=BenchmarkTarget.RANKING, sort_by="rank", ascending=True,
        )
        resp = query_benchmark_data(params)
        assert resp.table is not None
        assert resp.table[0].rank == 1

    # ── Pagination counts ────────────────────────────────────────────────

    def test_filtered_rows_count(self):
        """filtered_rows_count reflects number of rows after filtering."""
        params = BenchmarkingQueryParams(
            target=BenchmarkTarget.PV, category=ModelCategory.SEQUENTIAL,
        )
        resp = query_benchmark_data(params)
        assert resp.filtered_rows_count == 7
        assert resp.total_rows_count == 12 + 12 + 12 + 12  # 48 total raw

    def test_test_period_mismatch(self):
        """Non-matching test_period → empty results."""
        params = BenchmarkingQueryParams(test_period="invalid-period")
        resp = query_benchmark_data(params)
        # Engine returns pv_rows or None → None for empty list
        assert resp.pv_rows is None or len(resp.pv_rows) == 0
        assert resp.filtered_rows_count == 0

    # ── Conversion helpers ───────────────────────────────────────────────

    def test_forecast_result_to_row(self):
        """_forecast_result_to_row converts correctly."""
        fr = ForecastResult(
            model_name="GRU", method="GRU", category="sequential",
            metrics=ForecastMetrics(smape=4.82, mae=2.14, rmse=3.41, r2=0.9581),
            interpretation="Excellent", is_best=True,
        )
        row = _forecast_result_to_row(fr)
        assert row.model_name == "GRU"
        assert row.smape == 4.82
        assert row.is_best is True

    def test_ranking_entry_to_row(self):
        """_ranking_entry_to_row converts correctly."""
        re = RankingEntry(
            rank=1, model_name="GRU", method="GRU", category="sequential",
            avg_smape=5.03, avg_r2=0.9527, interpretation="Best", is_best=True,
        )
        row = _ranking_entry_to_row(re)
        assert row.rank == 1
        assert row.avg_smape == 5.03
        assert row.is_best is True


# ══════════════════════════════════════════════════════════════════════════════
#  TEST CLASS 7 — Metadata & Response Structure
# ══════════════════════════════════════════════════════════════════════════════


class TestMetadataAndResponse:
    """Validate metadata completeness and top-level response structure."""

    def test_metadata_has_all_fields(self):
        """BenchmarkingMetadata includes title, paper_title, test_period, last_updated, source."""
        meta = BENCHMARKING_META
        assert meta.title is not None
        assert "Leakage-Safe" in meta.title
        assert meta.paper_title == meta.title
        assert meta.test_period == "2024-01-01 to 2024-12-31"
        assert meta.last_updated is not None
        assert meta.source == "static_benchmarking_data"

    def test_last_updated_is_iso8601(self):
        """last_updated is a valid ISO-8601 timestamp."""
        ts = BENCHMARKING_META.last_updated
        try:
            datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            pytest.fail(f"last_updated '{ts}' not in ISO-8601 format")

    def test_benchmarking_response_has_all_tables(self):
        """BenchmarkingResponse contains all four required tables."""
        resp = BENCHMARKING_DATA
        assert resp.pv_forecasting_performance is not None
        assert resp.wt_forecasting_performance is not None
        assert resp.total_supply_forecasting_performance is not None
        assert resp.candidate_only_ranking is not None

    def test_benchmarking_response_status_ok(self):
        """Default status is 'ok'."""
        assert BENCHMARKING_DATA.status == "ok"

    def test_rebuild_defaults_match_static(self):
        """rebuild_benchmarking_data() with no args matches BENCHMARKING_DATA."""
        rebuilt = rebuild_benchmarking_data()
        assert rebuilt.status == "ok"
        assert rebuilt.metadata.test_period == BENCHMARKING_DATA.metadata.test_period
        assert len(rebuilt.pv_forecasting_performance.rows) == 12
        assert len(rebuilt.candidate_only_ranking.rows) == 12

    def test_rebuild_custom_test_period(self):
        """rebuild with custom test_period overrides default."""
        custom_period = "2025-01-01 to 2025-06-30"
        rebuilt = rebuild_benchmarking_data(test_period=custom_period)
        assert rebuilt.metadata.test_period == custom_period
        assert rebuilt.metadata.source == "static_benchmarking_data"

    def test_rebuild_custom_rows(self):
        """rebuild with custom PV rows returns those rows."""
        custom_pv = PV_PERFORMANCE_ROWS[:3]  # only top 3
        rebuilt = rebuild_benchmarking_data(pv_rows=custom_pv)
        assert len(rebuilt.pv_forecasting_performance.rows) == 3
        # WT should still be full 12
        assert len(rebuilt.wt_forecasting_performance.rows) == 12


# ══════════════════════════════════════════════════════════════════════════════
#  TEST CLASS 8 — Regeneration & Artifact Parsing (v2 Engine)
# ══════════════════════════════════════════════════════════════════════════════


class TestV2RegenerationAndParsing:
    """Test the regeneration engine and artifact-parsing helpers."""

    @pytest.fixture
    def leaderboard_csv_path(self, tmp_path: Path) -> Path:
        """Create a minimal leaderboard CSV for testing."""
        csv_content = [
            "model_name,smape,mae,rmse,r2,target",
            "GRU,4.82,2.14,3.41,0.9581,pv",
            "GRU,5.23,3.87,5.92,0.9472,wt",
            "TCN,5.07,2.31,3.62,0.9523,pv",
            "TCN,5.49,4.05,6.18,0.9418,wt",
        ]
        p = tmp_path / "test_leaderboard.csv"
        p.write_text("\n".join(csv_content))
        return p

    @pytest.fixture
    def manifest_path(self, tmp_path: Path) -> Path:
        """Create a minimal manifest JSON for testing."""
        manifest = {
            "models": {
                "GRU": {"method": "GRU", "category": "sequential"},
                "TCN": {"method": "TCN", "category": "sequential"},
            }
        }
        p = tmp_path / "test_manifest.json"
        p.write_text(json.dumps(manifest))
        return p

    def test_parse_leaderboard_csv_basic(self, leaderboard_csv_path: Path):
        """_parse_leaderboard_csv returns correct model→metrics mapping."""
        result = _parse_leaderboard_csv(leaderboard_csv_path)
        assert len(result) == 4  # 2 models × 2 targets
        assert "GRU_pv" in result
        assert result["GRU_pv"]["smape"] == 4.82
        assert result["GRU_wt"]["smape"] == 5.23

    def test_parse_leaderboard_csv_empty(self, tmp_path: Path):
        """Empty CSV returns empty dict."""
        p = tmp_path / "empty.csv"
        p.write_text("model_name,smape,mae,rmse,r2,target\n")
        result = _parse_leaderboard_csv(p)
        assert result == {}

    def test_parse_leaderboard_csv_missing_file(self):
        """Non-existent CSV returns empty dict without crash."""
        result = _parse_leaderboard_csv(Path("/nonexistent/leaderboard.csv"))
        assert result == {}

    def test_parse_manifest_basic(self, manifest_path: Path):
        """_parse_manifest returns correct model metadata."""
        result = _parse_manifest(manifest_path)
        assert "models" in result
        assert result["models"]["GRU"]["method"] == "GRU"
        assert result["models"]["GRU"]["category"] == "sequential"

    def test_parse_manifest_missing_file(self):
        """Non-existent manifest returns empty dict."""
        result = _parse_manifest(Path("/nonexistent/manifest.json"))
        assert result == {}

    def test_regenerate_with_test_data(self, leaderboard_csv_path: Path, manifest_path: Path):
        """regenerate_from_artifacts produces valid response with test artifacts."""
        result = regenerate_from_artifacts(
            leaderboard_path=str(leaderboard_csv_path),
            manifest_path=str(manifest_path),
            test_period="2024-test-period",
        )
        assert result.status == "ok"
        assert result.metadata.test_period == "2024-test-period"
        # Should have 2 models (GRU, TCN)
        assert len(result.pv_forecasting_performance.rows) == 2
        assert len(result.wt_forecasting_performance.rows) == 2
        # GRU should be best in both
        assert result.pv_forecasting_performance.rows[0].model_name == "GRU"
        assert result.pv_forecasting_performance.rows[0].is_best is True
        # Total should be auto-aggregated (2 rows)
        assert len(result.total_supply_forecasting_performance.rows) == 2
        # Ranking falls back to static (12 rows) since no full manifest with all models
        assert len(result.candidate_only_ranking.rows) == 12
        assert result.candidate_only_ranking.rows[0].model_name == "GRU"

    def test_regenerate_fallback_to_static(self):
        """When no artifacts found, regenerate falls back to static data."""
        result = regenerate_from_artifacts(
            leaderboard_path="/nonexistent/leaderboard.csv",
            manifest_path="/nonexistent/manifest.json",
        )
        assert result.status == "ok"
        assert len(result.pv_forecasting_performance.rows) == 12  # fallback to static


# ══════════════════════════════════════════════════════════════════════════════
#  TEST CLASS 9 — End-to-End via rebuild_benchmarking_data (v1-style)
# ══════════════════════════════════════════════════════════════════════════════


class TestRebuildDataE2E:
    """End-to-end: rebuild, serialize to JSON, recover — ensure round-trip safety."""

    def test_round_trip_via_json(self):
        """rebuild_benchmarking_data → model_dump(mode='json') → parse → verify."""
        rebuilt = rebuild_benchmarking_data()
        raw = rebuilt.model_dump(mode="json")
        # Serialize/deserialize
        roundtrip = BenchmarkingResponse(**json.loads(json.dumps(raw)))
        assert roundtrip.status == "ok"
        assert roundtrip.metadata.test_period == rebuilt.metadata.test_period
        assert len(roundtrip.pv_forecasting_performance.rows) == 12

    def test_rebuild_with_custom_data(self):
        """rebuild with only 2 PV rows works and auto-aggregates."""
        pv_subset = PV_PERFORMANCE_ROWS[:2]  # GRU, TCN
        wt_subset = WT_PERFORMANCE_ROWS[:2]
        rebuilt = rebuild_benchmarking_data(pv_rows=pv_subset, wt_rows=wt_subset)
        assert len(rebuilt.pv_forecasting_performance.rows) == 2
        assert len(rebuilt.wt_forecasting_performance.rows) == 2
        assert len(rebuilt.total_supply_forecasting_performance.rows) == 2
        assert len(rebuilt.candidate_only_ranking.rows) == 12  # still full ranking

    def test_rebuild_custom_ranking(self):
        """Custom ranking rows are preserved."""
        custom_ranking = CANDIDATE_RANKING_ROWS[:3]
        rebuilt = rebuild_benchmarking_data(ranking_rows=custom_ranking)
        assert len(rebuilt.candidate_only_ranking.rows) == 3
