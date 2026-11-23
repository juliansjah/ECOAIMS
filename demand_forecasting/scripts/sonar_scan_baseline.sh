#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

SONAR_HOST_URL="${SONAR_HOST_URL:-}"
SONAR_TOKEN="${SONAR_TOKEN:-}"
SONAR_PROJECT_KEY="${SONAR_PROJECT_KEY:-ecoaims_adv_be}"

if [[ -z "$SONAR_HOST_URL" ]]; then
  printf '%s\n' "missing env: SONAR_HOST_URL" >&2
  exit 2
fi
if [[ -z "$SONAR_TOKEN" ]]; then
  printf '%s\n' "missing env: SONAR_TOKEN" >&2
  exit 2
fi

GIT_SHA="$(git rev-parse --short HEAD)"

SCANNER_BIN=""
if command -v sonar-scanner >/dev/null 2>&1; then
  SCANNER_BIN="sonar-scanner"
elif command -v docker >/dev/null 2>&1; then
  SCANNER_BIN="docker"
fi

if [[ -z "$SCANNER_BIN" ]]; then
  printf '%s\n' "missing tool: sonar-scanner (or docker to run scanner container)" >&2
  exit 2
fi

if [[ "$SCANNER_BIN" == "sonar-scanner" ]]; then
  exec sonar-scanner \
    -Dsonar.host.url="$SONAR_HOST_URL" \
    -Dsonar.token="$SONAR_TOKEN" \
    -Dsonar.projectKey="$SONAR_PROJECT_KEY" \
    -Dsonar.projectVersion="$GIT_SHA"
fi

exec docker run --rm \
  -e SONAR_HOST_URL="$SONAR_HOST_URL" \
  -e SONAR_TOKEN="$SONAR_TOKEN" \
  -v "$ROOT:/usr/src" \
  sonarsource/sonar-scanner-cli:5 \
  -Dsonar.host.url="$SONAR_HOST_URL" \
  -Dsonar.token="$SONAR_TOKEN" \
  -Dsonar.projectKey="$SONAR_PROJECT_KEY" \
  -Dsonar.projectVersion="$GIT_SHA"
