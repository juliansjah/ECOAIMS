# Report 6F — Promotion Safety Checklist & Rollback Plan

## Purpose
This report defines the safety checklist and rollback plan required before any candidate forecasting model can be promoted to production.

This stage is documentation-only. No production model, manifest, leaderboard, API contract, endpoint behavior, artifact routing, or frontend default visualization is changed.

## Current Production State
The current production model remains EnsembleWeightedAverage.

## Candidate Promotion Context
Based on Stage 6D and 6E, Bi-LSTM is the strongest non-production candidate and CNN-LSTM is the second strongest non-production candidate. No candidate currently justifies replacing EnsembleWeightedAverage. GRU is unavailable and excluded from promotion consideration.

## Promotion Candidates
The only candidates eligible for future promotion study are Bi-LSTM and CNN-LSTM.

## Go / No-Go Checklist
A candidate may proceed only if it has complete prediction artifacts, metrics JSON, summary JSON, stable row alignment, no required missing columns, no unexpected null values, no train-test leakage, and documented PV, WT, and Total metrics.

A candidate may replace production only if it outperforms EnsembleWeightedAverage or provides a justified scientific or operational advantage that outweighs lower metric performance.

At the current stage, no candidate satisfies this production replacement condition.

## Backend Readiness
Before promotion, backend must verify that startup is ready, comparison endpoint returns status ok, candidate model appears in candidate_models, candidate columns are present, manifest update is intentional, leaderboard update is intentional, and git status is clean before and after promotion commit.

## Frontend Readiness
Before promotion, frontend must verify that forecasting callback compiles successfully, candidate trace is visible in comparison chart, unavailable candidates do not break charts, and UI behavior is validated manually.

## Files That May Be Changed During Future Promotion
Controlled future promotion may change only production manifest, production leaderboard, supply prediction routing, documented production artifact pointers, and promotion audit report.

## Files That Must Not Be Changed Without Explicit Approval
Do not change model training scripts, raw datasets, historical candidate artifacts, previous audit reports, unrelated API routes, unrelated frontend callbacks, or archived DLinear artifacts without explicit approval.

## Rollback Plan
If a promoted candidate fails validation, rollback must restore production_model to EnsembleWeightedAverage, production artifact pointers to EnsembleWeightedAverage artifacts, leaderboard production ranking to EnsembleWeightedAverage, comparison endpoint availability, and frontend chart stability.

Rollback should use git revert rather than manual edits whenever possible.

Rollback validation must include backend startup check, comparison endpoint check, production manifest check, frontend compile check, and git clean status.

## Current Decision
No production promotion is approved in Stage 6F.

The approved decision is to keep EnsembleWeightedAverage as production, keep Bi-LSTM as primary future promotion candidate, keep CNN-LSTM as secondary future promotion candidate, and require explicit go/no-go review before any production switch.

## Final Conclusion
Stage 6F establishes the safety and rollback framework for any future candidate model promotion. No production behavior is changed.
