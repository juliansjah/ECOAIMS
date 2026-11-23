# Optimization Decision Policy — ECOAIMS

Date: 2026-05-31

Purpose
- Specify when Optimization output is advisory (for human review), when it requires explicit override, and when it can flow directly to downstream systems.

---

## 1. Decision Flow & Authorization Levels

### Level 1: Optimization produces recommendation
- Status: **DRAFT** (not yet approved)
- UI: Show in Optimization tab; highlight risks; explain reasoning
- Human action: Review, modify parameters if needed, or reject

### Level 2: Human reviews & approves
- Status: **APPROVED** (human signed off)
- UI: "Approved" indicator; ready to promote
- Precooling engine: Can ingest as warm-start / soft target

### Level 3: Promote to schedule (if conditions allow)
- Status: **ACTIVE** (executing)
- Precooling engine: Validates against hard constraints; enforces final schedule
- BMS: Receives battery dispatch advisory; applies if consistent with safety limits

---

## 2. Specific Decision Rules

### Rule 2.1: Comfortable recommendation (low risk)
- **Trigger:** comfort_risk_score < 0.1 AND health_risk_score < 0.1 AND battery_risk_score < 0.2 AND recommendation_confidence > 0.8
- **Decision:** recommendation_strength = "strong"
- **Action:** Can be promoted to Precooling engine with high confidence
- **Human override:** Optional (convenient, not required for safety)

### Rule 2.2: Moderate risk recommendation
- **Trigger:** 0.1 ≤ comfort_risk_score < 0.3 OR battery_risk_score ≥ 0.5
- **Decision:** recommendation_strength = "moderate"
- **Action:** Requires human approval before Precooling engine processes
- **Human override:** Encouraged; recommend user review trade-off explanation

### Rule 2.3: High-risk or infeasible recommendation
- **Trigger:** comfort_risk_score ≥ 0.3 OR health_risk_score ≥ 0.3 OR recommendation_confidence < 0.6 OR fallback_needed = true
- **Decision:** recommendation_strength = "weak"
- **Action:** **REQUIRES EXPLICIT HUMAN APPROVAL** to promote; cannot auto-execute
- **Fallback:** If human rejects, trigger fallback mode: minimal precooling, maintain comfort, conservative battery dispatch
- **Notification:** Alert user to review; may indicate forecast error or conflicting constraints

### Rule 2.4: Precooling advisory acceptance
- **Trigger:** precooling_advisory present AND accept_precooling_advisory = true AND comfort_risk < 0.2
- **Decision:** Accept Precooling AI recommendation
- **Action:** Modify energy plan to accommodate precooling window
- **Human override:** Can reject if occupancy schedule changes or facility event overrides

### Rule 2.5: Battery dispatch recommendation
- **Trigger:** expected_battery_discharge_kwh > 0 (recommend discharge)
- **Decision:** battery_risk_score determines confidence
- **Action:** 
  - If battery_risk_score < 0.3: recommend to BMS as advisory
  - If battery_risk_score ≥ 0.3: flag for human review; BMS must explicitly approve
- **BMS override:** BMS retains final veto; never forced to discharge below soc_min_safe or above soc_max_safe

---

## 3. Human Override Scenarios

### Scenario A: Change occupancy
- **User action:** "Facility is empty today" (override occupancy_schedule)
- **Optimization response:** Recompute with relaxed comfort constraints; precooling becomes optional, not required
- **Output:** Plan may shift to full RE charging instead of comfort prep

### Scenario B: Extreme weather / forecast revision
- **Trigger:** Forecast error detected; outdoor temp forecast changes by >5°C mid-horizon
- **Optimization response:** Mark existing plan as stale; recompute with new forecast
- **Output:** May indicate recommendation_confidence drops; user notified

### Scenario C: Emergency / maintenance
- **User action:** "Maintenance window: no HVAC 10:00-11:00"
- **Optimization response:** Add hard constraint; recompute; may indicate infeasibility
- **Output:** May recommend extended precooling before or aggressive cooling after

### Scenario D: Battery near limits
- **Trigger:** SOC approaches soc_max_safe or soc_min_safe
- **Optimization response:** Discharge or charge recommendation may be overridden by BMS
- **Output:** Optimization shows "Limited by battery state"; user reviews alternative plan

---

## 4. Fallback Mode

### When fallback is triggered
- Comfort risk ≥ 0.3, OR
- Forecast error detected, OR
- Human rejects Optimization output

### Fallback behavior
- **Precooling:** Conservative (maintain floor temp, no aggressive targeting)
- **Battery:** Don't discharge unless tariff is extremely high (cost-driven)
- **HVAC:** Maintain occupancy comfort only; no load-shifting or RE optimization
- **Duration:** Until forecast refreshes and Optimization recomputes with higher confidence

### User notification
- Dashboard shows: "Fallback mode active — limited optimization available"
- Reason + estimated recovery time

---

## 5. Handoff to Precooling Engine

### Upon approval (Level 2 → Level 3)

1. Extract recommended precooling window from Optimization output
2. Pass to Precooling engine as `warm_start` input (not mandatory command)
3. Precooling engine validates:
   - Is recommended target compatible with hard constraints?
   - Is timing compatible with occupancy?
   - Are HVAC operational limits respected?
4. If valid: Precooling engine incorporates into candidate generation
5. If invalid: Precooling engine logs warning; proceeds with default strategy

### Data format for handoff
```json
{
  "source": "optimization_orchestration",
  "precooling_advice": {
    "start_utc": "2026-05-31T06:30:00Z",
    "stop_utc": "2026-05-31T07:45:00Z",
    "target_c": 23.5,
    "confidence": 0.85,
    "cost_benefit_rp": 125000
  },
  "energy_context": {
    "re_available_kwh": 45.2,
    "battery_available_kwh": 12.0,
    "tariff_period": "low"
  }
}
```

---

## 6. Monitoring & Continuous Improvement

### Post-execution analysis
- Track: Did approved plan actually deliver expected RE gain / cost savings?
- If not: Update forecast calibration, adjust model weights

### User feedback loop
- Log human overrides: when and why did user reject Optimization recommendation?
- Use to improve future confidence scoring

