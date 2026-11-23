#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

RUN_DIR="${RUN_DIR:-$ROOT/.run}"
VENV_DIR="${VENV_DIR:-$ROOT/.venv}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
ENV_FILE="${ENV_FILE:-$RUN_DIR/backend.env}"

API_APP="${API_APP:-api.qa_scorecard_fastapi:app}"
API_HOST="${API_HOST:-0.0.0.0}"
API_PORT="${API_PORT:-8008}"
UVICORN_WORKERS="${UVICORN_WORKERS:-1}"
UVICORN_LOG_LEVEL="${UVICORN_LOG_LEVEL:-info}"
ECOAIMS_DISABLE_LIVE_ENERGY_FILE="${ECOAIMS_DISABLE_LIVE_ENERGY_FILE:-1}"

PID_FILE="$RUN_DIR/backend.pid"
LOG_FILE="$RUN_DIR/backend.log"

die() {
  printf '%s\n' "$*" >&2
  exit 1
}

ensure_venv() {
  if [[ ! -x "$VENV_DIR/bin/python" ]]; then
    "$PYTHON_BIN" -m venv "$VENV_DIR"
  fi
}

install_deps() {
  ensure_venv
  "$VENV_DIR/bin/python" -m pip install -U pip setuptools wheel
  "$VENV_DIR/bin/python" -m pip install -r requirements.txt
  "$VENV_DIR/bin/python" -m pip install -r requirements-dev.txt
  "$VENV_DIR/bin/python" -m pip install -e .
}

pid_running() {
  local pid="$1"
  [[ -n "$pid" ]] || return 1
  kill -0 "$pid" >/dev/null 2>&1
}

read_pid() {
  if [[ -f "$PID_FILE" ]]; then
    tr -d '[:space:]' <"$PID_FILE" || true
  fi
}

load_env_file() {
  if [[ -f "$ENV_FILE" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "$ENV_FILE"
    set +a
  fi
}

bootstrap_env() {
  mkdir -p "$RUN_DIR"
  umask 077
  local tmp_file
  tmp_file="$ENV_FILE.tmp"

  shell_quote() {
    local s="$1"
    s="${s//\'/\'\"\'\"\'}"
    printf "'%s'" "$s"
  }

  local auth_secret
  local admin_salt
  local admin_hash
  auth_secret="$("$PYTHON_BIN" -c 'import secrets; print(secrets.token_urlsafe(48))')"
  admin_salt="$("$PYTHON_BIN" -c 'import secrets; print(secrets.token_urlsafe(16))')"
  admin_hash="$(ADMIN_SALT="$admin_salt" "$PYTHON_BIN" -c 'import base64,hashlib,os; iters=310000; salt=os.environ["ADMIN_SALT"]; pw="Admin3C041M5"; dk=hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt.encode("utf-8"), iters); print("pbkdf2_sha256$%d$%s$%s" % (iters, salt, base64.urlsafe_b64encode(dk).decode("ascii").rstrip("=")))')"

  {
    printf '%s\n' "ECOAIMS_AUTH_SECRET=$(shell_quote "$auth_secret")"
    printf '%s\n' "ECOAIMS_ADMIN_USERNAME=$(shell_quote "AdminECOAIMS")"
    printf '%s\n' "ECOAIMS_ADMIN_PASSWORD_SALT=$(shell_quote "$admin_salt")"
    printf '%s\n' "ECOAIMS_ADMIN_PASSWORD_HASH=$(shell_quote "$admin_hash")"
  } >"$tmp_file"

  chmod 600 "$tmp_file" || true
  mv -f "$tmp_file" "$ENV_FILE"
  chmod 600 "$ENV_FILE" || true
  printf '%s\n' "env persisted to $ENV_FILE"
}

start() {
  mkdir -p "$RUN_DIR"
  load_env_file

  local existing_pid
  existing_pid="$(read_pid || true)"
  if [[ -n "${existing_pid:-}" ]] && pid_running "$existing_pid"; then
    die "backend sudah jalan (pid=$existing_pid). Gunakan: $0 status | $0 restart"
  fi

  ensure_venv
  if ! "$VENV_DIR/bin/python" -c "import uvicorn" >/dev/null 2>&1; then
    install_deps
  fi

  : >>"$LOG_FILE"

  env \
    PYTHONUNBUFFERED=1 \
    ECOAIMS_DISABLE_LIVE_ENERGY_FILE="$ECOAIMS_DISABLE_LIVE_ENERGY_FILE" \
    "$VENV_DIR/bin/python" -m uvicorn "$API_APP" \
      --host "$API_HOST" \
      --port "$API_PORT" \
      --workers "$UVICORN_WORKERS" \
      --log-level "$UVICORN_LOG_LEVEL" \
      --proxy-headers \
      --forwarded-allow-ips "*" \
      >>"$LOG_FILE" 2>&1 &

  local pid="$!"
  printf '%s\n' "$pid" >"$PID_FILE"
  sleep 0.4

  if ! pid_running "$pid"; then
    die "backend gagal start. Cek log: $LOG_FILE"
  fi

  printf '%s\n' "backend started pid=$pid url=http://${API_HOST}:${API_PORT}"
}

stop() {
  local pid
  pid="$(read_pid || true)"
  if [[ -z "${pid:-}" ]]; then
    printf '%s\n' "backend tidak ada pidfile ($PID_FILE)."
    return 0
  fi
  if ! pid_running "$pid"; then
    rm -f "$PID_FILE"
    printf '%s\n' "backend sudah berhenti (pid=$pid)."
    return 0
  fi

  kill -TERM "$pid" >/dev/null 2>&1 || true
  for _ in {1..60}; do
    if ! pid_running "$pid"; then
      rm -f "$PID_FILE"
      printf '%s\n' "backend stopped (pid=$pid)."
      return 0
    fi
    sleep 0.2
  done

  kill -KILL "$pid" >/dev/null 2>&1 || true
  rm -f "$PID_FILE"
  printf '%s\n' "backend killed (pid=$pid)."
}

status() {
  local pid
  pid="$(read_pid || true)"
  if [[ -z "${pid:-}" ]]; then
    printf '%s\n' "backend: stopped (no pidfile)"
    return 0
  fi
  if pid_running "$pid"; then
    printf '%s\n' "backend: running pid=$pid url=http://${API_HOST}:${API_PORT} log=$LOG_FILE"
  else
    printf '%s\n' "backend: stopped (stale pidfile pid=$pid)"
    return 1
  fi
}

logs() {
  mkdir -p "$RUN_DIR"
  : >>"$LOG_FILE"
  exec tail -n "${TAIL:-200}" -f "$LOG_FILE"
}

rotate_logs() {
  bash "$ROOT/scripts/rotate_logs.sh" "${@}"
}

usage() {
  cat <<EOF
Usage: $0 <command>

Commands:
  install     install dependencies into venv
  bootstrap-env generate and persist auth env into $ENV_FILE
  start       start backend in background (pid: $PID_FILE, log: $LOG_FILE)
  stop        stop backend
  restart     stop then start
  status      show status
  logs        tail -f log (set TAIL=200)
  rotate-logs rotate .run/*.log files > 100 MB (see scripts/rotate_logs.sh)

Env (optional):
  PYTHON_BIN=python3.12
  VENV_DIR=$VENV_DIR
  RUN_DIR=$RUN_DIR
  ENV_FILE=$ENV_FILE
  API_APP=$API_APP
  API_HOST=$API_HOST
  API_PORT=$API_PORT
  UVICORN_WORKERS=$UVICORN_WORKERS
  UVICORN_LOG_LEVEL=$UVICORN_LOG_LEVEL
  ECOAIMS_DISABLE_LIVE_ENERGY_FILE=$ECOAIMS_DISABLE_LIVE_ENERGY_FILE
EOF
}

cmd="${1:-}"
case "$cmd" in
  install) install_deps ;;
  bootstrap-env) bootstrap_env ;;
  start) start ;;
  stop) stop ;;
  restart) stop; start ;;
  status) status ;;
  logs) logs ;;
  rotate-logs) shift; rotate_logs "$@" ;;
  ""|-h|--help|help) usage ;;
  *) die "unknown command: $cmd (run: $0 help)" ;;
esac
