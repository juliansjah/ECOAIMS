#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

PYTHON_BIN=""
if [[ -x "${PROJECT_DIR}/.venv/bin/python" ]]; then
  PYTHON_BIN="${PROJECT_DIR}/.venv/bin/python"
elif [[ -x "${PROJECT_DIR}/venv/bin/python" ]]; then
  PYTHON_BIN="${PROJECT_DIR}/venv/bin/python"
else
  PYTHON_BIN="python"
fi

cd "${PROJECT_DIR}"
# Skip tests that require tensorflow (not installed in default .venv)
"${PYTHON_BIN}" -m pytest -q \
  --ignore=tests/test_qa_scorecard_fastapi.py \
  --ignore=tests/test_reports_bundle_cli.py \
  --ignore=tests/test_soc_guardrails.py
