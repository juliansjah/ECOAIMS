# Precooling Backend Reachability Check — ECOAIMS

Date: 2026-05-31

## 1. Final service host/port
- **Host:** `127.0.0.1`
- **Port:** `8008`
- **Final FE backend base URL:** `http://127.0.0.1:8008`

## 2. Verification target endpoints
- `GET /api/v5/precooling/health`
- `GET /api/v5/precooling/config`
- `GET /api/v5/precooling/zone/floor1_a`

## 3. Reachability check
- The backend service was not previously active on port 8008.
- Started the final ECOAIMS backend process using:
  - `python -m uvicorn api.qa_scorecard_fastapi:app --host 127.0.0.1 --port 8008`

### Results

#### `GET /api/v5/precooling/health`
- **HTTP status:** `200 OK`
- **Sample response:**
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
  "timestamp": "2026-05-31T09:56:11.280925+00:00"
}
```

#### `GET /api/v5/precooling/config`
- **HTTP status:** `200 OK`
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
  "timestamp": "2026-05-31T09:56:11.415507+00:00"
}
```

#### `GET /api/v5/precooling/zone/floor1_a`
- **HTTP status:** `200 OK`
- **Sample response:**
```json
{
  "zone_id": "floor1_a",
  "data": {
    "zone_id": "floor1_a",
    "timestamp": "2026-05-31T09:56:11.489762+00:00",
    "temperature_c": 22.0,
    "humidity_pct": 50.0,
    "co2_ppm": null,
    "is_fallback": true,
    "fallback_strategy": "default_values",
    "insufficient_history": true,
    "is_stale": true,
    "data_age_seconds": 0.016874
  },
  "timestamp": "2026-05-31T09:56:11.506638+00:00",
  "success": true
}
```

## 4. Notes
- The route set is served by the final backend app at `http://127.0.0.1:8008`.
- The data route returned fallback values because no historical indoor data was available in the current runtime environment.
- No code patch was needed.
- **BMS untouched.**
- **Optimizer untouched.**
