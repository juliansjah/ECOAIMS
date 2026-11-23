from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests


def _iso_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_sha256_json(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _request_json(session: requests.Session, url: str, *, timeout_s: float) -> tuple[int | None, dict[str, Any] | None, str | None]:
    try:
        resp = session.get(url, timeout=timeout_s)
        status = int(resp.status_code)
        try:
            data = resp.json()
        except Exception:
            data = None
        if isinstance(data, dict):
            return status, data, None
        return status, None, "response_not_object"
    except Exception as e:
        return None, None, f"{type(e).__name__}:{e}"


def _snapshot(base_url: str, *, timeout_s: float) -> dict[str, Any]:
    session = requests.Session()

    health_status, health_json, health_err = _request_json(session, f"{base_url}/health", timeout_s=timeout_s)
    startup_status, startup_json, startup_err = _request_json(session, f"{base_url}/api/startup-info", timeout_s=timeout_s)
    index_status, index_json, index_err = _request_json(session, f"{base_url}/api/contracts/index", timeout_s=timeout_s)

    endpoint_keys: list[str] = []
    endpoint_map_digest: str | None = None
    manifests_digest: str | None = None
    registry_manifest_hash: str | None = None
    registry_manifest_version: str | None = None
    registry_manifest_id: str | None = None

    if isinstance(index_json, dict):
        endpoint_map = index_json.get("endpoint_map")
        if isinstance(endpoint_map, dict):
            endpoint_keys = sorted(str(k) for k in endpoint_map.keys())
            endpoint_map_digest = _safe_sha256_json(
                {
                    "endpoint_keys": endpoint_keys,
                    "endpoint_meta": {k: endpoint_map.get(k) for k in endpoint_keys},
                }
            )
        manifests = index_json.get("manifests")
        if isinstance(manifests, list):
            manifests_digest = _safe_sha256_json(manifests)
            if manifests:
                first = manifests[0] if isinstance(manifests[0], dict) else {}
                registry_manifest_id = str(first.get("manifest_id") or "") or None
                registry_manifest_version = str(first.get("manifest_version") or "") or None
                registry_manifest_hash = str(first.get("manifest_hash") or "") or None

    startup_contract_hash = (startup_json or {}).get("contract_manifest_hash") if isinstance(startup_json, dict) else None
    startup_contract_version = (startup_json or {}).get("contract_version") if isinstance(startup_json, dict) else None
    startup_required_endpoints_count = None
    if isinstance(startup_json, dict):
        req = startup_json.get("required_endpoints")
        if isinstance(req, list):
            startup_required_endpoints_count = int(len(req))

    out: dict[str, Any] = {
        "ts": _iso_utc(),
        "base_url": base_url,
        "health": {"http_status": health_status, "json": health_json, "error": health_err},
        "startup_info": {
            "http_status": startup_status,
            "error": startup_err,
            "schema_version": (startup_json or {}).get("schema_version") if isinstance(startup_json, dict) else None,
            "contract_version": startup_contract_version,
            "contract_manifest_hash": startup_contract_hash,
            "contract_manifest_id": (startup_json or {}).get("contract_manifest_id") if isinstance(startup_json, dict) else None,
            "required_endpoints_count": startup_required_endpoints_count,
        },
        "contracts_index": {
            "http_status": index_status,
            "error": index_err,
            "registry_version": (index_json or {}).get("registry_version") if isinstance(index_json, dict) else None,
            "registry_manifest": {
                "manifest_id": registry_manifest_id,
                "manifest_version": registry_manifest_version,
                "manifest_hash": registry_manifest_hash,
            },
            "endpoint_count": int(len(endpoint_keys)),
            "endpoint_map_sha256": endpoint_map_digest,
            "manifests_sha256": manifests_digest,
        },
        "derived": {
            "startup_vs_registry_hash_match": (
                bool(startup_contract_hash)
                and bool(registry_manifest_hash)
                and str(startup_contract_hash) == str(registry_manifest_hash)
            ),
        },
    }
    return out


def _maybe_rotate(path: Path, *, max_bytes: int) -> None:
    if max_bytes <= 0:
        return
    try:
        if not path.exists():
            return
        size = int(path.stat().st_size)
        if size <= int(max_bytes):
            return
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        rotated = path.with_name(f"{path.name}.{stamp}")
        path.replace(rotated)
    except Exception:
        return


def _append_line(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    max_bytes_raw = os.getenv("ECOAIMS_HEALTH_CONTRACT_MAX_BYTES", "").strip()
    max_bytes = int(max_bytes_raw) if max_bytes_raw else 10_000_000
    _maybe_rotate(path, max_bytes=max_bytes)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=os.getenv("ECOAIMS_API_BASE_URL", "http://127.0.0.1:8009"))
    parser.add_argument("--out", default=os.getenv("ECOAIMS_HEALTH_CONTRACT_LOG", ".run/health_contract.jsonl"))
    parser.add_argument("--interval-s", type=float, default=float(os.getenv("ECOAIMS_HEALTH_CONTRACT_INTERVAL_S", "30")))
    parser.add_argument("--timeout-s", type=float, default=float(os.getenv("ECOAIMS_HEALTH_CONTRACT_TIMEOUT_S", "3.5")))
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()

    base_url = str(args.base_url).rstrip("/")
    out_path = Path(str(args.out)).expanduser()
    interval_s = float(max(0.0, args.interval_s))
    timeout_s = float(max(0.5, args.timeout_s))

    while True:
        payload = _snapshot(base_url, timeout_s=timeout_s)
        _append_line(out_path, payload)
        sys.stdout.write(json.dumps({"ok": True, "ts": payload["ts"], "out": str(out_path), "base_url": base_url}) + "\n")
        sys.stdout.flush()
        if args.once or interval_s <= 0:
            return 0
        time.sleep(interval_s)


if __name__ == "__main__":
    raise SystemExit(main())
