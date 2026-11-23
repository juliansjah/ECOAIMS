from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SmokeCase:
    name: str
    ok: bool
    detail: str = ""


def _wait_port(host: str, port: int, timeout_sec: float = 20.0, proc: subprocess.Popen | None = None) -> tuple[bool, str]:
    started = time.time()
    while time.time() - started < timeout_sec:
        if proc is not None:
            rc = proc.poll()
            if rc is not None:
                return False, f"process_exited rc={rc}"
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return True, ""
        except OSError:
            time.sleep(0.2)
    return False, "timeout_waiting_port"


def _start_dashboard(root: Path, log_path: Path) -> subprocess.Popen:
    python = root / "venv" / "bin" / "python"
    if not python.exists():
        python = root / ".venv" / "bin" / "python"
    if not python.exists():
        python = Path(sys.executable)
    env = os.environ.copy()
    env.setdefault("ECOAIMS_API_BASE_URL", "http://127.0.0.1:1")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_file = open(log_path, "wb")
    proc = subprocess.Popen(
        [str(python), "dashboard/integrated_dashboard.py"],
        cwd=str(root),
        env=env,
        stdout=log_file,
        stderr=log_file,
        start_new_session=True,
    )
    try:
        log_file.close()
    except Exception:
        pass
    return proc


def _stop_process(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except Exception:
        try:
            proc.terminate()
        except Exception:
            return


def _run() -> list[SmokeCase]:
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        return [SmokeCase(name="playwright_available", ok=True, detail=f"skipped: {e}")]

    root = Path(__file__).resolve().parents[1]
    dash_script = root / "dashboard" / "integrated_dashboard.py"
    if not dash_script.exists():
        return [SmokeCase(name="dashboard_smoke", ok=True, detail="skipped: integrated_dashboard_removed")]
    host = "127.0.0.1"
    port = int(os.environ.get("ECOAIMS_DASH_PORT", "8050"))
    url = f"http://{host}:{port}/"

    log_path = root / "build" / "browser_smoke_dash.log"
    if _wait_port(host, port, timeout_sec=1.0)[0]:
        proc = None
        started_by_test = False
    else:
        proc = _start_dashboard(root=root, log_path=log_path)
        started_by_test = True

    try:
        ok, detail = _wait_port(host, port, timeout_sec=35.0, proc=proc)
        if not ok:
            log_tail = ""
            if log_path.exists():
                try:
                    text = log_path.read_text(encoding="utf-8", errors="replace")
                    log_tail = text[-2000:]
                except Exception:
                    log_tail = ""
            combined = detail if not log_tail else f"{detail} log_tail={log_tail}"
            return [SmokeCase(name="dashboard_server_start", ok=False, detail=combined)]

        results: list[SmokeCase] = []
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()

            def case(name: str, fn) -> None:
                try:
                    fn()
                    results.append(SmokeCase(name=name, ok=True))
                except Exception as e:
                    results.append(SmokeCase(name=name, ok=False, detail=str(e)))

            case(
                "dashboard_loads",
                lambda: (
                    page.goto(url, wait_until="domcontentloaded", timeout=20000),
                    page.get_by_text("ECO-AIMS Energy Management System").wait_for(timeout=20000),
                ),
            )

            case(
                "navigate_precooling_tab",
                lambda: (
                    page.get_by_text("🧊 Precooling / LAEOPF").click(timeout=20000),
                    page.locator("#precooling-zone").wait_for(timeout=20000),
                ),
            )

            case(
                "navigate_settings_tab",
                lambda: (
                    page.get_by_text("⚙️ Settings").click(timeout=20000),
                    page.locator("#pcs-load").wait_for(timeout=20000),
                ),
            )

            browser.close()
        return results
    finally:
        if started_by_test and proc is not None:
            _stop_process(proc)


def main() -> int:
    results = _run()
    failed = [r for r in results if not r.ok]
    for r in results:
        status = "ok" if r.ok else "fail"
        msg = f"{status} {r.name}"
        if r.detail:
            msg = f"{msg} detail={r.detail}"
        print(msg)
    return 2 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
