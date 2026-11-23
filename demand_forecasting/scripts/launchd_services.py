from __future__ import annotations

import argparse
import os
import plistlib
import subprocess
import sys
from pathlib import Path


def _run(cmd: list[str]) -> int:
    return int(subprocess.call(cmd))


def _run_launchctl(cmd: list[str]) -> int:
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    out = proc.communicate()[0]
    rc = int(proc.returncode or 0)
    if rc in {0, 5}:
        return 0
    sys.stderr.write((out or "").strip() + "\n")
    return rc


def _capture(cmd: list[str]) -> tuple[int, str]:
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    out = proc.communicate()[0]
    return int(proc.returncode or 0), str(out or "")


def _launch_agent_dir() -> Path:
    return Path.home().joinpath("Library", "LaunchAgents")


def _suffix(value: str) -> str:
    s = str(value or "").strip()
    if not s:
        return ""
    if not s.startswith("."):
        s = f".{s}"
    return s


def _label_backend(label_suffix: str) -> str:
    return f"com.ecoaims.adv.backend{_suffix(label_suffix)}"


def _label_frontend(label_suffix: str) -> str:
    return f"com.ecoaims.adv.frontend{_suffix(label_suffix)}"


def _label_contract_watch(label_suffix: str) -> str:
    return f"com.ecoaims.adv.contractwatch{_suffix(label_suffix)}"


def _label_sensor_bridge(label_suffix: str) -> str:
    return f"com.ecoaims.adv.sensorbridge{_suffix(label_suffix)}"


def _plist_paths(
    *,
    label_suffix: str,
    with_backend: bool,
    with_frontend: bool,
    with_contract_watch: bool,
    with_sensor_bridge: bool,
) -> list[Path]:
    d = _launch_agent_dir()
    paths: list[Path] = []
    if with_backend:
        paths.append(d / f"{_label_backend(label_suffix)}.plist")
    if with_frontend:
        paths.append(d / f"{_label_frontend(label_suffix)}.plist")
    if with_contract_watch:
        paths.append(d / f"{_label_contract_watch(label_suffix)}.plist")
    if with_sensor_bridge:
        paths.append(d / f"{_label_sensor_bridge(label_suffix)}.plist")
    return paths


def _write_plist(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f:
        plistlib.dump(payload, f)


def _parse_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    out: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip()
        if not k:
            continue
        if v.startswith('"') and v.endswith('"') and len(v) >= 2:
            v = v[1:-1]
        if v.startswith("'") and v.endswith("'") and len(v) >= 2:
            v = v[1:-1]
        out[k] = v
    return out


def _backend_auth_env(be_repo: Path) -> dict[str, str]:
    env_file = be_repo / ".run" / "backend.env"
    env = _parse_env_file(env_file)
    allow_prefix = "ECOAIMS_"
    out: dict[str, str] = {}
    for k, v in env.items():
        if str(k).startswith(allow_prefix):
            out[str(k)] = str(v)
    for k in [
        "ECOAIMS_AUTH_SECRET",
        "ECOAIMS_ADMIN_USERNAME",
        "ECOAIMS_ADMIN_PASSWORD_SALT",
        "ECOAIMS_ADMIN_PASSWORD_HASH",
        "ECOAIMS_ENFORCE_HTTPS",
        "ECOAIMS_CORS_MODE",
        "ECOAIMS_ALLOWED_ORIGINS",
    ]:
        if k in os.environ and k not in out:
            out[k] = str(os.environ.get(k) or "")
    return {k: v for k, v in out.items() if str(v).strip() != ""}


def _backend_plist(
    *,
    be_repo: Path,
    api_host: str,
    api_port: int,
    label_suffix: str,
    disable_live_energy_file: bool,
) -> dict:
    py = be_repo / ".venv" / "bin" / "python"
    if not py.exists():
        py = be_repo / "venv" / "bin" / "python"
    out_dir = be_repo / ".run" / "launchd"
    out_dir.mkdir(parents=True, exist_ok=True)
    suffix = _suffix(label_suffix)
    env = {
        "PYTHONUNBUFFERED": "1",
    }
    if disable_live_energy_file:
        env["ECOAIMS_DISABLE_LIVE_ENERGY_FILE"] = "1"
    env.update(_backend_auth_env(be_repo))
    return {
        "Label": _label_backend(label_suffix),
        "ProgramArguments": [
            str(py),
            "-m",
            "uvicorn",
            "api.qa_scorecard_fastapi:app",
            "--host",
            str(api_host),
            "--port",
            str(int(api_port)),
        ],
        "WorkingDirectory": str(be_repo),
        "RunAtLoad": True,
        "KeepAlive": True,
        "EnvironmentVariables": env,
        "StandardOutPath": str(out_dir / f"backend{suffix}.out.log"),
        "StandardErrorPath": str(out_dir / f"backend{suffix}.err.log"),
    }


def _frontend_plist(
    *,
    be_repo: Path,
    fe_repo: Path,
    api_base_url: str,
    dash_host: str,
    dash_port: int,
    label_suffix: str,
    fe_build_id: str | None,
) -> dict:
    py = be_repo / "venv" / "bin" / "python"
    wrapper = be_repo / "scripts" / "launchd_frontend_wrapper.py"
    out_dir = be_repo / ".run" / "launchd"
    out_dir.mkdir(parents=True, exist_ok=True)
    env = {
        "PYTHONUNBUFFERED": "1",
    }
    if isinstance(fe_build_id, str) and fe_build_id.strip():
        env["ECOAIMS_FE_BUILD_ID"] = fe_build_id.strip()
    return {
        "Label": _label_frontend(label_suffix),
        "ProgramArguments": [
            str(py),
            str(wrapper),
            "--fe-repo",
            str(fe_repo),
            "--api-base-url",
            str(api_base_url),
            "--dash-host",
            str(dash_host),
            "--dash-port",
            str(int(dash_port)),
        ],
        "WorkingDirectory": str(be_repo),
        "RunAtLoad": True,
        "KeepAlive": True,
        "EnvironmentVariables": env,
        "StandardOutPath": str(out_dir / "frontend.out.log"),
        "StandardErrorPath": str(out_dir / "frontend.err.log"),
    }

def _contract_watch_plist(*, be_repo: Path, api_base_url: str, label_suffix: str, interval_s: float) -> dict:
    py = be_repo / "venv" / "bin" / "python"
    out_dir = be_repo / ".run" / "launchd"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_jsonl = be_repo / ".run" / f"health_contract{_suffix(label_suffix)}.jsonl"
    return {
        "Label": _label_contract_watch(label_suffix),
        "ProgramArguments": [
            str(py),
            str(be_repo / "scripts" / "health_contract_dashboard.py"),
            "--base-url",
            str(api_base_url),
            "--out",
            str(out_jsonl),
            "--interval-s",
            str(float(interval_s)),
        ],
        "WorkingDirectory": str(be_repo),
        "RunAtLoad": True,
        "KeepAlive": True,
        "EnvironmentVariables": {
            "PYTHONUNBUFFERED": "1",
        },
        "StandardOutPath": str(out_dir / f"contractwatch{_suffix(label_suffix)}.out.log"),
        "StandardErrorPath": str(out_dir / f"contractwatch{_suffix(label_suffix)}.err.log"),
    }


def _sensor_bridge_plist(
    *,
    be_repo: Path,
    label_suffix: str,
    mode: str,
    interval_s: float,
    out_path: str,
    supply_path: str,
    demand_path: str,
) -> dict:
    py = be_repo / "venv" / "bin" / "python"
    out_dir = be_repo / ".run" / "launchd"
    out_dir.mkdir(parents=True, exist_ok=True)
    return {
        "Label": _label_sensor_bridge(label_suffix),
        "ProgramArguments": [
            str(py),
            str(be_repo / "scripts" / "sensor_bridge.py"),
            "--mode",
            str(mode),
            "--interval-s",
            str(float(interval_s)),
            "--out",
            str(out_path),
            "--supply-path",
            str(supply_path),
            "--demand-path",
            str(demand_path),
        ],
        "WorkingDirectory": str(be_repo),
        "RunAtLoad": True,
        "KeepAlive": True,
        "EnvironmentVariables": {
            "PYTHONUNBUFFERED": "1",
        },
        "StandardOutPath": str(out_dir / f"sensorbridge{_suffix(label_suffix)}.out.log"),
        "StandardErrorPath": str(out_dir / f"sensorbridge{_suffix(label_suffix)}.err.log"),
    }


def _boot_target() -> str:
    return f"gui/{os.getuid()}"


def install(
    *,
    be_repo: Path,
    fe_repo: Path,
    api_host: str,
    api_port: int,
    dash_host: str,
    dash_port: int,
    label_suffix: str,
    with_contract_watch: bool,
    contract_watch_interval_s: float,
    with_sensor_bridge: bool,
    sensor_bridge_mode: str,
    sensor_bridge_interval_s: float,
    sensor_bridge_out: str,
    sensor_bridge_supply: str,
    sensor_bridge_demand: str,
    fe_build_id: str | None,
    only: str,
    backend_disable_live_energy_file: bool,
) -> int:
    be_repo = be_repo.resolve()
    fe_repo = fe_repo.resolve()
    api_base_url = f"http://{api_host}:{int(api_port)}"

    only_mode = str(only or "all").strip().lower()
    if only_mode not in {"all", "backend", "frontend", "contract-watch", "sensor-bridge"}:
        raise SystemExit(f"invalid --only: {only_mode}")

    with_backend = only_mode in {"all", "backend"}
    with_frontend = only_mode in {"all", "frontend"}
    with_contract_watch = bool(with_contract_watch) or only_mode == "contract-watch"
    with_sensor_bridge = bool(with_sensor_bridge) or only_mode == "sensor-bridge"

    plist_paths = _plist_paths(
        label_suffix=label_suffix,
        with_backend=with_backend,
        with_frontend=with_frontend,
        with_contract_watch=with_contract_watch,
        with_sensor_bridge=with_sensor_bridge,
    )
    for p in plist_paths:
        name = p.name
        if name.startswith(_label_backend(label_suffix)) and with_backend:
            _write_plist(
                p,
                _backend_plist(
                    be_repo=be_repo,
                    api_host=api_host,
                    api_port=api_port,
                    label_suffix=label_suffix,
                    disable_live_energy_file=bool(backend_disable_live_energy_file),
                ),
            )
        elif name.startswith(_label_frontend(label_suffix)) and with_frontend:
            _write_plist(
                p,
                _frontend_plist(
                    be_repo=be_repo,
                    fe_repo=fe_repo,
                    api_base_url=api_base_url,
                    dash_host=dash_host,
                    dash_port=dash_port,
                    label_suffix=label_suffix,
                    fe_build_id=fe_build_id,
                ),
            )
        elif name.startswith(_label_contract_watch(label_suffix)) and with_contract_watch:
            _write_plist(
                p,
                _contract_watch_plist(
                    be_repo=be_repo,
                    api_base_url=api_base_url,
                    label_suffix=label_suffix,
                    interval_s=float(contract_watch_interval_s),
                ),
            )
        elif name.startswith(_label_sensor_bridge(label_suffix)) and with_sensor_bridge:
            _write_plist(
                p,
                _sensor_bridge_plist(
                    be_repo=be_repo,
                    label_suffix=label_suffix,
                    mode=str(sensor_bridge_mode),
                    interval_s=float(sensor_bridge_interval_s),
                    out_path=str(sensor_bridge_out),
                    supply_path=str(sensor_bridge_supply),
                    demand_path=str(sensor_bridge_demand),
                ),
            )

    labels = [_label_backend(label_suffix), _label_frontend(label_suffix)]
    if with_contract_watch:
        labels.append(_label_contract_watch(label_suffix))
    if with_sensor_bridge:
        labels.append(_label_sensor_bridge(label_suffix))
    for lb in labels:
        if lb == _label_backend(label_suffix) and not with_backend:
            continue
        if lb == _label_frontend(label_suffix) and not with_frontend:
            continue
        _run_launchctl(["launchctl", "bootout", _boot_target(), lb])
    rc = 0
    for p in plist_paths:
        rc = rc or _run_launchctl(["launchctl", "bootstrap", _boot_target(), str(p)])
    return 0 if rc == 0 else 1


def uninstall(*, label_suffix: str, with_contract_watch: bool, with_sensor_bridge: bool, only: str) -> int:
    only_mode = str(only or "all").strip().lower()
    with_backend = only_mode in {"all", "backend"}
    with_frontend = only_mode in {"all", "frontend"}
    with_contract_watch = bool(with_contract_watch) or only_mode == "contract-watch"
    with_sensor_bridge = bool(with_sensor_bridge) or only_mode == "sensor-bridge"
    for lb in [
        _label_sensor_bridge(label_suffix) if with_sensor_bridge else None,
        _label_contract_watch(label_suffix) if with_contract_watch else None,
        _label_frontend(label_suffix) if with_frontend else None,
        _label_backend(label_suffix) if with_backend else None,
    ]:
        if lb:
            _run_launchctl(["launchctl", "bootout", _boot_target(), lb])
    for p in _plist_paths(
        label_suffix=label_suffix,
        with_backend=with_backend,
        with_frontend=with_frontend,
        with_contract_watch=with_contract_watch,
        with_sensor_bridge=with_sensor_bridge,
    ):
        try:
            p.unlink(missing_ok=True)
        except Exception:
            pass

    if str(label_suffix or "").strip() == "" and only_mode in {"all", "backend", "frontend"}:
        d = _launch_agent_dir()
        legacy_patterns = []
        if with_backend:
            legacy_patterns.append("com.ecoaims.backend.*.plist")
        if with_frontend:
            legacy_patterns.append("com.ecoaims.frontend.*.plist")
        for pat in legacy_patterns:
            for p in d.glob(pat):
                label = p.name.replace(".plist", "")
                _run_launchctl(["launchctl", "bootout", _boot_target(), label])
                try:
                    p.unlink(missing_ok=True)
                except Exception:
                    pass
    return 0


def status(*, label_suffix: str, with_contract_watch: bool, with_sensor_bridge: bool, only: str) -> int:
    only_mode = str(only or "all").strip().lower()
    with_backend = only_mode in {"all", "backend"}
    with_frontend = only_mode in {"all", "frontend"}
    with_contract_watch = bool(with_contract_watch) or only_mode == "contract-watch"
    with_sensor_bridge = bool(with_sensor_bridge) or only_mode == "sensor-bridge"
    labels: list[str] = []
    if with_backend:
        labels.append(_label_backend(label_suffix))
    if with_frontend:
        labels.append(_label_frontend(label_suffix))
    if with_contract_watch:
        labels.append(_label_contract_watch(label_suffix))
    if with_sensor_bridge:
        labels.append(_label_sensor_bridge(label_suffix))
    for label in labels:
        rc, out = _capture(["launchctl", "print", f"{_boot_target()}/{label}"])
        sys.stdout.write(f"== {label} ==\n")
        sys.stdout.write(out.strip() + "\n\n")
        if rc != 0:
            return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["install", "uninstall", "status"])
    parser.add_argument("--be-repo", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--fe-repo", default=os.getenv("ECOAIMS_FE_REPO", ""))
    parser.add_argument("--api-host", default=os.getenv("API_HOST", "127.0.0.1"))
    parser.add_argument("--api-port", type=int, default=int(os.getenv("API_PORT", "8009")))
    parser.add_argument("--dash-host", default=os.getenv("DASH_HOST", "127.0.0.1"))
    parser.add_argument("--dash-port", type=int, default=int(os.getenv("DASH_PORT", "8050")))
    parser.add_argument("--label-suffix", default=os.getenv("ECOAIMS_LAUNCHD_SUFFIX", ""))
    parser.add_argument("--with-contract-watch", action="store_true", default=str(os.getenv("ECOAIMS_LAUNCHD_WITH_CONTRACT_WATCH", "false")).strip().lower() in {"1", "true", "yes", "y", "on"})
    parser.add_argument("--contract-watch-interval-s", type=float, default=float(os.getenv("ECOAIMS_CONTRACT_WATCH_INTERVAL_S", "30")))
    parser.add_argument("--with-sensor-bridge", action="store_true", default=str(os.getenv("ECOAIMS_LAUNCHD_WITH_SENSOR_BRIDGE", "false")).strip().lower() in {"1", "true", "yes", "y", "on"})
    parser.add_argument("--sensor-bridge-mode", default=os.getenv("ECOAIMS_SENSOR_BRIDGE_MODE", "csv"))
    parser.add_argument("--sensor-bridge-interval-s", type=float, default=float(os.getenv("ECOAIMS_SENSOR_BRIDGE_INTERVAL_S", "2")))
    parser.add_argument("--sensor-bridge-out", default=os.getenv("ECOAIMS_SENSOR_BRIDGE_OUT", "output/energy_live.json"))
    parser.add_argument("--sensor-bridge-supply", default=os.getenv("ECOAIMS_SENSOR_BRIDGE_SUPPLY", "output/live_supply.csv"))
    parser.add_argument("--sensor-bridge-demand", default=os.getenv("ECOAIMS_SENSOR_BRIDGE_DEMAND", "output/live_demand.csv"))
    parser.add_argument("--fe-build-id", default=os.getenv("ECOAIMS_FE_BUILD_ID", "").strip() or None)
    parser.add_argument("--only", default=os.getenv("ECOAIMS_LAUNCHD_ONLY", "all"), choices=["all", "backend", "frontend", "contract-watch", "sensor-bridge"])
    parser.add_argument("--backend-disable-live-energy-file", action="store_true", default=str(os.getenv("ECOAIMS_DISABLE_LIVE_ENERGY_FILE", "")).strip().lower() in {"1", "true", "yes", "y", "on"})
    args = parser.parse_args()

    if args.action == "uninstall":
        return uninstall(
            label_suffix=str(args.label_suffix),
            with_contract_watch=bool(args.with_contract_watch),
            with_sensor_bridge=bool(args.with_sensor_bridge),
            only=str(args.only),
        )

    if args.action == "status":
        return status(
            label_suffix=str(args.label_suffix),
            with_contract_watch=bool(args.with_contract_watch),
            with_sensor_bridge=bool(args.with_sensor_bridge),
            only=str(args.only),
        )

    only_mode = str(args.only)
    fe_repo = str(args.fe_repo).strip()
    if only_mode not in {"backend", "contract-watch", "sensor-bridge"} and not fe_repo:
        raise SystemExit("missing --fe-repo (or set ECOAIMS_FE_REPO)")
    if not fe_repo:
        fe_repo = str(args.be_repo)
    return install(
        be_repo=Path(str(args.be_repo)).expanduser(),
        fe_repo=Path(fe_repo).expanduser(),
        api_host=str(args.api_host),
        api_port=int(args.api_port),
        dash_host=str(args.dash_host),
        dash_port=int(args.dash_port),
        label_suffix=str(args.label_suffix),
        with_contract_watch=bool(args.with_contract_watch),
        contract_watch_interval_s=float(args.contract_watch_interval_s),
        with_sensor_bridge=bool(args.with_sensor_bridge),
        sensor_bridge_mode=str(args.sensor_bridge_mode),
        sensor_bridge_interval_s=float(args.sensor_bridge_interval_s),
        sensor_bridge_out=str(args.sensor_bridge_out),
        sensor_bridge_supply=str(args.sensor_bridge_supply),
        sensor_bridge_demand=str(args.sensor_bridge_demand),
        fe_build_id=args.fe_build_id,
        only=str(args.only),
        backend_disable_live_energy_file=bool(args.backend_disable_live_energy_file),
    )


if __name__ == "__main__":
    raise SystemExit(main())
