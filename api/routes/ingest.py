"""
Ingestion audit trail endpoints.

SEC-02 / AUTH-02: Every CSV upload from the frontend MUST be logged
with filename, row_count, columns, user_id, and timestamp.

This module is intentionally lightweight — no TensorFlow dependency.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.database import get_db
from api.models import AuditLog

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/ingest", tags=["ingest"])


# ── Request / Response Schemas ──────────────────────────────────────────────


class CsvUploadAuditRequest(BaseModel):
    """
    Payload sent by the frontend after a successful CSV upload.

    In production, `user_id` should be extracted from the JWT token
    (see AUTH-02). For now it is optional and defaults to "unknown".
    """

    filename: str = Field(..., description="Uploaded CSV file name")
    row_count: int = Field(..., ge=1, description="Number of valid data rows")
    columns: list[str] = Field(
        ...,
        min_length=1,
        description="List of column names in the CSV",
    )
    user_id: str | None = Field(
        None,
        description="Authenticated user ID (extracted from JWT in production)",
    )


class CsvUploadAuditResponse(BaseModel):
    status: str = "logged"
    audit_id: int


# ── Route ───────────────────────────────────────────────────────────────────


@router.post(
    "/csv/upload",
    response_model=CsvUploadAuditResponse,
    summary="Log a CSV upload event to the audit trail",
    description=(
        "Non-blocking audit log endpoint. Records filename, row count, "
        "columns, and user ID whenever the frontend uploads a CSV for "
        "forecasting training. Returns 200 even on DB error so the "
        "frontend is never blocked by audit logging."
    ),
)
def log_csv_upload(
    body: CsvUploadAuditRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Persist a CSV upload event to the audit_log table.

    This endpoint is intentionally **non-blocking**: if the database write
    fails, the error is logged server-side and a 200 is still returned.
    The frontend MUST NOT depend on this endpoint for its core workflow.
    """
    # Resolve user_id: in production this comes from the JWT token.
    # The `user_id` field in the request body is accepted for now but
    # should be replaced by JWT extraction in production (see AUTH-02).
    user_id = body.user_id or "unknown"

    entry = AuditLog(
        user_id=user_id,
        action="CSV_UPLOAD",
        details={
            "filename": body.filename,
            "row_count": body.row_count,
            "columns": body.columns,
        },
    )

    try:
        db.add(entry)
        db.commit()
        db.refresh(entry)
        audit_id = entry.id
        logger.info(
            "Audit log created id=%d action=CSV_UPLOAD filename=%s rows=%d user=%s",
            audit_id,
            body.filename,
            body.row_count,
            user_id,
        )
    except Exception:
        logger.exception(
            "Failed to write audit log for CSV upload filename=%s rows=%d user=%s — "
            "returning 200 anyway (non-blocking)",
            body.filename,
            body.row_count,
            user_id,
        )
        # Return a synthetic audit_id so the frontend still gets a valid response.
        audit_id = -1

    return {"status": "logged", "audit_id": audit_id}
