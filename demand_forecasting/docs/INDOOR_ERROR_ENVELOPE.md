# ECOAIMS Indoor Phase-1 Error Envelope Specification

## Overview

The ECOAIMS Indoor Phase-1 (DE only) API uses a standardized error envelope format for all error responses. This ensures consistent error handling across all endpoints.

**Format**: All errors return HTTP status codes with JSON payload following the ErrorEnvelope specification.

## Error Envelope Format

### Success Response (HTTP 200/201)

```json
{
  "ok": true,
  "ingest_key": "unique-idempotency-key",
  "replayed": false,
  "source": "sensor_push",
  "stream_id": "floor1_a",
  "accepted": 5,
  "request_sha256": "abc123..."
}
```

### Error Response

```json
{
  "ok": false,
  "error": {
    "code": "validation_error",
    "message": "zone_temp_c out of range",
    "details": {
      "field": "zone_temp_c",
      "value": -100.5,
      "constraint": "-50.0 <= value <= 80.0"
    }
  },
  "request_id": "req-uuid-here"
}
```

## HTTP Status Codes

| Status | Code | Use Case |
|--------|------|----------|
| **200** | OK | Successful ingestion |
| **201** | Created | Successful creation (rarely used for ingest) |
| **400** | Bad Request | Validation errors, invalid payload |
| **403** | Forbidden | Rate limit exceeded, feature disabled |
| **409** | Conflict | Idempotency conflict |
| **500** | Server Error | Database or internal errors |
| **503** | Service Unavailable | Feature disabled, database locked |

## Error Codes

### Feature Control Errors

#### `feature_disabled` (HTTP 503)

**When**: Feature flag is disabled

**Example Response**:
```json
{
  "ok": false,
  "error": {
    "code": "feature_disabled",
    "message": "INDOOR_SENSOR_ENABLED is disabled"
  }
}
```

**Environment Variable Check**:
```python
if not _is_truthy(os.getenv("INDOOR_SENSOR_ENABLED")):
    raise HTTPException(
        status_code=503,
        detail=error_envelope(
            code="feature_disabled",
            message="INDOOR_SENSOR_ENABLED is disabled"
        )
    )
```

---

### Validation Errors

#### `validation_error` (HTTP 400)

**When**: Request payload fails validation

**Common Scenarios**:

1. **Missing Required Field**

```json
{
  "ok": false,
  "error": {
    "code": "validation_error",
    "message": "zone_id is required",
    "details": {
      "field": "zone_id"
    }
  }
}
```

2. **Invalid Data Type**

```json
{
  "ok": false,
  "error": {
    "code": "validation_error",
    "message": "zone_temp_c must be a number",
    "details": {
      "field": "zone_temp_c",
      "received": "hot"
    }
  }
}
```

3. **Out of Range**

```json
{
  "ok": false,
  "error": {
    "code": "validation_error",
    "message": "zone_temp_c out of range",
    "details": {
      "field": "zone_temp_c",
      "value": -100.5,
      "min": -50.0,
      "max": 80.0
    }
  }
}
```

4. **Invalid Timestamp**

```json
{
  "ok": false,
  "error": {
    "code": "validation_error",
    "message": "timestamp_utc is required",
    "details": {
      "field": "timestamp_utc",
      "format": "ISO 8601 (YYYY-MM-DDTHH:MM:SS[Z|±HH:MM])"
    }
  }
}
```

5. **Timestamp Order Violation**

```json
{
  "ok": false,
  "error": {
    "code": "validation_error",
    "message": "timestamps must be strictly increasing per zone within request",
    "details": {
      "zone_id": "floor1_a",
      "reason": "ts[1] <= ts[0]"
    }
  }
}
```

---

#### `invalid_payload` (HTTP 400)

**When**: Request body is not valid JSON or missing required structure

```json
{
  "ok": false,
  "error": {
    "code": "invalid_payload",
    "message": "records must not be empty",
    "details": {
      "reason": "Empty records array"
    }
  }
}
```

---

### Idempotency Errors

#### `idempotency_mismatch` (HTTP 409)

**When**: Idempotency key exists with different request payload

```json
{
  "ok": false,
  "error": {
    "code": "idempotency_mismatch",
    "message": "Request content differs from previous request with same Idempotency-Key",
    "details": {
      "idempotency_key": "unique-key-123",
      "previous_hash": "abc123...",
      "current_hash": "def456..."
    }
  }
}
```

---

### Rate Limiting Errors

#### `rate_limit_exceeded` (HTTP 429/403)

**When**: Request exceeds rate limit

```json
{
  "ok": false,
  "error": {
    "code": "rate_limit_exceeded",
    "message": "Zone rate limit exceeded: 60 per minute",
    "details": {
      "zone_id": "floor1_a",
      "limit": 60,
      "window_seconds": 60,
      "retry_after_seconds": 42
    }
  }
}
```

---

### Database Errors

#### `database_error` (HTTP 500)

**When**: Database operation fails

```json
{
  "ok": false,
  "error": {
    "code": "database_error",
    "message": "Failed to store reading",
    "details": {
      "reason": "UNIQUE constraint failed: indoor_ingest_idempotency.ingest_key"
    }
  }
}
```

---

### Internal Errors

#### `internal_error` (HTTP 500)

**When**: Unexpected internal error

```json
{
  "ok": false,
  "error": {
    "code": "internal_error",
    "message": "An unexpected error occurred",
    "details": {
      "trace_id": "req-abc-123-def"
    }
  }
}
```

---

## Detailed Validation Rules

### Temperature (zone_temp_c)

```
Range: -50.0 to 80.0°C
Type: float
Required: true
Aliases: temp_c, temp, temperature

Error Message: "zone_temp_c out of range"
Details: {
  "field": "zone_temp_c",
  "constraint": "-50.0 <= value <= 80.0",
  "value": <received_value>
}
```

### Humidity (zone_rh_pct)

```
Range: 0.0 to 100.0%
Type: float
Required: true
Aliases: rh_pct, rh, humidity

Error Message: "zone_rh_pct out of range"
Details: {
  "field": "zone_rh_pct",
  "constraint": "0.0 <= value <= 100.0",
  "value": <received_value>
}
```

### CO2 Level (co2_ppm)

```
Range: 200.0 to 20000.0 ppm
Type: float (nullable)
Required: false
Aliases: co2

Error Message: "co2_ppm out of range"
Details: {
  "field": "co2_ppm",
  "constraint": "200.0 <= value <= 20000.0 OR null",
  "value": <received_value>
}
```

### Zone ID (zone_id)

```
Type: string
Required: true
Pattern: Non-empty string
Examples: "floor1_a", "zone_sensors_b", "indoor_zone_01"

Error Message: "zone_id is required"
Details: {
  "field": "zone_id"
}
```

### Timestamp (timestamp_utc)

```
Format: ISO 8601
Required: true
Timezone: UTC
Aliases: timestamp, ts
Accepted: "2026-04-22T10:30:45Z" or "2026-04-22T10:30:45+00:00"

Error Message: "timestamp_utc is required"
Details: {
  "field": "timestamp_utc",
  "format": "ISO 8601"
}
```

## Implementation Examples

### Python/FastAPI

```python
from fastapi import HTTPException
from api.error_envelope import error_envelope

# Feature disabled
def _require_flag(flag: str) -> None:
    if not _is_truthy(os.getenv(flag)):
        raise HTTPException(
            status_code=503,
            detail=error_envelope(
                code="feature_disabled",
                message=f"{flag} is disabled"
            )
        )

# Validation error with details
if not (-50.0 <= temp_c <= 80.0):
    raise HTTPException(
        status_code=400,
        detail=error_envelope(
            code="validation_error",
            message="zone_temp_c out of range",
            details={
                "field": "zone_temp_c",
                "value": temp_c,
                "constraint": "-50.0 <= value <= 80.0"
            }
        )
    )

# Rate limit exceeded
if not allowed:
    raise HTTPException(
        status_code=429,
        detail=error_envelope(
            code="rate_limit_exceeded",
            message=f"Zone rate limit exceeded: {limit} per minute",
            details={
                "zone_id": zone_id,
                "limit": limit,
                "window_seconds": 60,
                "retry_after_seconds": retry_after
            }
        )
    )
```

## Prometheus Metrics

Reserved metric names for Indoor Phase-1:

```python
# Ingest metrics
ecoaims_indoor_ingest_accepted_total
ecoaims_indoor_ingest_rejected_total
ecoaims_indoor_sensor_readings_total
ecoaims_indoor_csv_uploads_total
ecoaims_indoor_csv_records_processed_total

# Performance metrics
ecoaims_indoor_ingest_duration_seconds
ecoaims_indoor_ingest_latency_seconds

# Idempotency metrics
ecoaims_indoor_idempotency_cache_hit_total
ecoaims_indoor_idempotency_cache_miss_total

# Error metrics
ecoaims_indoor_zone_rate_limit_exceeded_total
ecoaims_indoor_validation_error_total
ecoaims_indoor_db_error_total

# Data quality metrics
ecoaims_indoor_readings_stored_total
ecoaims_indoor_readings_rejected_stored_total

# Measurement metrics
ecoaims_indoor_temperature_celsius
ecoaims_indoor_humidity_percent
ecoaims_indoor_co2_ppm

# Operational metrics
ecoaims_indoor_zone_last_update_seconds
ecoaims_indoor_db_table_size_bytes
```

## Testing Error Scenarios

### Test Feature Disabled

```bash
# With feature disabled
curl -X POST http://localhost:8008/api/sensors/indoor-live \
  -H "Content-Type: application/json" \
  -d '{"records": [...]}'
# Expected: 503 with feature_disabled error
```

### Test Validation Error

```bash
# Temperature out of range
curl -X POST http://localhost:8008/api/sensors/indoor-live \
  -H "Content-Type: application/json" \
  -d '{
    "records": [{
      "zone_id": "floor1_a",
      "timestamp_utc": "2026-04-22T10:30:45Z",
      "zone_temp_c": -100.5,
      "zone_rh_pct": 50.0
    }]
  }'
# Expected: 400 with validation_error
```

### Test Rate Limit

```bash
# Send 61+ requests in 60 seconds to same zone
for i in {1..65}; do
  curl -X POST http://localhost:8008/api/v1/data/indoor/raw \
    -H "Content-Type: application/json" \
    -d "{\"records\": [{\"zone_id\": \"floor1_a\", ...}]}" &
done
# Expected: 429 on requests > limit with rate_limit_exceeded error
```

## Monitoring

### Alert on Error Rates

```promql
# Alert if validation errors > 10% of total ingest
rate(ecoaims_indoor_validation_error_total[5m]) / 
  rate(ecoaims_indoor_ingest_accepted_total[5m]) > 0.1

# Alert on database errors
rate(ecoaims_indoor_db_error_total[5m]) > 1
```

### Track Error Distribution

```bash
# Group by error code (requires metric labels)
ecoaims_indoor_ingest_rejected_total{error_code="validation_error"}
ecoaims_indoor_ingest_rejected_total{error_code="rate_limit_exceeded"}
ecoaims_indoor_ingest_rejected_total{error_code="database_error"}
```

## References

- [error_envelope.py](../api/error_envelope.py)
- [metrics_names.py](../api/metrics_names.py)
- [indoor.py routes](../api/routes/indoor.py)
- [HTTP Status Codes - RFC 7231](https://tools.ietf.org/html/rfc7231#section-6)
