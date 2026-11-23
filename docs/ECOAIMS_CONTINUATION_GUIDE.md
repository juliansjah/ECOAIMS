# ECOAIMS CONTINUATION GUIDE

## 1. Tujuan dokumen
Panduan ini dirancang untuk developer baru atau tim penerus yang harus melanjutkan proyek ECOAIMS Backend v-4 tanpa melanggar batas freeze. Fokusnya adalah memetakan apa yang selesai, apa yang boleh disentuh, apa yang tidak boleh, dan bagaimana memahami repo dengan cepat.

## 2. Apa yang sudah selesai dan frozen
### Domain yang selesai
- **Supply Forecasting**: model dan API selesai, frozen.
- **Demand Forecasting**: model, ensemble, endpoint selesai, frozen.
- **BMS Bridge**: read-only BMS status endpoint selesai.
- **Precooling / LAEOPF**: engine constraint-based selesai.
- **Precooling AI advisory**: advisory layer selesai.
- **Optimization advisory**: minimal aggregation selesai.
- **Documentation**: final closure, demo checklist, deliverables index selesai.

### Technical status
- Backend FastAPI sudah production-ready.
- Semua endpoint dan route untuk demo final telah diverifikasi.
- Model retraining tidak dilakukan; model artifacts disimpan terpisah.
- Tidak ada code reuse atau refactor besar yang diperbolehkan setelah closure.

## 3. Apa yang advisory-only / read-only / human-in-the-loop
- `POST /api/v5/precooling/ai-decision` — **advisory-only**.
- `GET /api/bms/summary` — **read-only** BMS telemetry.
- `POST /api/v5/optimization/advisory/advisory` — **advisory-only**.
- `GET /api/v5/optimization/advisory/status` — status advisory.
- `POST /api/optimizer/dispatch` — async dispatch job, sebaiknya tidak diubah tanpa branch terpisah.
- `GET /api/models/status` — meta-status model availability.
- Semua rekomendasi harus mengindikasikan `human_approval_required` jika diperlukan.

## 4. Komponen yang aman disentuh berikutnya
### Prioritas aman
1. **Dokumentasi**: `docs/`, `README_BE.md`, `EXECUTIVE_SUMMARY.md`.
2. **Monitoring / observability**: logger, runtime metrics, scripts.
3. **Run scripts**: `Makefile`, `docker-compose.yml`, `start-be.sh`, `run_backend.sh`.
4. **Demo checklist**: `docs/ECOAIMS_DEMO_RUNTIME_CHECKLIST.md`, `docs/ECOAIMS_FINAL_RUNTIME_REHEARSAL.md`.
5. **Repository hygiene**: dokumentasi audit, `docs/REPO_HYGIENE_*`.
6. **Non-core helper utilities**: `utils/`, `scripts/`, `examples/`.

### Komponen aman untuk peningkatan minor
- menambahkan logging/metrics tanpa mengubah logika bisnis.
- memperbaiki dokumentasi endpoint atau README.
- menambahkan skrip validasi data non-mandatory.
- memperbarui konfigurasi environment jika dokumentasi menyertainya.

## 5. Komponen yang jangan disentuh sembarangan
- `precooling/` engine logic, terutama constraint dan schedule computation.
- `api/routes/precooling_ai_api.py` dan `api/routes/optimization_advisory_api.py`.
- `backend/optimization_adapter.py` dan aggregator 5 sumber.
- `battery/` dan BMS reading pipeline.
- `demand_forecasting/` produksi model, terutama hasil final.
- `supply_forecasting/` produksi model.
- `models/` artifacts dan manifest yang sudah di-freeze.
- `api/app_factory.py` route registration kritis.
- `api/routes/__init__.py` import router.
- `docs/ECOAIMS_FINAL_CLOSURE_DECISION.md` dan final closure docs.

## 6. Cara memahami repo dengan cepat
1. Baca `README_BE.md` untuk ringkasan backend, endpoint, dan perintah run.
2. Baca `EXECUTIVE_SUMMARY.md` untuk status akhir dan rekomendasi high-level.
3. Baca `docs/ECOAIMS_FINAL_CLOSURE_DECISION.md` untuk batas freeze dan keputusan final.
4. Baca `docs/ECOAIMS_FINAL_RUNTIME_REHEARSAL.md` untuk hasil runtime verifikasi terakhir.
5. Baca `docs/ECOAIMS_FINAL_DELIVERABLES_INDEX.md` untuk peta artefak dan dokumentasi.
6. Baca `docs/OPTIMIZATION_ADVISORY_FINAL_STATUS.md` dan `docs/PRECOOLING_AI_STRATEGY.md` untuk domain advisory.

## 7. Folder penting dan fungsi tiap folder
- `api/`: FastAPI app, routers, schema contract.
- `backend/`: service layer, aggregator, optimization adapter.
- `battery/`: BMS bridge dan telemetry logic.
- `demand_forecasting/`: model training artefak, dokumentasi, status audit.
- `forecasting/`: utilities forecasting umum.
- `optimizer/`: optimizer dispatch, MILP-related support.
- `precooling/`: precooling engine dan scheduling.
- `supply_forecasting/`: model supply forecasting.
- `dashboard/`: integrasi FE docs dan dashboard readme.
- `docs/`: katalog dokumentasi, audit, status, closure.
- `tests/`: regresi, verification, phase reports.
- `models/`: model metadata dan checkpoint / manifest.
- `outputs/`: laporan hasil, comprehensive output.
- `Makefile`, `docker-compose.yml`, `Dockerfile`: run/build orchestration.

## 8. Dokumen mana yang wajib dibaca dulu
1. `README_BE.md`
2. `EXECUTIVE_SUMMARY.md`
3. `docs/ECOAIMS_FINAL_CLOSURE_DECISION.md`
4. `docs/ECOAIMS_FINAL_RUNTIME_REHEARSAL.md`
5. `docs/ECOAIMS_FINAL_DELIVERABLES_INDEX.md`
6. `docs/OPTIMIZATION_ADVISORY_FINAL_STATUS.md`
7. `docs/PRECOOLING_AI_STRATEGY.md`
8. `docs/BMS_INTEGRATION_MAP.md`
9. `docs/PRECOOLING_ENDPOINT_VERIFICATION.md`
10. `docs/FINAL_SUBMISSION_CHECKLIST.md`

## 9. Urutan paling aman untuk melanjutkan pengembangan
```mermaid
flowchart TD
    A[Mulai dari Dokumentasi] --> B[Verifikasi status current build]
    B --> C[Setup environment & jalankan backend]
    C --> D[Verifikasi endpoint utama]
    D --> E[Sentuh modul non-kritis: logger / metrics / docs]
    E --> F[Jika diperlukan, cabang baru untuk domain besar]
    F --> G[Review final closure sebelum merge]
```

### Langkah yang disarankan
1. **Buat branch baru** untuk semua perubahan non-dokumentasi.
2. **Jangan** langsung ubah `precooling/`, `backend/optimization_adapter.py`, atau `api/routes/*` kritis.
3. Mulai dari perbaikan doc/readme dan runtime observability.
4. Jika ingin menambahkan fitur, pilih area non-kritis atau extension yang tidak memengaruhi kontrak route.
5. Lakukan verifikasi ulang dengan `docs/ECOAIMS_FINAL_RUNTIME_REHEARSAL.md`.

## 10. Risiko teknis dan area sensitif
### Risiko kritis
- **BMS read-only**: penyentuhan langsung pada `battery/` atau route BMS dapat mengubah behavior kritis.
- **Precooling constraints**: `precooling/` memiliki banyak hard constraint; perubahan kecil bisa merusak safety.
- **Optimization advisory**: aggregator 5 sumber rentan terhadap endpoint unavailable.
- **Model availability**: `GET /api/models/status` menentukan fallback; perubahan di sini bisa memengaruhi banyak route.
- **Auth / route registration**: `api/app_factory.py` dan router import sangat sensitif.

### Area sensitif
- `api/routes/optimizer_*` dan `backend/` dispatch logic.
- `demand_forecasting/` model artifacts, karena disimpan sebagai final artifacts.
- `supply_forecasting/` implementasi model.
- `docs/ECOAIMS_FINAL_*` karena menandakan freeze state.

## 11. Checklist onboarding developer baru
- [ ] Baca `README_BE.md` dan `EXECUTIVE_SUMMARY.md`.
- [ ] Jalankan backend lokal via `make run-api API_PORT=8008` atau `python -m uvicorn api.qa_scorecard_fastapi:app --reload`.
- [ ] Verifikasi `GET /health`, `GET /api/startup-info`, `GET /api/contracts/index`.
- [ ] Baca `docs/ECOAIMS_FINAL_CLOSURE_DECISION.md`.
- [ ] Baca `docs/ECOAIMS_FINAL_RUNTIME_REHEARSAL.md`.
- [ ] Baca `docs/ECOAIMS_FINAL_DELIVERABLES_INDEX.md`.
- [ ] Identifikasi folder domain dan file utama.
- [ ] Jangan ubah kode sebelum membuat branch baru.
- [ ] Selalu review `docs/FINAL_SUBMISSION_CHECKLIST.md` sebelum penggabungan.

## 12. Quick start verification commands
```bash
# Aktifkan venv dan jalankan backend
source .venv/bin/activate
make run-api API_PORT=8008

# Verifikasi endpoint utama
curl -s http://127.0.0.1:8008/health
curl -s http://127.0.0.1:8008/api/bms/summary
curl -s http://127.0.0.1:8008/api/v5/precooling/health
curl -s http://127.0.0.1:8008/api/v5/optimization/advisory/status
```

## 13. Diagram code structure map
```mermaid
flowchart TB
    API[api/] --> APP[api/app_factory.py]
    APP --> ROUTES[api/routes/]
    ROUTES --> OPT[api/routes/optimization_advisory_api.py]
    ROUTES --> PRE[api/routes/precooling_ai_api.py]
    ROUTES --> BMS[api/routes/bms_bridge.py]
    ROUTES --> FORE[api/routes/supply_predictions.py]
    BACK[backend/] --> OPTADJ[backend/optimization_adapter.py]
    BACK --> ANOM[backend/anomaly_detector.py]
    PRECO[precooling/] --> ENG[precooling/engine]
    DEMAND[demand_forecasting/] --> DMODEL[demand models]
    SUP[supply_forecasting/] --> SMODEL[supply models]
    BTRY[battery/] --> BMSLOG[bms logic]
    API --> BACK
    BACK --> PRECO
    BACK --> DEMAND
    BACK --> SUP
    BACK --> BTRY
```

## 14. Dokumentasi tambahan untuk rujukan
- `docs/ECOAIMS_FINAL_CLOSURE_DECISION.md`
- `docs/ECOAIMS_FINAL_RUNTIME_REHEARSAL.md`
- `docs/ECOAIMS_FINAL_DELIVERABLES_INDEX.md`
- `docs/PRECOOLING_AI_STRATEGY.md`
- `docs/OPTIMIZATION_ADVISORY_FINAL_STATUS.md`
- `docs/BMS_INTEGRATION_MAP.md`
- `docs/PRECOOLING_ENDPOINT_VERIFICATION.md`
- `README_BE.md`

## 15. Konfirmasi batas kerja
> Tidak ada code yang diubah dalam pembuatan dokumen ini.
> Fokus hanya dokumentasi, tidak ada fitur baru, tidak ada refactor, tidak ada runtime logic yang disentuh.
