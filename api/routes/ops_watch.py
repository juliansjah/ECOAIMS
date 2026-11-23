from __future__ import annotations

import json
import os
import re
import threading
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from fastapi import FastAPI, Query, Request
from fastapi.responses import PlainTextResponse


_RE_APP_HTTP = re.compile(r"http_request method=(?P<method>[A-Z]+)\s+path=(?P<path>\S+)\s+status=(?P<status>\d{3})")
_RE_ACCESS = re.compile(r"\"(?P<method>[A-Z]+)\s+(?P<path>\S+)\s+HTTP/[0-9.]+\"\s+(?P<status>\d{3})")


def _tail_text(path: Path, *, max_bytes: int) -> list[str]:
    try:
        with path.open("rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            start = max(0, size - int(max_bytes))
            f.seek(start, os.SEEK_SET)
            chunk = f.read()
        text = chunk.decode("utf-8", errors="replace")
        lines = text.splitlines()
        if start > 0 and lines:
            lines = lines[1:]
        return lines
    except Exception:
        return []


def _parse_events(lines: list[str], *, since: datetime) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    events: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        ts_raw = obj.get("timestamp")
        msg = obj.get("message")
        if not isinstance(ts_raw, str) or not isinstance(msg, str):
            continue
        try:
            ts = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
        except Exception:
            continue
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        if ts < since:
            continue

        method = None
        path = None
        status = None
        m = _RE_APP_HTTP.search(msg)
        if m:
            method = m.group("method")
            path = m.group("path")
            status = int(m.group("status"))
        else:
            m2 = _RE_ACCESS.search(msg)
            if m2:
                method = m2.group("method")
                path = m2.group("path")
                status = int(m2.group("status"))
        ev = {"ts": ts.isoformat(), "method": method, "path": path, "status": status, "level": obj.get("level"), "logger": obj.get("logger")}
        events.append(ev)
        if isinstance(status, int) and status >= 400:
            errors.append(ev)
        elif str(obj.get("level")).upper() in {"ERROR", "CRITICAL"}:
            errors.append({**ev, "status": status, "message": msg})
    return events, errors


def register_ops_watch_routes(
    app: FastAPI,
    *,
    contract_version: str,
    contract_hash: str,
    endpoint_map: dict[str, dict[str, str]],
    api_energy_data: Callable[..., dict[str, Any]],
) -> None:
    log_path = Path(os.getenv("ECOAIMS_BACKEND_LOG_PATH", ".run/backend.log"))
    cache_path = Path(os.getenv("ECOAIMS_OPS_WATCH_CACHE_PATH", ".run/ops_watch_latest.txt"))

    def build_report_text(*, base_url: str, tail: int, minutes: int, stream_id: str) -> str:
        now = datetime.now(timezone.utc)
        since = now - timedelta(minutes=int(minutes))
        lines = _tail_text(log_path, max_bytes=5_000_000)
        events, errors = _parse_events(lines, since=since)

        by_minute: dict[str, dict[str, int]] = {}
        endpoint_err: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        health_non_200 = 0
        for ev in events:
            ts = ev.get("ts")
            status = ev.get("status")
            path = ev.get("path") or "unknown"
            if not isinstance(ts, str) or not isinstance(status, int):
                continue
            try:
                dt_ts = datetime.fromisoformat(ts)
            except Exception:
                continue
            if dt_ts.tzinfo is None:
                dt_ts = dt_ts.replace(tzinfo=timezone.utc)
            minute_key = dt_ts.replace(second=0, microsecond=0).isoformat()
            bucket = by_minute.get(minute_key)
            if bucket is None:
                bucket = {"total": 0, "2xx": 0, "4xx": 0, "5xx": 0, "429": 0, "500": 0}
                by_minute[minute_key] = bucket
            bucket["total"] += 1
            if 200 <= status <= 299:
                bucket["2xx"] += 1
            elif 400 <= status <= 499:
                bucket["4xx"] += 1
            elif 500 <= status <= 599:
                bucket["5xx"] += 1
            if status == 429:
                bucket["429"] += 1
                endpoint_err[path]["429"] += 1
            if status == 500:
                bucket["500"] += 1
                endpoint_err[path]["500"] += 1
            if status >= 400:
                endpoint_err[path][str(status)] += 1
            if path == "/health" and status != 200:
                health_non_200 += 1

        minute_rows = []
        for k in sorted(by_minute.keys())[-min(240, len(by_minute)) :]:
            minute_rows.append({"minute": k, **by_minute[k]})

        top_err = []
        for p, cnts in endpoint_err.items():
            total_err = sum(int(v) for v in cnts.values())
            top_err.append((total_err, p, dict(cnts)))
        top_err.sort(reverse=True)

        try:
            diag = api_energy_data(stream_id=stream_id, limit=12)
            recs = diag.get("records") if isinstance(diag, dict) else None
            records_count = len(recs) if isinstance(recs, list) else None
        except Exception:
            records_count = None

        out_lines: list[str] = []
        out_lines.append("=== BACKEND OPS WATCH ===")
        out_lines.append(f"generated_at={now.isoformat()}")
        out_lines.append(f"base_url={base_url}")
        out_lines.append(f"contract_version={contract_version}")
        out_lines.append(f"contract_hash={contract_hash}")
        out_lines.append(f"endpoint_registry_count={len(endpoint_map)}")
        out_lines.append("")
        out_lines.append("=== DIAG SNAPSHOT ===")
        out_lines.append("health=ok")
        out_lines.append(f"health_non_200_in_window={health_non_200}")
        out_lines.append(f"diag_monitoring_records_count={records_count}")
        out_lines.append("")
        out_lines.append("=== LOG SUMMARY (per-minute) ===")
        out_lines.append(f"window_minutes={int(minutes)} events={len(events)} errors={len(errors)}")
        if minute_rows:
            out_lines.append("minute,total,2xx,4xx,5xx,429,500")
            for r in minute_rows[-min(30, len(minute_rows)) :]:
                out_lines.append(f"{r['minute']},{r['total']},{r['2xx']},{r['4xx']},{r['5xx']},{r['429']},{r['500']}")
        else:
            out_lines.append("no_recent_events_in_log_window")
        out_lines.append("")
        out_lines.append("=== TOP ERROR ENDPOINTS ===")
        if top_err:
            for total_err, p, cnts in top_err[:10]:
                out_lines.append(f"{p} total_err={total_err} counts={cnts}")
        else:
            out_lines.append("none")
        out_lines.append("")
        out_lines.append("=== RECENT ERRORS (tail) ===")
        if errors:
            for ev in errors[-int(tail) :]:
                out_lines.append(json.dumps(ev, ensure_ascii=False))
        else:
            out_lines.append("none")
        return "\n".join(out_lines)

    def _write_cache(text: str) -> None:
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(text, encoding="utf-8")
        except Exception:
            pass

    def _auto_loop() -> None:
        base_url = os.getenv("ECOAIMS_API_BASE_URL_CANONICAL") or "http://127.0.0.1:8008"
        interval_s = float(os.getenv("ECOAIMS_OPS_WATCH_INTERVAL_S", "10"))
        while True:
            try:
                txt = build_report_text(base_url=base_url, tail=120, minutes=60, stream_id="default")
                _write_cache(txt)
            except Exception:
                pass
            time.sleep(max(2.0, interval_s))

    if os.getenv("ECOAIMS_OPS_WATCH_ENABLE", "1").strip() not in {"0", "false", "False"}:
        t = threading.Thread(target=_auto_loop, daemon=True)
        t.start()

    @app.get("/ops/watch")
    def ops_watch(
        request: Request,
        tail: int = Query(default=200, ge=10, le=5000),
        minutes: int = Query(default=60, ge=1, le=24 * 60),
        stream_id: str = Query(default="default"),
    ):
        host = request.headers.get("host") or "127.0.0.1"
        base_url = f"{request.url.scheme}://{host}"
        txt = build_report_text(base_url=base_url, tail=int(tail), minutes=int(minutes), stream_id=stream_id)
        _write_cache(txt)
        return PlainTextResponse(txt, media_type="text/plain; charset=utf-8")
