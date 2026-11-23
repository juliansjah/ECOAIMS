# Precooling Real Backend Route Verification — ECOAIMS

Date: 2026-05-31

## 1. Final backend base URL for FE
- **Backend base URL (final FE backend):** `http://127.0.0.1:8008`
- This is the main ECOAIMS backend app entrypoint documented as `uvicorn api.qa_scorecard_fastapi:app --port 8008`.

## 2. Endpoints verified
- `GET /api/v5/precooling/health`
- `GET /api/v5/precooling/config`
- `GET /api/v5/precooling/zone/floor1_a`

## 3. Verification results

### `GET /api/v5/precooling/health`
- **Status:** `200 OK`
- **Sample response:**
```json
{
  "health": {
    "status": "healthy",
    "health_score": 100.0,
    "circuit_breaker": {
      "state": "closed",
      "failure_count": 0,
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
      "error_budget_remaining": 100.0
    },
    "config": {
      "fallback_strategy": "combined",
      "moving_average_hours": 7,
      "stale_threshold_minutes": 15,
      "error_budget_percentage": 5.0,
      "actuation_zones": []
    }
  },
  "timestamp": "2026-05-31T03:28:35.519930+00:00"
}
```

### `GET /api/v5/precooling/config`
- **Status:** `200 OK`
- **Sample response:**
```json
{
  "config": {
    "fallback_strategy": "combined",
    "moving_average_hours": 7,
    "stale_threshold_minutes": 15,
    "error_budget_percentage": 5.0,
    "actuation_zones": [],
    "circuit_breaker": {
      "failure_threshold": 5,
      "recovery_timeout": 30,
      "half_open_max_attempts": 3,
      "sliding_window_size": 10
    }
  },
  "timestamp": "2026-05-31T03:28:35.524043+00:00"
}
```

### `GET /api/v5/precooling/zone/floor1_a`
- **Status:** `200 OK`
- **Sample response:**
```json
{
  "zone_id": "floor1_a",
  "data": {
    "zone_id": "floor1_a",
    "timestamp": "2026-05-31T03:28:35.532639+00:00",
    "temperature_c": 22.0,
    "humidity_pct": 50.0,
    "co2_ppm": null,
    "is_fallback": true,
    "fallback_strategy": "default_values",
    "insufficient_history": true,
    "is_stale": true,
    "data_age_seconds": 7.1e-05
  },
  "timestamp": "2026-05-31T03:28:35.532714+00:00",
  "success": true
}
```
- Note: The route is reachable and returns valid JSON, but this run fell back to default values due to no indoor history data available in the test environment.

## 4. Patch wiring required?
- **No patch needed.**
- The read-only precooling endpoints are already wired in the final backend application entrypoint.

## 5. Decision
- **READY FOR FE PATCH**
- The final backend routes exist and are reachable on the expected FE backend base URL.

## 6. Confirmation
- **Patch code:** none
- **BMS untouched:** yes
- **Frontend untouched:** yes
- **optimizer untouched:** yes
