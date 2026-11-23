from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse, PlainTextResponse

from api.scorecard_service import list_available_dates, list_scorecard_metadata, read_scorecard_content, read_scorecard_json, resolve_scorecard_path


def register_scorecard_routes(app: FastAPI, *, base_dir: Path) -> None:
    @app.get("/qa/scorecard/latest")
    def latest_scorecard(format: str = Query(default="json", pattern="^(json|csv)$")):
        try:
            path = resolve_scorecard_path(base_dir, None, format.lower())
        except FileNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e))
        if format.lower() == "json":
            data = read_scorecard_json(path)
            return JSONResponse(content=data)
        _, body = read_scorecard_content(path)
        return PlainTextResponse(content=body, media_type="text/csv; charset=utf-8")

    @app.get("/qa/scorecard/dates")
    def scorecard_dates():
        dates = list_available_dates(base_dir)
        return {"dates": dates, "count": len(dates)}

    @app.get("/qa/scorecard/metadata")
    def scorecard_metadata(date: str | None = Query(default=None, pattern="^\\d{8}$")):
        items = list_scorecard_metadata(base_dir, date_str=date)
        return {"items": items, "count": len(items)}

    @app.get("/qa/scorecard/{date_str}")
    def scorecard_by_date(date_str: str, format: str = Query(default="json", pattern="^(json|csv)$")):
        if not (len(date_str) == 8 and date_str.isdigit()):
            raise HTTPException(status_code=400, detail="date must be YYYYMMDD")
        try:
            path = resolve_scorecard_path(base_dir, date_str, format.lower())
        except FileNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e))
        if format.lower() == "json":
            data = read_scorecard_json(path)
            return JSONResponse(content=data)
        _, body = read_scorecard_content(path)
        return PlainTextResponse(content=body, media_type="text/csv; charset=utf-8")
