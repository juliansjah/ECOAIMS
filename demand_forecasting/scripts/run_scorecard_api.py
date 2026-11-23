"""
Legacy QA Scorecard HTTP server (compatibility/dev only).

Entrypoint kanonik backend adalah FastAPI:
- uvicorn api.qa_scorecard_fastapi:app --port 8008

Script ini dipertahankan untuk kompatibilitas, tetapi default port-nya dibuat
berbeda agar tidak bentrok dengan FastAPI kanonik.
"""

import argparse
import json
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import sys
import os

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from api.scorecard_service import find_latest_date, list_available_dates, list_scorecard_metadata, resolve_scorecard_path, read_scorecard_content


def _find_latest_date(output_dir: Path) -> str | None:
    return find_latest_date(output_dir)


def _resolve_scorecard_path(output_dir: Path, date_str: str | None, fmt: str) -> Path:
    return resolve_scorecard_path(output_dir, date_str, fmt)


def _read_scorecard(path: Path) -> tuple[str, str]:
    return read_scorecard_content(path)


def create_handler(output_dir: str):
    base_dir = Path(output_dir).resolve()

    class ScorecardHandler(BaseHTTPRequestHandler):
        def _send_json(self, status: int, payload: dict):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/")
            qs = parse_qs(parsed.query)
            if path == "/health":
                self._send_json(200, {"status": "ok"})
                return
            if path == "/qa/scorecard/dates":
                dates = list_available_dates(base_dir)
                self._send_json(200, {"dates": dates, "count": len(dates)})
                return
            if path == "/qa/scorecard/metadata":
                date_str = (qs.get("date", [""])[0] or "").strip()
                if date_str and not (len(date_str) == 8 and date_str.isdigit()):
                    self._send_json(400, {"error": "date must be YYYYMMDD"})
                    return
                items = list_scorecard_metadata(base_dir, date_str=date_str or None)
                self._send_json(200, {"items": items, "count": len(items)})
                return
            if path == "/qa/scorecard/latest":
                fmt = (qs.get("format", ["json"])[0] or "json").lower()
                if fmt not in ("json", "csv"):
                    self._send_json(400, {"error": "format must be json or csv"})
                    return
                try:
                    p = _resolve_scorecard_path(base_dir, None, fmt)
                    content_type, body = _read_scorecard(p)
                    body_bytes = body.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", content_type)
                    self.send_header("Content-Length", str(len(body_bytes)))
                    self.end_headers()
                    self.wfile.write(body_bytes)
                except FileNotFoundError as e:
                    self._send_json(404, {"error": str(e)})
                return
            if path.startswith("/qa/scorecard/"):
                date_str = path.split("/")[-1]
                if not (len(date_str) == 8 and date_str.isdigit()):
                    self._send_json(400, {"error": "date must be YYYYMMDD"})
                    return
                fmt = (qs.get("format", ["json"])[0] or "json").lower()
                if fmt not in ("json", "csv"):
                    self._send_json(400, {"error": "format must be json or csv"})
                    return
                try:
                    p = _resolve_scorecard_path(base_dir, date_str, fmt)
                    content_type, body = _read_scorecard(p)
                    body_bytes = body.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", content_type)
                    self.send_header("Content-Length", str(len(body_bytes)))
                    self.end_headers()
                    self.wfile.write(body_bytes)
                except FileNotFoundError as e:
                    self._send_json(404, {"error": str(e)})
                return
            self._send_json(404, {"error": "not found"})

    return ScorecardHandler


def main():
    parser = argparse.ArgumentParser(description="QA Scorecard API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8012)
    parser.add_argument("--output-dir", default="output/csv")
    args = parser.parse_args()
    handler = create_handler(args.output_dir)
    server = ThreadingHTTPServer((args.host, args.port), handler)
    print(f"QA Scorecard API running at http://{args.host}:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
