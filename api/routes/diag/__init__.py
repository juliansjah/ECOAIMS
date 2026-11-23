from api.routes.diag.diagnostics import register_diag_routes
from api.routes.diag.system_startup import register_startup_info_route, register_system_routes

__all__ = [
    "register_diag_routes",
    "register_startup_info_route",
    "register_system_routes",
]
