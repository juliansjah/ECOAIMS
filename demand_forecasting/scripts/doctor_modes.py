from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True)
class EndpointCheck:
    method: str
    path: str


CORE_ENDPOINTS: list[EndpointCheck] = [
    EndpointCheck("GET", "/health"),
    EndpointCheck("GET", "/api/startup-info"),
    EndpointCheck("GET", "/api/contracts/index"),
    EndpointCheck("GET", "/diag/doctor"),
]


def _get_json(url: str, timeout_s: float = 3.0) -> dict[str, Any]:
    req = urllib.request.Request(url, method="GET", headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        raw = resp.read().decode("utf-8", "ignore")
    return json.loads(raw)


def _check_base(base_url: str) -> dict[str, Any]:
    out: dict[str, Any] = {"base_url": base_url, "checked_at": datetime.now(timezone.utc).isoformat(), "endpoints": []}
    ok = True
    for ep in CORE_ENDPOINTS:
        url = f"{base_url}{ep.path}"
        item: dict[str, Any] = {"method": ep.method, "path": ep.path, "url": url, "ok": False}
        try:
            data = _get_json(url)
            item["ok"] = True
            item["keys"] = list(data.keys())[:12] if isinstance(data, dict) else None
        except urllib.error.HTTPError as e:
            ok = False
            item["error"] = f"HTTP {e.code}"
        except Exception as e:
            ok = False
            item["error"] = f"{type(e).__name__}: {e}"
        out["endpoints"].append(item)
    out["ok"] = ok
    return out


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage: python scripts/doctor_modes.py <base_url_1> [<base_url_2> ...]", file=sys.stderr)
        return 2
    results = [_check_base(u.rstrip("/")) for u in argv[1:]]
    print(json.dumps({"results": results}, indent=2))
    return 0 if all(r.get("ok") for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

