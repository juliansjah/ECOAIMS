# Optimization Implementation Phase Plan — ECOAIMS

Date: 2026-05-31

Purpose
- Outline phased implementation roadmap from design to validated production operation.

---

## 1. Phase 0 (Current): Design & Contract Finalization

**Duration:** Now (design-first)  
**Scope:** NO code changes; documentation & architecture only

- ✅ Define Optimization orchestration strategy
- ✅ Specify I/O contract (inputs/outputs)
- ✅ Define decision policy (approval levels, fallback)
- ✅ Outline phased implementation plan (this doc)

**Deliverables:**
- Strategy doc
- IO contract doc
- Decision policy doc
- Implementation roadmap (this file)

**Exit criteria:**
- All stakeholders (design, BMS, Precooling, FE) approve documents
- No conflicts with frozen BMS / Precooling demo paths

---

## 2. Phase 1: Offline Simulation & Validation

**Duration:** 4–6 weeks (estimated)  
**Scope:** Build light-weight simulation; validate advisory output without runtime control

### 2.1 Setup
- Create lightweight Optimization simulator (Python + NumPy, no TensorFlow yet)
- Ingest historical data (Supply forecasts, Demand, Battery state, weather)
- Implement objective functions: RE utilization, cost, comfort margin
- Implement hard constraints checker

### 2.2 Validation
- Run batch simulations across 50–100 representative days
- Compare Optimization-advised plans vs. baseline (no optimization)
- Measure: RE gain, cost savings, comfort compliance, battery cycle count

### 2.3 Artifacts
- Simulation report: sensitivity to forecast errors, constraint conflicts
- Calibrated weights: RE preference, cost weight, comfort margin priority
- Fallback threshold: when is recommendation confidence too low?

### 2.4 Code artifacts (minimal)
- New module: `optimization/orchestrator.py` (core logic)
- New module: `optimization/simulator.py` (batch analysis)
- New data: `models/optimization_weights.json` (calibrated parameters)
- **NO runtime API; NO database changes; NO FE changes**

**Exit criteria:**
- Simulations show non-negative RE gain on average
- Comfort compliance ≥ 99% (no violations)
- Battery cycle count realistic (no aggressive oscillation)
- All stakeholders review & approve simulation report

---

## 3. Phase 2: Read-Only Runtime Integration

**Duration:** 4–6 weeks  
**Scope:** Expose Optimization output as read-only advisory via API; Optimization tab can query but not execute

### 3.1 Backend infrastructure
- Add read-only endpoint: `GET /api/v5/optimization/advisory`
  - Input: forecasts, state (already available from Supply/Demand modules)
  - Output: JSON per IO contract
  - No database writes; artifacts cached in memory or temp file
- Create `optimization/config_store.py` to hold advisory state (read-only copy)
- Add tracing: log all Optimization recommendations with confidence, risk scores

### 3.2 Optimization tab UI
- Display advisory recommendation (not executable yet)
- Show: precooling timing, battery recommendation, risk scores, explanation
- Allow user to inspect: "What if I change occupancy?" (re-run simulation in UI, not actual execution)
- **NO controls that modify HVAC or battery yet**

### 3.3 Data pipeline
- Integrate Supply forecast summary (from `supply_forecasting/` module)
- Integrate Demand forecast summary (from `demand_forecasting/` module)
- Integrate Precooling AI advisory (from `precooling/` module advisory endpoint)
- Integrate BMS battery state (via existing BMS bridge)

### 3.4 Code artifacts
- New endpoint: `api/routes/optimization_advisory.py`
- New module: `optimization/runtime.py` (real-time orchestrator)
- Config update: `optimization/config_store.py` with advisory storage
- **NO changes to BMS, Precooling demo, or FE business logic**

**Exit criteria:**
- Endpoint returns valid JSON per IO contract
- Optimization tab can query and display advisory
- No runtime errors over 48-hour continuous operation
- Confidence scores match Phase 1 simulation calibration

---

## 4. Phase 3: Soft Integration with Precooling Engine

**Duration:** 4–8 weeks  
**Scope:** Precooling engine can ingest Optimization advisory as optional warm-start; human approval required before execution

### 4.1 Precooling engine modification
- Precooling engine reads Optimization advisory endpoint (same as Optimization tab)
- If advisory.confidence > threshold: use as warm-start for candidate generation
- Else: ignore and proceed with default strategy
- **Precooling engine retains final veto** on all HVAC commands

### 4.2 Decision policy implementation
- Build approval UI in Optimization tab:
  - "Review & Approve" button (promotes to Precooling engine)
  - "Reject" button (triggers fallback)
  - Override controls: adjust occupancy, tariff, risk tolerance
- Implement Rule 2.1–2.5 from Decision Policy doc
- Add audit log: who approved, when, what recommendation

### 4.3 Handoff data format
- Optimization → Precooling: JSON per contract (subset: precooling_recommendation, expected_RE_utilization, etc.)
- Precooling validates and acknowledges receipt
- If rejected by Precooling: Optimization notified; logs discrepancy for future calibration

### 4.4 Code artifacts
- Update `precooling/api.py`: add logic to consume Optimization advisory
- Update `api/routes/precooling_api.py`: add optional warm-start parameter
- Add `optimization/approval_workflow.py` for human approval state machine
- Update Optimization tab UI with approval controls
- **FE changes limited to Optimization tab; BMS & Precooling demo paths untouched**

**Exit criteria:**
- Optimization advisory successfully flows to Precooling engine without errors
- Human approval workflow tested with representative scenarios
- Precooling engine can accept or reject advice without crashing
- 2–4 weeks field trial with human operators

---

## 5. Phase 4: Battery Dispatch Integration (Future, Optional)

**Duration:** TBD  
**Scope:** BMS can ingest Optimization battery recommendation as advisory (not yet implemented)

- Similar pattern to Precooling integration
- BMS retains full override authority
- Optimization recommends discharge/charge timing; BMS executes if safe
- **Deferred pending Phase 3 success & BMS team readiness**

---

## 6. Phase 5: Closed-Loop Optimization (Future, Autonomous Mode)

**Duration:** TBD  
**Scope:** Optimization output promoted to automatic execution (high confidence, human review optional)

- Enabled only after 6–12 months of Phase 3 field data
- Risk-based auto-execution: low-risk recommendations (comfort_risk < 0.1) execute without approval
- High-risk recommendations still require approval
- **Requires safety review, liability assessment, regulatory approval**

---

## 7. Phased Feature Roadmap (Summary)

| Phase | Duration | Features | Risk Level |
|-------|----------|----------|-----------|
| 0 | Now | Design, contract, no code | None |
| 1 | 4–6 wk | Simulation, offline validation | Low |
| 2 | 4–6 wk | Read-only advisory API, UI display | Low |
| 3 | 4–8 wk | Soft integration with Precooling, human approval | Low-Medium |
| 4 | TBD | Battery dispatch advisory (optional) | Medium |
| 5 | TBD | Closed-loop autonomous execution | Medium-High |

---

## 8. Risk & Contingency

### Risk: Forecast errors cause suboptimal recommendations
- Mitigation: Phase 1 validates sensitivity; Phase 2 adds explainability
- Fallback: Operator can manually override; system reverts to conservative mode

### Risk: Optimization output conflicts with hard constraints
- Mitigation: Phase 1 ensures hard constraints are never violated
- Fallback: Decision policy triggers fallback mode; user alerted

### Risk: Integration with Precooling engine causes latency or crash
- Mitigation: Phase 2/3 extensive testing; optional warm-start (can be ignored)
- Fallback: Precooling engine disables advisory consumption; uses default strategy

---

## 9. Success Criteria

### Phase 1
- Simulations show ≥10% RE utilization gain vs. baseline (without violating comfort)
- Comfort compliance 100% (no violations across test cases)
- Forecast error sensitivity documented

### Phase 2
- Advisory API responds in <100ms
- Optimization tab correctly displays recommendations
- Zero runtime crashes over 48-hour trial

### Phase 3
- Operator approves 80%+ of recommendations (indicates relevance)
- Approved recommendations deliver predicted RE gain (±10%)
- No safety incidents
- BMS and Precooling engine logs show no conflicts

---

## 10. Code Inventory: What's New vs. Existing

### Already exists (reuse):
- Supply forecasting module
- Demand forecasting module
- BMS bridge / battery state API
- Precooling engine (demo frozen)
- Config store infrastructure

### Needs new contract:
- Optimization I/O schema (defined in IO contract doc)

### Needs new code (Phase 1+):
- `optimization/orchestrator.py` — core optimization logic
- `optimization/simulator.py` — batch simulation harness
- `optimization/runtime.py` — real-time orchestrator
- `optimization/approval_workflow.py` — decision approval state machine
- `api/routes/optimization_advisory.py` — read-only advisory endpoint
- `optimization/config_store.py` — advisory state storage

### Needs UI changes (Phase 2+):
- Optimization tab: add advisory display + approval controls
- FE integration: minor (no BMS/Precooling/core system changes)

---

## 11. Communication & Stakeholders

### Approval path
- Design → BMS team (battery dispatch impact)
- Design → Precooling team (precooling advisory handoff)
- Design → Facility ops (human workflow impact)
- Design → FE team (Optimization tab UI)

### Checkpoint reviews
- End of Phase 1: Simulation results
- End of Phase 2: API integration test
- End of Phase 3: Field trial results + operator feedback

