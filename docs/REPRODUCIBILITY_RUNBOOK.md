# Reproducibility Runbook

## Overview
Dokumen ini menjelaskan cara menjalankan ulang dan memverifikasi komponen penting proyek ECOAIMS setelah freeze di 7D. Semua langkah dirancang untuk verifikasi tanpa modifikasi source code, retraining model, atau perubahan artifact.

## Backend Start / Stop

### Start Backend
```bash
cd "/Users/juliansyah/Documents/UNDIP/Disertasi/4_Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_BE v-4"
python3 app.py
```
Backend akan berjalan di `http://127.0.0.1:8008`.

### Stop Backend
Tekan `Ctrl+C` di terminal yang menjalankan backend.

Alternatiif untuk background process:
```bash
ps aux | grep "python3 app.py" | grep -v grep
kill -9 <PID>
```

### Verify Backend Status
```bash
curl http://127.0.0.1:8008/api/health
```
Respons yang diharapkan: `{"status": "ok"}` atau similar health indicator.

## Frontend Start / Stop

### Start Frontend
Frontend Dash v-4 biasanya terintegrasi dengan backend atau berjalan sebagai proses terpisah.

```bash
cd "/Users/juliansyah/Documents/UNDIP/Disertasi/4_Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_BE v-4"
python3 app.py  # Frontend mungkin berjalan sebagai bagian dari app.py atau script terpisah
```

Atau jika ada script FE terpisah:
```bash
bash start-fe.sh  # jika ada
```

### Verify Frontend Connectivity
Frontend harus dapat mengakses backend di `http://127.0.0.1:8008`.

Periksa browser console untuk error connections atau verifikasi endpoint calls:
```bash
curl http://127.0.0.1:8008/api/forecasting/demand
```

## Runtime Checks

### Verify Backend Model Endpoints
```bash
# Check TFT model endpoint
curl http://127.0.0.1:8008/api/forecasting/demand?model=TFT

# Check XGBoost baseline
curl http://127.0.0.1:8008/api/forecasting/demand?model=XGBoost

# Check GRU sequential
curl http://127.0.0.1:8008/api/forecasting/demand?model=GRU
```

### Check Process Health
```bash
# List running processes
ps aux | grep python3 | grep app.py

# Monitor CPU/Memory
top -p <PID>
```

### Verify Database Connectivity
Tergantung pada database yang digunakan (check `api/database.py`):
```bash
# Example untuk SQLite
sqlite3 demand_forecasting/db/ecoaims.db ".tables"

# Example untuk PostgreSQL
psql -d ecoaims -c "\dt"
```

## Demand Forecasting Final Artifacts

### Location of Final Leaderboard
- **File**: `demand_forecasting/artifacts/demand_model_leaderboard.csv`
- **Purpose**: Final leaderboard reconciling models dari 7B/7C/7D
- **Model count**: 10 final models

### Check Leaderboard Content
```bash
cd "/Users/juliansyah/Documents/UNDIP/Disertasi/4_Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_BE v-4"
head -20 demand_forecasting/artifacts/demand_model_leaderboard.csv
```

### Location of 7D Advanced Report
- **File**: `demand_forecasting/docs/report_7d_advanced_demand_models.md`
- **Purpose**: Dokumentasi hasil tahap 7D dengan TFT sebagai top performer
- **Key finding**: TFT memenuhi ASHRAE threshold dan melewati gate 7D

### Check TFT Metrics
```bash
cat demand_forecasting/artifacts/metrics/metrics_tft.json | python3 -m json.tool
```

### Check XGBoost Baseline Metrics
```bash
cat demand_forecasting/artifacts/metrics/metrics_xgboost.json | python3 -m json.tool
```

### Check GRU Sequential Metrics
```bash
cat demand_forecasting/artifacts/metrics/metrics_gru.json | python3 -m json.tool
```

### Check Hybrid CNN-LSTM (Failed Model)
```bash
cat demand_forecasting/artifacts/metrics/metrics_hybrid_cnn_lstm.json | python3 -m json.tool
```

## Model Freeze Status

**IMPORTANT**: Semua model di tahap 7D adalah **candidate-only** atau **evaluated-only**. Tidak ada model baru yang dipromosikan ke production status dalam dokumentasi saat ini.

- **TFT**: nominated as top performer advanced architecture
- **XGBoost**: certified as best tabular baseline
- **GRU**: nominated as best lightweight sequential candidate
- **Hybrid CNN-LSTM**: evaluated, FAILED (tidak memenuhi ASHRAE)
- **Seasonal Naive**: evaluated, FAILED (tidak memenuhi ASHRAE)
- **TCN** dan **DLinear**: evaluated only, not promoted

Production masih menggunakan `EnsembleWeightedAverage` di supply forecasting backend.

## Verify Artifact Integrity

### Check File Integrity
```bash
# Verify leaderboard file
ls -lh demand_forecasting/artifacts/demand_model_leaderboard.csv

# Verify all metrics JSON files
ls -lh demand_forecasting/artifacts/metrics/*.json

# Verify benchmarking summary
ls -lh supply_forecasting/artifacts/benchmarking_summary.json
```

### Verify No Recent Changes to Artifacts
```bash
# Check modification timestamps (harus lama, tidak ada perubahan setelah 7D)
stat demand_forecasting/artifacts/demand_model_leaderboard.csv
stat demand_forecasting/artifacts/metrics/metrics_tft.json

# Git history should show freeze at 7D
git log --oneline -- demand_forecasting/artifacts/ | head -10
```

## Troubleshooting

### Backend tidak start
- Periksa Python version: `python3 --version` (harus Python 3.8+)
- Periksa dependencies: `pip list | grep -E "flask|fastapi|torch|tensorflow"`
- Periksa port 8008 tidak terpakai: `lsof -i :8008`
- Lihat full error di terminal output atau check logs di `logs/` folder

### Frontend tidak terkoneksi ke backend
- Verify backend sedang running: `curl http://127.0.0.1:8008/api/health`
- Check frontend console untuk CORS errors
- Verify backend endpoint configuration di FE code
- Periksa firewall/network settings

### Model endpoint returns error
- Verify model artifact file ada: `ls -lh demand_forecasting/artifacts/metrics/metrics_*.json`
- Check model loader code di `ai_models/forecasting.py` atau `ai_models/modeling.py`
- Verify model weights file di artifact folder tidak corrupted
- Check logs untuk error detail

### Database connection error
- Verify database service sedang running
- Check credentials di `api/database.py`
- Verify database file atau database server accessible

## Verification After Reproduction

Setelah semua komponen running, lakukan check final:

1. **Backend Health**: `curl http://127.0.0.1:8008/api/health` → OK
2. **Model Endpoints**: Test TFT, XGBoost, GRU endpoints → Responses valid
3. **Frontend Load**: Browser dapat load UI → Charts functional
4. **Leaderboard Access**: `demand_forecasting/artifacts/demand_model_leaderboard.csv` readable → 10 models present
5. **Artifact Integrity**: Semua metrics JSON files present dan valid → No recent changes

## Important Notes

- **Model Freeze**: Tidak ada retraining sejak 7D freeze. Semua model dalam status read-only.
- **No Production Promotion**: Meskipun TFT adalah top performer, produksi tetap menggunakan `EnsembleWeightedAverage` tanpa perubahan baru.
- **FE Frozen**: Frontend tidak ada perubahan development sejak 6H. Hanya endpoint validation yang telah dilakukan.
- **BE Frozen**: Backend tetap dalam status 6H/7D. Tidak ada perubahan kode atau endpoint baru.

Jika ada ketidaksesuaian, referensi ke dokumen final decision dan execution history sebelum membuat perubahan.
