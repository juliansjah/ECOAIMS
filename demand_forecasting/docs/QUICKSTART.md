# ECOAIMS Quickstart (Kanonik FastAPI + Dashboard)

Target: developer baru bisa menjalankan sistem dalam 5–10 menit.

## 1) Prasyarat
- Python 3.12.x
- macOS/Linux/Windows

## 2) Install dependency
```bash
python -m venv venv
./venv/bin/pip install -r requirements.txt
./venv/bin/pip install -r requirements-dev.txt
```

Alternatif cepat:
```bash
make install
```

## 3) Jalankan backend kanonik (FastAPI)
```bash

```
- Default: `http://127.0.0.1:8008`
- Entrypoint kanonik: `api.qa_scorecard_fastapi:app`

## 4) Jalankan frontend kanonik (Dash)
```bash
make run-dashboard
```
- Default: `http://127.0.0.1:8050`

## 5) Env var utama
- `ECOAIMS_API_BASE_URL` (default: `http://127.0.0.1:8008`)make run-api

Contoh:
```bash
ECOAIMS_API_BASE_URL=http://127.0.0.1:8008 make run-dashboard
```

## 6) Port default resmi
- FastAPI (kanonik): `8008`
- Dashboard (Dash): `8050`

## 7) Jalankan quality gate (wajib sebelum merge)
```bash
make check
```
Menjalankan: lint (ruff) + pytest + audit-callbacks + smoke (non-browser).

## 8) Jalankan smoke test
Non-browser smoke (ringan, masuk quality gate):
```bash
make smoke
```

Browser smoke (opsional, untuk sanity check UI):
```bash
make deps-ui
make browser-smoke
```

## 9) Cara menghentikan proses
- Proses foreground: `Ctrl-C`
- Jika port bentrok, hentikan proses yang listen:
  - `lsof -nP -iTCP:8008 -sTCP:LISTEN`
  - `lsof -nP -iTCP:8050 -sTCP:LISTEN`

## 10) Catatan legacy path (tidak direkomendasikan)
- Flask settings service: `api/settings_flask_api.py` adalah legacy/compatibility only (bukan source of truth).
- HTTP scorecard server: `scripts/run_scorecard_api.py` adalah legacy/compatibility only.

## Baseline freeze
- Branch: `baseline/stable-fastapi-dashboard`
- Tag: `baseline-fastapi-stable-v1`
- Guardrail utama: jalankan `make check` sebelum perubahan besar.
