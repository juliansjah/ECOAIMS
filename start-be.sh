#!/usr/bin/env bash
# =============================================================================
#  start-be.sh — ECOAIMS Backend Multi-Mode Launcher (Local)
#
#  Usage:
#    ./start-be.sh [api|dash] [stop|status|logs]
#
#  MODE API (default):
#    ./start-be.sh               — start FastAPI backend (uvicorn)
#    ./start-be.sh api           — start FastAPI backend (uvicorn)
#    ./start-be.sh api stop      — matikan FastAPI backend
#    ./start-be.sh api status    — cek status FastAPI backend
#    ./start-be.sh api logs      — tail -f log FastAPI backend
#
#  MODE DASH:
#    ./start-be.sh dash          — start Dash dashboard (app.py)
#    ./start-be.sh dash stop     — matikan Dash dashboard
#    ./start-be.sh dash status   — cek status Dash dashboard
#    ./start-be.sh dash logs     — tail -f log Dash dashboard
#
#  Environment overrides:
#    PORT=8008  HOST=127.0.0.1  LOG_FILE=.run/backend.log
# =============================================================================
set -euo pipefail

# ── Konfigurasi ──────────────────────────────────────────────────────────────
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${PROJECT_DIR}"

# Default mode
MODE="${1:-api}"

# Warna / Emoji helper ─────────────────────────────────────────────────────
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m' # No Color

info()  { echo -e "${CYAN}ℹ️  ${NC}$*"; }
ok()    { echo -e "${GREEN}✅ ${NC}$*"; }
warn()  { echo -e "${YELLOW}⚠️  ${NC}$*"; }
err()   { echo -e "${RED}❌ ${NC}$*" >&2; }
die()   { err "$@"; exit 1; }
header(){ echo -e "\n${BOLD}━━━ $* ━━━${NC}\n"; }

# ── Mode-specific config ─────────────────────────────────────────────────────

case "$MODE" in
  api)
    HOST="${HOST:-127.0.0.1}"
    PORT="${PORT:-8008}"
    APP_MODULE="${APP_MODULE:-api.qa_scorecard_fastapi:app}"
    LOG_DIR="${LOG_DIR:-${PROJECT_DIR}/.run}"
    LOG_FILE="${LOG_FILE:-${LOG_DIR}/backend.log}"
    VENV_DIR="${VENV_DIR:-${PROJECT_DIR}/.venv}"
    PYTHON_BIN="${VENV_DIR}/bin/python"
    ;;
  dash)
    HOST="${HOST:-127.0.0.1}"
    PORT="${PORT:-8050}"
    LOG_DIR="${LOG_DIR:-${PROJECT_DIR}/.run}"
    LOG_FILE="${LOG_FILE:-/tmp/ecoaims_backend.log}"
    VENV_DIR="${VENV_DIR:-${PROJECT_DIR}/.venv}"
    PYTHON_BIN="${VENV_DIR}/bin/python"
    APP_FILE="app.py"
    ;;
  stop|status|logs|-h|--help|help)
    # Backward compatibility: tanpa mode, assume api
    MODE="api"
    HOST="${HOST:-127.0.0.1}"
    PORT="${PORT:-8008}"
    APP_MODULE="${APP_MODULE:-api.qa_scorecard_fastapi:app}"
    LOG_DIR="${LOG_DIR:-${PROJECT_DIR}/.run}"
    LOG_FILE="${LOG_FILE:-${LOG_DIR}/backend.log}"
    VENV_DIR="${VENV_DIR:-${PROJECT_DIR}/.venv}"
    PYTHON_BIN="${VENV_DIR}/bin/python"
    ;;
  *)
    die "Mode tidak dikenali: $MODE. Gunakan: api atau dash"
    ;;
esac

# ── Fungsi bantu ─────────────────────────────────────────────────────────────

# Cek apakah suatu PID masih hidup
pid_alive() {
  local pid="$1"
  [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null
}

# Baca PID dari proses di port target
find_process_pid() {
  lsof -ti "tcp:${PORT}" -sTCP:LISTEN 2>/dev/null | head -1 || true
}

# ── API MODE Functions ───────────────────────────────────────────────────────

# Matikan proses uvicorn
kill_existing_api() {
  header "🔪 Mematikan proses uvicorn di port ${PORT}"

  local pids
  pids=$(lsof -ti "tcp:${PORT}" -sTCP:LISTEN 2>/dev/null || true)

  if [[ -z "$pids" ]]; then
    ok "Tidak ada proses uvicorn di port ${PORT}."
    return 0
  fi

  # Pkill semua uvicorn (per project) agar bersih
  if pgrep -f "uvicorn.*api\.qa_scorecard_fastapi" >/dev/null 2>&1; then
    warn "Mematikan semua proses uvicorn project ini dengan pkill..."
    pkill -f "uvicorn.*api\.qa_scorecard_fastapi" 2>/dev/null || true
  fi

  # Pastikan dengan lsof (hard kill)
  local remaining
  remaining=$(lsof -ti "tcp:${PORT}" -sTCP:LISTEN 2>/dev/null || true)
  if [[ -n "$remaining" ]]; then
    warn "Port ${PORT} masih terpakai — kill -9 ..."
    echo "$remaining" | xargs kill -9 2>/dev/null || true
  fi

  # Tunggu port benar-benar kosong (maks 10 detik)
  info "Menunggu port ${PORT} kosong..."
  local waited=0
  while lsof -ti "tcp:${PORT}" -sTCP:LISTEN 2>/dev/null | grep -q .; do
    sleep 0.5
    waited=$((waited + 1))
    if [[ $waited -ge 20 ]]; then
      die "Gagal membebaskan port ${PORT} setelah 10 detik."
    fi
  done

  ok "Port ${PORT} kosong dan siap digunakan."
}

check_venv() {
  header "🔍 Memeriksa virtual environment"

  if [[ ! -d "$VENV_DIR" ]]; then
    die "Virtual environment tidak ditemukan di ${VENV_DIR}. Buat dulu: python3 -m venv .venv"
  fi

  if [[ ! -x "$PYTHON_BIN" ]]; then
    die "Python binary tidak ditemukan di ${PYTHON_BIN}. Coba: python3 -m venv --upgrade .venv"
  fi

  # Cek apakah uvicorn terinstal
  if ! "$PYTHON_BIN" -c "import uvicorn" 2>/dev/null; then
    die "uvicorn tidak terinstal. Jalankan: ${VENV_DIR}/bin/pip install uvicorn"
  fi

  # Cek apakah app module bisa diimport (dry-run tanpa menjalankan server)
  if ! "$PYTHON_BIN" -c "import api.qa_scorecard_fastapi" 2>/dev/null; then
    warn "Modul 'api.qa_scorecard_fastapi' belum bisa di-import. Mungkin dependensi belum di-install."
    warn "Lanjutkan tetap dicoba, tapi siap-siap error..."
  fi

  local venv_python_version
  venv_python_version=$("$PYTHON_BIN" --version 2>&1)
  ok "Virtual environment: ${VENV_DIR} (${venv_python_version})"
}

ensure_log_dir() {
  mkdir -p "$LOG_DIR"
  touch "$LOG_FILE"
}

start_uvicorn() {
  header "🚀 Menjalankan FastAPI backend"

  local url="http://${HOST}:${PORT}"
  local start_ts
  start_ts=$(date '+%Y-%m-%d %H:%M:%S')

  info "App      : ${APP_MODULE}"
  info "Host     : ${HOST}"
  info "Port     : ${PORT}"
  info "Reload   : aktif"
  info "Log      : ${LOG_FILE}"
  info "Mulai    : ${start_ts}"
  echo ""

  # Jalankan di background, stdout + stderr dialihkan ke log file
  env PYTHONUNBUFFERED=1 \
    "$PYTHON_BIN" -m uvicorn "$APP_MODULE" \
      --host "$HOST" \
      --port "$PORT" \
      --reload \
      --log-level info \
      >> "$LOG_FILE" 2>&1 &

  local pid="$!"
  info "PID      : ${pid}"

  # Tunggu sebentar lalu cek apakah proses masih hidup
  sleep 2
  if ! pid_alive "$pid"; then
    die "Backend gagal start dalam 2 detik. Cek log: ${LOG_FILE}"
  fi

  ok "Backend berjalan di ${url}  (PID ${pid})"
}

check_contract() {
  header "📋 Memeriksa contract (startup-info)"

  local url="http://${HOST}:${PORT}"
  local max_retries=12
  local retry=0

  while [[ $retry -lt $max_retries ]]; do
    if curl -sf "${url}/startup-info" > /dev/null 2>&1; then
      break
    fi
    retry=$((retry + 1))
    sleep 2.5
  done

  if [[ $retry -ge $max_retries ]]; then
    warn "Backend tidak merespon endpoint /startup-info dalam 30 detik."
    warn "Cek log untuk detail: ${LOG_FILE}"
    echo ""
    tail -20 "$LOG_FILE" 2>/dev/null || true
    return 1
  fi

  info "Mengambil /startup-info ..."
  local startup_json
  startup_json=$(curl -sf "${url}/startup-info" 2>/dev/null || echo '{}')

  echo ""
  echo -e "${CYAN}━━━ Startup Info ━━━${NC}"
  echo "$startup_json" | python3 -m json.tool 2>/dev/null || echo "$startup_json"
  echo ""

  info "Mengambil /contracts/index ..."
  local contracts_json
  contracts_json=$(curl -sf "${url}/contracts/index" 2>/dev/null || echo '{}')

  echo ""
  echo -e "${CYAN}━━━ Contracts Index ━━━${NC}"
  echo "$contracts_json" | python3 -m json.tool 2>/dev/null || echo "$contracts_json"
  echo ""

  ok "Contract verifikasi selesai."
}

# ── DASH MODE Functions ──────────────────────────────────────────────────────

kill_existing_dash() {
  header "🔪 Mematikan proses Dash di port ${PORT}"

  # Kill proses di port 8050
  local pids
  pids=$(lsof -ti "tcp:${PORT}" -sTCP:LISTEN 2>/dev/null || true)

  if [[ -n "$pids" ]]; then
    warn "Mematikan proses di port ${PORT}..."
    echo "$pids" | xargs kill -9 2>/dev/null || true
  fi

  # Kill proses app.py
  if pgrep -f "python.*app\.py" >/dev/null 2>&1; then
    warn "Mematikan proses python app.py..."
    pkill -f "python.*app\.py" 2>/dev/null || true
  fi

  # Tunggu port benar-benar kosong
  info "Menunggu port ${PORT} kosong..."
  local waited=0
  while lsof -ti "tcp:${PORT}" -sTCP:LISTEN 2>/dev/null | grep -q .; do
    sleep 0.5
    waited=$((waited + 1))
    if [[ $waited -ge 20 ]]; then
      die "Gagal membebaskan port ${PORT} setelah 10 detik."
    fi
  done

  ok "Port ${PORT} kosong dan siap digunakan."
}

start_dash() {
  header "🚀 Menjalankan Dash dashboard"

  local url="http://${HOST}:${PORT}"
  local start_ts
  start_ts=$(date '+%Y-%m-%d %H:%M:%S')

  info "App      : ${APP_FILE}"
  info "Host     : ${HOST}"
  info "Port     : ${PORT}"
  info "Mode     : production (no debug, no reloader)"
  info "Log      : ${LOG_FILE}"
  info "Mulai    : ${start_ts}"
  echo ""

  # Jalankan app.py di background dengan env production
  env PYTHONUNBUFFERED=1 \
      FLASK_ENV=production \
      DASH_DEBUG=0 \
      DASH_USE_RELOADER=0 \
      HOST="${HOST}" \
      PORT="${PORT}" \
    "$PYTHON_BIN" "$APP_FILE" \
      >> "$LOG_FILE" 2>&1 &

  local pid="$!"
  info "PID      : ${pid}"

  # Tunggu sebentar lalu cek apakah proses masih hidup
  sleep 3
  if ! pid_alive "$pid"; then
    die "Dash gagal start dalam 3 detik. Cek log: ${LOG_FILE}"
  fi

  ok "Dash berjalan di ${url}  (PID ${pid})"
}

check_dash_health() {
  header "📋 Memeriksa Dash health"

  local url="http://${HOST}:${PORT}"
  local max_retries=10
  local retry=0

  # Coba akses /__runtime (Dash internal endpoint)
  while [[ $retry -lt $max_retries ]]; do
    if curl --max-time 5 -sf "${url}/__runtime" > /dev/null 2>&1; then
      break
    fi
    retry=$((retry + 1))
    sleep 2
  done

  if [[ $retry -ge $max_retries ]]; then
    warn "Dash tidak merespon /__runtime dalam 20 detik."
    warn "Cek log untuk detail: ${LOG_FILE}"
    echo ""
    tail -20 "$LOG_FILE" 2>/dev/null || true
    return 1
  fi

  ok "Dash merespon di ${url}"
}

# ── Command handlers ─────────────────────────────────────────────────────────

status_cmd() {
  local pid
  pid=$(find_process_pid)
  if [[ -n "$pid" ]]; then
    local url="http://${HOST}:${PORT}"
    local proc_info
    proc_info=$(ps -p "$pid" -o pid,comm,lstart 2>/dev/null | tail -1 || echo "$pid")
    echo ""
    echo -e "${GREEN}✅ ${MODE} mode sedang berjalan${NC}"
    echo -e "   PID   : ${pid}"
    echo -e "   URL   : ${url}"
    echo -e "   Proses: ${proc_info}"
    echo -e "   Log   : ${LOG_FILE}"
    echo ""
    
    if curl --max-time 5 -sf "${url}/" > /dev/null 2>&1; then
      ok "Endpoint / merespon."
    else
      warn "Endpoint / tidak merespon (masih starting atau error)."
    fi
  else
    echo ""
    echo -e "${YELLOW}⚠️  ${MODE} mode tidak berjalan.${NC}"
    echo ""
  fi
}

stop_cmd() {
  header "🛑 Mematikan ${MODE} mode"
  if [[ "$MODE" == "api" ]]; then
    kill_existing_api
  else
    kill_existing_dash
  fi
  ok "${MODE} mode dihentikan."
}

logs_cmd() {
  if [[ ! -f "$LOG_FILE" ]]; then
    die "Log file belum ada: ${LOG_FILE}"
  fi
  exec tail -n "${TAIL:-100}" -f "$LOG_FILE"
}

usage() {
  cat <<EOF
╔══════════════════════════════════════════════════════════════╗
║           ECOAIMS Backend Multi-Mode Launcher                ║
╚══════════════════════════════════════════════════════════════╝

Usage:
  ./$(basename "$0") [api|dash] [stop|status|logs]

MODE API (FastAPI/uvicorn - port 8008):
  ./$(basename "$0")              — start API backend (default)
  ./$(basename "$0") api          — start API backend
  ./$(basename "$0") api stop     — stop API backend
  ./$(basename "$0") api status   — check API status
  ./$(basename "$0") api logs     — tail API logs

MODE DASH (Dash dashboard - port 8050):
  ./$(basename "$0") dash         — start Dash dashboard
  ./$(basename "$0") dash stop    — stop Dash dashboard
  ./$(basename "$0") dash status  — check Dash status
  ./$(basename "$0") dash logs    — tail Dash logs

Examples:
  ./start-be.sh                   # start API (default)
  ./start-be.sh api               # start API
  ./start-be.sh dash              # start Dash
  ./start-be.sh dash stop         # stop Dash
  TAIL=50 ./start-be.sh dash logs # tail 50 lines

Environment:
  HOST          (default: 127.0.0.1)
  PORT          (api: 8008, dash: 8050)
  LOG_DIR       (default: .run/ or /tmp/)
  LOG_FILE      (api: .run/backend.log, dash: /tmp/ecoaims_backend.log)

EOF
}

# ── Main ─────────────────────────────────────────────────────────────────────

# Parse command
CMD="${2:-}"

# Handle backward compatibility: ./start-be.sh stop
if [[ "$MODE" == "stop" || "$MODE" == "status" || "$MODE" == "logs" ]]; then
  CMD="$MODE"
  MODE="api"
fi

case "$CMD" in
  stop )
    stop_cmd
    ;;
  status )
    status_cmd
    ;;
  logs )
    logs_cmd
    ;;
  -h|--help|help )
    usage
    ;;
  "" )
    # Start mode
    if [[ "$MODE" == "api" ]]; then
      kill_existing_api
      check_venv
      ensure_log_dir
      start_uvicorn
      check_contract
      header "🎯 FastAPI Backend siap — Selamat bekerja!"
      echo -e "   ${GREEN}URL : http://${HOST}:${PORT}${NC}"
      echo -e "   ${CYAN}Log : ${LOG_FILE}${NC}"
      echo -e "   ${YELLOW}Gunakan: ./$(basename "$0") api logs  untuk ikuti log${NC}"
      echo ""
    elif [[ "$MODE" == "dash" ]]; then
      kill_existing_dash
      ensure_log_dir
      start_dash
      check_dash_health
      header "🎯 Dash Dashboard siap — Selamat bekerja!"
      echo -e "   ${GREEN}URL : http://${HOST}:${PORT}${NC}"
      echo -e "   ${CYAN}Log : ${LOG_FILE}${NC}"
      echo -e "   ${YELLOW}Gunakan: ./$(basename "$0") dash logs  untuk ikuti log${NC}"
      echo ""
    fi
    ;;
  * )
    err "Perintah tidak dikenali: $CMD"
    usage
    exit 1
    ;;
esac