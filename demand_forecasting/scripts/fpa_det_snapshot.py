from __future__ import annotations

import argparse
import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any

import requests


EXCLUDE_KEYS = {"contract_manifest_id", "contract_manifest_version", "contract_manifest_hash"}


def _norm_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256(obj: Any) -> str:
    return hashlib.sha256(_norm_json(obj).encode("utf-8")).hexdigest()


def _iter_leaf_paths(obj: Any, prefix: str, *, sample_list_items: int) -> set[str]:
    leaves: set[str] = set()
    stack: list[tuple[Any, str]] = [(obj, prefix)]
    while stack:
        cur, pre = stack.pop()
        if isinstance(cur, dict):
            for k, v in cur.items():
                key = str(k)
                if key in EXCLUDE_KEYS:
                    continue
                path = f"{pre}.{key}" if pre else key
                stack.append((v, path))
            continue
        if isinstance(cur, list):
            for item in cur[:sample_list_items]:
                stack.append((item, pre))
            continue
        if pre:
            leaves.add(pre)
    return leaves


def _top_paths(paths: set[str], *, limit: int) -> list[str]:
    return sorted(paths)[: int(limit)]


def _det_summary(
    *,
    input_obj: Any,
    output_obj: Any,
    include_input: bool,
    sample_list_items: int,
    sample_paths_limit: int,
) -> dict[str, Any]:
    s_in = _iter_leaf_paths(input_obj, "", sample_list_items=sample_list_items) if include_input else set()
    s_out = _iter_leaf_paths(output_obj, "", sample_list_items=sample_list_items)
    s_total = s_in | s_out
    return {
        "det_in": len(s_in),
        "det_out": len(s_out),
        "det_total": len(s_total),
        "det_paths_sample": _top_paths(s_total, limit=sample_paths_limit),
        "det_in_paths_sample": _top_paths(s_in, limit=sample_paths_limit),
        "det_out_paths_sample": _top_paths(s_out, limit=sample_paths_limit),
    }


@dataclass(frozen=True)
class Case:
    ep_id: str
    name: str
    method: str
    path: str
    params: dict[str, Any] | None
    body: dict[str, Any] | None
    det_rule: str


def _request_json(
    sess: requests.Session,
    *,
    base_url: str,
    method: str,
    path: str,
    params: dict[str, Any] | None,
    body: dict[str, Any] | None,
    timeout_s: float,
) -> tuple[int, Any]:
    url = f"{base_url}{path}"
    if method == "GET":
        resp = sess.get(url, params=params, timeout=timeout_s)
    else:
        resp = sess.post(url, params=params, json=body, timeout=timeout_s)
    resp.raise_for_status()
    return resp.status_code, resp.json()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8008")
    parser.add_argument("--sample-list-items", type=int, default=50)
    parser.add_argument("--sample-paths-limit", type=int, default=10)
    parser.add_argument("--timeout-s", type=float, default=25)
    args = parser.parse_args()

    base_url: str = args.base_url.rstrip("/")
    sample_list_items: int = int(args.sample_list_items)
    sample_paths_limit: int = int(args.sample_paths_limit)
    timeout_s: float = float(args.timeout_s)

    sess = requests.Session()
    sess.get(f"{base_url}/health", timeout=timeout_s).raise_for_status()

    iso_now = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())

    cases: list[Case] = [
        Case(
            ep_id="T18",
            name="Dashboard KPI",
            method="GET",
            path="/dashboard/kpi",
            params={"stream_id": "default", "tz": "UTC"},
            body=None,
            det_rule="DET = unique leaf fields (output) + selection criteria (query params); exclude contract_manifest_*; arrays union first N items",
        ),
        Case(
            ep_id="T22",
            name="Dashboard Export",
            method="POST",
            path="/dashboard/export",
            params=None,
            body={"stream_id": "default", "artifact_type": "greenship", "user": "audit", "time_range": None},
            det_rule="DET = unique leaf fields (request + output); exclude contract_manifest_*; arrays union first N items",
        ),
        Case(
            ep_id="T26",
            name="Optimizer Tuner Suggest",
            method="POST",
            path="/api/optimizer/tuner/suggest",
            params=None,
            body={
                "stream_id": "default",
                "optimizer_backend": "hybrid",
                "end_use_cols": ["HVAC", "Lighting", "Pump"],
                "soc": 0.55,
                "demand_total_kwh": 80.0,
                "renewable_potential_kwh": 20.0,
                "timestamp": iso_now,
            },
            det_rule="DET = unique leaf fields (request + output); exclude contract_manifest_*",
        ),
        Case(
            ep_id="T27",
            name="Optimizer Policy Propose",
            method="POST",
            path="/api/optimizer/policy/propose",
            params=None,
            body={
                "stream_id": "default",
                "optimizer_backend": "hybrid",
                "end_use_cols": ["HVAC", "Lighting", "Pump"],
                "soc": 0.55,
                "demand_total_kwh": 80.0,
                "renewable_potential_kwh": 20.0,
                "timestamp": iso_now,
            },
            det_rule="DET = unique leaf fields (request + output); exclude contract_manifest_*",
        ),
        Case(
            ep_id="T29",
            name="Optimizer Dispatch (single)",
            method="POST",
            path="/ai/optimizer/dispatch",
            params=None,
            body={
                "stream_id": "default",
                "optimizer_backend": "hybrid",
                "end_use_cols": ["HVAC", "Lighting", "Pump"],
                "demand_row": {"timestamp": iso_now, "HVAC": 10, "Lighting": 5, "Pump": 2},
                "supply_row": {"timestamp": iso_now, "PV_potential_kWh": 0, "WT_potential_kWh": 0},
                "optimizer_config": {"grid_import_limit_kw": 80.0},
            },
            det_rule="DET = unique leaf fields (request + output); exclude contract_manifest_*",
        ),
        Case(
            ep_id="T30",
            name="Optimizer Dispatch (batch)",
            method="POST",
            path="/ai/optimizer/dispatch/batch",
            params=None,
            body={
                "stream_id": "default",
                "optimizer_backend": "hybrid",
                "end_use_cols": ["HVAC", "Lighting", "Pump"],
                "demand_rows": [
                    {"timestamp": iso_now, "HVAC": 10, "Lighting": 5, "Pump": 2},
                    {"timestamp": iso_now, "HVAC": 11, "Lighting": 5, "Pump": 2},
                ],
                "supply_rows": [
                    {"timestamp": iso_now, "PV_potential_kWh": 0, "WT_potential_kWh": 0},
                    {"timestamp": iso_now, "PV_potential_kWh": 0, "WT_potential_kWh": 0},
                ],
                "optimizer_config": {"grid_import_limit_kw": 80.0},
            },
            det_rule="DET = unique leaf fields (request + output); exclude contract_manifest_*; arrays union first N items",
        ),
        Case(
            ep_id="T33",
            name="Precooling Status v2",
            method="GET",
            path="/api/precooling/status_v2",
            params={"zone_id": "floor1_a"},
            body=None,
            det_rule="DET = unique leaf fields (output) + selection criteria (zone_id); exclude contract_manifest_*",
        ),
        Case(
            ep_id="T36",
            name="Precooling Simulate",
            method="POST",
            path="/api/precooling/simulate",
            params=None,
            body={"zone_id": "floor1_a", "scenario": "optimized", "payload": {}},
            det_rule="DET = unique leaf fields (request + output); exclude contract_manifest_*; arrays union first N items",
        ),
        Case(
            ep_id="T37",
            name="Precooling Selector Preview",
            method="POST",
            path="/api/precooling/selector/preview",
            params=None,
            body={"zone_id": "floor1_a", "payload": {}, "return_candidates": False},
            det_rule="DET = unique leaf fields (request + output); exclude contract_manifest_*",
        ),
        Case(
            ep_id="T45",
            name="Precooling Settings Default",
            method="GET",
            path="/api/precooling/settings/default",
            params=None,
            body=None,
            det_rule="DET = unique leaf fields (output); exclude contract_manifest_*",
        ),
    ]

    rows: list[dict[str, Any]] = []
    job_ids: list[str] = []

    for c in cases:
        status, out = _request_json(
            sess,
            base_url=base_url,
            method=c.method,
            path=c.path,
            params=c.params,
            body=c.body,
            timeout_s=timeout_s,
        )
        inp = c.params if c.method == "GET" else (c.body or {})
        include_input = c.method != "GET" or bool(c.params)
        dets = _det_summary(
            input_obj=inp,
            output_obj=out,
            include_input=include_input,
            sample_list_items=sample_list_items,
            sample_paths_limit=sample_paths_limit,
        )
        row: dict[str, Any] = {
            "ep_id": c.ep_id,
            "name": c.name,
            "method": c.method,
            "path": c.path,
            "http": int(status),
            **dets,
            "resp_sha256": _sha256(out),
            "det_rule": c.det_rule,
            "curl_example": (
                (
                    f"curl -sS -X GET '{base_url}{c.path}'"
                    + (
                        ""
                        if not c.params
                        else " -G " + " ".join([f"--data-urlencode '{k}={v}'" for k, v in c.params.items()])
                    )
                )
                if c.method == "GET"
                else f"curl -sS -X POST '{base_url}{c.path}' -H 'Content-Type: application/json' -d '{json.dumps(c.body)}'"
            ),
        }
        if c.ep_id in {"T29", "T30"} and isinstance(out, dict) and isinstance(out.get("job_id"), str):
            row["job_id"] = out["job_id"]
            job_ids.append(out["job_id"])
        rows.append(row)

    for jid in job_ids[:2]:
        status, out = _request_json(
            sess,
            base_url=base_url,
            method="GET",
            path=f"/ai/optimizer/jobs/{jid}",
            params=None,
            body=None,
            timeout_s=timeout_s,
        )
        dets = _det_summary(
            input_obj={"job_id": jid},
            output_obj=out,
            include_input=True,
            sample_list_items=sample_list_items,
            sample_paths_limit=sample_paths_limit,
        )
        rows.append(
            {
                "ep_id": "T28",
                "name": "Optimizer Job Status",
                "method": "GET",
                "path": "/ai/optimizer/jobs/{job_id}",
                "http": int(status),
                **dets,
                "resp_sha256": _sha256(out),
                "det_rule": "DET = unique leaf fields (output) + selection criteria (job_id); exclude contract_manifest_*",
                "curl_example": f"curl -sS '{base_url}/ai/optimizer/jobs/{jid}'",
                "job_id": jid,
            }
        )

    print(
        json.dumps(
            {
                "base_url": base_url,
                "sample_list_items": sample_list_items,
                "sample_paths_limit": sample_paths_limit,
                "rows": rows,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
