from __future__ import annotations

"""
Legacy QA Scorecard HTTP handler (compatibility only).

Entrypoint kanonik backend adalah FastAPI:
- uvicorn api.qa_scorecard_fastapi:app --port 8008
"""

import json
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from api.scorecard_service import (
    find_latest_date,
    list_available_dates,
    list_scorecard_metadata,
    read_scorecard_content,
    resolve_scorecard_path,
)


def _find_latest_date(output_dir: Path) -> str | None:
    return find_latest_date(output_dir)


def _resolve_scorecard_path(output_dir: Path, date_str: str | None, fmt: str) -> Path:
    return resolve_scorecard_path(output_dir, date_str, fmt)


def create_handler(output_dir: str):
    base_dir = Path(output_dir)

    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, payload, status_code: int = 200) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_text(self, body: str, content_type: str, status_code: int = 200) -> None:
            raw = body.encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/")
            qs = parse_qs(parsed.query or "")

            try:
                if path == "/qa/scorecard/dates":
                    dates = list_available_dates(base_dir)
                    self._send_json({"count": len(dates), "dates": dates})
                    return

                if path == "/qa/scorecard/metadata":
                    date = (qs.get("date") or [None])[0]
                    items = list_scorecard_metadata(base_dir, date_str=date)
                    self._send_json({"count": len(items), "items": items})
                    return

                if path == "/qa/scorecard/latest":
                    fmt = (qs.get("format") or ["json"])[0]
                    scorecard_path = resolve_scorecard_path(base_dir, None, fmt)
                    content_type, body = read_scorecard_content(scorecard_path)
                    self._send_text(body, content_type)
                    return

                if path.startswith("/qa/scorecard/"):
                    date = path.split("/")[-1]
                    fmt = (qs.get("format") or ["json"])[0]
                    scorecard_path = resolve_scorecard_path(base_dir, date, fmt)
                    content_type, body = read_scorecard_content(scorecard_path)
                    self._send_text(body, content_type)
                    return

                self._send_json({"detail": "not found"}, status_code=404)
            except FileNotFoundError as e:
                self._send_json({"detail": str(e)}, status_code=404)
            except Exception as e:
                self._send_json({"detail": "internal error", "error": str(e)}, status_code=500)

        def log_message(self, format: str, *args) -> None:
            return

    return Handler
