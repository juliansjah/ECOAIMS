from __future__ import annotations

import concurrent.futures
import logging
import os
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.middleware.cors import CORSMiddleware

from ai_models.forecasting import MultiEndUseForecaster
from calibration.certification import CalibrationTestingCertificationService
from dashboard.alerts import AlertManager
from dashboard.monitoring import DashboardMonitoringService
from optimizer.adaptive_control import AdaptiveDispatchOptimizer, OptimizerConfig
from pipelines.end_to_end import EcoAIMSEndToEndPipeline, EndToEndPaths
from precooling.api import router as precooling_router
from security.redaction import mask_sensitive_headers
from utils.contract_meta import CONTRACT_HASH, CONTRACT_VERSION, REGISTRY_MANIFEST_ID

from api.registry_builder import build_contracts_and_endpoint_map, build_required_endpoints
from api.json_logger import setup_json_logging, fe_session_var, request_id_var
from api.database import engine, Base, sqlite_busy_retry
import api.models

# Initialize DB
Base.metadata.create_all(bind=engine)

from api.routes import (
    PipelineE2ERunPayload,
    register_auth_routes,
    register_calibration_routes,
    register_contract_routes,
    register_dashboard_reporting_routes,
    register_diag_routes,
    register_forecasting_routes,
    register_indoor_routes,
    register_indoor_v1_data_routes,
    register_monitoring_dashboard_routes,
    register_optimize_simple_route,
    register_optimizer_dispatch_routes,
    register_ops_watch_routes,
    register_pipeline_e2e_routes,
    register_reports_files_routes,
    register_scorecard_routes,
    register_startup_info_route,
    register_system_routes,
    reports_precooling_impact_router,
)
# Phase-3 Cache API
from api.routes.cache_api import router as cache_router
# Phase-4 CSV Upload API
from api.routes.csv_upload_api import router as csv_upload_router
# Model status API (LSTM/TensorFlow availability check)
from api.routes.ai.models_status import router as models_status_router
# Phase-5 Precooling Read-only API
from api.routes.precooling_readonly_api import router as precooling_readonly_router
# Audit trail ingestion (SEC-02 / AUTH-02)
from api.routes.ingest import router as ingest_router
# Phase 1C-B2: AWS Realtime Weather
from api.routes.weather_aws import router as weather_aws_router
# Physical Supply Estimate (PV/WT direct estimation)
from api.routes.supply_physical import router as supply_physical_router
# Supply Baseline Forecast (Ridge / Random Forest artifacts)
from api.routes.supply_baseline import router as supply_baseline_router
# Supply Model Leaderboard (Ridge, RF, XGBoost — model-level)
from api.routes.supply_leaderboard import router as supply_leaderboard_router, reports_router as supply_reports_router
# Supply Model Manifest (artifact inventory — Ridge, RF, XGBoost)
from api.routes.supply_manifest import router as supply_manifest_router
# Supply Ensemble Test Predictions (EnsembleWeightedAverage — production predictions)
from api.routes.supply_predictions import router as supply_predictions_router
# Supply Weather Manual Upload Validation (staging only)
from api.routes.supply_weather_upload import router as supply_weather_upload_router
# BMS Demo Presentation Bridge (READ-ONLY)
from api.routes.bms_bridge import router as bms_bridge_router
# Precooling AI Decision Endpoint (Phase 1)
from api.routes.precooling_ai_api import router as precooling_ai_router
# Optimization Advisory Endpoint (Advisory-only)
from api.routes.optimization_advisory_api import router as optimization_advisory_router
# AI Forecast 5 Model -- dashboard backtest (item 2.21)
from api.routes.ai_forecast_dashboard import router as ai_forecast_dashboard_router
from api.routes.l0_dashboard import router as l0_dashboard_router

# Benchmarking v2 Dynamic Query, Snapshots & Regenerate API
from api.reports.benchmarking.router import router as benchmarking_router, v1_router as benchmarking_v1_router
# TEMPORARY DISABLED: # TEMPORARY DISABLED: from api.reports.benchmarking_v2.router import router as benchmarking_v2_router

logger = logging.getLogger("api.qa_scorecard_fastapi")


def _parse_csv_list(value: str) -> list[str]:
    out: list[str] = []
    for raw in str(value or "").split(","):
        item = raw.strip()
        if item:
            out.append(item)
    return out


def _cors_config_from_env() -> tuple[list[str], bool]:
    mode = os.getenv("ECOAIMS_CORS_MODE", os.getenv("ECOAIMS_ENV", "dev")).strip().lower()
    origins = _parse_csv_list(os.getenv("ECOAIMS_ALLOWED_ORIGINS", ""))
    if mode in {"prod", "production"}:
        if not origins:
            raise RuntimeError("ECOAIMS_ALLOWED_ORIGINS must be set (comma-separated) when ECOAIMS_CORS_MODE=prod")
        return origins, True
    if origins:
        return origins, True
    return ["*"], True


def _is_truthy(value: str) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "y", "on"}


def _assert_secure_auth_config() -> None:
    env_mode = os.getenv("ECOAIMS_ENV", "dev").strip().lower()
    force = _is_truthy(os.getenv("ECOAIMS_REQUIRE_SECURE_AUTH", ""))
    if not force and env_mode not in {"prod", "production"}:
        return
    auth_secret = os.getenv("ECOAIMS_AUTH_SECRET", "").strip()
    if not auth_secret or auth_secret == "dev-insecure-ecoaims-auth-secret":
        raise RuntimeError("ECOAIMS_AUTH_SECRET must be set to a strong random value when ECOAIMS_ENV=prod")
    if not os.getenv("ECOAIMS_ADMIN_PASSWORD_HASH", "").strip():
        raise RuntimeError("ECOAIMS_ADMIN_PASSWORD_HASH must be set when ECOAIMS_ENV=prod")
    if not _is_truthy(os.getenv("ECOAIMS_ENFORCE_HTTPS", "")):
        raise RuntimeError("ECOAIMS_ENFORCE_HTTPS must be enabled when ECOAIMS_ENV=prod")


class _CircuitBreaker:
    def __init__(self, *, failure_threshold: int, open_seconds: float) -> None:
        self._lock = Lock()
        self._failure_threshold = int(failure_threshold)
        self._open_seconds = float(open_seconds)
        self._failure_count = 0
        self._open_until_ts = 0.0

    def allow(self) -> bool:
        now = time.time()
        with self._lock:
            return now >= self._open_until_ts

    def record_success(self) -> None:
        with self._lock:
            self._failure_count = 0
            self._open_until_ts = 0.0

    def record_failure(self) -> None:
        now = time.time()
        with self._lock:
            self._failure_count += 1
            if self._failure_count >= self._failure_threshold:
                self._open_until_ts = now + self._open_seconds


class StreamForecastRegistry:
    def __init__(self):
        self._models: dict[str, MultiEndUseForecaster] = {}
        self._lock = Lock()

    def get_or_create(
        self,
        stream_id: str,
        end_use_cols: list[str],
        sequence_length: int,
        forecast_horizon: int,
        model_type: str,
        scaler_type: str,
    ) -> MultiEndUseForecaster:
        with self._lock:
            model = self._models.get(stream_id)
            if model is None:
                model = MultiEndUseForecaster(
                    end_use_cols=end_use_cols,
                    sequence_length=sequence_length,
                    forecast_horizon=forecast_horizon,
                    model_type=model_type,
                    scaler_type=scaler_type,
                )
                self._models[stream_id] = model
                return model
            if (
                model.end_use_cols != end_use_cols
                or model.sequence_length != sequence_length
                or model.forecast_horizon != forecast_horizon
                or model.model_type != model_type
                or model.scaler_type != scaler_type
            ):
                model = MultiEndUseForecaster(
                    end_use_cols=end_use_cols,
                    sequence_length=sequence_length,
                    forecast_horizon=forecast_horizon,
                    model_type=model_type,
                    scaler_type=scaler_type,
                )
                self._models[stream_id] = model
            return model

    def reset(self, stream_id: str) -> bool:
        with self._lock:
            existed = stream_id in self._models
            if existed:
                del self._models[stream_id]
            return existed


class OptimizerDispatchRegistry:
    def __init__(self):
        self._optimizers: dict[str, AdaptiveDispatchOptimizer] = {}
        self._signatures: dict[str, tuple[Any, ...]] = {}
        self._lock = Lock()

    @staticmethod
    def _normalize_signature(
        optimizer_backend: str,
        end_use_cols: list[str],
        critical_loads: list[str] | None,
        flexible_loads: list[str] | None,
        optimizer_config: dict[str, Any],
    ) -> tuple[Any, ...]:
        cfg_items = tuple(sorted((str(k), str(v)) for k, v in optimizer_config.items()))
        return (
            str(optimizer_backend).strip().lower(),
            tuple(end_use_cols),
            tuple(critical_loads or []),
            tuple(flexible_loads or []),
            cfg_items,
        )

    def get_or_create(
        self,
        stream_id: str,
        optimizer_backend: str,
        end_use_cols: list[str],
        critical_loads: list[str] | None,
        flexible_loads: list[str] | None,
        optimizer_config: dict[str, Any],
    ) -> AdaptiveDispatchOptimizer:
        signature = self._normalize_signature(optimizer_backend, end_use_cols, critical_loads, flexible_loads, optimizer_config)
        with self._lock:
            optimizer = self._optimizers.get(stream_id)
            if optimizer is None or self._signatures.get(stream_id) != signature:
                cfg = OptimizerConfig(**optimizer_config)
                optimizer = AdaptiveDispatchOptimizer(
                    config=cfg,
                    optimizer_backend=optimizer_backend,
                    end_use_cols=end_use_cols,
                    critical_loads=critical_loads,
                    flexible_loads=flexible_loads,
                )
                self._optimizers[stream_id] = optimizer
                self._signatures[stream_id] = signature
            return optimizer

    def reset(self, stream_id: str) -> bool:
        with self._lock:
            existed = stream_id in self._optimizers
            if existed:
                del self._optimizers[stream_id]
            if stream_id in self._signatures:
                del self._signatures[stream_id]
            return existed


from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from api.rate_limit import limiter

def create_app(
    output_dir: str = "output/csv",
    e2e_job_ttl_seconds: int = 3600,
    e2e_job_max_items: int = 500,
    enable_internal_debug_endpoints: bool = False,
    qa_internal_debug_token: str | None = None,
    request_logging_skip_paths: list[str] | None = None,
) -> FastAPI:
    setup_json_logging()
    _assert_secure_auth_config()
    app = FastAPI(title="ECO-AIMS QA Scorecard API", version="1.0.0")

    # Rate Limiting setup
    import sys
    if "pytest" not in sys.modules:
        app.state.limiter = limiter
        app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
        app.add_middleware(SlowAPIMiddleware)
    cors_allow_origins, cors_allow_credentials = _cors_config_from_env()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_allow_origins,
        allow_credentials=cors_allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Auth middleware ───────────────────────────────────────────────────
    # Protect all /api/* routes when ECOAIMS_AUTH_ENABLED=true.
    # Public paths (auth endpoints, health, docs) are excluded.
    from api.routes.auth import _auth_enabled, _decode_jwt

    AUTH_PUBLIC_PATHS = {
        "/api/auth/login",
        "/api/v1/auth/login",
        "/api/auth/me",
        "/api/v1/auth/me",
        "/api/auth/refresh",
        "/api/v1/auth/refresh",
        "/api/auth/logout",
        "/api/v1/auth/logout",
        "/health",
        "/health/deep",
        "/api/startup-info",
        "/api/v1/startup-info",
        "/api/contracts/index",
        "/api/contracts/ecoaims-contract-v1",
        "/api/system/status",
        "/api/system/runtime-config",
        "/api/v1/forecast/supply/weather/upload/validate",
        "/api/v4/csv/upload",
        "/api/indoor/csv/upload",
        "/api/energy-data",
        "/api/reports/precooling-impact",
        "/api/reports/precooling-impact/history",
        "/api/reports/precooling-impact/filter-options",
        "/api/reports/precooling-impact/session-detail",
        "/api/reports/precooling-impact/session-timeseries",
        "/api/reports/precooling-impact/export.csv",
        "/api/canonical-proof",
        "/api/proof/backend_canonical_proof",
        "/docs",
        "/openapi.json",
        "/redoc",
    }

    @app.middleware("http")
    async def auth_middleware(request: Request, call_next):
        if _auth_enabled():
            path = request.url.path.rstrip("/") or "/"
            # Only protect /api/* paths
            if path.startswith("/api/") and path not in AUTH_PUBLIC_PATHS:
                # Try Authorization header
                auth_header = request.headers.get("Authorization", "")
                token: str | None = None
                if auth_header.startswith("Bearer "):
                    token = auth_header[7:]
                # Fallback to cookie
                if not token:
                    token = request.cookies.get("ecoaims_session")
                if not token:
                    return JSONResponse(status_code=401, content={"detail": "authentication_required"})
                try:
                    _decode_jwt(token)
                except HTTPException:
                    return JSONResponse(status_code=401, content={"detail": "authentication_required"})
        response = await call_next(request)
        return response

    app.include_router(precooling_router)
    app.include_router(reports_precooling_impact_router)
    # Phase-3 Cache API
    app.include_router(cache_router)
    # Phase-4 CSV Upload API
    app.include_router(csv_upload_router)
    # Phase-5 Precooling Read-only API
    app.include_router(precooling_readonly_router)
    # Model Status API (LSTM/TensorFlow availability check)
    app.include_router(models_status_router)
    # Audit trail ingestion (SEC-02 / AUTH-02)
    app.include_router(ingest_router)
    # Phase 1C-B2: AWS Realtime Weather
    app.include_router(weather_aws_router)
    # Physical Supply Estimate (PV/WT direct estimation)
    app.include_router(supply_physical_router)
    # Supply Baseline Forecast (Ridge / Random Forest artifacts)
    app.include_router(supply_baseline_router)
    # Supply Model Leaderboard (Ridge, RF, XGBoost — model-level)
    app.include_router(supply_leaderboard_router)
    # Supply Reports Benchmarking Tables (Reports tab)
    app.include_router(supply_reports_router)
    # Supply Model Manifest (artifact inventory — Ridge, RF, XGBoost)
    app.include_router(supply_manifest_router)
    # Supply Ensemble Test Predictions (EnsembleWeightedAverage — production predictions)
    app.include_router(supply_predictions_router)
    # Supply Weather Manual Upload Validation (staging only)
    app.include_router(supply_weather_upload_router)
    # BMS Demo Presentation Bridge (READ-ONLY)
    app.include_router(bms_bridge_router)
    # Precooling AI Decision Endpoint (Phase 1)
    app.include_router(precooling_ai_router)
    # Optimization Advisory Endpoint (Advisory-only)
    app.include_router(optimization_advisory_router)
    # AI Forecast 5 Model -- dashboard backtest (item 2.21)
    app.include_router(ai_forecast_dashboard_router)
    # L0 Shadow -- hasil tahap bayangan, read-only (tracker 3.30/3.42/3.46)
    app.include_router(l0_dashboard_router)
    alert_manager = AlertManager()

    register_optimize_simple_route(app)
    register_auth_routes(app)
    repo_root = Path(__file__).resolve().parents[1]
    default_reports_dir = str((repo_root / "output" / "reports").resolve())
    reports_dir = os.getenv("ECOAIMS_REPORTS_DIR", default_reports_dir)
    app.include_router(benchmarking_router)
    app.include_router(benchmarking_v1_router)
# TEMPORARY DISABLED:     app.include_router(benchmarking_v2_router)
    register_reports_files_routes(app, reports_dir=reports_dir)

    base_dir = Path(output_dir).resolve()
    forecast_registry = StreamForecastRegistry()
    optimizer_registry = OptimizerDispatchRegistry()
    dashboard_service = DashboardMonitoringService()
    app.state.dashboard_service = dashboard_service
    calibration_service = CalibrationTestingCertificationService(dashboard_service=dashboard_service)
    calibration_health_rate_limit = 30
    calibration_health_window_seconds = 60.0
    calibration_health_hits: deque[float] = deque()
    calibration_health_lock = Lock()
    e2e_pipeline_lock = Lock()
    e2e_job_lock = Lock()
    e2e_jobs: dict[str, dict[str, Any]] = {}
    e2e_timeout_s_raw = os.getenv("ECOAIMS_E2E_RUN_TIMEOUT_S", "").strip()
    e2e_timeout_s = float(e2e_timeout_s_raw) if e2e_timeout_s_raw else 0.0
    e2e_breaker_failures_raw = os.getenv("ECOAIMS_E2E_CIRCUIT_FAILURES", "").strip()
    e2e_breaker_open_s_raw = os.getenv("ECOAIMS_E2E_CIRCUIT_OPEN_S", "").strip()
    e2e_breaker_failures = int(e2e_breaker_failures_raw) if e2e_breaker_failures_raw else 3
    e2e_breaker_open_s = float(e2e_breaker_open_s_raw) if e2e_breaker_open_s_raw else 20.0
    e2e_breaker = _CircuitBreaker(failure_threshold=e2e_breaker_failures, open_seconds=e2e_breaker_open_s)
    optimizer_job_lock = Lock()
    optimizer_jobs: dict[str, dict[str, Any]] = {}
    optimizer_job_ttl_s_raw = os.getenv("ECOAIMS_OPTIMIZER_JOB_TTL_S", "").strip()
    optimizer_job_max_items_raw = os.getenv("ECOAIMS_OPTIMIZER_JOB_MAX_ITEMS", "").strip()
    optimizer_job_ttl_seconds = int(optimizer_job_ttl_s_raw) if optimizer_job_ttl_s_raw else 1800
    optimizer_job_max_items = int(optimizer_job_max_items_raw) if optimizer_job_max_items_raw else 1000

    def normalize_request_path(path: str) -> str:
        value = str(path).strip()
        if value == "":
            return "/"
        if not value.startswith("/"):
            value = f"/{value}"
        if len(value) > 1:
            value = value.rstrip("/")
            if value == "":
                return "/"
        return value

    default_request_logging_skip_paths = {
        normalize_request_path("/health"),
        normalize_request_path("/dashboard/health"),
        normalize_request_path("/calibration/health"),
    }
    if request_logging_skip_paths is None:
        request_logging_skip_paths_set = default_request_logging_skip_paths
    else:
        request_logging_skip_paths_set = {
            normalize_request_path(p) for p in request_logging_skip_paths if str(p).strip() != ""
        }

    def sanitize_log_token(value: Any, *, max_len: int = 120) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        if text == "":
            return None
        text = text.replace("\n", "\\n").replace("\r", "\\r")
        if len(text) > int(max_len):
            text = text[: int(max_len)]
        return text

    @app.middleware("http")
    async def request_logging_middleware(request: Request, call_next):
        started = time.perf_counter()
        request_id = request.headers.get("X-Request-ID") or uuid4().hex
        request.state.request_id = request_id
        
        fe_session_val = sanitize_log_token(request.headers.get("X-ECOAIMS-FE-SESSION"))
        
        # Set context variables for JSON logger
        token_req = request_id_var.set(request_id)
        token_fe = fe_session_var.set(fe_session_val)
        
        status_code = 500
        try:
            response = await call_next(request)
            status_code = int(response.status_code)
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            request_path = normalize_request_path(request.url.path)
            if request_path not in request_logging_skip_paths_set:
                duration_ms = int((time.perf_counter() - started) * 1000)
                fe_build = sanitize_log_token(request.headers.get("X-ECOAIMS-FE-BUILD") or request.headers.get("X-ECOAIMS-FE-BUILD-ID"))
                fe_version = sanitize_log_token(request.headers.get("X-ECOAIMS-FE-VERSION"))
                masked_headers = mask_sensitive_headers(dict(request.headers))
                logger.info(
                    "http_request method=%s path=%s status=%s duration_ms=%s request_id=%s fe_build=%s fe_session=%s fe_version=%s headers=%s",
                    request.method,
                    request_path,
                    status_code,
                    duration_ms,
                    request_id,
                    fe_build,
                    fe_session_val,
                    fe_version,
                    masked_headers,
                )
            
            # Reset context variables
            request_id_var.reset(token_req)
            fe_session_var.reset(token_fe)

    def run_e2e_pipeline(payload: PipelineE2ERunPayload) -> dict[str, Any]:
        runner = EcoAIMSEndToEndPipeline(
            paths=EndToEndPaths(
                supply_csv="S_2006_2024.csv",
                demand_csv="D_2006_2024.csv",
                output_dir=payload.output_dir or "output",
            ),
            stream_id=payload.stream_id,
        )
        return runner.run_pipeline(
            max_hist_rows=payload.max_hist_rows,
            steps_per_scenario=payload.steps_per_scenario,
            scenarios=payload.scenarios,
        )

    def run_e2e_pipeline_guarded(payload: PipelineE2ERunPayload) -> dict[str, Any]:
        if not e2e_breaker.allow():
            raise HTTPException(status_code=503, detail="e2e_pipeline_circuit_open")
        try:
            if e2e_timeout_s <= 0:
                result = run_e2e_pipeline(payload)
                e2e_breaker.record_success()
                return result
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
                fut = ex.submit(run_e2e_pipeline, payload)
                result = fut.result(timeout=e2e_timeout_s)
                e2e_breaker.record_success()
                return result
        except concurrent.futures.TimeoutError:
            e2e_breaker.record_failure()
            raise HTTPException(status_code=504, detail="e2e_pipeline_timeout")
        except HTTPException:
            e2e_breaker.record_failure()
            raise
        except Exception:
            e2e_breaker.record_failure()
            raise

    def normalize_optimizer_backend(value: str) -> str:
        backend = str(value).strip().lower()
        if backend not in {"hybrid", "milp", "rl", "grid", "random", "mpc", "cem", "ga"}:
            raise HTTPException(status_code=400, detail="optimizer_backend must be one of: hybrid, milp, rl, grid, random, mpc, cem, ga")
        return backend

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/health/deep")
    def health_deep():
        def _check():
            with engine.connect() as conn:
                conn.exec_driver_sql("SELECT 1;")
                mode = conn.exec_driver_sql("PRAGMA journal_mode;").scalar()
                return str(mode or "").strip().lower()

        try:
            journal_mode = sqlite_busy_retry(_check)
        except Exception as e:
            return JSONResponse(status_code=503, content={"status": "error", "db": {"ok": False, "error": f"{type(e).__name__}: {e}"}})
        ok = journal_mode == "wal"
        status = 200 if ok else 503
        return JSONResponse(status_code=status, content={"status": "ok" if ok else "error", "db": {"ok": ok, "journal_mode": journal_mode}})

    @app.get("/metrics")
    def global_metrics():
        """
        Global /metrics endpoint exposing cache metrics in Prometheus format.
        Exposes cache_hit and cache_mismatch_count as required.
        """
        try:
            from api.cache_service import get_cache_service
            cache_service = get_cache_service()
            prometheus_metrics = cache_service.get_prometheus_metrics()
            return PlainTextResponse(
                content=prometheus_metrics,
                media_type="text/plain; version=0.0.4"
            )
        except Exception as e:
            logger.warning(f"Error generating Prometheus metrics: {e}")
            return PlainTextResponse(
                content="# ecoaims_cache_metrics_error 1\n",
                media_type="text/plain; version=0.0.4",
                status_code=200
            )

    contract_version = CONTRACT_VERSION
    contract_hash = CONTRACT_HASH
    register_system_routes(app, contract_version=contract_version, contract_hash=contract_hash)
    register_indoor_routes(app)
    register_indoor_v1_data_routes(app)
    contracts, endpoint_map = build_contracts_and_endpoint_map(contract_version=contract_version, contract_hash=contract_hash)

    registry_manifest_id = REGISTRY_MANIFEST_ID
    for meta in endpoint_map.values():
        meta["contract_manifest_id"] = registry_manifest_id
        meta["contract_manifest_version"] = contract_version
        meta["contract_manifest_hash"] = contract_hash

    register_contract_routes(
        app,
        contracts=contracts,
        endpoint_map=endpoint_map,
        contract_version=contract_version,
        contract_hash=contract_hash,
        registry_manifest_id=registry_manifest_id,
    )

    api_energy_data = register_monitoring_dashboard_routes(
        app,
        contract_version=contract_version,
        contract_hash=contract_hash,
        alert_manager=alert_manager,
    )

    register_diag_routes(
        app,
        endpoint_map=endpoint_map,
        contract_version=contract_version,
        contract_hash=contract_hash,
        api_energy_data=api_energy_data,
    )
    register_ops_watch_routes(
        app,
        contract_version=contract_version,
        contract_hash=contract_hash,
        endpoint_map=endpoint_map,
        api_energy_data=api_energy_data,
    )

    required_endpoints = build_required_endpoints(REGISTRY_MANIFEST_ID, endpoint_map)
    register_startup_info_route(
        app,
        contract_version=contract_version,
        contract_hash=contract_hash,
        required_endpoints=required_endpoints,
    )
    register_scorecard_routes(app, base_dir=base_dir)

    register_optimizer_dispatch_routes(
        app,
        optimizer_registry=optimizer_registry,
        dashboard_service=dashboard_service,
        optimizer_job_lock=optimizer_job_lock,
        optimizer_jobs=optimizer_jobs,
        optimizer_job_ttl_seconds=optimizer_job_ttl_seconds,
        optimizer_job_max_items=optimizer_job_max_items,
    )
    register_forecasting_routes(
        app,
        forecast_registry=forecast_registry,
        dashboard_service=dashboard_service,
        contract_version=contract_version,
        contract_hash=contract_hash,
        logger=logger,
    )
    register_dashboard_reporting_routes(
        app,
        dashboard_service=dashboard_service,
        contract_version=contract_version,
        contract_hash=contract_hash,
        logger=logger,
    )

    register_pipeline_e2e_routes(
        app,
        run_e2e_pipeline=run_e2e_pipeline_guarded,
        e2e_pipeline_lock=e2e_pipeline_lock,
        e2e_job_lock=e2e_job_lock,
        e2e_jobs=e2e_jobs,
        e2e_job_ttl_seconds=e2e_job_ttl_seconds,
        e2e_job_max_items=e2e_job_max_items,
        enable_internal_debug_endpoints=enable_internal_debug_endpoints,
        qa_internal_debug_token=qa_internal_debug_token,
        mask_sensitive_headers=mask_sensitive_headers,
        logger=logger,
    )
    register_calibration_routes(
        app,
        calibration_service=calibration_service,
        calibration_health_rate_limit=calibration_health_rate_limit,
        calibration_health_window_seconds=calibration_health_window_seconds,
        calibration_health_hits=calibration_health_hits,
        calibration_health_lock=calibration_health_lock,
        logger=logger,
    )

    # ── Simple CSV Upload Endpoint (MASALAH 3 fix) ────────────────────────
    # Frontend mengirim POST /api/upload-csv dengan multipart file "file"
    @app.post("/api/upload-csv")
    async def upload_csv(request: Request):
        """Menerima upload file CSV via multipart form-data.
        
        Field: file (the CSV file)
        Returns: {"status": "success", "filename": "...", "size": ...}
        """
        try:
            form = await request.form()
            file = form.get("file")
            if file is None:
                raise HTTPException(status_code=400, detail="No file uploaded. Use field name 'file'.")
            filename = file.filename or "upload.csv"
            content = await file.read()
            size = len(content)
            # Save temporarily to output/uploads/
            upload_dir = Path(output_dir) / "uploads"
            upload_dir.mkdir(parents=True, exist_ok=True)
            dest = upload_dir / f"{uuid4().hex}_{filename}"
            dest.write_bytes(content)
            logger.info("CSV uploaded: %s (%d bytes) -> %s", filename, size, dest)
            return {
                "status": "success",
                "filename": filename,
                "size": size,
                "saved_as": str(dest.name),
            }
        except HTTPException:
            raise
        except Exception as e:
            logger.error("CSV upload failed: %s", e)
            raise HTTPException(status_code=500, detail=f"Upload failed: {e}")

    _ = normalize_optimizer_backend

    return app


# Module-level app instance for uvicorn (e.g. `uvicorn api.app_factory:app`)
app = create_app()


@app.middleware("http")
async def public_compat_endpoints(request, call_next):
    path = request.url.path
    if request.method == "GET" and path == "/api/reports/benchmarking-summary":
        from fastapi.responses import JSONResponse
        return JSONResponse({"version": "v1", "target": "summary", "metadata": {}, "data": {"pv": {}, "wt": {}, "total": {}, "ranking": {}}})
    return await call_next(request)
