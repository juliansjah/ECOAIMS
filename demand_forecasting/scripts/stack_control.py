from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


def _pid_running(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except Exception:
        return False


def _read_pid(path: Path) -> int | None:
    try:
        raw = path.read_text(encoding="utf-8").strip()
        if not raw:
            return None
        return int(raw)
    except Exception:
        return None


def _write_pid(path: Path, pid: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(int(pid)), encoding="utf-8")


def _kill_pg(pid: int, sig: int) -> bool:
    try:
        os.killpg(pid, sig)
        return True
    except Exception:
        return False


def _terminate(pid: int, timeout_s: float = 8.0) -> dict[str, Any]:
    out: dict[str, Any] = {"pid": pid, "stopped": False, "signal": "INT"}
    if not _pid_running(pid):
        out["stopped"] = True
        return out
    _kill_pg(pid, signal.SIGINT)
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        if not _pid_running(pid):
            out["stopped"] = True
            return out
        time.sleep(0.15)
    out["signal"] = "KILL"
    _kill_pg(pid, signal.SIGKILL)
    out["stopped"] = True
    return out


def _start_process(cmd: list[str], cwd: Path, env: dict[str, str], pid_file: Path, log_file: Path) -> dict[str, Any]:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    fp = log_file.open("ab")
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd),
        env=env,
        stdout=fp,
        stderr=subprocess.STDOUT,
        preexec_fn=os.setsid,
    )
    _write_pid(pid_file, proc.pid)
    return {"pid": proc.pid, "cmd": cmd, "cwd": str(cwd), "log_file": str(log_file)}


def _wait_http_ok(url: str, timeout_s: float = 20.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        try:
            with urllib.request.urlopen(url, timeout=2.5) as resp:
                if 200 <= int(resp.status) < 300:
                    return True
        except urllib.error.HTTPError as e:
            if 200 <= int(e.code) < 300:
                return True
        except Exception:
            pass
        time.sleep(0.35)
    return False


def _port_available(host: str, port: int) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((host, int(port)))
        return True
    except Exception:
        return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["up", "down", "restart", "status"])
    parser.add_argument("--api-host", default=os.getenv("API_HOST", "127.0.0.1"))
    parser.add_argument("--api-port", type=int, default=int(os.getenv("API_PORT", "8009")))
    parser.add_argument("--fe-repo", default=os.getenv("FE_REPO", ""))
    parser.add_argument("--no-open", action="store_true", default=True)
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    run_dir = repo_root / ".run"
    run_dir.mkdir(parents=True, exist_ok=True)

    pid_backend = run_dir / "backend.pid"
    pid_frontend = run_dir / "frontend.pid"
    log_backend = run_dir / "backend.log"
    log_frontend = run_dir / "frontend.log"

    base_url = f"http://{args.api_host}:{int(args.api_port)}"
    health_url = f"{base_url}/health"

    fe_repo = str(args.fe_repo).strip()
    if not fe_repo:
        fe_repo = os.getenv("ECOAIMS_FE_REPO", "")
    if not fe_repo:
        raise SystemExit("missing FE_REPO (set FE_REPO in Makefile or env)")
    fe_repo_path = Path(fe_repo).expanduser().resolve()

    def status() -> dict[str, Any]:
        bpid = _read_pid(pid_backend) or 0
        fpid = _read_pid(pid_frontend) or 0
        return {
            "base_url": base_url,
            "health_url": health_url,
            "backend": {"pid": bpid, "running": _pid_running(bpid), "pid_file": str(pid_backend), "log": str(log_backend)},
            "frontend": {"pid": fpid, "running": _pid_running(fpid), "pid_file": str(pid_frontend), "log": str(log_frontend)},
        }

    if args.action == "status":
        sys.stdout.write(json.dumps(status(), indent=2) + "\n")
        return 0

    if args.action in {"down", "restart"}:
        st = status()
        out: dict[str, Any] = {"stopped": []}
        if st["frontend"]["running"]:
            out["stopped"].append(_terminate(int(st["frontend"]["pid"])))
        if st["backend"]["running"]:
            out["stopped"].append(_terminate(int(st["backend"]["pid"])))
        for p in [pid_backend, pid_frontend]:
            try:
                p.unlink(missing_ok=True)
            except Exception:
                pass
        sys.stdout.write(json.dumps(out, indent=2) + "\n")
        if args.action == "down":
            return 0

    st = status()
    if st["backend"]["running"] or st["frontend"]["running"]:
        raise SystemExit("stack already running (use restart or down first)")

    if not _port_available(str(args.api_host), int(args.api_port)):
        raise SystemExit(f"port already in use: {args.api_host}:{int(args.api_port)} (stop that process or choose another API_PORT)")

    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    env["ECOAIMS_API_BASE_URL_CANONICAL"] = base_url

    backend_cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "api.qa_scorecard_fastapi:app",
        "--host",
        str(args.api_host),
        "--port",
        str(int(args.api_port)),
    ]
    backend = _start_process(backend_cmd, cwd=repo_root, env=env, pid_file=pid_backend, log_file=log_backend)
    ok = _wait_http_ok(health_url, timeout_s=25.0)
    if not ok:
        _terminate(int(backend["pid"]))
        raise SystemExit(f"backend not ready at {health_url}")

    fe_env = dict(env)
    fe_env["ECOAIMS_API_BASE_URL_CANONICAL"] = base_url
    fe_env["ECOAIMS_API_BASE_URL"] = base_url
    fe_env["ECOAIMS_REQUIRE_CANONICAL_POLICY"] = "false"
    fe_env["ECOAIMS_ALLOW_MINIMAL_STARTUP_INFO"] = "true"
    if args.no_open:
        fe_env["NO_OPEN"] = "1"

    frontend_cmd = ["make", "run-frontend-canonical", f"ECOAIMS_API_BASE_URL_CANONICAL={base_url}"]
    frontend = _start_process(frontend_cmd, cwd=fe_repo_path, env=fe_env, pid_file=pid_frontend, log_file=log_frontend)
    sys.stdout.write(json.dumps({"started": {"backend": backend, "frontend": frontend}, "base_url": base_url}, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
