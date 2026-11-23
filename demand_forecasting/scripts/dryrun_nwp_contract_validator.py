#!/usr/bin/env python3
"""
dryrun_nwp_contract_validator.py — NWP Daily Contract Validator Dry-Run (Tahap 6D-C1)

Purpose:
    Validate the NWP (Numerical Weather Prediction) daily input contract for
    Transformer supply forecasting pipeline.

    This is a READ-ONLY dry-run:
      - Does NOT train Transformer
      - Does NOT create prediction artifacts
      - Does NOT write to supply_forecasting/artifacts/
      - Does NOT edit API / leaderboard / manifest / FE
      - Generates synthetic NWP daily data (deterministic, no leakage from actuals)

Steps:
    1. Generate synthetic NWP daily CSV sample
    2. Run contract validation against the sample
    3. Print validation summary
    4. Exit 0 on PASS, 1 on FAIL

Constraints:
    - No model training
    - No prediction artifact creation
    - No metrics/model output
    - No production artifact writes
    - No API/endpoint edits
    - No leaderboard/manifest edits
    - No FE edits
    - No git commit/push
    - No package installation

Output:
    output/tmp/nwp_contract/sample_nwp_daily_contract.csv
    output/tmp/nwp_contract/validation_report.log  (optional info)

Usage:
    python scripts/dryrun_nwp_contract_validator.py
"""

from __future__ import annotations

import csv
import logging
import sys
from datetime import datetime, timedelta, date
from pathlib import Path
from typing import Any

# =============================================================================
# Constants
# =============================================================================

SAMPLE_PATH = Path("output/tmp/nwp_contract/sample_nwp_daily_contract.csv")
REQUIRED_COLUMNS: list[str] = [
    "date",
    "ghi_daily_forecast",
    "ghi_mean_forecast",
    "ghi_max_forecast",
    "temperature_mean_forecast",
    "temperature_max_forecast",
    "temperature_min_forecast",
    "humidity_mean_forecast",
    "wind_speed_mean_forecast",
    "wind_speed_max_forecast",
    "wind_speed_min_forecast",
]

METADATA_COLUMNS: list[str] = [
    "forecast_issue_time",
    "forecast_horizon_days",
    "source",
    "station_id",
    "provider",
    "scenario_id",
    "is_synthetic",
]

ALL_COLUMNS: list[str] = REQUIRED_COLUMNS + METADATA_COLUMNS

NUMERIC_FORECAST_COLUMNS: list[str] = [
    "ghi_daily_forecast",
    "ghi_mean_forecast",
    "ghi_max_forecast",
    "temperature_mean_forecast",
    "temperature_max_forecast",
    "temperature_min_forecast",
    "humidity_mean_forecast",
    "wind_speed_mean_forecast",
    "wind_speed_max_forecast",
    "wind_speed_min_forecast",
]

NUM_SAMPLE_ROWS: int = 45
ISSUE_DATES: list[str] = ["2025-01-01", "2025-01-05", "2025-01-10", "2025-01-15", "2025-01-20"]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("nwp_contract_validator")


# =============================================================================
# 1. Generate Synthetic NWP Daily Sample
# =============================================================================

def _synthetic_forecast_value(
    base: float,
    day_offset: int,
    amplitude: float = 0.15,
) -> float:
    """Generate a deterministic synthetic forecast value.

    Uses day_offset and base to create a reproducible value without any
    connection to actual weather observations.
    """
    # Deterministic pseudo-random-ish variation using modular arithmetic
    variation = ((day_offset * 7 + 11) % 100) / 100.0  # 0.00–0.99
    scaled = base * (1.0 + (variation - 0.5) * 2.0 * amplitude)
    return round(scaled, 4)


def generate_synthetic_nwp_csv(path: Path, num_rows: int = 45) -> None:
    """Generate a synthetic NWP daily CSV file for contract validation.

    All values are deterministic — no actual weather data is used.
    """
    logger.info("Generating synthetic NWP daily CSV → %s", path)
    path.parent.mkdir(parents=True, exist_ok=True)

    # Base synthetic values (purely invented, no real weather)
    base_gbi = 4500.0       # Wh/m²
    base_temp = 30.0        # °C
    base_humidity = 75.0    # %
    base_wind = 5.0         # m/s

    # Issue time: 2025-01-01 00:00:00 UTC
    issue_dt = datetime(2025, 1, 1, 0, 0, 0)
    forecast_date_start = date(2025, 1, 1)

    rows: list[dict[str, Any]] = []

    for i in range(num_rows):
        d = forecast_date_start + timedelta(days=i)
        date_str = d.isoformat()

        # Horizon days = days since issue time
        horizon = i  # 0 = same day, 1 = D+1, etc.

        # Deterministic synthetic values
        ghi_daily = _synthetic_forecast_value(base_gbi, i, amplitude=0.20)
        ghi_mean = round(ghi_daily * 0.65, 4)
        ghi_max = round(ghi_daily * 1.35, 4)
        temp_mean = _synthetic_forecast_value(base_temp, i, amplitude=0.12)
        temp_max = round(temp_mean * 1.15, 2)
        temp_min = round(temp_mean * 0.80, 2)
        hum_mean = _synthetic_forecast_value(base_humidity, i, amplitude=0.10)
        wind_mean = _synthetic_forecast_value(base_wind, i, amplitude=0.30)
        wind_max = round(wind_mean * 1.6, 4)
        wind_min = round(wind_mean * 0.5, 4)

        row: dict[str, Any] = {
            # Required columns
            "date": date_str,
            "ghi_daily_forecast": ghi_daily,
            "ghi_mean_forecast": ghi_mean,
            "ghi_max_forecast": ghi_max,
            "temperature_mean_forecast": temp_mean,
            "temperature_max_forecast": temp_max,
            "temperature_min_forecast": temp_min,
            "humidity_mean_forecast": hum_mean,
            "wind_speed_mean_forecast": wind_mean,
            "wind_speed_max_forecast": wind_max,
            "wind_speed_min_forecast": wind_min,
            # Metadata columns
            "forecast_issue_time": issue_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "forecast_horizon_days": horizon,
            "source": "gfs_forecast",
            "station_id": "SYNTH_STN_001",
            "provider": "nwp_synthetic_forecast",
            "scenario_id": "deterministic_control",
            "is_synthetic": True,
        }
        rows.append(row)

    # Write CSV
    with open(path, mode="w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=ALL_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    logger.info("Written %d rows to %s", len(rows), path)


# =============================================================================
# 2. Validation Functions
# =============================================================================

def _check_leakage(source: str | None, provider: str | None) -> str:
    """Check if source/provider contains actual/observed keywords.

    Returns "PASS" or "WARN: <reason>".
    """
    leakage_keywords = ["actual", "observed", "observation"]
    for val in [source, provider]:
        if val is None:
            continue
        val_lower = val.lower()
        for kw in leakage_keywords:
            if kw in val_lower:
                return f"WARN: '{val}' contains leakage keyword '{kw}'"
    return "PASS"


def validate_nwp_daily_contract(path: Path) -> dict[str, Any]:
    """Validate an NWP daily CSV against the contract specification.

    Returns a dict with all validation results.
    """
    logger.info("=" * 70)
    logger.info("NWP Daily Contract Validator")
    logger.info("=" * 70)
    logger.info("Path: %s", path)

    result: dict[str, Any] = {
        "file_exists": False,
        "all_required_columns_present": False,
        "all_metadata_columns_present": False,
        "date_parseable": False,
        "forecast_issue_time_parseable": False,
        "duplicate_dates": 0,
        "missing_required_values": 0,
        "non_finite_numeric_values": 0,
        "horizon_min": None,
        "horizon_max": None,
        "issue_time_valid": False,
        "leakage_guard_status": "PASS",
        "rows": 0,
        "date_min": None,
        "date_max": None,
        "missing_metadata_values": 0,
        "errors": [],
        "warnings": [],
    }

    # ── 2a. File exists ─────────────────────────────────────────────────────
    if not path.is_file():
        result["errors"].append(f"File not found: {path}")
        logger.error("FAIL: File not found")
        return result

    result["file_exists"] = True
    logger.info("[CHECK] file_exists ........................... PASS")

    # ── 2b. Read CSV ────────────────────────────────────────────────────────
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        actual_columns: list[str] = reader.fieldnames or []
        rows: list[dict[str, str]] = list(reader)

    result["rows"] = len(rows)
    logger.info("Rows read: %d", len(rows))

    # ── 2c. Required columns check ──────────────────────────────────────────
    missing_required = [c for c in REQUIRED_COLUMNS if c not in actual_columns]
    result["all_required_columns_present"] = len(missing_required) == 0
    if missing_required:
        msg = f"Missing required columns: {missing_required}"
        result["errors"].append(msg)
        logger.error("FAIL: %s", msg)
    else:
        logger.info("[CHECK] all_required_columns_present ......... PASS")

    # ── 2d. Metadata columns check ──────────────────────────────────────────
    missing_meta = [c for c in METADATA_COLUMNS if c not in actual_columns]
    result["all_metadata_columns_present"] = len(missing_meta) == 0
    if missing_meta:
        msg = f"Missing metadata columns: {missing_meta}"
        result["errors"].append(msg)
        logger.error("FAIL: %s", msg)
    else:
        logger.info("[CHECK] all_metadata_columns_present ......... PASS")

    # Found columns summary
    found_required = [c for c in REQUIRED_COLUMNS if c in actual_columns]
    found_meta = [c for c in METADATA_COLUMNS if c in actual_columns]
    logger.info("  Required columns found: %d / %d", len(found_required), len(REQUIRED_COLUMNS))
    logger.info("  Metadata columns found: %d / %d", len(found_meta), len(METADATA_COLUMNS))

    # ── 2e. Parse dates ─────────────────────────────────────────────────────
    dates_parsed: list[date] = []
    date_parse_errors = 0
    for i, row in enumerate(rows):
        raw = (row.get("date") or "").strip()
        if not raw:
            date_parse_errors += 1
            continue
        try:
            dt = datetime.strptime(raw, "%Y-%m-%d")
            dates_parsed.append(dt.date())
        except ValueError:
            try:
                dt = datetime.fromisoformat(raw)
                dates_parsed.append(dt.date())
            except (ValueError, TypeError):
                date_parse_errors += 1

    result["date_parseable"] = date_parse_errors == 0
    if date_parse_errors > 0:
        msg = f"{date_parse_errors} row(s) have unparseable 'date'"
        result["errors"].append(msg)
        logger.error("FAIL: %s", msg)
    else:
        logger.info("[CHECK] date_parseable ....................... PASS")

    # ── 2f. Parse forecast_issue_time ───────────────────────────────────────
    issue_time_errors = 0
    for i, row in enumerate(rows):
        raw = (row.get("forecast_issue_time") or "").strip()
        if not raw:
            issue_time_errors += 1
            continue
        try:
            # Try ISO format first
            datetime.fromisoformat(raw)
        except (ValueError, TypeError):
            try:
                datetime.strptime(raw, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                issue_time_errors += 1

    result["forecast_issue_time_parseable"] = issue_time_errors == 0
    if issue_time_errors > 0:
        msg = f"{issue_time_errors} row(s) have unparseable 'forecast_issue_time'"
        result["errors"].append(msg)
        logger.error("FAIL: %s", msg)
    else:
        logger.info("[CHECK] forecast_issue_time_parseable ....... PASS")

    # ── 2g. Duplicate dates ─────────────────────────────────────────────────
    date_strs = [(row.get("date") or "").strip() for row in rows]
    seen: set[str] = set()
    duplicates: set[str] = set()
    for ds in date_strs:
        if ds in seen:
            duplicates.add(ds)
        seen.add(ds)
    result["duplicate_dates"] = len(duplicates)
    if duplicates:
        msg = f"Duplicate dates found: {sorted(duplicates)}"
        result["warnings"].append(msg)
        logger.warning("WARN: %s", msg)
    else:
        logger.info("[CHECK] duplicate_dates ...................... PASS (0)")

    # ── 2h. Missing values in required columns ──────────────────────────────
    missing_required_values = 0
    for row in rows:
        for col in REQUIRED_COLUMNS:
            raw = row.get(col)
            if raw is None or str(raw).strip() == "":
                missing_required_values += 1
    result["missing_required_values"] = missing_required_values
    if missing_required_values > 0:
        msg = f"{missing_required_values} missing required value(s)"
        result["errors"].append(msg)
        logger.error("FAIL: %s", msg)
    else:
        logger.info("[CHECK] missing_required_values ............. PASS (0)")

    # ── 2i. Missing values in metadata columns ──────────────────────────────
    missing_meta_values = 0
    for row in rows:
        for col in METADATA_COLUMNS:
            raw = row.get(col)
            if raw is None or str(raw).strip() == "":
                missing_meta_values += 1
    result["missing_metadata_values"] = missing_meta_values
    if missing_meta_values > 0:
        msg = f"{missing_meta_values} missing metadata value(s)"
        result["warnings"].append(msg)
        logger.warning("WARN: %s", msg)
    else:
        logger.info("[CHECK] missing_metadata_values ............. PASS (0)")

    # ── 2j. Numeric forecast columns finite ─────────────────────────────────
    non_finite = 0
    for i, row in enumerate(rows):
        for col in NUMERIC_FORECAST_COLUMNS:
            raw = (row.get(col) or "").strip()
            if raw == "":
                # Already counted as missing required value
                continue
            try:
                val = float(raw)
                import math
                if math.isnan(val) or math.isinf(val):
                    non_finite += 1
            except (ValueError, TypeError):
                non_finite += 1
    result["non_finite_numeric_values"] = non_finite
    if non_finite > 0:
        msg = f"{non_finite} non-finite numeric forecast value(s)"
        result["errors"].append(msg)
        logger.error("FAIL: %s", msg)
    else:
        logger.info("[CHECK] non_finite_numeric_values ........... PASS (0)")

    # ── 2k. forecast_horizon_days >= 0 ──────────────────────────────────────
    horizons: list[int] = []
    horizon_errors = 0
    for row in rows:
        raw = (row.get("forecast_horizon_days") or "").strip()
        if raw == "":
            horizon_errors += 1
            continue
        try:
            h = int(float(raw))
            horizons.append(h)
            if h < 0:
                horizon_errors += 1
        except (ValueError, TypeError):
            horizon_errors += 1

    result["horizon_min"] = min(horizons) if horizons else None
    result["horizon_max"] = max(horizons) if horizons else None
    if horizon_errors > 0:
        msg = f"{horizon_errors} row(s) with invalid forecast_horizon_days (must be >= 0)"
        result["errors"].append(msg)
        logger.error("FAIL: %s", msg)
    else:
        logger.info(
            "[CHECK] forecast_horizon_days >= 0 ............ PASS (min=%s, max=%s)",
            result["horizon_min"],
            result["horizon_max"],
        )

    # ── 2l. forecast_issue_time <= date ─────────────────────────────────────
    issue_time_valid = True
    issue_time_violations = 0
    for row in rows:
        raw_date = (row.get("date") or "").strip()
        raw_issue = (row.get("forecast_issue_time") or "").strip()
        if not raw_date or not raw_issue:
            issue_time_violations += 1
            continue
        try:
            d = datetime.fromisoformat(raw_date)
            i = datetime.fromisoformat(raw_issue)
            if i > d:
                issue_time_valid = False
                issue_time_violations += 1
            # Also check issue_time <= date for date-only
        except (ValueError, TypeError):
            try:
                d = datetime.strptime(raw_date, "%Y-%m-%d")
                i = datetime.strptime(raw_issue, "%Y-%m-%d %H:%M:%S")
                if i > d:
                    issue_time_valid = False
                    issue_time_violations += 1
            except ValueError:
                issue_time_violations += 1

    result["issue_time_valid"] = issue_time_valid
    if issue_time_violations > 0:
        msg = f"{issue_time_violations} row(s) where forecast_issue_time > date"
        result["errors"].append(msg)
        logger.error("FAIL: %s", msg)
    else:
        logger.info("[CHECK] issue_time <= date ................... PASS")

    # ── 2m. is_synthetic boolean-like ───────────────────────────────────────
    synthetic_errors = 0
    for i, row in enumerate(rows):
        raw = (row.get("is_synthetic") or "").strip().lower()
        if raw not in {"true", "false", "1", "0", "yes", "no"}:
            synthetic_errors += 1
    if synthetic_errors > 0:
        msg = f"{synthetic_errors} row(s) with non-boolean is_synthetic"
        result["warnings"].append(msg)
        logger.warning("WARN: %s", msg)
    else:
        logger.info("[CHECK] is_synthetic boolean-like ........... PASS")

    # ── 2n. Metadata not empty (source, provider, scenario_id, station_id) ─
    meta_empty_errors = 0
    for col in ["source", "provider", "scenario_id", "station_id"]:
        for i, row in enumerate(rows):
            raw = (row.get(col) or "").strip()
            if raw == "":
                meta_empty_errors += 1
    if meta_empty_errors > 0:
        msg = f"{meta_empty_errors} empty metadata field(s) (source/provider/scenario_id/station_id)"
        result["errors"].append(msg)
        logger.error("FAIL: %s", msg)
    else:
        logger.info("[CHECK] metadata not empty ................... PASS")

    # ── 2o. Leakage guard ───────────────────────────────────────────────────
    # Check first row for source and provider
    source_val = rows[0].get("source", "").strip() if rows else ""
    provider_val = rows[0].get("provider", "").strip() if rows else ""
    leakage_status = _check_leakage(source_val, provider_val)
    result["leakage_guard_status"] = leakage_status
    if leakage_status == "PASS":
        logger.info("[CHECK] leakage_guard ........................ PASS")
    else:
        result["warnings"].append(leakage_status)
        logger.warning("WARN: %s", leakage_status)

    # ── 2p. Date range ──────────────────────────────────────────────────────
    if dates_parsed:
        result["date_min"] = min(dates_parsed).isoformat()
        result["date_max"] = max(dates_parsed).isoformat()
        logger.info("  date_min: %s", result["date_min"])
        logger.info("  date_max: %s", result["date_max"])
    elif rows:
        result["date_min"] = rows[0].get("date")
        result["date_max"] = rows[-1].get("date")

    return result


# =============================================================================
# 3. Summary & Verdict
# =============================================================================

def print_summary(result: dict[str, Any]) -> str:
    """Print formatted validation summary and return verdict."""
    print()
    print("=" * 70)
    print("  NWP DAILY CONTRACT VALIDATOR — SUMMARY")
    print("=" * 70)
    print(f"  File               : {SAMPLE_PATH}")
    print(f"  Status             : {'PASS' if not result['errors'] else 'FAIL'}")
    print()
    print("  ── Metrics ──")
    print(f"  Rows               : {result['rows']}")
    print(f"  date_min           : {result['date_min']}")
    print(f"  date_max           : {result['date_max']}")
    print(f"  Duplicate dates    : {result['duplicate_dates']}")
    print(f"  Missing required   : {result['missing_required_values']}")
    print(f"  Non-finite numeric : {result['non_finite_numeric_values']}")
    print(f"  Horizon min        : {result['horizon_min']}")
    print(f"  Horizon max        : {result['horizon_max']}")
    print(f"  Missing metadata   : {result['missing_metadata_values']}")
    print()
    print("  ── Checks ──")
    print(f"  file_exists                    : {result['file_exists']}")
    print(f"  all_required_columns_present   : {result['all_required_columns_present']}")
    print(f"  all_metadata_columns_present   : {result['all_metadata_columns_present']}")
    print(f"  date_parseable                 : {result['date_parseable']}")
    print(f"  forecast_issue_time_parseable  : {result['forecast_issue_time_parseable']}")
    print(f"  issue_time_valid               : {result['issue_time_valid']}")
    print(f"  leakage_guard_status           : {result['leakage_guard_status']}")
    print()
    print("  ── Verdict ──")

    if result["errors"]:
        print("  ❌ FAIL")
        print()
        print("  Errors:")
        for err in result["errors"]:
            print(f"    • {err}")
        if result["warnings"]:
            print()
            print("  Warnings:")
            for w in result["warnings"]:
                print(f"    • {w}")
        verdict = "FAIL"
    else:
        print("  ✅ PASS")
        if result["warnings"]:
            print()
            print("  Warnings:")
            for w in result["warnings"]:
                print(f"    • {w}")
        verdict = "PASS"

    print("=" * 70)
    return verdict


# =============================================================================
# 4. Main
# =============================================================================

def main() -> int:
    """Main entry point. Returns 0 on PASS, 1 on FAIL."""
    logger.info("=" * 70)
    logger.info("  Tahap 6D-C1: NWP Contract Validator Dry-Run")
    logger.info("=" * 70)

    # ── Step 1: Generate synthetic NWP daily CSV ────────────────────────────
    generate_synthetic_nwp_csv(SAMPLE_PATH, num_rows=NUM_SAMPLE_ROWS)

    # ── Step 2: Validate ────────────────────────────────────────────────────
    result = validate_nwp_daily_contract(SAMPLE_PATH)

    # ── Step 3: Print summary ───────────────────────────────────────────────
    verdict = print_summary(result)

    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
