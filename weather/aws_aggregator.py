"""
AWS Daily Aggregator — aggregates AWS realtime observations into daily
canonical format compatible with Forecasting Supply PV and WT.

Aggregation rules
-----------------

1. GHI daily (kWh/m²) is computed by time-integrating GHI (W/m²) using a
   **left-hand Riemann sum**:

       ghi_interval_kWh_m² = ghi_W_m²(prev) × delta_hours / 1000

   where ``delta_hours`` is the actual time between consecutive observations,
   clamped to ``max_delta_hours``.  The last observation in the day does NOT
   contribute to the sum (it has no following interval).  This is the simplest
   and most conservative method — equivalent to assuming GHI is constant at
   the measured value until the next measurement arrives.

2. Data with quality_flag == "bad" is excluded by default
   (include_bad=False). Bad records are still visible via the
   ``records_bad`` counter but are not used for statistical calculations.

3. Two separate coverage metrics are computed:
   - **sampling_density_ratio**: measures how densely observations are
     spaced within the observed time span (first → last timestamp).
   - **day_coverage_ratio**: measures coverage against the full 24-hour
     day.  Both are needed for a complete assessment.

4. Aggregation status is "complete_day" if ALL of the following hold:
   - day_coverage_ratio >= complete_day_threshold
   - sampling_density_ratio >= sampling_density_threshold
   - at least 2 valid observations exist (for GHI integration)
   Otherwise the status is "partial_day".
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from weather.aws_store import get_weather_observations_range

logger = logging.getLogger(__name__)

# ── Defaults ──────────────────────────────────────────────────────────────────

DEFAULT_EXPECTED_INTERVAL_MINUTES = 60
"""Expected regular sampling interval in minutes.

This is a conservative default assuming hourly AWS transmissions.
Set to a smaller value (e.g. 10) if the AWS station transmits every
10 minutes."""

DEFAULT_MAX_DELTA_HOURS = 1.0
"""Maximum allowed time delta in hours between consecutive observations
for GHI integration. Gaps larger than this are clamped to prevent
inflated daily GHI totals."""

DEFAULT_COMPLETE_THRESHOLD = 0.8
"""day_coverage_ratio at or above which day_status becomes 'complete_day'
(provided sampling_density_ratio also meets its threshold)."""

DEFAULT_SAMPLING_DENSITY_THRESHOLD = 0.8
"""sampling_density_ratio at or above which day_status can become
'complete_day' (provided day_coverage_ratio also meets its threshold)."""

MINUTES_PER_DAY = 24 * 60  # 1440
"""Number of minutes in a full day, used for day_coverage_ratio."""


# ── Public API ────────────────────────────────────────────────────────────────


def aggregate_aws_to_daily(
    db: Session,
    station_id: str,
    target_date: date | str,
    *,
    include_bad: bool = False,
    max_delta_hours: float = DEFAULT_MAX_DELTA_HOURS,
    expected_interval_minutes: int | None = None,
    complete_threshold: float = DEFAULT_COMPLETE_THRESHOLD,
    sampling_density_threshold: float = DEFAULT_SAMPLING_DENSITY_THRESHOLD,
) -> dict[str, Any]:
    """Aggregate AWS realtime observations into daily canonical format.

    Parameters
    ----------
    db : Session
        Active SQLAlchemy database session.
    station_id : str
        Station identifier.
    target_date : date or str (YYYY-MM-DD)
        The calendar date to aggregate.
    include_bad : bool, optional
        If True, observations with quality_flag == "bad" are included in
        statistical calculations (default False).
    max_delta_hours : float, optional
        Maximum allowed delta in hours between consecutive observations
        for GHI time integration (default 1.0). Deltas larger than this
        are clamped.
    expected_interval_minutes : int or None, optional
        Expected regular sampling interval in minutes, used to estimate
        expected observation count for both density and day coverage
        ratios.  None uses DEFAULT_EXPECTED_INTERVAL_MINUTES (default
        None).
    complete_threshold : float, optional
        day_coverage_ratio threshold for "complete_day" status (default 0.8).
    sampling_density_threshold : float, optional
        sampling_density_ratio threshold for "complete_day" status
        (default 0.8).

    Returns
    -------
    dict
        Daily aggregation result with the following keys:

        - status                   (str)   — "success"
        - date                     (str)   — ISO date string
        - station_id               (str)
        - records_total            (int)
        - records_good             (int)
        - records_bad              (int)
        - records_valid_used       (int)   — number of records used for
                                             statistical calculations
        - sampling_density_ratio   (float) — density within observed span
        - day_coverage_ratio       (float) — coverage against full 24h day
        - coverage_ratio           (float) — backward-compat alias for
                                             day_coverage_ratio
        - day_status               (str)   — "complete_day" or "partial_day"
        - aggregation_status       (str)   — backward-compat alias for day_status
        - first_timestamp          (str | None) — ISO timestamp of first obs
        - last_timestamp           (str | None) — ISO timestamp of last obs
        - daily                    (dict)  — aggregated daily metrics:
            - ghi_daily            (float | None)  — kWh/m²
            - ghi_mean             (float | None)  — W/m²
            - ghi_max              (float | None)  — W/m²
            - temperature_mean     (float | None)  — °C
            - temperature_max      (float | None)  — °C
            - temperature_min      (float | None)  — °C
            - humidity_mean        (float | None)  — %
            - wind_speed_mean      (float | None)  — m/s
            - wind_speed_max       (float | None)  — m/s
            - wind_speed_min       (float | None)  — m/s
            - wind_direction_mean  (float | None)  — degrees
            - pressure_mean        (float | None)  — hPa
            - rainfall_sum         (float | None)  — mm
    """
    # ── Parse date ────────────────────────────────────────────────────
    if isinstance(target_date, str):
        target_date = datetime.strptime(target_date, "%Y-%m-%d").date()

    day_start = datetime.combine(target_date, datetime.min.time(), tzinfo=timezone.utc)
    day_end = day_start + timedelta(days=1) - timedelta(seconds=1)

    # ── Fetch observations ────────────────────────────────────────────
    rows = get_weather_observations_range(
        db, station_id=station_id, start=day_start, end=day_end,
    )

    if not rows:
        logger.info(
            "No data for station=%s date=%s", station_id, target_date.isoformat()
        )
        return _empty_result(target_date.isoformat(), station_id)

    records_total = len(rows)

    # ── Separate good vs bad ──────────────────────────────────────────
    good_rows = [r for r in rows if r.quality_flag != "bad"]
    bad_rows = [r for r in rows if r.quality_flag == "bad"]
    records_good = len(good_rows)
    records_bad = len(bad_rows)

    # ── Determine which rows to use for stats ─────────────────────────
    stats_rows = rows if include_bad else good_rows
    records_valid_used = len(stats_rows)

    # ── Compute both coverage metrics ─────────────────────────────────
    sampling_density_ratio = _compute_sampling_density_ratio(
        stats_rows, expected_interval_minutes
    )
    day_coverage_ratio = _compute_day_coverage_ratio(
        stats_rows, expected_interval_minutes
    )

    # ── Aggregation status (requires BOTH ratios + sufficient obs) ────
    day_status = _compute_status(
        day_coverage_ratio=day_coverage_ratio,
        sampling_density_ratio=sampling_density_ratio,
        complete_threshold=complete_threshold,
        sampling_density_threshold=sampling_density_threshold,
        records_valid_used=records_valid_used,
    )

    # ── Timestamps ────────────────────────────────────────────────────
    sorted_rows = sorted(stats_rows, key=lambda r: r.timestamp or datetime.min.replace(tzinfo=timezone.utc))
    first_ts = sorted_rows[0].timestamp if sorted_rows else None
    last_ts = sorted_rows[-1].timestamp if sorted_rows else None
    first_timestamp = first_ts.isoformat() if first_ts else None
    last_timestamp = last_ts.isoformat() if last_ts else None

    # ── Handle empty stats_rows ───────────────────────────────────────
    if not stats_rows:
        logger.info(
            "No good data for station=%s date=%s (include_bad=%s)",
            station_id, target_date.isoformat(), include_bad,
        )
        result = _empty_result(target_date.isoformat(), station_id)
        result["records_total"] = records_total
        result["records_good"] = records_good
        result["records_bad"] = records_bad
        result["records_valid_used"] = 0
        result["sampling_density_ratio"] = round(sampling_density_ratio, 4)
        result["day_coverage_ratio"] = round(day_coverage_ratio, 4)
        result["coverage_ratio"] = result["day_coverage_ratio"]
        result["day_status"] = day_status
        result["aggregation_status"] = day_status
        result["first_timestamp"] = first_timestamp
        result["last_timestamp"] = last_timestamp
        return result

    # ── Time-integrated GHI daily ─────────────────────────────────────
    # Method: left-hand Riemann sum.
    #
    #   ghi_interval_kWh_m² = ghi_W_m²(prev) × delta_hours / 1000
    #
    # where delta_hours = min(actual_hours, max_delta_hours).
    # The last observation has no following interval and does NOT
    # contribute.  This is the simplest and most conservative rule.
    ghi_daily_kwh_m2 = _compute_ghi_daily(stats_rows, max_delta_hours)

    # ── Statistical aggregates ────────────────────────────────────────
    temp_values = [r.temperature for r in stats_rows if r.temperature is not None]
    hum_values = [r.humidity for r in stats_rows if r.humidity is not None]
    ws_values = [r.wind_speed for r in stats_rows if r.wind_speed is not None]
    wd_values = [r.wind_direction for r in stats_rows if r.wind_direction is not None]
    pres_values = [r.pressure for r in stats_rows if r.pressure is not None]
    rain_values = [r.rainfall for r in stats_rows if r.rainfall is not None]
    ghi_values = [r.ghi for r in stats_rows if r.ghi is not None]

    daily: dict[str, Any] = {
        "ghi_daily": round(ghi_daily_kwh_m2, 4) if ghi_daily_kwh_m2 is not None else None,
        "ghi_mean": _safe_mean(ghi_values),
        "ghi_max": _safe_max(ghi_values),
        "temperature_mean": _safe_mean(temp_values),
        "temperature_max": _safe_max(temp_values),
        "temperature_min": _safe_min(temp_values),
        "humidity_mean": _safe_mean(hum_values),
        "wind_speed_mean": _safe_mean(ws_values),
        "wind_speed_max": _safe_max(ws_values),
        "wind_speed_min": _safe_min(ws_values),
        "wind_direction_mean": _safe_mean(wd_values),
        "pressure_mean": _safe_mean(pres_values),
        "rainfall_sum": _safe_sum(rain_values),
    }

    return {
        "status": "success",
        "date": target_date.isoformat(),
        "station_id": station_id,
        "records_total": records_total,
        "records_good": records_good,
        "records_bad": records_bad,
        "records_valid_used": records_valid_used,
        "sampling_density_ratio": round(sampling_density_ratio, 4),
        "day_coverage_ratio": round(day_coverage_ratio, 4),
        "coverage_ratio": round(day_coverage_ratio, 4),  # backward-compat alias
        "day_status": day_status,
        "aggregation_status": day_status,  # backward-compat alias
        "first_timestamp": first_timestamp,
        "last_timestamp": last_timestamp,
        "daily": daily,
    }


# ── Internal helpers ──────────────────────────────────────────────────────────


def _empty_result(date_str: str, station_id: str) -> dict[str, Any]:
    """Return a result structure for days with no observations."""
    return {
        "status": "success",
        "date": date_str,
        "station_id": station_id,
        "records_total": 0,
        "records_good": 0,
        "records_bad": 0,
        "records_valid_used": 0,
        "sampling_density_ratio": 0.0,
        "day_coverage_ratio": 0.0,
        "coverage_ratio": 0.0,
        "day_status": "partial_day",
        "aggregation_status": "partial_day",
        "first_timestamp": None,
        "last_timestamp": None,
        "daily": {
            "ghi_daily": None,
            "ghi_mean": None,
            "ghi_max": None,
            "temperature_mean": None,
            "temperature_max": None,
            "temperature_min": None,
            "humidity_mean": None,
            "wind_speed_mean": None,
            "wind_speed_max": None,
            "wind_speed_min": None,
            "wind_direction_mean": None,
            "pressure_mean": None,
            "rainfall_sum": None,
        },
    }


def _compute_sampling_density_ratio(
    rows: list[Any],
    expected_interval_minutes: int | None = None,
) -> float:
    """Compute sampling density ratio within the observed time span.

    Definition
    ----------
        expected_observations = observed_span_minutes / expected_interval_minutes
        sampling_density_ratio = actual_count / expected_observations

    This measures how densely the observations are spaced *within the
    observed period*.  A value close to 1.0 means the observations are
    tightly packed at the expected interval, even if the observed period
    covers only part of the day.

    If expected_interval_minutes is None, uses the module default
    DEFAULT_EXPECTED_INTERVAL_MINUTES (=60).

    If fewer than 2 observations exist, returns 0.0.
    Clamped to [0.0, 1.0].

    Parameters
    ----------
    rows : list[WeatherObservation]
        Observations for the day.
    expected_interval_minutes : int or None, optional
        Expected regular sampling interval in minutes.  None = default (60).

    Returns
    -------
    float
        Sampling density ratio in [0.0, 1.0].
    """
    if expected_interval_minutes is None:
        expected_interval_minutes = DEFAULT_EXPECTED_INTERVAL_MINUTES

    if len(rows) < 2:
        return 0.0

    timestamps = [r.timestamp for r in rows if r.timestamp is not None]
    if len(timestamps) < 2:
        return 0.0

    time_span_minutes = (max(timestamps) - min(timestamps)).total_seconds() / 60.0
    if time_span_minutes <= 0:
        return 0.0

    expected_count = time_span_minutes / expected_interval_minutes
    if expected_count <= 0:
        return 0.0

    ratio = len(rows) / expected_count
    return max(0.0, min(1.0, ratio))


def _compute_day_coverage_ratio(
    rows: list[Any],
    expected_interval_minutes: int | None = None,
) -> float:
    """Compute coverage ratio against a full 24-hour day.

    Definition
    ----------
        expected_observations = 1440 / expected_interval_minutes
        day_coverage_ratio = actual_count / expected_observations

    This measures how close the actual observation count is to the
    number expected for a complete 24-hour day.  For example, with
    expected_interval_minutes=60, a full day expects 24 observations.
    If only 12 observations exist (e.g. 00:00–11:00), the ratio is
    0.5, correctly reflecting that only half the day is covered.

    If expected_interval_minutes is None, uses the module default
    DEFAULT_EXPECTED_INTERVAL_MINUTES (=60).

    If fewer than 2 observations exist, returns 0.0.
    Clamped to [0.0, 1.0].

    Parameters
    ----------
    rows : list[WeatherObservation]
        Observations for the day.
    expected_interval_minutes : int or None, optional
        Expected regular sampling interval in minutes.  None = default (60).

    Returns
    -------
    float
        Day coverage ratio in [0.0, 1.0].
    """
    if expected_interval_minutes is None:
        expected_interval_minutes = DEFAULT_EXPECTED_INTERVAL_MINUTES

    actual_count = len(rows)
    if actual_count < 1:
        return 0.0

    expected_count = MINUTES_PER_DAY / expected_interval_minutes
    if expected_count <= 0:
        return 0.0

    ratio = actual_count / expected_count
    return max(0.0, min(1.0, ratio))


def _compute_status(
    day_coverage_ratio: float,
    sampling_density_ratio: float,
    complete_threshold: float = DEFAULT_COMPLETE_THRESHOLD,
    sampling_density_threshold: float = DEFAULT_SAMPLING_DENSITY_THRESHOLD,
    records_valid_used: int = 0,
) -> str:
    """Return 'complete_day' or 'partial_day'.

    A day is considered complete only when ALL of the following hold:
    - day_coverage_ratio >= complete_threshold
    - sampling_density_ratio >= sampling_density_threshold
    - at least 2 valid observations exist (needed for GHI integration)

    Otherwise the day is partial.
    """
    if records_valid_used < 2:
        return "partial_day"
    if day_coverage_ratio < complete_threshold:
        return "partial_day"
    if sampling_density_ratio < sampling_density_threshold:
        return "partial_day"
    return "complete_day"


def _compute_ghi_daily(
    stats_rows: list[Any],
    max_delta_hours: float = DEFAULT_MAX_DELTA_HOURS,
) -> float | None:
    """Time-integrate GHI (W/m²) over the day to obtain kWh/m².

    Integration method: **left-hand Riemann sum**.

    GHI is assumed to be piecewise-constant: the value measured at the
    START of each interval holds for the entire duration until the next
    observation.

        ghi_interval_kWh_m² = ghi_W_m²(prev) × delta_hours / 1000

    where ``delta_hours`` is the actual time between consecutive
    observations, clamped to ``max_delta_hours``.  Deltas that are
    zero or negative are skipped as a safety measure.

    The last observation in the day has no following interval and does
    NOT contribute to the total.  This is the simplest and most
    conservative method.

    Parameters
    ----------
    stats_rows : list[WeatherObservation]
        Observations (may be unsorted; will be sorted internally).
    max_delta_hours : float
        Maximum allowed delta in hours. Longer deltas are clamped.

    Returns
    -------
    float or None
        Total daily GHI in kWh/m², or None if fewer than 2 usable
        observations (need at least 2 for any interval).
    """
    # ── Safety sort by timestamp ──────────────────────────────────────
    sorted_rows = sorted(stats_rows, key=lambda r: r.timestamp)

    # ── Filter rows that have both a timestamp and a GHI value ────────
    usable = [
        (r.timestamp, r.ghi)
        for r in sorted_rows
        if r.timestamp is not None and r.ghi is not None
    ]
    if len(usable) < 2:
        # Need at least 2 observations for any interval contribution
        return None

    total_kwh_m2 = 0.0

    for i in range(1, len(usable)):
        prev_ts, prev_ghi = usable[i - 1]
        curr_ts, _curr_ghi = usable[i]

        delta_seconds = (curr_ts - prev_ts).total_seconds()

        # ── Safety: skip zero or negative deltas ──────────────────────
        if delta_seconds <= 0:
            continue

        delta_hours = delta_seconds / 3600.0

        # ── Clamp to max_delta_hours ──────────────────────────────────
        delta_hours = min(delta_hours, max_delta_hours)

        # ── Left-hand Riemann contribution ────────────────────────────
        # Use the GHI at the START of the interval
        total_kwh_m2 += prev_ghi * delta_hours / 1000.0

    return total_kwh_m2


def _safe_mean(values: list[float]) -> float | None:
    """Return mean of list, or None if empty."""
    if not values:
        return None
    return round(sum(values) / len(values), 4)


def _safe_max(values: list[float]) -> float | None:
    """Return max of list, or None if empty."""
    return round(max(values), 4) if values else None


def _safe_min(values: list[float]) -> float | None:
    """Return min of list, or None if empty."""
    return round(min(values), 4) if values else None


def _safe_sum(values: list[float]) -> float | None:
    """Return sum of list, or None if empty."""
    return round(sum(values), 4) if values else None