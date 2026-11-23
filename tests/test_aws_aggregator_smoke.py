"""
Smoke Test — AWS Daily Aggregator

Tests the ``aggregate_aws_to_daily`` function and the
``GET /api/v1/weather/aws/daily`` endpoint using FastAPI TestClient
with an isolated SQLite database.

Test scenarios (task requirement):
  a. Valid day aggregation (24 hourly obs → complete_day)
  b. Bad humidity excluded when include_bad=False
  c. Deduplication is safe
  d. Partial day (2 obs, 8h apart) → day_status = "partial_day"
  e. GHI daily computed from delta time (left-hand Riemann sum)
  f. Delta 2h with max_delta_hours=1.0 produces correct value
  g. Unsorted observations produce correct result after sorting
  h. First observation of the day: single obs returns None
  i. sampling_density_ratio and day_coverage_ratio with explicit interval
  j. include_bad=False excludes bad data from ghi_daily

New tests (hardening):
  k. Full day hourly 00:00–23:00 → day_coverage_ratio=1.0 → complete_day
  l. Half day hourly 00:00–11:00 → day_coverage_ratio=0.5 → partial_day
  m. Sparse full-day data → partial_day (low sampling_density)
  n. Single observation → partial_day and ghi_daily=None
  o. Unsorted data still correct
  p. Bad quality not counted when include_bad=False
  q. expected_interval_minutes affects day_coverage_ratio correctly
"""

from __future__ import annotations

import json
import os
import sys
from datetime import timedelta, timezone

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from datetime import datetime

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from api.app_factory import create_app
from api.database import Base, get_db

# -------------------------------------------------------------------
# Isolated test database
# -------------------------------------------------------------------

TEST_DB_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", ".run", "test_aws_aggregator_smoke.db")
)
TEST_DB_URL = f"sqlite:///{TEST_DB_PATH}"

test_engine = create_engine(
    TEST_DB_URL,
    connect_args={"check_same_thread": False, "timeout": 10},
)
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestSessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


Base.metadata.create_all(bind=test_engine)

app = create_app()
app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)

# -------------------------------------------------------------------
# Helpers
# -------------------------------------------------------------------

STATION_ID = "AWS_AGG_01"
BASE_DATE = "2026-05-13"


def _clean_db() -> None:
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)


def _iso_ts(hour: int, minute: int = 0) -> str:
    """Return ISO timestamp on BASE_DATE in WIB (+07:00)."""
    return f"{BASE_DATE}T{hour:02d}:{minute:02d}:00+07:00"


def _ingest(
    ts: str,
    temp: float = 28.0,
    humidity: float = 75.0,
    radiation: float = 500.0,
    wind: float = 3.0,
    wdir: float = 180.0,
    rain: float = 0.0,
    pressure: float = 1009.0,
    volt: float = 12.5,
) -> dict:
    """POST one observation and return JSON."""
    payload = {
        "station_id": STATION_ID,
        "timestamp": ts,
        "temperature": temp,
        "humidity": humidity,
        "pressure": pressure,
        "solar_radiation": radiation,
        "wind_speed": wind,
        "wind_direction": wdir,
        "rainfall": rain,
        "battery_voltage": volt,
    }
    r = client.post("/api/v1/weather/aws/ingest", json=payload)
    assert r.status_code == 200, f"Ingest failed for ts={ts}: {r.text}"
    return r.json()


def _daily(
    station: str = STATION_ID,
    date: str = BASE_DATE,
    include_bad: bool = False,
    expected_interval_minutes: int | None = None,
) -> dict:
    """GET daily aggregation."""
    params = {"date": date, "station_id": station}
    if include_bad:
        params["include_bad"] = "true"
    if expected_interval_minutes is not None:
        params["expected_interval_minutes"] = str(expected_interval_minutes)
    r = client.get("/api/v1/weather/aws/daily", params=params)
    assert r.status_code == 200, f"Daily endpoint failed: {r.text}"
    return r.json()


def _assert_presence(data: dict) -> None:
    """Verify that all required response fields are present."""
    required = [
        "records_total",
        "records_good",
        "records_bad",
        "records_valid_used",
        "sampling_density_ratio",
        "day_coverage_ratio",
        "day_status",
        "ghi_daily",
        "first_timestamp",
        "last_timestamp",
    ]
    for field in required:
        if field == "ghi_daily":
            assert field in data.get("daily", {}), f"Missing daily.{field}"
        else:
            assert field in data, f"Missing top-level field: {field}"
    # Backward-compat aliases
    assert "coverage_ratio" in data, "Missing backward-compat field: coverage_ratio"
    assert "aggregation_status" in data, "Missing backward-compat field: aggregation_status"


# -------------------------------------------------------------------
# Test a: Aggregation of one day of valid data
# -------------------------------------------------------------------


def test_a_valid_day_aggregation() -> None:
    """
    Insert 24 hourly observations spanning a full 24-hour day.
    With default expected_interval_minutes=60:
        day_coverage_ratio = 24 / 24 = 1.0
        sampling_density_ratio: time_span=23h=1380min, expected=1380/60=23,
                                density=24/23≈1.0
    -> day_status = "complete_day".
    """
    print("\n" + "=" * 60)
    print("  a. Valid day aggregation (24 hourly obs)")
    print("=" * 60)

    _clean_db()

    for hour in range(24):
        _ingest(
            ts=_iso_ts(hour=hour),
            temp=28.0 + (hour % 5) * 0.5,
            humidity=70.0 + (hour % 3) * 2.0,
            radiation=700.0 if 6 <= hour < 18 else 0.0,
        )

    print("  Ingested 24 hourly observations (full day)")

    data = _daily()
    print(f"  Response: {json.dumps(data, indent=2)}")
    _assert_presence(data)

    assert data["status"] == "success"
    assert data["date"] == BASE_DATE
    assert data["station_id"] == STATION_ID
    assert data["records_total"] == 24
    assert data["records_good"] == 24
    assert data["records_bad"] == 0
    assert data["records_valid_used"] == 24

    # day_coverage_ratio: 24 obs / 24 expected = 1.0
    assert data["day_coverage_ratio"] >= 0.99, (
        f"Expected day_coverage_ratio ~1.0, got {data['day_coverage_ratio']}"
    )
    # sampling_density_ratio: 24 obs / (1380/60=23) ≈ 1.0
    assert data["sampling_density_ratio"] >= 0.99, (
        f"Expected sampling_density_ratio ~1.0, got {data['sampling_density_ratio']}"
    )
    # coverage_ratio is backward-compat alias
    assert data["coverage_ratio"] == data["day_coverage_ratio"]
    assert data["aggregation_status"] == data["day_status"]
    assert data["day_status"] == "complete_day"
    assert data["first_timestamp"] is not None
    assert data["last_timestamp"] is not None

    d = data["daily"]
    assert d["temperature_mean"] is not None
    assert d["ghi_daily"] is not None and d["ghi_daily"] > 0
    assert d["ghi_mean"] is not None and d["ghi_mean"] >= 0

    print("  [PASS] Valid day -> complete_day with metrics")


# -------------------------------------------------------------------
# Test b: Bad humidity excluded when include_bad=False
# -------------------------------------------------------------------


def test_b_bad_humidity_excluded() -> None:
    """
    10 good + 1 bad (humidity > 100). With include_bad=False, the bad
    observation is excluded from daily statistics.
    """
    print("\n" + "=" * 60)
    print("  b. Bad humidity excluded when include_bad=False")
    print("=" * 60)

    _clean_db()

    # 10 good hourly obs (06:00 - 15:00)
    for i in range(10):
        _ingest(
            ts=_iso_ts(hour=6 + i),
            temp=29.0,
            humidity=70.0 + float(i),
            radiation=600.0,
        )

    # 1 bad obs (humidity > 100)
    _ingest(
        ts=_iso_ts(hour=16),
        temp=30.0,
        humidity=150.0,
        radiation=700.0,
    )
    print("  Ingested 10 good + 1 bad (humidity=150%)")

    # Default include_bad=False
    data = _daily()
    print(f"  include_bad=False: {json.dumps(data, indent=2)}")
    _assert_presence(data)

    assert data["records_total"] == 11
    assert data["records_good"] == 10
    assert data["records_bad"] == 1
    # Only good rows used for stats
    assert data["records_valid_used"] == 10

    # Humidity mean from 10 good obs: (70+71+...+79)/10 = 74.5
    expected = sum(70.0 + i for i in range(10)) / 10.0
    got = data["daily"]["humidity_mean"]
    assert abs(got - expected) < 1e-4, f"Expected humidity_mean={expected:.4f}, got {got}"

    # include_bad=True should include humidity=150
    data2 = _daily(include_bad=True)
    print(f"  include_bad=True: humidity_mean={data2['daily']['humidity_mean']}")
    _assert_presence(data2)
    # All 11 rows used for stats
    assert data2["records_valid_used"] == 11

    all_h = [70.0 + i for i in range(10)] + [150.0]
    expected2 = sum(all_h) / len(all_h)
    got2 = data2["daily"]["humidity_mean"]
    assert abs(got2 - expected2) < 1e-4, f"Expected humidity_mean={expected2:.4f}, got {got2}"

    print("  [PASS] Bad humidity excluded by default, included when include_bad=True")


# -------------------------------------------------------------------
# Test c: Deduplication safety
# -------------------------------------------------------------------


def test_c_dedup_safe() -> None:
    """
    Insert same (station_id, timestamp) twice -> upsert returns same id.
    Daily aggregation must not double-count.
    """
    print("\n" + "=" * 60)
    print("  c. Deduplication safety")
    print("=" * 60)

    _clean_db()

    ts = _iso_ts(8, 0)
    payload = {
        "station_id": STATION_ID,
        "timestamp": ts,
        "temperature": 28.0,
        "humidity": 75.0,
        "pressure": 1009.0,
        "solar_radiation": 600.0,
        "wind_speed": 3.0,
        "wind_direction": 180.0,
        "rainfall": 0.0,
        "battery_voltage": 12.5,
    }
    r1 = client.post("/api/v1/weather/aws/ingest", json=payload)
    r2 = client.post("/api/v1/weather/aws/ingest", json=payload)
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"], "Upsert should return same id"
    print("  Duplicate insert returned same id (upsert)")

    # Second unique timestamp
    payload2 = dict(payload, timestamp=_iso_ts(9, 0), temperature=29.0)
    client.post("/api/v1/weather/aws/ingest", json=payload2)

    data = _daily()
    print(f"  records_total after dedup: {data['records_total']}")
    _assert_presence(data)

    assert data["records_total"] == 2, f"Expected 2, got {data['records_total']}"
    assert data["records_valid_used"] == 2
    print("  [PASS] Deduplication safe")


# -------------------------------------------------------------------
# Test d: Partial day -> day_status = "partial_day"
# -------------------------------------------------------------------


def test_d_partial_day() -> None:
    """
    Only 2 observations at 08:00 and 16:00 (8-hour span).
    day_coverage_ratio = 2 / 24 ≈ 0.083 → partial_day.
    sampling_density_ratio = 2 / (480/60=8) = 0.25 → also low.
    """
    print("\n" + "=" * 60)
    print("  d. Partial day -> partial_day status")
    print("=" * 60)

    _clean_db()

    # 2 observations far apart — very sparse
    _ingest(ts=_iso_ts(8, 0), temp=28.0, radiation=600.0)
    _ingest(ts=_iso_ts(16, 0), temp=29.0, radiation=400.0)
    print("  Inserted 2 observations (08:00 and 16:00) — 8h apart")

    data = _daily()
    print(f"  Response: {json.dumps(data, indent=2)}")
    _assert_presence(data)

    assert data["day_status"] == "partial_day", (
        f"Expected partial_day, got {data['day_status']}"
    )
    assert data["aggregation_status"] == "partial_day"
    assert data["day_coverage_ratio"] < 0.8
    assert data["coverage_ratio"] == data["day_coverage_ratio"]
    assert data["daily"]["temperature_mean"] is not None
    print("  [PASS] Partial day returns partial_day status")


# -------------------------------------------------------------------
# Test e: GHI daily computed from delta time (left-hand Riemann sum)
# -------------------------------------------------------------------


def test_e_ghi_daily_delta_time() -> None:
    """
    3 obs at 08:00 (600 W/m²), 09:00 (800 W/m²), 11:00 (200 W/m²).
    Integration method: left-hand Riemann sum.

    Contributions:
      - 08:00→09:00:  600 × 1h / 1000 = 0.6
      - 09:00→11:00:  800 × 1h / 1000 = 0.8  (delta 2h clamped to 1h)
    No tail contribution for 11:00 (last obs).

    Expected GHI daily = 0.6 + 0.8 = 1.4 kWh/m²
    """
    print("\n" + "=" * 60)
    print("  e. GHI daily computed from delta time (left-hand Riemann sum)")
    print("=" * 60)

    _clean_db()

    _ingest(ts=_iso_ts(8, 0), temp=28.0, radiation=600.0)
    _ingest(ts=_iso_ts(9, 0), temp=29.0, radiation=800.0)
    _ingest(ts=_iso_ts(11, 0), temp=30.0, radiation=200.0)
    print("  Inserted 3 obs with GHI: 600, 800, 200 W/m² at 08:00, 09:00, 11:00")

    data = _daily()
    print(f"  Response: {json.dumps(data, indent=2)}")
    _assert_presence(data)

    # Expected: 0.6 + 0.8 = 1.4 kWh/m² (pure left-hand sum, no tail)
    ghi_expected = 1.4
    ghi_actual = data["daily"]["ghi_daily"]
    assert ghi_actual is not None
    assert abs(ghi_actual - ghi_expected) < 0.01, (
        f"Expected ghi_daily ~ {ghi_expected}, got {ghi_actual}"
    )
    print(f"  Expected: {ghi_expected} kWh/m²")
    print(f"  Actual:   {ghi_actual} kWh/m²")
    print("  [PASS] GHI daily correctly computed from delta time")


# -------------------------------------------------------------------
# Test f: Delta 2 hours with max_delta_hours=1.0
# -------------------------------------------------------------------


def test_f_delta_2h_clamped() -> None:
    """
    2 obs at 08:00 (500 W/m²) and 10:00 (300 W/m²) → delta = 2h.
    max_delta_hours = 1.0 (default), so delta is clamped to 1h.

    Left-hand sum: 500 × 1.0 / 1000 = 0.5 kWh/m².
    The second observation contributes nothing (no following interval).
    """
    print("\n" + "=" * 60)
    print("  f. Delta 2h clamped to max_delta_hours=1.0")
    print("=" * 60)

    _clean_db()

    _ingest(ts=_iso_ts(8, 0), radiation=500.0)
    _ingest(ts=_iso_ts(10, 0), radiation=300.0)
    print("  Inserted 2 obs: 08:00 (500 W/m²), 10:00 (300 W/m²) — 2h apart")

    data = _daily()
    print(f"  Response: {json.dumps(data, indent=2)}")
    _assert_presence(data)

    # Left-hand Riemann: first obs contributes for 1h (clamped)
    ghi_expected = 500.0 * 1.0 / 1000.0  # = 0.5
    ghi_actual = data["daily"]["ghi_daily"]
    assert ghi_actual is not None
    assert abs(ghi_actual - ghi_expected) < 0.001, (
        f"Expected ghi_daily ~ {ghi_expected}, got {ghi_actual}"
    )
    print(f"  Expected: {ghi_expected} kWh/m²")
    print(f"  Actual:   {ghi_actual} kWh/m²")
    print("  [PASS] Delta correctly clamped")


# -------------------------------------------------------------------
# Test g: Unsorted observations produce correct result after sorting
# -------------------------------------------------------------------


def test_g_unsorted_observations() -> None:
    """
    Insert 3 obs out of chronological order: 10:00, 08:00, 09:00.
    After internal sorting, the left-hand sum should be identical to
    sorted input.
    """
    print("\n" + "=" * 60)
    print("  g. Unsorted observations produce correct result")
    print("=" * 60)

    _clean_db()

    # Insert in non-chronological order
    _ingest(ts=_iso_ts(10, 0), radiation=400.0)
    _ingest(ts=_iso_ts(8, 0), radiation=600.0)
    _ingest(ts=_iso_ts(9, 0), radiation=800.0)
    print("  Inserted 3 obs out of order: 10:00, 08:00, 09:00")

    data = _daily()
    print(f"  Response: {json.dumps(data, indent=2)}")
    _assert_presence(data)

    # After sorting: 08:00(600), 09:00(800), 10:00(400)
    # Contributions: 600×1/1000 + 800×1/1000 = 0.6 + 0.8 = 1.4
    ghi_expected = 1.4
    ghi_actual = data["daily"]["ghi_daily"]
    assert ghi_actual is not None
    assert abs(ghi_actual - ghi_expected) < 0.001, (
        f"Expected ghi_daily ~ {ghi_expected}, got {ghi_actual}"
    )
    print(f"  Expected: {ghi_expected} kWh/m²")
    print(f"  Actual:   {ghi_actual} kWh/m²")
    print("  [PASS] Unsorted observations handled correctly")


# -------------------------------------------------------------------
# Test h: First observation of the day — single obs returns None
# -------------------------------------------------------------------


def test_h_single_observation() -> None:
    """
    A single observation in the day has no interval to integrate.
    ghi_daily should be None (need at least 2 observations).
    day_status should be partial_day.
    """
    print("\n" + "=" * 60)
    print("  h. Single observation → ghi_daily = None")
    print("=" * 60)

    _clean_db()

    _ingest(ts=_iso_ts(8, 0), radiation=600.0)
    print("  Inserted 1 observation at 08:00")

    data = _daily()
    print(f"  Response: {json.dumps(data, indent=2)}")
    _assert_presence(data)

    assert data["records_total"] == 1
    assert data["records_valid_used"] == 1
    assert data["day_status"] == "partial_day", (
        f"Expected partial_day for single obs, got {data['day_status']}"
    )
    assert data["daily"]["ghi_daily"] is None, (
        f"Expected ghi_daily=None for single obs, got {data['daily']['ghi_daily']}"
    )
    print("  [PASS] Single observation returns ghi_daily=None and partial_day")


# -------------------------------------------------------------------
# Test i: coverage ratios with explicit expected_interval_minutes
# -------------------------------------------------------------------


def test_i_coverage_ratio_explicit_interval() -> None:
    """
    Insert 5 observations at 30-min intervals (08:00-10:00).
    Fix: range(0, 150, 30) yields 5 values (0,30,60,90,120), not 6.
    time_span = 120 min (08:00 to 10:00).

    With expected_interval_minutes=30:
      day_coverage_ratio = 5 / (1440/30=48) ≈ 0.1042 → partial_day
      sampling_density_ratio: time_span=120min, expected=120/30=4,
                              density=5/4=1.25→1.0

    With expected_interval_minutes=15:
      day_coverage_ratio = 5 / (1440/15=96) ≈ 0.0521
      sampling_density_ratio: time_span=120min, expected=120/15=8,
                              density=5/8=0.625
    """
    print("\n" + "=" * 60)
    print("  i. Coverage ratios with explicit expected_interval_minutes")
    print("=" * 60)

    _clean_db()

    # 5 observations at 30-min intervals: 08:00, 08:30, 09:00, 09:30, 10:00
    for minutes_offset in range(0, 150, 30):
        h = 8 + minutes_offset // 60
        m = minutes_offset % 60
        _ingest(ts=_iso_ts(hour=h, minute=m), radiation=500.0)
    print("  Inserted 5 obs at 30-min intervals (08:00-10:00)")

    # With 30-min interval
    data_30 = _daily(expected_interval_minutes=30)
    print(f"  expected_interval_minutes=30: day_coverage={data_30['day_coverage_ratio']}, "
          f"density={data_30['sampling_density_ratio']}, "
          f"status={data_30['day_status']}")
    _assert_presence(data_30)

    # day_coverage = 5/48 ≈ 0.1042 (partial day — only 5 out of 48 expected obs)
    expected_30_cov = 5.0 / (1440.0 / 30.0)  # = 5/48 ≈ 0.1042
    assert abs(data_30["day_coverage_ratio"] - expected_30_cov) < 0.01, (
        f"Expected day_coverage ~{expected_30_cov:.4f}, got {data_30['day_coverage_ratio']}"
    )
    # sampling_density = 5/4 = 1.25 → clamped to 1.0 (dense within span)
    assert data_30["sampling_density_ratio"] >= 0.99
    assert data_30["day_status"] == "partial_day"  # low day coverage

    # With 15-min interval
    data_15 = _daily(expected_interval_minutes=15)
    print(f"  expected_interval_minutes=15: day_coverage={data_15['day_coverage_ratio']}, "
          f"density={data_15['sampling_density_ratio']}, "
          f"status={data_15['day_status']}")
    _assert_presence(data_15)

    # day_coverage = 5/96 ≈ 0.0521
    expected_15_cov = 5.0 / (1440.0 / 15.0)  # = 5/96 ≈ 0.0521
    assert abs(data_15["day_coverage_ratio"] - expected_15_cov) < 0.01, (
        f"Expected day_coverage ~{expected_15_cov:.4f}, got {data_15['day_coverage_ratio']}"
    )
    # sampling_density = 5/8 = 0.625
    assert 0.5 <= data_15["sampling_density_ratio"] <= 0.75, (
        f"Expected sampling_density ~0.625, got {data_15['sampling_density_ratio']}"
    )
    assert data_15["day_status"] == "partial_day"

    # Verify backward compat
    assert data_30["coverage_ratio"] == data_30["day_coverage_ratio"]
    assert data_15["coverage_ratio"] == data_15["day_coverage_ratio"]

    print("  [PASS] Coverage ratios correctly computed with explicit interval")


# -------------------------------------------------------------------
# Test j: include_bad=False excludes bad data from ghi_daily
# -------------------------------------------------------------------


def test_j_include_bad_excludes_bad_from_ghi() -> None:
    """
    2 good obs + 1 bad obs with high GHI.
    With include_bad=False (default), the bad obs should NOT contribute
    to ghi_daily. Records counters should still count all data.
    """
    print("\n" + "=" * 60)
    print("  j. include_bad=False excludes bad from ghi_daily")
    print("=" * 60)

    _clean_db()

    # 2 good hourly obs (08:00, 09:00) with moderate GHI
    _ingest(ts=_iso_ts(8, 0), temp=28.0, humidity=70.0, radiation=500.0)
    _ingest(ts=_iso_ts(9, 0), temp=29.0, humidity=75.0, radiation=600.0)

    # 1 bad obs (10:00) — humidity > 100, very high GHI
    _ingest(ts=_iso_ts(10, 0), temp=30.0, humidity=150.0, radiation=9999.0)
    print("  Ingested 2 good + 1 bad (humidity=150%, GHI=9999 W/m²)")

    # Default include_bad=False
    data = _daily()
    print(f"  include_bad=False: {json.dumps(data, indent=2)}")
    _assert_presence(data)

    # Records counters show all data
    assert data["records_total"] == 3
    assert data["records_good"] == 2
    assert data["records_bad"] == 1
    assert data["records_valid_used"] == 2  # only good rows

    # ghi_daily should only use the 2 good obs
    # 08:00→09:00: 500 × 1.0 / 1000 = 0.5
    ghi_expected = 0.5
    ghi_actual = data["daily"]["ghi_daily"]
    assert ghi_actual is not None
    assert abs(ghi_actual - ghi_expected) < 0.001, (
        f"Expected ghi_daily ~ {ghi_expected} (good only), got {ghi_actual}"
    )
    print(f"  ghi_daily (include_bad=False): {ghi_actual} kWh/m² (expected ~{ghi_expected})")

    # include_bad=True should include the bad obs in ghi
    data2 = _daily(include_bad=True)
    print(f"  include_bad=True: ghi_daily={data2['daily']['ghi_daily']} kWh/m²")
    _assert_presence(data2)
    assert data2["records_valid_used"] == 3  # all rows
    ghi2_actual = data2["daily"]["ghi_daily"]
    # All 3 obs: 08→09: 500×1/1000=0.5, 09→10: 600×1/1000=0.6, total=1.1
    ghi2_expected = 1.1
    assert ghi2_actual is not None
    assert abs(ghi2_actual - ghi2_expected) < 0.001, (
        f"Expected ghi_daily ~ {ghi2_expected} with bad included, got {ghi2_actual}"
    )
    print(f"  ghi_daily (include_bad=True): {ghi2_actual} kWh/m² (expected ~{ghi2_expected})")

    print("  [PASS] include_bad=False correctly excludes bad from ghi_daily")


# ===================================================================
# NEW TESTS — Hardening coverage and day_status definitions
# ===================================================================


# -------------------------------------------------------------------
# Test k: Full day hourly 00:00-23:00 should be complete_day
# -------------------------------------------------------------------


def test_k_full_day_hourly_complete() -> None:
    """
    Full 24-hour coverage at hourly intervals (00:00 to 23:00).
    With expected_interval_minutes=60:
      day_coverage_ratio = 24/24 = 1.0
      sampling_density_ratio: time_span=23h=1380min, expected=1380/60=23,
                              density=24/23≈1.0
    → complete_day
    """
    print("\n" + "=" * 60)
    print("  k. Full day hourly 00:00-23:00 → complete_day")
    print("=" * 60)

    _clean_db()

    for hour in range(24):
        _ingest(ts=_iso_ts(hour=hour), radiation=500.0 if 6 <= hour < 18 else 0.0)

    data = _daily(expected_interval_minutes=60)
    print(f"  day_coverage={data['day_coverage_ratio']}, "
          f"density={data['sampling_density_ratio']}, "
          f"status={data['day_status']}")
    _assert_presence(data)

    assert data["records_total"] == 24
    assert data["day_coverage_ratio"] == 1.0, (
        f"Expected day_coverage_ratio=1.0, got {data['day_coverage_ratio']}"
    )
    assert data["sampling_density_ratio"] >= 0.99
    assert data["day_status"] == "complete_day", (
        f"Expected complete_day, got {data['day_status']}"
    )
    assert data["daily"]["ghi_daily"] is not None
    assert data["first_timestamp"] is not None
    assert data["last_timestamp"] is not None
    print("  [PASS] Full day hourly → complete_day")


# -------------------------------------------------------------------
# Test l: Half day hourly 00:00-11:00 must be partial_day
# -------------------------------------------------------------------


def test_l_half_day_hourly_partial() -> None:
    """
    Only half the day covered: 00:00 to 11:00 (12 hourly obs).
    With expected_interval_minutes=60:
      day_coverage_ratio = 12/24 = 0.5 (< 0.8)
      sampling_density_ratio: time_span=11h=660min, expected=660/60=11,
                              density=12/11≈1.0 (dense within span)
    → partial_day because day_coverage_ratio < 0.8
    """
    print("\n" + "=" * 60)
    print("  l. Half day hourly 00:00-11:00 → partial_day")
    print("=" * 60)

    _clean_db()

    for hour in range(12):
        _ingest(ts=_iso_ts(hour=hour), radiation=500.0 if 6 <= hour < 18 else 0.0)

    data = _daily(expected_interval_minutes=60)
    print(f"  day_coverage={data['day_coverage_ratio']}, "
          f"density={data['sampling_density_ratio']}, "
          f"status={data['day_status']}")
    _assert_presence(data)

    assert data["records_total"] == 12
    assert data["day_coverage_ratio"] == 0.5, (
        f"Expected day_coverage_ratio=0.5, got {data['day_coverage_ratio']}"
    )
    assert data["sampling_density_ratio"] >= 0.99, (
        "Hourly obs within 11h span should give high density"
    )
    assert data["day_status"] == "partial_day", (
        f"Expected partial_day for half-day coverage, got {data['day_status']}"
    )
    # GHI daily is still computed (partial but useful)
    assert data["daily"]["ghi_daily"] is not None
    print("  [PASS] Half day → partial_day despite high density")


# -------------------------------------------------------------------
# Test m: Sparse full-day data → partial_day (low sampling density)
# -------------------------------------------------------------------


def test_m_sparse_full_day_partial() -> None:
    """
    Only 3 observations spread across a full day: 00:00, 12:00, 23:00.
    With expected_interval_minutes=60:
      day_coverage_ratio = 3/24 = 0.125 (< 0.8) → partial_day
      sampling_density_ratio: time_span=23h=1380min, expected=1380/60=23,
                              density=3/23≈0.13 (< 0.8) → partial_day
    Both ratios fail the threshold.
    """
    print("\n" + "=" * 60)
    print("  m. Sparse full-day data → partial_day")
    print("=" * 60)

    _clean_db()

    _ingest(ts=_iso_ts(0, 0), radiation=0.0)
    _ingest(ts=_iso_ts(12, 0), radiation=800.0)
    _ingest(ts=_iso_ts(23, 0), radiation=0.0)
    print("  Inserted 3 obs at 00:00, 12:00, 23:00")

    data = _daily(expected_interval_minutes=60)
    print(f"  day_coverage={data['day_coverage_ratio']}, "
          f"density={data['sampling_density_ratio']}, "
          f"status={data['day_status']}")
    _assert_presence(data)

    assert data["records_total"] == 3
    assert data["day_coverage_ratio"] < 0.8, (
        f"Expected low day_coverage, got {data['day_coverage_ratio']}"
    )
    assert data["sampling_density_ratio"] < 0.8, (
        f"Expected low sampling_density, got {data['sampling_density_ratio']}"
    )
    assert data["day_status"] == "partial_day"
    # GHI daily should be computed (3 obs → 2 intervals)
    assert data["daily"]["ghi_daily"] is not None
    print("  [PASS] Sparse full-day → partial_day")


# -------------------------------------------------------------------
# Test n: Single observation → partial_day and ghi_daily=None
# -------------------------------------------------------------------


def test_n_single_obs_partial() -> None:
    """
    A single observation in the day.
    day_coverage_ratio = 1/24 ≈ 0.042 (< 0.8)
    sampling_density_ratio = 0.0 (< 0.8, <2 obs)
    records_valid_used = 1 (< 2)
    → partial_day, ghi_daily=None
    """
    print("\n" + "=" * 60)
    print("  n. Single observation → partial_day and ghi_daily=None")
    print("=" * 60)

    _clean_db()

    _ingest(ts=_iso_ts(8, 0), radiation=600.0)
    print("  Inserted 1 observation at 08:00")

    data = _daily()
    print(f"  day_coverage={data['day_coverage_ratio']}, "
          f"density={data['sampling_density_ratio']}, "
          f"status={data['day_status']}, "
          f"ghi_daily={data['daily']['ghi_daily']}")
    _assert_presence(data)

    assert data["records_total"] == 1
    assert data["records_valid_used"] == 1
    assert data["day_coverage_ratio"] < 0.8
    assert data["sampling_density_ratio"] == 0.0  # <2 obs
    assert data["day_status"] == "partial_day"
    assert data["daily"]["ghi_daily"] is None
    print("  [PASS] Single obs → partial_day, ghi_daily=None")


# -------------------------------------------------------------------
# Test o: Unsorted data still correct after sorting
# -------------------------------------------------------------------


def test_o_unsorted_still_correct() -> None:
    """
    Non-chronological insertion: 12:00, 00:00, 06:00, 18:00.
    The aggregator must sort internally and produce correct metrics.

    After sorting: 00:00(0), 06:00(100), 12:00(800), 18:00(50).
    Each delta is 6h, clamped to max_delta_hours=1.0 (default).
    Contributions:
      00→06: 0 × 1 / 1000 = 0.0
      06→12: 100 × 1 / 1000 = 0.1
      12→18: 800 × 1 / 1000 = 0.8
    Total = 0.9 kWh/m²
    """
    print("\n" + "=" * 60)
    print("  o. Unsorted data still correct after sorting")
    print("=" * 60)

    _clean_db()

    _ingest(ts=_iso_ts(12, 0), radiation=800.0)
    _ingest(ts=_iso_ts(0, 0), radiation=0.0)
    _ingest(ts=_iso_ts(6, 0), radiation=100.0)
    _ingest(ts=_iso_ts(18, 0), radiation=50.0)
    print("  Inserted 4 obs out of order: 12:00, 00:00, 06:00, 18:00")

    data = _daily()
    print(f"  Response: {json.dumps(data, indent=2)}")
    _assert_presence(data)

    assert data["records_total"] == 4
    assert data["daily"]["ghi_daily"] is not None

    # After sorting: 00:00(0), 06:00(100), 12:00(800), 18:00(50)
    # All deltas = 6h, each clamped to 1h by max_delta_hours=1.0
    # 00→06: 0×1/1000=0.0, 06→12: 100×1/1000=0.1, 12→18: 800×1/1000=0.8
    # Total: 0.9 kWh/m²
    expected_ghi = 0.0 + 0.1 + 0.8  # = 0.9
    assert abs(data["daily"]["ghi_daily"] - expected_ghi) < 0.01, (
        f"Expected ghi_daily ~{expected_ghi}, got {data['daily']['ghi_daily']}"
    )
    print("  [PASS] Unsorted data processed correctly")


# -------------------------------------------------------------------
# Test p: Bad quality not counted when include_bad=False
# -------------------------------------------------------------------


def test_p_bad_not_in_valid_count() -> None:
    """
    Insert a mix of good, suspect, and bad observations.
    When include_bad=False, only good+suspect count as valid_used.
    """
    print("\n" + "=" * 60)
    print("  p. Bad quality not counted when include_bad=False")
    print("=" * 60)

    _clean_db()

    # Good obs at 08:00
    _ingest(ts=_iso_ts(8, 0), temp=28.0, humidity=70.0, radiation=500.0)
    # Suspect obs at 09:00 (temperature -60 is suspect per QC rules)
    _ingest(ts=_iso_ts(9, 0), temp=-60.0, humidity=70.0, radiation=600.0)
    # Bad obs at 10:00 (humidity > 100)
    _ingest(ts=_iso_ts(10, 0), temp=30.0, humidity=150.0, radiation=700.0)
    print("  Ingested 1 good + 1 suspect + 1 bad")

    data = _daily(include_bad=False)
    print(f"  records_valid_used={data['records_valid_used']} "
          f"(should be 2 = good + suspect)")
    _assert_presence(data)

    assert data["records_total"] == 3
    assert data["records_good"] == 2  # good + suspect
    assert data["records_bad"] == 1
    assert data["records_valid_used"] == 2, (
        f"Expected valid_used=2, got {data['records_valid_used']}"
    )
    print("  [PASS] Bad records excluded from valid count when include_bad=False")


# -------------------------------------------------------------------
# Test q: expected_interval_minutes affects day_coverage_ratio
# -------------------------------------------------------------------


def test_q_interval_affects_day_coverage() -> None:
    """
    12 hourly observations (00:00-11:00).
    With expected_interval_minutes=60:
      day_coverage_ratio = 12/24 = 0.5
    With expected_interval_minutes=30:
      day_coverage_ratio = 12/48 = 0.25
    With expected_interval_minutes=120:
      day_coverage_ratio = 12/12 = 1.0 → if density also passes, complete_day
    """
    print("\n" + "=" * 60)
    print("  q. expected_interval_minutes affects day_coverage_ratio")
    print("=" * 60)

    _clean_db()

    for hour in range(12):
        _ingest(ts=_iso_ts(hour=hour), radiation=500.0)
    print("  Inserted 12 hourly obs (00:00-11:00)")

    # 60-min interval → day_coverage = 12/24 = 0.5
    data_60 = _daily(expected_interval_minutes=60)
    print(f"  interval=60: day_coverage={data_60['day_coverage_ratio']}")
    _assert_presence(data_60)
    assert abs(data_60["day_coverage_ratio"] - 0.5) < 0.01
    assert data_60["day_status"] == "partial_day"

    # 30-min interval → day_coverage = 12/48 = 0.25
    data_30 = _daily(expected_interval_minutes=30)
    print(f"  interval=30: day_coverage={data_30['day_coverage_ratio']}")
    _assert_presence(data_30)
    assert abs(data_30["day_coverage_ratio"] - 0.25) < 0.01
    assert data_30["day_status"] == "partial_day"

    # 120-min interval → day_coverage = 12/12 = 1.0
    data_120 = _daily(expected_interval_minutes=120)
    print(f"  interval=120: day_coverage={data_120['day_coverage_ratio']}, "
          f"density={data_120['sampling_density_ratio']}, "
          f"status={data_120['day_status']}")
    _assert_presence(data_120)
    assert data_120["day_coverage_ratio"] >= 0.99, (
        f"Expected day_coverage ~1.0 for 120-min interval, got {data_120['day_coverage_ratio']}"
    )
    # sampling_density: time_span=11h=660min, expected=660/120=5.5, ratio=12/5.5≈1.0→clamped
    assert data_120["sampling_density_ratio"] >= 0.99
    # With both ratios >= 0.8 and records_valid_used=12 >= 2 → complete_day
    assert data_120["day_status"] == "complete_day", (
        f"Expected complete_day for 120-min interval, got {data_120['day_status']}"
    )

    print("  [PASS] expected_interval_minutes correctly affects day_coverage_ratio")


# ===================================================================
# Run all
# ===================================================================

if __name__ == "__main__":
    print(f"\n{'#' * 60}")
    print("#  AWS DAILY AGGREGATOR SMOKE TEST (TestClient)")
    print(f"#  Database: {TEST_DB_PATH}")
    print(f"{'#' * 60}")

    results = []
    tests = [
        ("a", test_a_valid_day_aggregation, "Valid day aggregation"),
        ("b", test_b_bad_humidity_excluded, "Bad humidity excluded"),
        ("c", test_c_dedup_safe, "Deduplication safety"),
        ("d", test_d_partial_day, "Partial day -> partial_day"),
        ("e", test_e_ghi_daily_delta_time, "GHI daily from delta time"),
        ("f", test_f_delta_2h_clamped, "Delta 2h clamped to max_delta_hours=1.0"),
        ("g", test_g_unsorted_observations, "Unsorted observations"),
        ("h", test_h_single_observation, "Single observation -> ghi_daily=None"),
        ("i", test_i_coverage_ratio_explicit_interval, "Coverage ratios explicit interval"),
        ("j", test_j_include_bad_excludes_bad_from_ghi, "include_bad excludes bad from ghi"),
        ("k", test_k_full_day_hourly_complete, "Full day hourly -> complete_day"),
        ("l", test_l_half_day_hourly_partial, "Half day hourly -> partial_day"),
        ("m", test_m_sparse_full_day_partial, "Sparse full-day -> partial_day"),
        ("n", test_n_single_obs_partial, "Single obs -> partial_day, ghi_daily=None"),
        ("o", test_o_unsorted_still_correct, "Unsorted data still correct"),
        ("p", test_p_bad_not_in_valid_count, "Bad not in valid count"),
        ("q", test_q_interval_affects_day_coverage, "Interval affects day_coverage"),
    ]

    for label, fn, desc in tests:
        try:
            fn()
            results.append({"test": label, "description": desc, "status": "PASS"})
        except Exception as exc:
            print(f"\n  [FAIL] {label} - {desc}")
            import traceback
            traceback.print_exc()
            results.append({"test": label, "description": desc, "status": "FAIL", "error": str(exc)})

    # Summary
    print(f"\n{'#' * 60}")
    print("  SUMMARY")
    print(f"{'#' * 60}")
    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = sum(1 for r in results if r["status"] == "FAIL")
    for r in results:
        icon = "PASS" if r["status"] == "PASS" else "FAIL"
        print(f"  [{icon}] [{r['test']}] {r['description']}")
        if r.get("error"):
            print(f"       Error: {r['error']}")
    print(f"\n  Total: {len(tests)} | Passed: {passed} | Failed: {failed}")

    # Cleanup
    try:
        os.remove(TEST_DB_PATH)
        print(f"  Cleaned up: {TEST_DB_PATH}")
    except OSError:
        pass

    if failed:
        sys.exit(1)