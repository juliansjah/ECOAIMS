from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


def _wait_http_ok(url: str, timeout_s: float) -> bool:
    start = time.time()
    while time.time() - start < timeout_s:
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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fe-repo", required=True)
    parser.add_argument("--api-base-url", required=True)
    parser.add_argument("--dash-host", default=os.getenv("DASH_HOST", "127.0.0.1"))
    parser.add_argument("--dash-port", default=os.getenv("DASH_PORT", "8050"))
    parser.add_argument("--wait-backend-timeout-s", type=float, default=float(os.getenv("ECOAIMS_LAUNCHD_WAIT_BACKEND_S", "45")))
    args = parser.parse_args()

    fe_repo = Path(str(args.fe_repo)).expanduser().resolve()
    api_base_url = str(args.api_base_url).rstrip("/")
    health_url = f"{api_base_url}/health"

    _wait_http_ok(health_url, timeout_s=float(args.wait_backend_timeout_s))

    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    env["ECOAIMS_API_BASE_URL"] = api_base_url
    env["ECOAIMS_API_BASE_URL_CANONICAL"] = api_base_url
    env["ECOAIMS_REQUIRE_CANONICAL_POLICY"] = "false"
    env["ECOAIMS_ALLOW_MINIMAL_STARTUP_INFO"] = "true"
    env["NO_OPEN"] = "1"
    env["ECOAIMS_DASH_HOST"] = str(args.dash_host)
    env["ECOAIMS_DASH_PORT"] = str(args.dash_port)

    os.chdir(str(fe_repo))
    fe_python = fe_repo / "ecoaims_frontend_env" / "bin" / "python"
    py = str(fe_python) if fe_python.exists() else sys.executable
    try:
        subprocess.call([py, "scripts/stop_frontend_port.py", "--port", str(args.dash_port)], env=env)
    except Exception:
        pass
    proc = subprocess.Popen([py, "-m", "ecoaims_frontend.app"], env=env)
    return int(proc.wait())


if __name__ == "__main__":
    raise SystemExit(main())
