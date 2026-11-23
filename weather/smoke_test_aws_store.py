"""
Smoke test for the AWS Store Layer (Phase 1B — Weather Store only).

This script:
  1. Creates an in-memory SQLite database with the WeatherObservation table.
  2. Builds a valid AwsWeatherPayload → normalizes → quality-controls.
  3. Saves the observation to the store.
  4. Attempts to save a duplicate payload (same station_id + timestamp)
     and verifies no duplicate row is created.
  5. Queries the latest observation.
  6. Queries observations within a time range.
  7. Prints a summary of all results.

No production database, FastAPI endpoint, or server is touched.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from api.database import Base
from api.models import WeatherObservation
from weather.aws_normalizer import normalize_aws_payload
from weather.aws_quality_control import quality_check_weather_observation
from weather.aws_schema import AwsWeatherPayload
from weather.aws_store import (
    create_weather_observation,
    get_latest_weather_observations,
    get_weather_observations_range,
)


def _setup_in_memory_db() -> Session:
    """Create all tables on an in-memory SQLite database and return a session."""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine)
    return session_factory()


def _run_smoke() -> None:
    """Execute the smoke-test scenarios and print results."""
    print("=" * 72)
    print("AWS Weather Store — Smoke Test (Phase 1B Store Layer)")
    print("=" * 72)

    db: Session = _setup_in_memory_db()
    passed = 0
    failed = 0

    # ── 1. Create a valid payload ────────────────────────────────────
    print(f"\n{'─' * 72}")
    print("Step 1: Build valid payload → normalize → QC")
    print(f"{'─' * 72}")

    now = datetime(2026, 5, 13, 8, 0, 0, tzinfo=timezone.utc)
    payload = AwsWeatherPayload(
        station_id="AWS001",
        timestamp=now,
        temperature=28.5,
        humidity=78.0,
        pressure=1009.3,
        solar_radiation=650.0,
        wind_speed=3.2,
        wind_direction=180.0,
        rainfall=0.0,
        battery_voltage=12.5,
    )
    canonical = normalize_aws_payload(payload)
    qc_result = quality_check_weather_observation(canonical)

    # Embed QC results and raw payload
    canonical["quality_flag"] = qc_result["quality_flag"]
    canonical["quality_messages"] = qc_result["quality_messages"]
    canonical["raw_payload"] = payload.model_dump(mode="json")

    print(f"  Payload validated & normalized: station_id={payload.station_id}")
    print(f"  QC flag: {qc_result['quality_flag']}")
    print(f"  QC messages: {qc_result['quality_messages']}")

    # ── 2. Save first observation ────────────────────────────────────
    print(f"\n{'─' * 72}")
    print("Step 2: Save observation to store (first insert)")
    print(f"{'─' * 72}")

    obs1 = create_weather_observation(db, canonical)
    print(f"  Created row: id={obs1.id}, station_id={obs1.station_id}, "
          f"timestamp={obs1.timestamp}, temperature={obs1.temperature}")
    assert obs1.id is not None, "Expected a valid id after insert"
    passed += 1

    # ── 3. Save duplicate payload ────────────────────────────────────
    print(f"\n{'─' * 72}")
    print("Step 3: Save duplicate payload (same station_id + timestamp)")
    print(f"{'─' * 72}")

    # Build an identical payload — same station_id, same timestamp
    payload_dup = AwsWeatherPayload(
        station_id="AWS001",
        timestamp=now,
        temperature=30.0,  # changed value to verify update behaviour
        humidity=80.0,
        pressure=1010.0,
        solar_radiation=700.0,
        wind_speed=4.0,
        wind_direction=200.0,
        rainfall=0.5,
        battery_voltage=12.6,
    )
    canonical_dup = normalize_aws_payload(payload_dup)
    qc_dup = quality_check_weather_observation(canonical_dup)
    canonical_dup["quality_flag"] = qc_dup["quality_flag"]
    canonical_dup["quality_messages"] = qc_dup["quality_messages"]
    canonical_dup["raw_payload"] = payload_dup.model_dump(mode="json")

    obs2 = create_weather_observation(db, canonical_dup)

    # Verify: same id (updated), not a new row
    assert obs2.id == obs1.id, (
        f"Expected same id ({obs1.id}) for duplicate payload, got {obs2.id}"
    )
    print(f"  Duplicate detected — reused id={obs2.id}")
    # Verify columns were updated
    print(f"  Updated temperature: {obs2.temperature} (expected 30.0)")
    assert obs2.temperature == 30.0, f"Expected 30.0, got {obs2.temperature}"
    passed += 1

    # ── 4. Verify no duplicate rows in DB ────────────────────────────
    print(f"\n{'─' * 72}")
    print("Step 4: Verify no duplicate rows exist")
    print(f"{'─' * 72}")

    rows = (
        db.query(WeatherObservation)
        .filter(
            WeatherObservation.station_id == "AWS001",
            WeatherObservation.timestamp == now,
        )
        .all()
    )
    assert len(rows) == 1, f"Expected 1 row, found {len(rows)}"
    print(f"  Row count for (AWS001, {now}): {len(rows)} ✅")
    passed += 1

    # ── 5. Save a second observation (different timestamp) ───────────
    print(f"\n{'─' * 72}")
    print("Step 5: Save a second observation (different timestamp)")
    print(f"{'─' * 72}")

    now_plus_1h = now + timedelta(hours=1)
    payload2 = AwsWeatherPayload(
        station_id="AWS001",
        timestamp=now_plus_1h,
        temperature=29.0,
        humidity=75.0,
        pressure=1008.0,
        solar_radiation=800.0,
        wind_speed=2.5,
        wind_direction=90.0,
        rainfall=0.0,
        battery_voltage=12.4,
    )
    canonical2 = normalize_aws_payload(payload2)
    qc2 = quality_check_weather_observation(canonical2)
    canonical2["quality_flag"] = qc2["quality_flag"]
    canonical2["quality_messages"] = qc2["quality_messages"]
    canonical2["raw_payload"] = payload2.model_dump(mode="json")

    obs3 = create_weather_observation(db, canonical2)
    print(f"  Created row: id={obs3.id}, timestamp={obs3.timestamp}")
    assert obs3.id != obs1.id, "Expected a different id for different timestamp"
    passed += 1

    # ── 6. Query latest observations ─────────────────────────────────
    print(f"\n{'─' * 72}")
    print("Step 6: get_latest_weather_observations (limit=1, limit=3)")
    print(f"{'─' * 72}")

    latest = get_latest_weather_observations(db, "AWS001", limit=1)
    assert len(latest) == 1, f"Expected 1 latest row, got {len(latest)}"
    print(f"  Latest (limit=1): id={latest[0].id}, timestamp={latest[0].timestamp}")
    assert latest[0].timestamp == now_plus_1h, (
        f"Expected latest timestamp {now_plus_1h}, got {latest[0].timestamp}"
    )
    passed += 1

    latest_3 = get_latest_weather_observations(db, "AWS001", limit=3)
    assert len(latest_3) == 2, f"Expected 2 rows (only 2 exist), got {len(latest_3)}"
    print(f"  Latest (limit=3, only 2 exist): {len(latest_3)} rows")
    passed += 1

    # ── 7. Query range ───────────────────────────────────────────────
    print(f"\n{'─' * 72}")
    print("Step 7: get_weather_observations_range")
    print(f"{'─' * 72}")

    range_start = now - timedelta(hours=1)
    range_end = now + timedelta(hours=2)
    obs_range = get_weather_observations_range(db, "AWS001", range_start, range_end)
    assert len(obs_range) == 2, f"Expected 2 rows in range, got {len(obs_range)}"
    print(f"  Range [{range_start} .. {range_end}]: {len(obs_range)} rows")

    for r in obs_range:
        print(f"    id={r.id} timestamp={r.timestamp} temp={r.temperature}")
    passed += 1

    # ── 8. Query empty range ─────────────────────────────────────────
    print(f"\n{'─' * 72}")
    print("Step 8: Query range with no matching data")
    print(f"{'─' * 72}")

    empty_range = get_weather_observations_range(
        db, "AWS001", now + timedelta(days=1), now + timedelta(days=2)
    )
    assert len(empty_range) == 0, f"Expected 0 rows, got {len(empty_range)}"
    print(f"  Empty range: {len(empty_range)} rows ✅")
    passed += 1

    # ── 9. Query unknown station ─────────────────────────────────────
    print(f"\n{'─' * 72}")
    print("Step 9: Query latest for unknown station")
    print(f"{'─' * 72}")

    unknown = get_latest_weather_observations(db, "UNKNOWN", limit=1)
    assert len(unknown) == 0, f"Expected 0 rows for unknown station, got {len(unknown)}"
    print(f"  Unknown station: {len(unknown)} rows ✅")
    passed += 1

    db.close()

    # ── Summary ──────────────────────────────────────────────────────
    print(f"\n{'=' * 72}")
    print(f"Smoke test complete — passed: {passed}, failed: {failed}")
    print(f"{'=' * 72}")


if __name__ == "__main__":
    _run_smoke()