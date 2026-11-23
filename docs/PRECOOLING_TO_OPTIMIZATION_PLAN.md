# Precooling → Optimization Plan — ECOAIMS

Date: 2026-05-31

Purpose
- Describe how Precooling AI recommendations feed into the existing Optimization tab and pipelines without taking direct control.

1. Principle
- Precooling AI outputs are advisory: `start_precooling_at`, `stop_precooling_at`, `recommended_precooling_target`, plus economic and RE utilization estimates.
- The Optimization tab ingests these advisories as additional constraints / warm-start hints, not as mandatory actuation commands.

2. Integration flow (high level)
- Precooling AI (service) exposes an API or produces messages (e.g., saved JSON artifact) using the IO contract.
- Optimization tab / optimizer pipeline reads advisory as input for dispatch optimization, e.g. treat `recommended_precooling_target` as a soft target with a weight derived from `comfort_readiness_score` and `confidence`.
- Optimizer produces final schedule that satisfies hard constraints and returns schedule to `precooling` engine for validation and enforcement.

3. Recommended implementation roadmap (phased)
- Phase A (design & contract): finalize IO contract and small adapter in `precooling/config_store.py` to hold advisory artifacts.
- Phase B (offline validation): run batch simulations to verify predicted gains vs baseline; no runtime changes.
- Phase C (read-only runtime): expose advisory endpoint `/api/precooling/advisory` read-only; Optimization tab can query it.
- Phase D (soft integration): optimizer accepts advisory as warm-start; present UI toggle in Optimization tab to enable/disable advisory influence.

4. Weighting & safety
- Advisory influence is parameterized by `confidence` and `comfort_readiness_score`.
- Default optimizer behavior: treat advisory as a soft objective with low-medium weight until validated in field tests.

5. Minimal code adapters (no runtime patches now)
- `precooling/config_store.py`: add read-only storage for last advisory artifact (JSON) and timestamp.
- `api/routes`: add a read-only route to fetch last advisory if needed (only if design requires; keep read-only and optional).

6. Testing & validation
- Simulation harness to compare baseline vs advisory-assisted optimizer across representative days.
- Acceptance criteria: no violation of hard constraints; non-negative RE_utilization_gain on average; occupant comfort metric within agreed bounds.


