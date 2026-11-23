from api.routes.ai.forecasting import register_forecasting_routes
from api.routes.ai.optimizer_dispatch import register_optimizer_dispatch_routes
from api.routes.ai.optimizer_simple import register_optimize_simple_route

__all__ = [
    "register_forecasting_routes",
    "register_optimize_simple_route",
    "register_optimizer_dispatch_routes",
]
