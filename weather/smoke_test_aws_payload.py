"""
Smoke test for the AWS weather payload pipeline.

This script:
  1. Creates several example AwsWeatherPayload instances (valid, partial,
     extreme, and missing station_id).
  2. Normalises each payload to a canonical dict.
  3. Runs quality-control checks on each.
  4. Prints a summary of all results.

No database writes or API calls are made.
"""

from __future__ import annotations

from datetime import datetime, timezone

from weather.aws_normalizer import normalize_aws_payload
from weather.aws_quality_control import quality_check_weather_observation
from weather.aws_schema import AwsWeatherPayload


def _run_smoke() -> None:
    """Execute the smoke-test scenarios and print results."""
    print("=" * 72)
    print("AWS Weather Payload — Smoke Test (Phase 1A Foundation)")
    print("=" * 72)

    # ── Test cases ──────────────────────────────────────────────────
    test_cases = [
        ("1. Valid full payload", {
            "station_id": "AWS001",
            "timestamp": datetime(2026, 5, 13, 8, 0, 0, tzinfo=timezone.utc),
            "temperature": 28.5,
            "humidity": 78.0,
            "pressure": 1009.3,
            "solar_radiation": 650.0,
            "wind_speed": 3.2,
            "wind_direction": 180.0,
            "rainfall": 0.0,
            "battery_voltage": 12.5,
        }),
        ("2. Partial payload (missing fields)", {
            "station_id": "AWS002",
            "timestamp": datetime(2026, 5, 13, 9, 0, 0),
            "temperature": None,
            "humidity": None,
            "pressure": None,
            "solar_radiation": None,
            "wind_speed": None,
            "wind_direction": None,
            "rainfall": None,
            "battery_voltage": None,
        }),
        ("3. Extreme values (suspect temperature, suspect pressure)", {
            "station_id": "AWS003",
            "timestamp": datetime(2026, 5, 13, 10, 0, 0, tzinfo=timezone.utc),
            "temperature": 65.0,   # outside -50..60, but < 80 → suspect
            "humidity": 100.0,
            "pressure": 750.0,     # outside 800-1100, but > 500 → suspect
            "solar_radiation": 1362.0,
            "wind_speed": 45.0,
            "wind_direction": 360.0,
            "rainfall": 0.0,
            "battery_voltage": 11.8,
        }),
        ("4. Bad values (negative ghi, negative rainfall, bad humidity)", {
            "station_id": "AWS004",
            "timestamp": datetime(2026, 5, 13, 11, 0, 0, tzinfo=timezone.utc),
            "temperature": 55.0,
            "humidity": 150.0,     # > 100 → bad
            "pressure": 1010.0,
            "solar_radiation": -10.0,  # negative → bad
            "wind_speed": 5.0,
            "wind_direction": 45.0,
            "rainfall": -1.0,      # negative → bad
            "battery_voltage": 12.0,
        }),
        ("5. Empty station_id (should fail validation)", {
            "station_id": "   ",
            "timestamp": datetime(2026, 5, 13, 12, 0, 0, tzinfo=timezone.utc),
            "temperature": 25.0,
            "humidity": 50.0,
            "pressure": 1013.0,
            "solar_radiation": 500.0,
            "wind_speed": 2.0,
            "wind_direction": 90.0,
            "rainfall": 0.0,
            "battery_voltage": 12.3,
        }),
    ]

    passed = 0
    failed = 0

    for label, data in test_cases:
        print(f"\n{'─' * 72}")
        print(f"Scenario: {label}")
        print(f"{'─' * 72}")

        try:
            payload = AwsWeatherPayload(**data)
        except Exception as exc:
            print(f"  ❌  Validation error (expected for invalid data): {exc}")
            failed += 1
            continue

        canonical = normalize_aws_payload(payload)
        qc_result = quality_check_weather_observation(canonical)

        print(f"  ✅  Validated OK")
        print(f"  Canonical keys: {list(canonical.keys())}")
        print(f"  Canonical values:")
        for k, v in canonical.items():
            print(f"    {k:20s} = {v!r}")
        print(f"  Quality flag : {qc_result['quality_flag']}")
        if qc_result["quality_messages"]:
            print(f"  Messages     :")
            for msg in qc_result["quality_messages"]:
                print(f"    • {msg}")
        else:
            print(f"  Messages     : (none — observation is clean)")
        passed += 1

    print(f"\n{'=' * 72}")
    print(f"Smoke test complete — passed: {passed}, failed: {failed}")
    print(f"{'=' * 72}")

    # Additional check: ensure quality_check works directly on a dict
    print(f"\n{'─' * 72}")
    print("Edge: quality_check on raw dict (no normalizer)")
    print(f"{'─' * 72}")
    raw_bad = {"station_id": "", "timestamp": None}
    qc_result = quality_check_weather_observation(raw_bad)
    print(f"  Quality flag : {qc_result['quality_flag']}")
    for msg in qc_result["quality_messages"]:
        print(f"    • {msg}")


if __name__ == "__main__":
    _run_smoke()