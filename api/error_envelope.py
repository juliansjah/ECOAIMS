from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    code: str = Field(...)
    message: str = Field(...)
    details: dict[str, Any] | None = None


class ErrorEnvelope(BaseModel):
    ok: bool = False
    error: ErrorDetail
    request_id: str | None = None


def error_envelope(*, code: str, message: str, details: dict[str, Any] | None = None, request_id: str | None = None) -> dict[str, Any]:
    return ErrorEnvelope(error=ErrorDetail(code=code, message=message, details=details), request_id=request_id).model_dump()

