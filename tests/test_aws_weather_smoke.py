"""
Smoke Test — AWS Weather Endpoints (Phase 1C-C)

Uses FastAPI TestClient with an isolated SQLite database to avoid
writing any test data to the runtime database (.run/ecoaims.db).

All endpoints are tested through FastAPI's dependency override mechanism
so no uvicorn server is started.
"""

from __future__ import annotations

import json
import sys
import os
from datetime import datetime

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from api.app_factory import create_app
from api.database import Base, get_db
from api.models import WeatherObservation

# ═══════════════════════════════════════════════════════════════════
# Isolated test database — file-based so it persists within the test
# run but is separate from the runtime ecoaims.db.
# ═══════════════════════════════════════════════════════════════════

TEST_DB_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", ".run", "test_aws_smoke.db")
)
TEST_DB_URL = f"sqlite:///{TEST_DB_PATH}"

test_engine = create_engine(
    TEST_DB_URL,
    connect_args={"check_same_thread": False, "timeout": 10},
)
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    """Yield a session on the isolated test database and commit on success."""
    db = TestSessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


# ── Create all tables in the isolated DB ──────────────────────
Base.metadata.create_all(bind=test_engine)

# ── Build the FastAPI app & override the DB dependency ────────
app = create_app()
app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)

# ═══════════════════════════════════════════════════════════════════
# Helper
# ═══════════════════════════════════════════════════════════════════

STATION_ID = "AWS001"
BASE_TS = "2026-05-13T14:00:00+07:00"

VALID_PAYLOAD = {
    "station_id": STATION_ID,
    "timestamp": BASE_TS,
    "temperature": 28.5,
    "humidity": 78.0,
    "pressure": 1009.3,
    "solar_radiation": 650.0,
    "wind_speed": 3.2,
    "wind_direction": 180.0,
    "rainfall": 0.0,
    "battery_voltage": 12.5,
}


def _clean_db() -> None:
    """Drop and re-create all tables in the isolated test DB."""
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)


def _count_rows(station_id: str = STATION_ID, ts_str: str | None = None) -> int:
    """Count rows matching station_id and optionally timestamp."""
    db = TestSessionLocal()
    q = db.query(WeatherObservation).filter(
        WeatherObservation.station_id == station_id
    )
    if ts_str:
        q = q.filter(WeatherObservation.timestamp == datetime.fromisoformat(ts_str))
    count = q.count()
    db.close()
    return count


# ═══════════════════════════════════════════════════════════════════
# Tests
# ═══════════════════════════════════════════════════════════════════


def section(title: str) -> None:
    """Print a section header."""
    print(f"\n{'=' * 60}")
    print(f"  {title}")
    print(f"{'=' * 60}")


# ── Test a: POST /ingest with valid payload ───────────────────────


def test_a_ingest_valid() -> None:
    """POST /api/v1/weather/aws/ingest with valid payload → 200 + ok=True."""
    section("a. POST ingest valid")
    _clean_db()

    r = client.post("/api/v1/weather/aws/ingest", json=VALID_PAYLOAD)
    assert r.status_code == 200, f"Expected 200, got {r.status_code}: {r.text}"
    data = r.json()

    # Response shape
    assert data["ok"] is True, f"ok should be True, got {data.get('ok')}"
    assert data["station_id"] == STATION_ID
    assert isinstance(data["id"], int)
    assert data["id"] > 0
    assert data["quality_flag"] == "good"
    assert data["quality_messages"] == []

    print(f"  Status: {r.status_code}")
    print(f"  Response: {json.dumps(data, indent=4)}")
    print("  ✅ PASS: Valid payload ingested successfully")


# ── Test b: POST duplicate → upsert, no duplicate row ────────────


def test_b_ingest_duplicate_upsert() -> None:
    """POST duplicate (station_id + timestamp) → update in-place, no extra row."""
    section("b. POST duplicate / upsert")
    _clean_db()

    # Insert first
    r1 = client.post("/api/v1/weather/aws/ingest", json=VALID_PAYLOAD)
    assert r1.status_code == 200
    first_id = r1.json()["id"]
    print(f"  First ingest: id={first_id}")

    # Insert duplicate with changed value
    dup_payload = dict(VALID_PAYLOAD, temperature=29.0)
    r2 = client.post("/api/v1/weather/aws/ingest", json=dup_payload)
    assert r2.status_code == 200
    data2 = r2.json()
    print(f"  Second ingest (duplicate): id={data2['id']}, temperature now in response")

    # Same id → upsert preserved original id
    assert data2["id"] == first_id, (
        f"Expected same id {first_id} on upsert, got {data2['id']}"
    )

    # Verify exactly 1 row in DB
    count = _count_rows(STATION_ID, BASE_TS)
    assert count == 1, f"Expected 1 row, found {count}"

    print(f"  DB row count for (station, ts): {count}")
    print(f"  Response: {json.dumps(data2, indent=4)}")
    print("  ✅ PASS: Duplicate upserted without creating extra row")


# ── Test c: GET /latest ──────────────────────────────────────────


def test_c_get_latest() -> None:
    """GET /api/v1/weather/aws/latest?station_id=AWS001&limit=1."""
    section("c. GET latest")
    _clean_db()

    # Insert 2 records with different timestamps
    ts_earlier = "2026-05-13T13:00:00+07:00"
    ts_later = "2026-05-13T14:00:00+07:00"
    p1 = dict(VALID_PAYLOAD, timestamp=ts_earlier, temperature=27.0)
    p2 = dict(VALID_PAYLOAD, timestamp=ts_later, temperature=28.0)
    client.post("/api/v1/weather/aws/ingest", json=p1)
    client.post("/api/v1/weather/aws/ingest", json=p2)
    print("  Inserted 2 records (13:00 temp=27.0, 14:00 temp=28.0)")

    r = client.get(
        "/api/v1/weather/aws/latest",
        params={"station_id": STATION_ID, "limit": 1},
    )
    assert r.status_code == 200, f"Expected 200, got {r.status_code}: {r.text}"
    data = r.json()

    assert data["ok"] is True
    assert data["station_id"] == STATION_ID
    assert data["count"] == 1
    assert len(data["data"]) == 1
    # Latest should be the one with later timestamp
    assert data["data"][0]["temperature"] == 28.0, (
        f"Expected latest temp=28.0, got {data['data'][0]['temperature']}"
    )

    print(f"  Response: {json.dumps(data, indent=4)}")
    print(f"  ✅ PASS: GET latest returned the most recent observation")


# ── Test d: GET /range ───────────────────────────────────────────


def test_d_get_range() -> None:
    """GET /api/v1/weather/aws/range with start & end params."""
    section("d. GET range")
    _clean_db()

    # Insert 3 records
    ts_list = [
        "2026-05-13T12:00:00+07:00",
        "2026-05-13T13:00:00+07:00",
        "2026-05-13T14:00:00+07:00",
    ]
    for i, ts in enumerate(ts_list):
        p = dict(VALID_PAYLOAD, timestamp=ts, temperature=25.0 + i)
        client.post("/api/v1/weather/aws/ingest", json=p)
    print("  Inserted 3 records at 12:00, 13:00, 14:00")

    r = client.get(
        "/api/v1/weather/aws/range",
        params={
            "station_id": STATION_ID,
            "start": "2026-05-13T12:30:00+07:00",
            "end": "2026-05-13T14:30:00+07:00",
        },
    )
    assert r.status_code == 200, f"Expected 200, got {r.status_code}: {r.text}"
    data = r.json()

    assert data["ok"] is True
    assert data["station_id"] == STATION_ID
    assert data["start"] == "2026-05-13T12:30:00+07:00"
    assert data["end"] == "2026-05-13T14:30:00+07:00"
    # Should match 13:00 and 14:00 (2 records)
    assert data["count"] == 2, f"Expected 2 records in range, got {data['count']}"
    # Ascending order: first should be 26.0 (temp at 13:00)
    assert data["data"][0]["temperature"] == 26.0, (
        f"Expected first temp=26.0 (ascending), got {data['data'][0]['temperature']}"
    )

    print(f"  Response: {json.dumps(data, indent=4)}")
    print("  ✅ PASS: GET range returned correct records in ascending order")


# ── Test e: Invalid payloads / QC ─────────────────────────────────


def test_e1_invalid_station_id_empty() -> None:
    """POST with empty station_id → 422 validation error via Pydantic."""
    section("e1. Invalid payload — empty station_id")
    _clean_db()

    payload = dict(VALID_PAYLOAD, station_id="")
    r = client.post("/api/v1/weather/aws/ingest", json=payload)
    assert r.status_code == 422, (
        f"Expected 422 for empty station_id, got {r.status_code}: {r.text[:200]}"
    )
    body = r.json()
    # FastAPI returns {"detail": [...]} for Pydantic validation errors
    print(f"  Status: {r.status_code}")
    print(f"  Response body (truncated): {json.dumps(body, indent=2)[:400]}")
    print("  ✅ PASS: Empty station_id correctly rejected with 422")


def test_e2_humidity_over_100_qc_flag() -> None:
    """POST with humidity > 100 → accepted but quality_flag='bad'."""
    section("e2. Invalid payload — humidity > 100 (QC should flag bad)")
    _clean_db()

    payload = dict(VALID_PAYLOAD, humidity=150.0)
    r = client.post("/api/v1/weather/aws/ingest", json=payload)
    assert r.status_code == 200, (
        f"Expected 200 (QC flags but does not reject), got {r.status_code}: {r.text[:200]}"
    )
    data = r.json()
    assert data["quality_flag"] == "bad", (
        f"Expected quality_flag='bad' for humidity=150, got {data['quality_flag']}"
    )
    assert len(data["quality_messages"]) > 0, "Should have at least one QC message"
    assert any("humidity" in m.lower() for m in data["quality_messages"]), (
        "QC messages should mention humidity"
    )

    print(f"  Status: {r.status_code}")
    print(f"  Response: {json.dumps(data, indent=4)}")
    print("  ✅ PASS: Humidity > 100 correctly flagged as 'bad' by QC")


# ── Run all if invoked directly ──────────────────────────────────


if __name__ == "__main__":
    """Execute smoke test and print results."""
    print(f"\n{'#' * 60}")
    print("#  AWS WEATHER SMOKE TEST (TestClient)")
    print(f"#  Database: {TEST_DB_PATH}")
    print(f"{'#' * 60}")

    # Track results
    results: list[dict] = []

    tests = [
        ("a", test_a_ingest_valid, "POST /ingest valid payload"),
        ("b", test_b_ingest_duplicate_upsert, "POST duplicate / upsert"),
        ("c", test_c_get_latest, "GET /latest"),
        ("d", test_d_get_range, "GET /range"),
        ("e1", test_e1_invalid_station_id_empty, "POST empty station_id"),
        ("e2", test_e2_humidity_over_100_qc_flag, "POST humidity > 100"),
    ]

    for label, fn, desc in tests:
        try:
            fn()
            results.append({"test": label, "description": desc, "status": "PASS"})
        except Exception as exc:
            print(f"\n  ❌ FAIL: {label} — {desc}")
            import traceback
            traceback.print_exc()
            results.append({"test": label, "description": desc, "status": "FAIL", "error": str(exc)})

    # ── Summary ────────────────────────────────────────────────────
    print(f"\n{'#' * 60}")
    print("  SUMMARY")
    print(f"{'#' * 60}")
    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = sum(1 for r in results if r["status"] == "FAIL")
    for r in results:
        icon = "✅" if r["status"] == "PASS" else "❌"
        print(f"  {icon} [{r['test']}] {r['description']}: {r['status']}")
        if r.get("error"):
            print(f"       Error: {r['error']}")
    print(f"\n  Total: {len(tests)} | Passed: {passed} | Failed: {failed}")

    # Clean up test DB
    try:
        os.remove(TEST_DB_PATH)
        print(f"  Cleaned up test DB: {TEST_DB_PATH}")
    except OSError:
        pass

    if failed:
        sys.exit(1)