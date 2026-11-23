from api.routes.ai import register_forecasting_routes, register_optimize_simple_route, register_optimizer_dispatch_routes
from api.routes.calibration import register_calibration_routes
from api.routes.contracts_registry import register_contract_routes
from api.routes.dashboard import AlertCheckPayload, register_dashboard_reporting_routes, register_monitoring_dashboard_routes
from api.routes.diag import register_diag_routes, register_startup_info_route, register_system_routes
from api.routes.indoor import register_indoor_routes
from api.routes.indoor_v1_data import register_indoor_v1_data_routes
from api.routes.auth import register_auth_routes, get_current_user, require_role
from api.routes.ops_watch import register_ops_watch_routes
from api.routes.qa import PipelineE2ERunPayload, register_pipeline_e2e_routes, register_scorecard_routes
from api.routes.reports_precooling_impact import router as reports_precooling_impact_router
from api.routes.reports_files import register_reports_files_routes
from api.routes.ingest import router as ingest_router
from api.routes.supply_physical import router as supply_physical_router
from api.routes.supply_baseline import router as supply_baseline_router
from api.routes.supply_leaderboard import router as supply_leaderboard_router, reports_router as supply_reports_router
from api.routes.supply_manifest import router as supply_manifest_router
from api.routes.supply_predictions import router as supply_predictions_router
from api.routes.supply_weather_upload import router as supply_weather_upload_router
from api.routes.bms_bridge import router as bms_bridge_router
from api.routes.precooling_ai_api import router as precooling_ai_router
from api.routes.optimization_advisory_api import router as optimization_advisory_router

__all__ = [
    "optimization_advisory_router",
    "precooling_ai_router",


    "supply_physical_router",
    "supply_baseline_router",
    "supply_leaderboard_router",
    "supply_reports_router",
    "supply_manifest_router",
    "supply_predictions_router",
    "supply_weather_upload_router",
    "bms_bridge_router",
    "AlertCheckPayload",
    "PipelineE2ERunPayload",
    "ingest_router",
    "register_calibration_routes",
    "register_contract_routes",
    "register_dashboard_reporting_routes",
    "register_diag_routes",
    "register_auth_routes",
    "get_current_user",
    "require_role",
    "register_forecasting_routes",
    "register_monitoring_dashboard_routes",
    "register_indoor_routes",
    "register_indoor_v1_data_routes",
    "register_optimize_simple_route",
    "register_optimizer_dispatch_routes",
    "register_ops_watch_routes",
    "register_pipeline_e2e_routes",
    "register_reports_files_routes",
    "register_scorecard_routes",
    "register_startup_info_route",
    "register_system_routes",
    "reports_precooling_impact_router",
]



