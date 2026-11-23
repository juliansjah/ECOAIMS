Task: Fix 2 isu teknis pasca Fase 2 — CSV quoting & status_original pada EnsembleWeightedAverage

- [ ] Read current CSV file and loader_leaderboard.py to understand existing state
- [ ] Fix 1: Rewrite supply_model_leaderboard.csv with csv.QUOTE_ALL
- [ ] Verify Fix 1 with CSV parsing check
- [ ] Fix 2: Add status_original to _load_ensemble_production() in loader_leaderboard.py
- [ ] Run smoke test: pytest tests/test_supply_metrics_integrity.py -v
- [ ] Confirm both issues resolved
