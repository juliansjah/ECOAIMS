# Precooling Endpoint Verification — ECOAIMS

Date: 2026-05-31

## 1. Endpoint inventory

### Phase-4 / Phase-5 Precooling endpoints found
- `GET /api/v5/precooling/health`
- `GET /api/v5/precooling/config`
- `GET /api/v5/precooling/zone/{zone_id}`
- `GET /api/v5/precooling/zones`
- `GET /api/v5/precooling/circuit-breaker`
- `POST /api/v5/precooling/circuit-breaker/reset`
- `GET /api/v5/precooling/metrics`
- `GET /api/v5/precooling/config`
- `PUT /api/v5/precooling/config`

### Additional existing Precooling endpoints in the repo
- `GET /api/precooling/status`
- `GET /api/precooling/status_v2`
- `GET /api/precooling/zones`
- `GET /api/precooling/schedule`
- `POST /api/precooling/simulate`
- `POST /api/precooling/selector/preview`
- `/api/precooling` subroutes under `precooling.settings_api`

## 2. Demo endpoint selected

- **Base URL (verified):** `http://127.0.0.1:8100`
- **Path:** `/api/v5/precooling/health`

## 3. Reason for selecting this endpoint

- **Lowest dependency surface:** does not require database records, only returns service health/config status.
- **Most stable for demo:** no heavy simulation, no large payload, and no optimizer or frontend interaction.
- **Read-only service focus:** matches the target component `precooling_readonly_api`.
- **Verified actual HTTP response:** status 200 and valid JSON.

## 4. Verification result

### Actual curl result
- **HTTP status code:** `200 OK`
- **Response headers:** `content-type: application/json`
- **Response body sample:**

```json
{
  "health": {
    "status": "healthy",
    "health_score": 100.0,
    "circuit_breaker": {
      "state": "closed",
      "failure_count": 0,
      "last_failure_time": null,
      "half_open_attempts": 0,
      "config": {
        "failure_threshold": 5,
        "recovery_timeout": 30,
        "half_open_max_attempts": 3,
        "sliding_window_size": 10
      }
    },
    "metrics": {
      "total_requests": 0,
      "successful_requests": 0,
      "failed_requests": 0,
      "success_rate": 100.0,
      "circuit_breaker_trips": 0,
      "fallback_used": 0,
      "stale_data_returned": 0,
      "insufficient_history_count": 0,
      "error_budget_remaining": 100.0,
      "timestamp": "2026-05-31T03:19:15.552866+00:00"
    },
    "config": {
      "fallback_strategy": "combined",
      "moving_average_hours": 7,
      "stale_threshold_minutes": 15,
      "error_budget_percentage": 5.0,
      "actuation_zones": []
    },
    "timestamp": "2026-05-31T03:19:15.552907+00:00"
  },
  "timestamp": "2026-05-31T03:19:15.552918+00:00"
}
```

### Additional endpoint observations
- `GET /api/v5/precooling/config` also returned `200` successfully with configuration payload.
- `GET /api/v5/precooling/zone/floor1_a` returned `200` using default fallback values; it is functional but internally logged fallback path and data insufficiency.
- `GET /api/v5/precooling/zones` returned `200` with `zones: {}` and is operational.

## 5. Decision

- **DEMO-READY**

## 6. Patch status

- **Code patch:** none applied.
- **Verified:** no changes made to BMS, frontend, or `optimizer/adaptive_control.py`.

## 7. Notes

- The selected demo endpoint is `GET /api/v5/precooling/health` on a local running instance.
- The endpoint is part of the partial read-only Precooling service and is suitable for a lightweight demo verification.
