from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True)
class ProcSpec:
    name: str
    popen_args: list[str]
    env: dict[str, str]


def _http_get_json(url: str, timeout_s: float = 2.5) -> dict[str, Any]:
    req = urllib.request.Request(url, method="GET", headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        raw = resp.read().decode("utf-8", "ignore")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("expected JSON object")
    return data


def _pids_listening_on_port(port: int) -> list[int]:
    try:
        out = subprocess.check_output(
            ["lsof", "-tiTCP:%d" % port, "-sTCP:LISTEN"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
    except Exception:
        return []
    pids: list[int] = []
    for part in out.splitlines():
        part = part.strip()
        if part.isdigit():
            pids.append(int(part))
    return pids


def _kill_pids(pids: list[int], sig: int) -> None:
    for pid in pids:
        try:
            os.kill(pid, sig)
        except Exception:
            continue


def _free_port(port: int, grace_s: float = 1.2) -> None:
    pids = _pids_listening_on_port(port)
    if not pids:
        return
    _kill_pids(pids, signal.SIGINT)
    deadline = time.time() + grace_s
    while time.time() < deadline:
        if not _pids_listening_on_port(port):
            return
        time.sleep(0.1)
    _kill_pids(_pids_listening_on_port(port), signal.SIGKILL)


def _wait_ready(base_url: str, dash_url: str, timeout_s: float = 25.0) -> dict[str, Any]:
    checks = [
        "/health",
        "/api/startup-info",
        "/api/contracts/index",
        "/diag/doctor",
        "/api/energy-data?stream_id=default&limit=12",
    ]
    start = time.time()
    last_error: str | None = None
    while time.time() - start < timeout_s:
        ok = True
        results: dict[str, Any] = {"base_url": base_url, "dash_url": dash_url, "checks": {}, "ts": datetime.now(timezone.utc).isoformat()}
        for path in checks:
            url = f"{base_url}{path}"
            try:
                data = _http_get_json(url, timeout_s=2.5)
                results["checks"][path] = {"ok": True, "keys": list(data.keys())[:10]}
            except Exception as e:
                ok = False
                last_error = f"{path}: {type(e).__name__}: {e}"
                results["checks"][path] = {"ok": False, "error": last_error}
                break
        if ok:
            results["ok"] = True
            return results
        time.sleep(0.25)
    return {"ok": False, "base_url": base_url, "dash_url": dash_url, "error": last_error, "ts": datetime.now(timezone.utc).isoformat()}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api-host", default="127.0.0.1")
    ap.add_argument("--api-port", type=int, default=8008)
    ap.add_argument("--dash-host", default="127.0.0.1")
    ap.add_argument("--dash-port", type=int, default=8050)
    ap.add_argument("--no-reload", action="store_true")
    args = ap.parse_args(argv[1:])

    api_base_url = f"http://{args.api_host}:{args.api_port}"
    dash_url = f"http://{args.dash_host}:{args.dash_port}"

    _free_port(args.api_port)

    api_args = [
        sys.executable,
        "-m",
        "uvicorn",
        "api.qa_scorecard_fastapi:app",
        "--host",
        args.api_host,
        "--port",
        str(args.api_port),
    ]
    if not args.no_reload:
        api_args.append("--reload")

    specs = [
        ProcSpec("api", api_args, dict(os.environ)),
    ]

    procs: list[subprocess.Popen[str]] = []
    try:
        for s in specs:
            procs.append(subprocess.Popen(s.popen_args, env=s.env, text=True))
        readiness = _wait_ready(api_base_url, dash_url, timeout_s=30.0)
        print(json.dumps({"readiness": readiness, "open": {"api_base_url": api_base_url}}, indent=2))
        if not readiness.get("ok"):
            return 1
        while True:
            alive = any(p.poll() is None for p in procs)
            if not alive:
                break
            time.sleep(0.4)
        codes = [p.returncode for p in procs]
        return 0 if all(c == 0 for c in codes if c is not None) else 1
    except KeyboardInterrupt:
        for p in procs:
            try:
                p.send_signal(signal.SIGINT)
            except Exception:
                continue
        return 130


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
