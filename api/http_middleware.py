from __future__ import annotations

import time
import uuid
from typing import Callable

from fastapi import FastAPI, Request


def add_request_id_middleware(
    app: FastAPI,
    *,
    header_name: str = "X-Request-ID",
    skip_paths: set[str] | None = None,
    log_requests: bool = True,
    logger,
) -> None:
    skip = skip_paths or set()

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next: Callable):
        started = time.perf_counter()
        request_id = request.headers.get(header_name) or uuid.uuid4().hex
        request.state.request_id = request_id
        status_code = 500
        try:
            response = await call_next(request)
            status_code = int(response.status_code)
            return response
        finally:
            if log_requests and request.url.path not in skip:
                duration_ms = int((time.perf_counter() - started) * 1000)
                logger.info(
                    "http_request request_id=%s method=%s path=%s status=%s duration_ms=%s",
                    request_id,
                    request.method,
                    request.url.path,
                    status_code,
                    duration_ms,
                )
