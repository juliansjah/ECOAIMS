# Makefile untuk ECO-AIMS
# Jalankan dengan: make <target>

.PHONY: help install deps-dev deps-ui lint test static-baseline static-report sec-install sec-bandit sec-pip-audit sec-semgrep sonar-baseline precommit-install precommit-run build clean run-api run-dashboard dev audit-callbacks smoke browser-smoke check doctor-backend-only doctor-modes stack-reset contract-doctor verify-fe-integration manifest-coverage stack-up stack-down stack-restart stack-status release-check release-check-stack stack-logs services-install services-uninstall services-status demo-install demo-full-install demo-uninstall demo-full-uninstall demo-status demo-full-status demo-backend-install demo-backend-uninstall demo-backend-status demo-preflight demo-watch-install demo-watch-uninstall demo-watch-status health-contract-snapshot health-contract-watch health-contract-tail diag-doctor diag-monitoring sensor-bridge-once sensor-bridge-watch realtime-backend-install realtime-backend-uninstall realtime-sensor-install realtime-sensor-uninstall realtime-status reports-bundle

PRECOMMIT := $(shell if [ -x ./venv/bin/pre-commit ]; then echo ./venv/bin/pre-commit; elif [ -x ./.venv/bin/pre-commit ]; then echo ./.venv/bin/pre-commit; else echo pre-commit; fi)
PY := $(shell if [ -x ./venv/bin/python ]; then echo ./venv/bin/python; elif [ -x ./.venv/bin/python ]; then echo ./.venv/bin/python; else echo python; fi)
UVICORN := $(PY) -m uvicorn
FE_REPO ?= /Users/juliansyah/Documents/UNDIP/Disertasi/4. Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_FE v-2

API_HOST ?= 127.0.0.1
API_PORT ?= 8008
API_BASE_URL ?= http://$(API_HOST):$(API_PORT)
BACKEND ?= $(API_BASE_URL)

DASH_HOST ?= 127.0.0.1
DASH_PORT ?= 8050

help: ## Tampilkan bantuan
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

install: ## Instal dependensi
	$(PY) -m pip install -r requirements.txt
	$(PY) -m pip install -r requirements-dev.txt
	$(PY) -m pip install -e .

deps-dev: ## Sinkronisasi dependency dev (requirements-dev.txt)
	$(PY) -m pip install -r requirements-dev.txt

deps-ui: ## Instal dependency untuk browser smoke test (Playwright)
	$(PY) -m pip install -r requirements-dev-ui.txt
	$(PY) -m playwright install chromium

audit-callbacks: ## Audit duplicate Dash callback outputs (frontend)
	$(PY) scripts/audit_dash_callbacks.py

smoke: ## Smoke test ringan dashboard + error-path API client (tanpa browser)
	$(PY) scripts/smoke_dashboard.py

browser-smoke: ## Browser smoke test ringan (opsional; butuh Playwright)
	$(PY) scripts/browser_smoke.py

check: ## Quality gate ringan (lint + test + audit-callbacks + smoke)
	$(MAKE) lint
	$(MAKE) test
	$(MAKE) audit-callbacks
	$(MAKE) smoke

doctor-backend-only: ## Verifikasi backend non-destruktif (tanpa restart FE)
	@$(MAKE) verify-fe-integration API_BASE_URL="$(BACKEND)"
	@$(MAKE) manifest-coverage API_BASE_URL="$(BACKEND)"
	@$(MAKE) ops-snapshot API_BASE_URL="$(BACKEND)"
	@$(MAKE) health-contract-snapshot API_BASE_URL="$(BACKEND)"

lint: ## Lint kode (ruff)
	$(PY) -m ruff check .

test: ## Jalankan pytest
	$(PY) -m pytest tests/ -v

static-baseline: ## Baseline scan gratis (ruff+pytest) + report JSON (set BASELINE_REF=... untuk new-code stats)
	@$(MAKE) lint
	@$(MAKE) test
	@$(MAKE) static-report

static-report: ## Tulis report JSON ke .run/static_analysis_report.json (set BASELINE_REF=... opsional)
	@mkdir -p .run
	@BASELINE_REF="$${BASELINE_REF:-}" $(PY) scripts/static_analysis_report.py --out ".run/static_analysis_report.json"

sec-install: ## Install tools security gratis ke venv (bandit, pip-audit, semgrep)
	$(PY) -m pip install -U bandit pip-audit semgrep

sec-bandit: ## Security scan gratis (bandit) - butuh `make sec-install`
	@command -v bandit >/dev/null 2>&1 || { echo "bandit not found. Run: make sec-install"; exit 2; }
	bandit -r . -q

sec-pip-audit: ## Dependency vuln scan gratis (pip-audit) - butuh `make sec-install`
	@command -v pip-audit >/dev/null 2>&1 || { echo "pip-audit not found. Run: make sec-install"; exit 2; }
	pip-audit -r requirements.txt

sec-semgrep: ## SAST scan gratis (semgrep) - butuh `make sec-install`
	@command -v semgrep >/dev/null 2>&1 || { echo "semgrep not found. Run: make sec-install"; exit 2; }
	semgrep --config auto .

sonar-baseline: ## Baseline scan SonarQube (requires SONAR_HOST_URL and SONAR_TOKEN)
	bash scripts/sonar_scan_baseline.sh

reports-bundle: ## Generate bundle CSV untuk tab Reports (output/reports/*.csv)
	$(PY) scripts/generate_reports_bundle.py --out-dir "output/reports"

precommit-install: ## Install git hooks pre-commit
	$(PRECOMMIT) install

precommit-run: ## Jalankan pre-commit untuk semua file
	$(PRECOMMIT) run --all-files

build: ## Build artefak (contoh)
	mkdir -p build
	echo "Build selesai" > build/artefak.txt

clean: ## Bersihkan output dan cache
	rm -rf output build __pycache__ .pytest_cache
	find . -name "*.pyc" -delete
	find . -name "*.pyo" -delete

run-api: ## Jalankan backend FastAPI kanonik (Precooling + Settings) di port 8008
	@pid=$$(lsof -tiTCP:$(API_PORT) -sTCP:LISTEN 2>/dev/null || true); \
	if [ -n "$$pid" ]; then \
		echo "Port $(API_PORT) sudah dipakai (pid=$$pid). Hentikan proses itu atau jalankan: make run-api API_PORT=8009"; \
		exit 1; \
	fi; \
	ECOAIMS_DISABLE_LIVE_ENERGY_FILE=$${ECOAIMS_DISABLE_LIVE_ENERGY_FILE:-1} $(UVICORN) api.qa_scorecard_fastapi:app --host $(API_HOST) --port $(API_PORT)

run-dashboard: ## Jalankan frontend (Dash) dari repo FE (kanonik)
	@$(MAKE) fe-run-canonical API_BASE_URL="$(API_BASE_URL)"

dev: ## Jalankan backend FastAPI + FE canonical (Ctrl-C untuk stop)
	@set -e; \
	trap 'kill 0' INT TERM; \
	$(MAKE) run-api API_PORT="$(API_PORT)" API_HOST="$(API_HOST)" & \
	sleep 1.2; \
	$(MAKE) fe-run-canonical API_BASE_URL="$(API_BASE_URL)" & \
	wait

dev-reset: ## Matikan proses di port API/Dashboard lalu jalankan dev
	@set -e; \
	api_pid=$$(lsof -ti tcp:$(API_PORT) 2>/dev/null || true); \
	dash_pid=$$(lsof -ti tcp:$(DASH_PORT) 2>/dev/null || true); \
	if [ -n "$$api_pid" ]; then kill -INT $$api_pid 2>/dev/null || true; fi; \
	if [ -n "$$dash_pid" ]; then kill -INT $$dash_pid 2>/dev/null || true; fi; \
	sleep 0.8; \
	$(MAKE) dev

doctor-modes: ## Cek endpoint inti untuk dua mode (canonical 8008 dan devtools 8009) bila sedang berjalan
	@$(PY) scripts/doctor_modes.py http://127.0.0.1:8008 http://127.0.0.1:8009

stack-reset: ## Restart backend canonical + dashboard, lakukan warm-up, dan cetak URL dashboard dengan cache-buster
	@$(PY) scripts/stack_reset_canonical.py --api-host $(API_HOST) --api-port $(API_PORT) --dash-host $(DASH_HOST) --dash-port $(DASH_PORT)

contract-doctor: ## Loop mismatch BE-first: cek route/index/manifest/runtime metadata untuk semua endpoint di registry (atau satu endpoint via ENDPOINT_KEY)
	@$(PY) scripts/contract_doctor.py --endpoint-key "$(ENDPOINT_KEY)"

verify-fe-integration: ## Verifikasi integrasi FE↔BE (startup-info + registry + endpoint utama)
	@ECOAIMS_API_BASE_URL="$(API_BASE_URL)" $(PY) scripts/verify_fe_integration.py --base-url "$(API_BASE_URL)"

manifest-coverage: ## Verifikasi anti-drift: endpoint FE core ada di endpoint_map + response punya contract_manifest_*
	@ECOAIMS_API_BASE_URL="$(API_BASE_URL)" $(PY) scripts/verify_manifest_coverage.py --base-url "$(API_BASE_URL)"

release-check: ## Quality gate rilis/demo: lint+test+smoke + verifikasi integrasi FE↔BE
	@$(MAKE) check
	@$(MAKE) verify-fe-integration API_BASE_URL="$(API_BASE_URL)"
	@$(MAKE) manifest-coverage API_BASE_URL="$(API_BASE_URL)"

fe-run-canonical:
	@$(MAKE) -C "$(FE_REPO)" run-frontend-canonical ECOAIMS_API_BASE_URL_CANONICAL="$(API_BASE_URL)"

fe-doctor:
	@$(MAKE) -C "$(FE_REPO)" doctor-stack BACKEND="$(API_BASE_URL)"

stack-canonical-fe:
	@$(MAKE) run-api
	@$(MAKE) fe-run-canonical

stack-up: ## Jalankan BE + FE dengan satu perintah (background, pidfile di .run/)
	@FE_REPO="$(FE_REPO)" API_HOST="$(API_HOST)" API_PORT="$(API_PORT)" ECOAIMS_DISABLE_LIVE_ENERGY_FILE=$${ECOAIMS_DISABLE_LIVE_ENERGY_FILE:-1} $(PY) scripts/stack_control.py up --api-host "$(API_HOST)" --api-port "$(API_PORT)" --fe-repo "$(FE_REPO)" --no-open

stack-down: ## Stop BE + FE (berdasarkan pidfile .run/)
	@FE_REPO="$(FE_REPO)" API_HOST="$(API_HOST)" API_PORT="$(API_PORT)" $(PY) scripts/stack_control.py down --api-host "$(API_HOST)" --api-port "$(API_PORT)" --fe-repo "$(FE_REPO)"

stack-restart: ## Restart BE + FE
	@FE_REPO="$(FE_REPO)" API_HOST="$(API_HOST)" API_PORT="$(API_PORT)" ECOAIMS_DISABLE_LIVE_ENERGY_FILE=$${ECOAIMS_DISABLE_LIVE_ENERGY_FILE:-1} $(PY) scripts/stack_control.py restart --api-host "$(API_HOST)" --api-port "$(API_PORT)" --fe-repo "$(FE_REPO)" --no-open

stack-status: ## Cek status BE + FE (pid/running/log)
	@FE_REPO="$(FE_REPO)" API_HOST="$(API_HOST)" API_PORT="$(API_PORT)" $(PY) scripts/stack_control.py status --api-host "$(API_HOST)" --api-port "$(API_PORT)" --fe-repo "$(FE_REPO)"

stack-logs: ## Tampilkan log BE/FE (tail)
	@echo "== backend.log =="; tail -n 200 .run/backend.log 2>/dev/null || true; echo; \
	echo "== frontend.log =="; tail -n 200 .run/frontend.log 2>/dev/null || true

ops-snapshot: ## Triage cepat: cek health, startup-info, contracts, diag/monitoring, dan tail 50 log terakhir
	@echo "=== OPS SNAPSHOT ==="
	@echo "1. Health Status:"
	@curl -s "$(API_BASE_URL)/health" || echo "  [Backend Offline]"
	@echo "\n2. Startup Info:"
	@curl -s "$(API_BASE_URL)/api/startup-info" | grep -E '"build_id"|"startup_mode"|"contract_manifest_version"' || echo "  [N/A]"
	@echo "\n3. Contract Index:"
	@curl -s "$(API_BASE_URL)/api/contracts/index" | head -n 10 || echo "  [N/A]"
	@echo "\n4. Diag Monitoring (Sensor Bridge):"
	@curl -s "$(API_BASE_URL)/diag/monitoring" || echo "  [N/A]"
	@echo "\n\n5. Tail Logs (Last 50 lines):"
	@echo "--- backend.log ---"
	@tail -n 50 .run/backend.log 2>/dev/null || echo "  [No backend.log]"
	@echo "--- frontend.log ---"
	@tail -n 50 .run/frontend.log 2>/dev/null || echo "  [No frontend.log]"
	@echo "===================="

ops-watch: ## Report monitoring backend (ops-watch). Penggunaan: make ops-watch API_PORT=8008 TAIL=200 MINUTES=60
	@curl -s "$(API_BASE_URL)/ops/watch?tail=$${TAIL:-200}&minutes=$${MINUTES:-60}" || echo "  [Ops Watch Not Available]"

release-check-stack: ## Gate rilis/demo end-to-end: stack-up + verify-fe + fe-doctor + stack-down
	@$(MAKE) stack-up
	@sleep 1.2
	@$(MAKE) verify-fe-integration
	@$(MAKE) manifest-coverage
	@$(MAKE) fe-doctor
	@$(MAKE) stack-down

dev-seed-history: ## Suntik data riwayat mock untuk demo. Penggunaan: make dev-seed-history RECORDS=24 STREAM_ID=default
	@$(PY) scripts/dev_seed_history.py --records $(RECORDS) --stream-id $(STREAM_ID)

dev-seed-energy: ## Suntik data energi live mock untuk demo. Penggunaan: make dev-seed-energy RECORDS=24 STREAM_ID=default
	@$(PY) scripts/dev_seed_energy.py --records $(RECORDS) --stream-id $(STREAM_ID)

services-install: ## macOS launchd: install + start service always-on (BE+FE)
	@ECOAIMS_FE_REPO="$(FE_REPO)" API_HOST="$(API_HOST)" API_PORT="$(API_PORT)" DASH_HOST="$(DASH_HOST)" DASH_PORT="$(DASH_PORT)" $(PY) scripts/launchd_services.py install --fe-repo "$(FE_REPO)" --api-host "$(API_HOST)" --api-port "$(API_PORT)" --dash-host "$(DASH_HOST)" --dash-port "$(DASH_PORT)"

services-uninstall: ## macOS launchd: stop + uninstall service always-on (BE+FE)
	@$(PY) scripts/launchd_services.py uninstall

services-status: ## macOS launchd: status service always-on (BE+FE)
	@$(PY) scripts/launchd_services.py status

demo-install: ## Demo lane (8008): bekukan backend (always-on) + watcher kontrak (tanpa FE)
	@$(MAKE) demo-backend-install

demo-full-install: ## Demo lane (8008): install + start launchd (BE+FE+contract watcher) dengan suffix demo8008
	@ECOAIMS_LAUNCHD_SUFFIX="demo8008" ECOAIMS_LAUNCHD_WITH_CONTRACT_WATCH=true ECOAIMS_DISABLE_LIVE_ENERGY_FILE=1 API_HOST="127.0.0.1" API_PORT="8008" DASH_HOST="127.0.0.1" DASH_PORT="8050" ECOAIMS_FE_BUILD_ID="$${ECOAIMS_FE_BUILD_ID:-demo-$$(date +%Y%m%d-%H%M%S)}" $(PY) scripts/launchd_services.py install --fe-repo "$(FE_REPO)" --api-host "127.0.0.1" --api-port 8008 --dash-host "127.0.0.1" --dash-port 8050 --label-suffix "demo8008" --with-contract-watch --contract-watch-interval-s "$${ECOAIMS_CONTRACT_WATCH_INTERVAL_S:-30}" --fe-build-id "$${ECOAIMS_FE_BUILD_ID:-}" --backend-disable-live-energy-file

demo-uninstall: ## Demo lane (8008): stop + uninstall launchd untuk BE + contract watcher
	@$(PY) scripts/launchd_services.py uninstall --label-suffix "demo8008" --only contract-watch --with-contract-watch
	@$(PY) scripts/launchd_services.py uninstall --label-suffix "demo8008" --only backend

demo-full-uninstall: ## Demo lane (8008): stop + uninstall launchd (BE+FE+contract watcher)
	@$(PY) scripts/launchd_services.py uninstall --label-suffix "demo8008" --with-contract-watch --only all

demo-status: ## Demo lane (8008): status launchd untuk BE + contract watcher
	@$(PY) scripts/launchd_services.py status --label-suffix "demo8008" --only backend
	@$(PY) scripts/launchd_services.py status --label-suffix "demo8008" --only contract-watch --with-contract-watch

demo-full-status: ## Demo lane (8008): status launchd (BE+FE+contract watcher)
	@$(PY) scripts/launchd_services.py status --label-suffix "demo8008" --with-contract-watch --only all

demo-backend-install: ## Demo lane (8008): install + start launchd untuk BE saja (disable live file) + contract watcher
	@ECOAIMS_DISABLE_LIVE_ENERGY_FILE=1 $(PY) scripts/launchd_services.py install --label-suffix "demo8008" --only backend --api-host "127.0.0.1" --api-port 8008 --fe-repo "$(FE_REPO)" --backend-disable-live-energy-file
	@$(PY) scripts/launchd_services.py install --label-suffix "demo8008" --only contract-watch --with-contract-watch --api-host "127.0.0.1" --api-port 8008 --contract-watch-interval-s "$${ECOAIMS_CONTRACT_WATCH_INTERVAL_S:-30}" --fe-repo "$(FE_REPO)"

demo-backend-uninstall: ## Demo lane (8008): uninstall BE saja + contract watcher
	@$(PY) scripts/launchd_services.py uninstall --label-suffix "demo8008" --only contract-watch --with-contract-watch
	@$(PY) scripts/launchd_services.py uninstall --label-suffix "demo8008" --only backend

demo-backend-status: ## Demo lane (8008): status BE saja + contract watcher
	@$(PY) scripts/launchd_services.py status --label-suffix "demo8008" --only backend
	@$(PY) scripts/launchd_services.py status --label-suffix "demo8008" --only contract-watch --with-contract-watch

demo-preflight: ## Checklist BE sebelum demo/uji (8008): release-check + snapshot kontrak
	@$(MAKE) release-check API_BASE_URL="http://127.0.0.1:8008"
	@$(MAKE) health-contract-snapshot API_BASE_URL="http://127.0.0.1:8008"

demo-watch-install: ## Demo lane (8008): install + start hanya contract watcher (tanpa BE/FE), cocok jika port 8008/8050 sudah dipakai stack lain
	@$(PY) scripts/launchd_services.py install --label-suffix "demo8008" --only contract-watch --with-contract-watch --api-host "127.0.0.1" --api-port 8008 --contract-watch-interval-s "$${ECOAIMS_CONTRACT_WATCH_INTERVAL_S:-30}" --fe-repo "$(FE_REPO)"

demo-watch-uninstall: ## Demo lane (8008): uninstall hanya contract watcher
	@$(PY) scripts/launchd_services.py uninstall --label-suffix "demo8008" --only contract-watch --with-contract-watch

demo-watch-status: ## Demo lane (8008): status hanya contract watcher
	@$(PY) scripts/launchd_services.py status --label-suffix "demo8008" --only contract-watch --with-contract-watch

health-contract-snapshot: ## Snapshot health+contract (startup-info + contracts/index) ke .run/health_contract.jsonl
	@ECOAIMS_API_BASE_URL="$(API_BASE_URL)" $(PY) scripts/health_contract_dashboard.py --base-url "$(API_BASE_URL)" --out ".run/health_contract.jsonl" --once

health-contract-watch: ## Periodik catat health+contract ke .run/health_contract.jsonl (set interval via ECOAIMS_HEALTH_CONTRACT_INTERVAL_S)
	@ECOAIMS_API_BASE_URL="$(API_BASE_URL)" $(PY) scripts/health_contract_dashboard.py --base-url "$(API_BASE_URL)" --out ".run/health_contract.jsonl" --interval-s "$${ECOAIMS_HEALTH_CONTRACT_INTERVAL_S:-30}"

health-contract-tail: ## Tail log health+contract
	@tail -n 200 .run/health_contract.jsonl 2>/dev/null || true

diag-doctor: ## Cek diag doctor untuk base URL aktif
	@curl -s "$(API_BASE_URL)/diag/doctor" | $(PY) -m json.tool

diag-monitoring: ## Cek diag monitoring untuk base URL aktif
	@curl -s "$(API_BASE_URL)/diag/monitoring?stream_id=default&required_min_for_comparison=12" | $(PY) -m json.tool

sensor-bridge-once: ## Generate output/energy_live.json sekali dari output/live_supply.csv + output/live_demand.csv
	@$(PY) scripts/sensor_bridge.py --mode "$${ECOAIMS_SENSOR_BRIDGE_MODE:-csv}" --out "$${ECOAIMS_SENSOR_BRIDGE_OUT:-output/energy_live.json}" --supply-path "$${ECOAIMS_SENSOR_BRIDGE_SUPPLY:-output/live_supply.csv}" --demand-path "$${ECOAIMS_SENSOR_BRIDGE_DEMAND:-output/live_demand.csv}" --records "$${ECOAIMS_SENSOR_BRIDGE_RECORDS:-12}" --once

sensor-bridge-watch: ## Loop sensor bridge (perbarui output/energy_live.json periodik)
	@$(PY) scripts/sensor_bridge.py --mode "$${ECOAIMS_SENSOR_BRIDGE_MODE:-csv}" --interval-s "$${ECOAIMS_SENSOR_BRIDGE_INTERVAL_S:-2}" --out "$${ECOAIMS_SENSOR_BRIDGE_OUT:-output/energy_live.json}" --supply-path "$${ECOAIMS_SENSOR_BRIDGE_SUPPLY:-output/live_supply.csv}" --demand-path "$${ECOAIMS_SENSOR_BRIDGE_DEMAND:-output/live_demand.csv}" --records "$${ECOAIMS_SENSOR_BRIDGE_RECORDS:-12}"

realtime-backend-install: ## Realtime lane (8009): install + start launchd untuk BE saja (terisolasi dari demo)
	@$(PY) scripts/launchd_services.py install --label-suffix "rt8009" --only backend --api-host "127.0.0.1" --api-port 8009 --fe-repo "$(FE_REPO)"

realtime-backend-uninstall: ## Realtime lane (8009): uninstall BE saja
	@$(PY) scripts/launchd_services.py uninstall --label-suffix "rt8009" --only backend

realtime-sensor-install: ## Realtime lane: install + start launchd untuk sensor-bridge saja
	@$(PY) scripts/launchd_services.py install --label-suffix "rt8009" --only sensor-bridge --with-sensor-bridge --sensor-bridge-mode "$${ECOAIMS_SENSOR_BRIDGE_MODE:-csv}" --sensor-bridge-interval-s "$${ECOAIMS_SENSOR_BRIDGE_INTERVAL_S:-2}" --sensor-bridge-out "$${ECOAIMS_SENSOR_BRIDGE_OUT:-output/energy_live.json}" --sensor-bridge-supply "$${ECOAIMS_SENSOR_BRIDGE_SUPPLY:-output/live_supply.csv}" --sensor-bridge-demand "$${ECOAIMS_SENSOR_BRIDGE_DEMAND:-output/live_demand.csv}" --fe-repo "$(FE_REPO)"

realtime-sensor-uninstall: ## Realtime lane: uninstall sensor-bridge saja
	@$(PY) scripts/launchd_services.py uninstall --label-suffix "rt8009" --only sensor-bridge --with-sensor-bridge

realtime-status: ## Realtime lane (8009): status BE + sensor-bridge
	@$(PY) scripts/launchd_services.py status --label-suffix "rt8009" --only backend || true
	@$(PY) scripts/launchd_services.py status --label-suffix "rt8009" --only sensor-bridge --with-sensor-bridge
