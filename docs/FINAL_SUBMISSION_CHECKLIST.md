# Final Submission Checklist

## Project Freeze Status
- [x] Backend (BE) status: **FROZEN** at 6H/7D
- [x] Frontend (FE) status: **FROZEN** at 6H/7D
- [x] Demand forecasting status: **FROZEN** at 7D (TFT as top performer, no production promotion)
- [x] Model selection freeze: **FINAL** (TFT, XGBoost, GRU nominated; Hybrid CNN-LSTM and Seasonal Naive failed; TCN and DLinear evaluated only)

## Important Git Commits / Tags
- [ ] Verify `demand-7d-advanced-complete` tag exists
- [ ] Verify `demand-7c-sequential-complete` tag exists
- [ ] Verify `demand-7b-baseline-complete` tag exists
- [ ] Verify `git log --oneline` shows project milestone commits

## Final Deliverables Directory
- [ ] Check `FINAL_DELIVERABLES/` folder exists
- [ ] Verify final report files are present
- [ ] Verify final presentation materials are present
- [ ] Confirm no temporary files in FINAL_DELIVERABLES

## Main Final Documentation Files
- [x] `docs/FINAL_PROJECT_DECISION_7D.md` — official final decision document
- [x] `docs/PROJECT_EXECUTION_HISTORY_UP_TO_7D.md` — full technical execution history
- [ ] `demand_forecasting/docs/report_7d_advanced_demand_models.md` — 7D advanced results
- [ ] `demand_forecasting/docs/report_6h_final_be_fe_closure.md` — BE/FE final integration
- [ ] `demand_forecasting/docs/report_6h_gru_final_ranking_closure.md` — GRU 7C results

## Main Final Artifacts
- [ ] `demand_forecasting/artifacts/demand_model_leaderboard.csv` — final leaderboard (10 models)
- [ ] `demand_forecasting/artifacts/metrics/metrics_tft.json` — TFT 7D performance
- [ ] `demand_forecasting/artifacts/metrics/metrics_xgboost.json` — XGBoost baseline
- [ ] `demand_forecasting/artifacts/metrics/metrics_gru.json` — GRU sequential candidate
- [ ] `demand_forecasting/artifacts/metrics/metrics_hybrid_cnn_lstm.json` — Hybrid CNN-LSTM evaluated
- [ ] `supply_forecasting/artifacts/benchmarking_summary.json` — supply benchmarking
- [ ] `docs/MODEL_VALIDATION_LOG.md` — backend validation compliance log

## Backend Runtime Verification
- [ ] Backend can start via `python3 app.py` without errors
- [ ] Backend API endpoints respond to health checks
- [ ] Database connections verified
- [ ] No recent source code changes in `api/` or `ai_models/`
- [ ] No recent changes to launcher scripts

## Frontend Verification
- [ ] Frontend Dash v-4 deployment is accessible
- [ ] Frontend correctly points to backend at `http://127.0.0.1:8008`
- [ ] Chart integrations for supply/demand forecasting are functional
- [ ] No recent FE source code changes in `app/` or visualization components

## Model Freeze Verification
- [ ] TFT model weights and metadata unchanged
- [ ] XGBoost baseline model weights unchanged
- [ ] GRU sequential model weights unchanged
- [ ] No retraining executed since 7D freeze
- [ ] All model artifacts in `demand_forecasting/artifacts/metrics/` are read-only

## Backup Checklist
- [ ] Full repository backup created before final submission
- [ ] `FINAL_DELIVERABLES/` folder backed up
- [ ] Database backup created
- [ ] Artifact folders backed up: `demand_forecasting/artifacts/`, `supply_forecasting/artifacts/`

## What Cannot Be Changed After This Point
- ⛔ Application source code in `api/`, `ai_models/`, `app/`, `utils/`
- ⛔ Frontend deployment and visualization components
- ⛔ Launcher scripts (`run_backend.sh`, `start-be.sh`, etc.)
- ⛔ Model artifact files and JSON metrics
- ⛔ Database schema and historical data
- ⛔ Git tags and commit history
- ⛔ Final decision documents and core documentation

## Sign-Off
- [ ] All checklist items verified
- [ ] No uncommitted changes in source directories
- [ ] Final git commit: `git log --oneline -n 1` recorded
- [ ] Approval for final submission given
- [ ] Ready to proceed with dissertation Chapter 4 and final submission
