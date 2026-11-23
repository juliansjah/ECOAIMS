from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SmokeResult:
    name: str
    ok: bool
    detail: str = ""


def _run_step(name: str, fn) -> SmokeResult:
    try:
        fn()
        return SmokeResult(name=name, ok=True)
    except Exception as e:
        return SmokeResult(name=name, ok=False, detail=str(e))


def _smoke_import_and_register_callbacks() -> None:
    root = Path(__file__).resolve().parents[1]
    dash_script = root / "dashboard" / "integrated_dashboard.py"
    if not dash_script.exists():
        return
    sys.path.insert(0, str(root))
    from dashboard import integrated_dashboard

    integrated_dashboard.init_callbacks(integrated_dashboard.app)
    integrated_dashboard.init_callbacks(integrated_dashboard.app)


def _smoke_layout_builds() -> None:
    root = Path(__file__).resolve().parents[1]
    dash_script = root / "dashboard" / "integrated_dashboard.py"
    if not dash_script.exists():
        return
    sys.path.insert(0, str(root))
    from dashboard import integrated_dashboard

    _ = integrated_dashboard.app.layout
    _ = integrated_dashboard.monitoring_tab.layout()
    _ = integrated_dashboard.forecasting_tab.layout()
    _ = integrated_dashboard.precooling_tab.layout()
    _ = integrated_dashboard.settings_tab.layout()


def _smoke_precooling_api_error_path() -> None:
    os.environ["ECOAIMS_API_BASE_URL"] = "http://127.0.0.1:1"
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from dashboard.tabs.precooling.services import precooling_api

    resp = precooling_api.get_status("office_a")
    if resp.get("ok") is True:
        raise RuntimeError("expected_precooling_api_to_fail_when_backend_unavailable")

    resp2 = precooling_api.post_simulate(
        zone_id="office_a",
        scenario="optimized",
        payload={"weather": [], "indoor": [], "energy": [], "optimizer_backend": "grid"},
        objective_weights={"cost": 1.0},
    )
    if resp2.get("ok") is True:
        raise RuntimeError("expected_precooling_simulate_to_fail_when_backend_unavailable")


def main() -> int:
    steps = [
        ("dashboard_import_and_register_callbacks", _smoke_import_and_register_callbacks),
        ("dashboard_layout_builds", _smoke_layout_builds),
        ("precooling_api_error_path", _smoke_precooling_api_error_path),
    ]
    results = [_run_step(name, fn) for name, fn in steps]
    failed = [r for r in results if not r.ok]
    for r in results:
        status = "ok" if r.ok else "fail"
        line = f"{status} {r.name}"
        if r.detail:
            line = f"{line} detail={r.detail}"
        print(line)
    if failed:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
