#!/usr/bin/env bash
# start_backend_safe.sh — Matikan proses di port 8008, lalu jalankan backend dengan --reload
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

cd "${PROJECT_DIR}"

echo "[1/3] Mematikan proses di port 8008..."
lsof -ti :8008 | xargs kill -9 2>/dev/null || true
sleep 1

echo "[2/3] Mengaktifkan virtual environment..."
PYTHON_BIN=""
if [[ -x "${PROJECT_DIR}/.venv/bin/python" ]]; then
  PYTHON_BIN="${PROJECT_DIR}/.venv/bin/python"
elif [[ -x "${PROJECT_DIR}/venv/bin/python" ]]; then
  PYTHON_BIN="${PROJECT_DIR}/venv/bin/python"
else
  echo "ERROR: Tidak menemukan virtual environment di .venv/ atau venv/"
  exit 1
fi

echo "[3/3] Menjalankan backend di http://127.0.0.1:8008 ..."
echo "     Tekan Ctrl+C untuk berhenti."
echo ""
exec "${PYTHON_BIN}" -m uvicorn api.qa_scorecard_fastapi:app \
  --host 127.0.0.1 \
  --port 8008 \
  --reload
