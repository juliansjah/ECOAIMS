# Report 6G — Final Closure for Stages 6C–6F

## Status
Stages 6C through 6F are completed.

## Summary
CNN-LSTM was successfully integrated as a candidate model into the backend comparison endpoint and frontend comparison charts. Candidate ranking, promotion readiness, and rollback safety documentation were completed.

## Stage 6C
CNN-LSTM candidate was integrated into the supply comparison endpoint and frontend charts.

Backend:
- CNN-LSTM candidate artifacts available.
- Comparison endpoint returns status ok.
- CNN-LSTM columns are available.

Frontend:
- CNN-LSTM Candidate trace added to PV, WT, and Total charts.
- Trace is hidden by default using legendonly.
- No production display change.

## Stage 6D
Candidate ranking audit was completed.

Ranking by Total RMSE:
1. EnsembleWeightedAverage
2. Bi-LSTM
3. CNN-LSTM
4. LSTM
5. Transformer
6. DLinear Archived
7. TCN

## Stage 6E
Candidate promotion readiness study was completed.

Conclusion:
- Bi-LSTM is the strongest future promotion candidate.
- CNN-LSTM is the secondary future promotion candidate.
- No candidate should replace EnsembleWeightedAverage at this stage.

## Stage 6F
Promotion safety checklist and rollback plan were completed.

Rollback target:
- EnsembleWeightedAverage

## Final Decision
No production promotion is approved.

Production remains:
- EnsembleWeightedAverage

Candidate shortlist:
1. Bi-LSTM
2. CNN-LSTM

## Final Conclusion
Stages 6C–6F are closed. The system remains production-safe, with candidate models available for comparison and future controlled promotion study.
