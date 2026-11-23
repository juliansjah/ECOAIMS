#!/usr/bin/env python3
"""
End-to-End Smoke Test for Benchmarking Results Integration (v1).

Tests the complete lifecycle of the benchmarking module after Benchmarking
Results integration, covering:

  1. Backend health check (eco-full-status / /health)
  2. GET /api/reports/benchmarking-results              (full 4-table response)
  3. GET /api/reports/benchmarking-results?target=pv    (single-target query param)
  4. GET /api/reports/benchmarking-results?target=pv&version=v2  (versioned)
  5. GET /api/v1/reports/benchmarking-results           (versioned full)
  6. GET /api/v1/reports/benchmarking-results/pv        (versioned single-target)
  7. GET /api/v1/reports/benchmarking-results/ranking   (ranking target)
  8. POST /api/reports/benchmarking/rebuild             (cache invalidation)
  9. GET /api/contracts/index                           (contract registration)
  10. Invalid target → 404
  11. Response-time validation (< 300 ms)
  12. Data structure validation (4 tables, 12 models, correct fields)
  13. Frontend integration — validate contract manifest match

Usage:
    python scripts/smoke_test_benchmarking_e2e.py

Requirements:
    - Backend must be running on localhost:8008 (default, configure via BASE_URL)
    - No special setup needed; uses stdlib urllib only.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request

# ── Configuration ─────────────────────────────────────────────────────────────
BASE_URL = "http://localhost:8008"
PASSED = 0
FAILED = 0
ERRORS: list[str] = []
RESPONSE_TIMES: list[tuple[str, float]] = []

# Expected data constants (matching api/reports/benchmarking/data.py)
EXPECTED_MODEL_COUNT_PV = 12
EXPECTED_MODEL_COUNT_WT = 12
EXPECTED_MODEL_COUNT_TOTAL = 12
EXPECTED_RANKING_COUNT = 12
EXPECTED_BEST_MODEL_PV = "GRU"
EXPECTED_BEST_SMAPE_PV = 4.82
EXPECTED_PROD_MODEL = "EnsembleWeightedAverage"
EXPECTED_VALID_TARGETS = {"pv", "wt", "total", "ranking"}

# Required top-level fields in BenchmarkingResponse
REQUIRED_RESPONSE_FIELDS = {
    "status", "metadata",
    "pv_forecasting_performance", "wt_forecasting_performance",
    "total_supply_forecasting_performance", "candidate_only_ranking",
}

# Required metadata fields
REQUIRED_METADATA_FIELDS = {
    "title", "paper_title", "test_period", "last_updated", "source",
}

# Required ForecastResult fields
REQUIRED_MODEL_FIELDS = {
    "model_name", "method", "category", "metrics", "interpretation",
    "is_best", "is_production_reference",
}

# Required ForecastMetrics fields
REQUIRED_METRICS_FIELDS = {"smape", "mae", "rmse", "r2"}

# Required RankingEntry fields
REQUIRED_RANKING_FIELDS = {
    "rank", "model_name", "method", "category",
    "avg_smape", "avg_r2", "interpretation", "is_best", "is_production_reference",
}

# Required fields for BenchmarkingSingleTargetResponse
REQUIRED_SINGLE_TARGET_FIELDS = {
    "status", "version", "metadata", "target", "data",
}

# Required fields for _RebuildResponse
REQUIRED_REBUILD_FIELDS = {
    "status", "message", "version", "last_updated",
}

# Frontend contract registration keys
REQUIRED_CONTRACT_KEYS = {
    "benchmarking_results_contract",
    "benchmarking_results_v1_contract",
    "benchmarking_results_target_contract",
    "benchmarking_rebuild_contract",
}

TIMEOUT_SEC = 15


# ── Helpers ───────────────────────────────────────────────────────────────────


def _request(
    method: str,
    path: str,
    body: dict | None = None,
) -> tuple[int, dict | str, float]:
    """Make an HTTP request and return (status_code, parsed_body, elapsed_seconds)."""
    url = f"{BASE_URL}{path}"
    data = json.dumps(body).encode("utf-8") if body else None
    req = urllib.request.Request(url, method=method, data=data)
    if data:
        req.add_header("Content-Type", "application/json")

    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SEC) as resp:
            elapsed = time.perf_counter() - start
            body_bytes = resp.read()
            body_str = body_bytes.decode("utf-8") if body_bytes else ""
            try:
                parsed = json.loads(body_str) if body_str else {}
            except json.JSONDecodeError:
                parsed = body_str
            return resp.status, parsed, elapsed
    except urllib.error.HTTPError as e:
        elapsed = time.perf_counter() - start
        body_bytes = e.read()
        try:
            parsed = json.loads(body_bytes.decode("utf-8")) if body_bytes else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            parsed = body_bytes.decode("utf-8", errors="replace") if body_bytes else ""
        return e.code, parsed, elapsed
    except Exception as e:
        elapsed = time.perf_counter() - start
        ERRORS.append(f"  Network/connection error on {method} {path}: {e}")
        return 0, str(e), elapsed


def _check_bool(
    name: str,
    condition: bool,
    detail: str = "",
) -> bool:
    """Assert a boolean condition, printing pass/fail."""
    global PASSED, FAILED
    if condition:
        PASSED += 1
        print(f"  ✓ {name}")
        return True
    FAILED += 1
    msg = f"  ✗ {name}"
    if detail:
        msg += f" — {detail}"
    print(msg)
    return False


def _check_response_time(path: str, elapsed: float, threshold: float = 0.3) -> None:
    """Assert response time is below threshold (default 300 ms)."""
    ms = round(elapsed * 1000, 2)
    RESPONSE_TIMES.append((path, ms))
    ok = ms < threshold * 1000
    detail = f"{ms}ms (threshold {threshold*1000}ms)"
    _check_bool(f"Response time {path}", ok, detail)


def _assert_fields_exist(data: dict, required: set[str], prefix: str = "") -> list[str]:
    """Check that all required fields exist in data. Returns missing fields."""
    missing = [f"{prefix}{f}" for f in required if f not in data]
    return missing


def _validate_model_row(row: dict, index: int, table_name: str) -> list[str]:
    """Validate a single ForecastResult row."""
    errs: list[str] = []
    missing = _assert_fields_exist(row, REQUIRED_MODEL_FIELDS, f"{table_name}[{index}].")
    errs.extend(missing)

    if "metrics" in row and isinstance(row["metrics"], dict):
        mm = _assert_fields_exist(
            row["metrics"], REQUIRED_METRICS_FIELDS,
            f"{table_name}[{index}].metrics.",
        )
        errs.extend(mm)

    # Validate smape range
    metrics = row.get("metrics", {})
    smape = metrics.get("smape")
    if smape is not None and not (0.0 <= smape <= 100.0):
        errs.append(f"{table_name}[{index}].metrics.smape={smape} outside [0, 100]")

    # Validate is_best / is_production_reference are bool
    for field in ("is_best", "is_production_reference"):
        val = row.get(field)
        if val is not None and not isinstance(val, bool):
            errs.append(f"{table_name}[{index}].{field} is not bool (got {type(val).__name__})")

    return errs


# ── Test Runner ───────────────────────────────────────────────────────────────


def main() -> int:
    global PASSED, FAILED
    print("=" * 70)
    print("E2E Smoke Test — Benchmarking Results Integration (v1)")
    print(f"Base URL : {BASE_URL}")
    print(f"Timeout  : {TIMEOUT_SEC}s")
    print("=" * 70)

    # ╔═════════════════════════════════════════════════════════════════════════╗
    # ║  SECTION 1 — Backend Health                                           ║
    # ╚═════════════════════════════════════════════════════════════════════════╝
    print("\n" + "─" * 70)
    print("1. Backend Health")
    print("─" * 70)

    status, data, elapsed = _request("GET", "/health")
    _check_bool("GET /health returns 200", status == 200,
                f"got status {status}")
    if isinstance(data, dict):
        _check_bool("/health has 'status' field", "status" in data)
        if data.get("status") is not None:
            _check_bool("/health status is truthy", bool(data["status"]))
    _check_response_time("/health", elapsed)

    # ╔═════════════════════════════════════════════════════════════════════════╗
    # ║  SECTION 2 — GET /api/reports/benchmarking-results (full 4 tables)    ║
    # ╚═════════════════════════════════════════════════════════════════════════╝
    print("\n" + "─" * 70)
    print("2. GET /api/reports/benchmarking-results (Full 4-Table Response)")
    print("─" * 70)

    full_path = "/api/reports/benchmarking-results"
    status, data, elapsed = _request("GET", full_path)
    _check_bool(f"GET {full_path} returns 200", status == 200, f"got {status}")
    _check_response_time(full_path, elapsed)

    if isinstance(data, dict):
        # Top-level fields
        missing_fields = _assert_fields_exist(data, REQUIRED_RESPONSE_FIELDS)
        _check_bool("All required response fields present",
                    len(missing_fields) == 0,
                    f"missing: {missing_fields}" if missing_fields else "")

        # Metadata
        meta = data.get("metadata", {})
        if isinstance(meta, dict):
            missing_meta = _assert_fields_exist(meta, REQUIRED_METADATA_FIELDS, "metadata.")
            _check_bool("Metadata has all required fields",
                        len(missing_meta) == 0,
                        f"missing: {missing_meta}" if missing_meta else "")

        # Status
        _check_bool('status = "ok"', data.get("status") == "ok",
                    f"got {data.get('status')!r}")

        # ── Validate PV table ───────────────────────────────────────────────
        pv = data.get("pv_forecasting_performance", {})
        pv_rows = pv.get("rows", []) if isinstance(pv, dict) else []
        _check_bool(f"PV table has {EXPECTED_MODEL_COUNT_PV} rows",
                    len(pv_rows) == EXPECTED_MODEL_COUNT_PV,
                    f"got {len(pv_rows)}")

        if pv_rows:
            pv_errors: list[str] = []
            for i, row in enumerate(pv_rows):
                pv_errors.extend(_validate_model_row(row, i, "pv"))
            _check_bool("All PV rows valid",
                        len(pv_errors) == 0,
                        f"{len(pv_errors)} errors; first: {pv_errors[0] if pv_errors else ''}")

            # Best model
            best_pv = next((r for r in pv_rows if r.get("is_best")), None)
            _check_bool("PV best model is GRU",
                        best_pv and best_pv.get("model_name") == EXPECTED_BEST_MODEL_PV,
                        f"got {best_pv.get('model_name') if best_pv else 'None'}")
            # Best SMAPE
            _check_bool(f"PV best SMAPE = {EXPECTED_BEST_SMAPE_PV}",
                        best_pv and best_pv.get("metrics", {}).get("smape") == EXPECTED_BEST_SMAPE_PV,
                        f"got {best_pv.get('metrics', {}).get('smape') if best_pv else 'None'}")

            # Production reference
            prod_pv = next((r for r in pv_rows if r.get("is_production_reference")), None)
            _check_bool("PV production reference is EnsembleWeightedAverage",
                        prod_pv and prod_pv.get("model_name") == EXPECTED_PROD_MODEL,
                        f"got {prod_pv.get('model_name') if prod_pv else 'None'}")

        # ── Validate WT table ───────────────────────────────────────────────
        wt = data.get("wt_forecasting_performance", {})
        wt_rows = wt.get("rows", []) if isinstance(wt, dict) else []
        _check_bool(f"WT table has {EXPECTED_MODEL_COUNT_WT} rows",
                    len(wt_rows) == EXPECTED_MODEL_COUNT_WT,
                    f"got {len(wt_rows)}")
        if wt_rows:
            wt_errors: list[str] = []
            for i, row in enumerate(wt_rows):
                wt_errors.extend(_validate_model_row(row, i, "wt"))
            _check_bool("All WT rows valid",
                        len(wt_errors) == 0,
                        f"{len(wt_errors)} errors; first: {wt_errors[0] if wt_errors else ''}")

        # ── Validate Total table ────────────────────────────────────────────
        total = data.get("total_supply_forecasting_performance", {})
        total_rows = total.get("rows", []) if isinstance(total, dict) else []
        _check_bool(f"Total table has {EXPECTED_MODEL_COUNT_TOTAL} rows",
                    len(total_rows) == EXPECTED_MODEL_COUNT_TOTAL,
                    f"got {len(total_rows)}")
        if total_rows:
            total_errors: list[str] = []
            for i, row in enumerate(total_rows):
                total_errors.extend(_validate_model_row(row, i, "total"))
            _check_bool("All Total rows valid",
                        len(total_errors) == 0,
                        f"{len(total_errors)} errors; first: {total_errors[0] if total_errors else ''}")

        # ── Validate Ranking table ──────────────────────────────────────────
        ranking = data.get("candidate_only_ranking", {})
        ranking_rows = ranking.get("rows", []) if isinstance(ranking, dict) else []
        _check_bool(f"Ranking table has {EXPECTED_RANKING_COUNT} entries",
                    len(ranking_rows) == EXPECTED_RANKING_COUNT,
                    f"got {len(ranking_rows)}")
        if ranking_rows:
            ranking_errors: list[str] = []
            for i, row in enumerate(ranking_rows):
                mm = _assert_fields_exist(row, REQUIRED_RANKING_FIELDS, f"ranking[{i}].")
                ranking_errors.extend(mm)

                # Validate rank
                rank = row.get("rank")
                if rank is not None and not isinstance(rank, int):
                    ranking_errors.append(f"ranking[{i}].rank is not int (got {type(rank).__name__})")

                # Validate avg_smape range
                avg_smape = row.get("avg_smape")
                if avg_smape is not None and not (0.0 <= avg_smape <= 100.0):
                    ranking_errors.append(f"ranking[{i}].avg_smape={avg_smape} outside [0, 100]")

            _check_bool("All Ranking rows valid",
                        len(ranking_errors) == 0,
                        f"{len(ranking_errors)} errors; first: {ranking_errors[0] if ranking_errors else ''}")

        # Rank ordering check
        ranks = [r.get("rank") for r in ranking_rows if isinstance(r.get("rank"), int)]
        _check_bool("Ranking is sequential 1..N",
                    ranks == list(range(1, len(ranks) + 1)),
                    f"got ranks {ranks}")

    # ╔═════════════════════════════════════════════════════════════════════════╗
    # ║  SECTION 3 — Single-target with query param                           ║
    # ╚═════════════════════════════════════════════════════════════════════════╝
    print("\n" + "─" * 70)
    print("3. GET /api/reports/benchmarking-results?target=pv (Query Param)")
    print("─" * 70)

    qp_path = "/api/reports/benchmarking-results?target=pv"
    status, data, elapsed = _request("GET", qp_path)
    _check_bool(f"GET {qp_path} returns 200", status == 200, f"got {status}")
    _check_response_time(qp_path, elapsed)

    if isinstance(data, dict):
        missing_single = _assert_fields_exist(data, {"status", "version", "metadata", "target", "data"})
        _check_bool("Single-target response has all required fields",
                    len(missing_single) == 0,
                    f"missing: {missing_single}" if missing_single else "")
        _check_bool('target = "pv"', data.get("target") == "pv",
                    f"got {data.get('target')!r}")

        # Validate data contains rows
        single_data = data.get("data", {})
        if isinstance(single_data, dict):
            rows = single_data.get("rows", [])
            _check_bool("Single-target PV has rows",
                        len(rows) > 0,
                        "no rows in data")

    # ╔═════════════════════════════════════════════════════════════════════════╗
    # ║  SECTION 4 — Versioned query param                                    ║
    # ╚═════════════════════════════════════════════════════════════════════════╝
    print("\n" + "─" * 70)
    print("4. GET /api/reports/benchmarking-results?target=pv&version=v2")
    print("─" * 70)

    vq_path = "/api/reports/benchmarking-results?target=pv&version=v2"
    status, data, elapsed = _request("GET", vq_path)
    _check_bool(f"GET {vq_path} returns 200", status == 200, f"got {status}")
    _check_response_time(vq_path, elapsed)

    if isinstance(data, dict):
        _check_bool('version field present', "version" in data)
        if "version" in data:
            _check_bool("version is a string",
                        isinstance(data["version"], str),
                        f"got {type(data['version']).__name__}")

    # ╔═════════════════════════════════════════════════════════════════════════╗
    # ║  SECTION 5 — GET /api/v1/reports/benchmarking-results (versioned full)║
    # ╚═════════════════════════════════════════════════════════════════════════╝
    print("\n" + "─" * 70)
    print("5. GET /api/v1/reports/benchmarking-results (Versioned Full)")
    print("─" * 70)

    v1_path = "/api/v1/reports/benchmarking-results"
    status, data, elapsed = _request("GET", v1_path)
    _check_bool(f"GET {v1_path} returns 200", status == 200, f"got {status}")
    _check_response_time(v1_path, elapsed)

    if isinstance(data, dict):
        missing_fields = _assert_fields_exist(data, REQUIRED_RESPONSE_FIELDS)
        _check_bool("v1 full response has all required fields",
                    len(missing_fields) == 0,
                    f"missing: {missing_fields}" if missing_fields else "")

        # Quick row counts
        pv_rows = data.get("pv_forecasting_performance", {}).get("rows", []) if isinstance(data.get("pv_forecasting_performance"), dict) else []
        _check_bool(f"v1 PV has {EXPECTED_MODEL_COUNT_PV} rows (same as unversioned)",
                    len(pv_rows) == EXPECTED_MODEL_COUNT_PV,
                    f"got {len(pv_rows)}")

    # ╔═════════════════════════════════════════════════════════════════════════╗
    # ║  SECTION 6 — GET /api/v1/reports/benchmarking-results/pv (single)     ║
    # ╚═════════════════════════════════════════════════════════════════════════╝
    print("\n" + "─" * 70)
    print("6. GET /api/v1/reports/benchmarking-results/pv (Versioned Single)")
    print("─" * 70)

    v1_pv_path = "/api/v1/reports/benchmarking-results/pv"
    status, data, elapsed = _request("GET", v1_pv_path)
    _check_bool(f"GET {v1_pv_path} returns 200", status == 200, f"got {status}")
    _check_response_time(v1_pv_path, elapsed)

    if isinstance(data, dict):
        missing_single = _assert_fields_exist(data, REQUIRED_SINGLE_TARGET_FIELDS)
        _check_bool("v1 single-target has required fields",
                    len(missing_single) == 0,
                    f"missing: {missing_single}" if missing_single else "")
        _check_bool('target = "pv"', data.get("target") == "pv",
                    f"got {data.get('target')!r}")
        _check_bool('version = "v1"', data.get("version") == "v1",
                    f"got {data.get('version')!r}")

    # ╔═════════════════════════════════════════════════════════════════════════╗
    # ║  SECTION 7 — GET /api/v1/reports/benchmarking-results/ranking         ║
    # ╚═════════════════════════════════════════════════════════════════════════╝
    print("\n" + "─" * 70)
    print("7. GET /api/v1/reports/benchmarking-results/ranking (Ranking Target)")
    print("─" * 70)

    rank_path = "/api/v1/reports/benchmarking-results/ranking"
    status, data, elapsed = _request("GET", rank_path)
    _check_bool(f"GET {rank_path} returns 200", status == 200, f"got {status}")
    _check_response_time(rank_path, elapsed)

    if isinstance(data, dict):
        _check_bool('target = "ranking"', data.get("target") == "ranking",
                    f"got {data.get('target')!r}")
        ranking_data = data.get("data", {})
        if isinstance(ranking_data, dict):
            rows = ranking_data.get("rows", [])
            _check_bool("Ranking has rows",
                        len(rows) > 0, "no rows")
            if rows:
                # Check first entry has rank=1
                _check_bool("First ranking entry rank=1",
                            rows[0].get("rank") == 1,
                            f"got rank={rows[0].get('rank')}")

    # ╔═════════════════════════════════════════════════════════════════════════╗
    # ║  SECTION 8 — POST /api/reports/benchmarking/rebuild (cache invalidation)║
    # ╚═════════════════════════════════════════════════════════════════════════╝
    print("\n" + "─" * 70)
    print("8. POST /api/reports/benchmarking/rebuild (Cache Invalidation)")
    print("─" * 70)

    rebuild_path = "/api/reports/benchmarking/rebuild"
    status, data, elapsed = _request("POST", rebuild_path)
    _check_bool(f"POST {rebuild_path} returns 200", status == 200, f"got {status}")
    _check_response_time(rebuild_path, elapsed)

    if isinstance(data, dict):
        missing_rebuild = _assert_fields_exist(data, REQUIRED_REBUILD_FIELDS)
        _check_bool("Rebuild response has all required fields",
                    len(missing_rebuild) == 0,
                    f"missing: {missing_rebuild}" if missing_rebuild else "")
        _check_bool('status = "ok"', data.get("status") == "ok",
                    f"got {data.get('status')!r}")
        _check_bool("message is non-empty",
                    bool(data.get("message")),
                    "empty message")
        _check_bool("version is int",
                    isinstance(data.get("version"), int),
                    f"got {type(data.get('version')).__name__}")
        _check_bool("last_updated is non-empty string",
                    isinstance(data.get("last_updated"), str) and bool(data["last_updated"]),
                    "invalid last_updated")

    # ╔═════════════════════════════════════════════════════════════════════════╗
    # ║  SECTION 9 — Contract Registration                                    ║
    # ╚═════════════════════════════════════════════════════════════════════════╝
    print("\n" + "─" * 70)
    print("9. Contract Registration (/api/contracts/index)")
    print("─" * 70)

    contract_path = "/api/contracts/index"
    status, data, elapsed = _request("GET", contract_path)
    _check_bool(f"GET {contract_path} returns 200", status == 200, f"got {status}")
    _check_response_time(contract_path, elapsed)

    if isinstance(data, dict):
        # Check that all benchmarking contracts are registered
        # The contracts may be under "contracts" key or directly in response
        contracts_dict: dict = {}

        # Try different possible structures
        if "contracts" in data and isinstance(data["contracts"], dict):
            contracts_dict = data["contracts"]
        elif isinstance(data, dict):
            # Some contract endpoints return flat contract entries
            contracts_dict = data

        found_contracts = set(contracts_dict.keys())
        missing_contracts = REQUIRED_CONTRACT_KEYS - found_contracts
        _check_bool("All benchmarking contracts registered",
                    len(missing_contracts) == 0,
                    f"missing: {missing_contracts}" if missing_contracts else "")

    # ╔═════════════════════════════════════════════════════════════════════════╗
    # ║  SECTION 10 — Invalid Target (404)                                    ║
    # ╚═════════════════════════════════════════════════════════════════════════╝
    print("\n" + "─" * 70)
    print("10. Invalid Target (404 Expected)")
    print("─" * 70)

    invalid_path = "/api/v1/reports/benchmarking-results/invalid_target_xyz"
    status, data, elapsed = _request("GET", invalid_path)
    _check_bool(f"GET {invalid_path} returns 404", status == 404, f"got {status}")
    if isinstance(data, dict):
        _check_bool("Error response has 'detail' field",
                    "detail" in data,
                    f"keys: {list(data.keys())}")

    # Test invalid target via query param
    invalid_qp_path = "/api/reports/benchmarking-results?target=invalid_target_xyz"
    status, data, elapsed = _request("GET", invalid_qp_path)
    _check_bool(f"GET {invalid_qp_path} returns 404", status == 404, f"got {status}")

    # ╔═════════════════════════════════════════════════════════════════════════╗
    # ║  SECTION 11 — Rebuild idempotency (calling rebuild twice)             ║
    # ╚═════════════════════════════════════════════════════════════════════════╝
    print("\n" + "─" * 70)
    print("11. Rebuild Idempotency (Calling rebuild twice)")
    print("─" * 70)

    # First rebuild
    status1, data1, _ = _request("POST", "/api/reports/benchmarking/rebuild")
    # Second rebuild (version should increment)
    status2, data2, elapsed2 = _request("POST", "/api/reports/benchmarking/rebuild")
    _check_bool("Second rebuild returns 200", status2 == 200, f"got {status2}")

    if isinstance(data1, dict) and isinstance(data2, dict):
        v1 = data1.get("version")
        v2 = data2.get("version")
        _check_bool("Rebuild version increments",
                    isinstance(v1, int) and isinstance(v2, int) and v2 > v1,
                    f"v1={v1}, v2={v2}")

        # Verify timestamp updates
        ts1 = data1.get("last_updated")
        ts2 = data2.get("last_updated")
        _check_bool("Timestamps exist",
                    bool(ts1) and bool(ts2),
                    "missing timestamp")

    # ╔═════════════════════════════════════════════════════════════════════════╗
    # ║  SECTION 12 — All-target scan via v1 single-target endpoints          ║
    # ╚═════════════════════════════════════════════════════════════════════════╝
    print("\n" + "─" * 70)
    print("12. All-Target Scan (pv, wt, total, ranking)")
    print("─" * 70)

    all_ok = True
    for t in sorted(EXPECTED_VALID_TARGETS):
        p = f"/api/v1/reports/benchmarking-results/{t}"
        s, d, e = _request("GET", p)
        ok = s == 200
        _check_bool(f"  Target '{t}' returns 200", ok, f"got {s}")
        _check_response_time(p, e)
        if not ok:
            all_ok = False

        if ok and isinstance(d, dict):
            _check_bool(f"  Target '{t}' data has rows",
                        bool(d.get("data", {}).get("rows")) if isinstance(d.get("data"), dict) else False,
                        "missing rows")

    # ╔═════════════════════════════════════════════════════════════════════════╗
    # ║  SECTION 13 — Cross-endpoint consistency check                       ║
    # ╚═════════════════════════════════════════════════════════════════════════╝
    print("\n" + "─" * 70)
    print("13. Cross-Endpoint Consistency Check")
    print("─" * 70)

    # Fetch data from both unversioned and versioned endpoints
    _, full_unv, _ = _request("GET", "/api/reports/benchmarking-results")
    _, full_v1, _ = _request("GET", "/api/v1/reports/benchmarking-results")
    _, single_v1_pv, _ = _request("GET", "/api/v1/reports/benchmarking-results/pv")

    if isinstance(full_unv, dict) and isinstance(full_v1, dict):
        # Compare PV row counts
        pv_unv = full_unv.get("pv_forecasting_performance", {})
        pv_unv_rows = pv_unv.get("rows", []) if isinstance(pv_unv, dict) else []
        pv_v1 = full_v1.get("pv_forecasting_performance", {})
        pv_v1_rows = pv_v1.get("rows", []) if isinstance(pv_v1, dict) else []

        _check_bool("Unversioned and v1 PV row counts match",
                    len(pv_unv_rows) == len(pv_v1_rows),
                    f"unv={len(pv_unv_rows)} vs v1={len(pv_v1_rows)}")

        # Compare model names match
        if pv_unv_rows and pv_v1_rows:
            names_unv = [r.get("model_name") for r in pv_unv_rows]
            names_v1 = [r.get("model_name") for r in pv_v1_rows]
            _check_bool("Unversioned and v1 PV model names match",
                        names_unv == names_v1,
                        "model name mismatch")

    if isinstance(full_v1, dict) and isinstance(single_v1_pv, dict):
        # Compare single-target pv data with full response pv data
        full_pv = full_v1.get("pv_forecasting_performance", {})
        full_pv_rows = full_pv.get("rows", []) if isinstance(full_pv, dict) else []
        single_data = single_v1_pv.get("data", {})
        single_rows = single_data.get("rows", []) if isinstance(single_data, dict) else []

        _check_bool("Full v1 PV and single-target PV row counts match",
                    len(full_pv_rows) == len(single_rows),
                    f"full={len(full_pv_rows)} vs single={len(single_rows)}")

    # ╔═════════════════════════════════════════════════════════════════════════╗
    # ║  SECTION 14 — Summary                                                 ║
    # ╚═════════════════════════════════════════════════════════════════════════╝
    print("\n" + "=" * 70)
    total = PASSED + FAILED
    pct = round(PASSED / total * 100, 1) if total > 0 else 0

    print(f"  Total Tests  : {total}")
    print(f"  Passed       : {PASSED}")
    print(f"  Failed       : {FAILED}")
    print(f"  Pass Rate    : {pct}%")

    if RESPONSE_TIMES:
        max_ms = max(ms for _, ms in RESPONSE_TIMES)
        min_ms = min(ms for _, ms in RESPONSE_TIMES)
        avg_ms = round(sum(ms for _, ms in RESPONSE_TIMES) / len(RESPONSE_TIMES), 2)
        print(f"\n  Response Times:")
        print(f"    Min  : {min_ms} ms")
        print(f"    Avg  : {avg_ms} ms")
        print(f"    Max  : {max_ms} ms")

        # Show slowest endpoints
        slow = sorted(RESPONSE_TIMES, key=lambda x: -x[1])[:3]
        if slow:
            print(f"    Top 3 slowest:")
            for path, ms in slow:
                label = "⚠" if ms > 300 else " "
                print(f"    {label} {ms:>8.2f} ms  {path}")

    if ERRORS:
        print("\n  Errors:")
        for e in ERRORS:
            print(f"    {e}")

    print("=" * 70)

    verdict = "✅ ALL TESTS PASSED" if FAILED == 0 else f"❌ {FAILED} TEST(S) FAILED"
    print(f"\n  Verdict: {verdict}")
    print()

    return 0 if FAILED == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
