#!/usr/bin/env python3
"""
validate_benchmarking_integration.py
=====================================
Validasi integrasi endpoint benchmarking (/api/reports/benchmarking-results)
dengan sistem ECOAIMS yang existing:

1. Terdaftar di contract manifest (registry_builder.py)
2. Muncul di startup-info capabilities
3. check-contract / contract/index tidak error
4. eco-full-status / eco-monitor.sh menampilkan informasi benchmarking

Usage:
    python scripts/validate_benchmarking_integration.py            # test via TestClient
    python scripts/validate_benchmarking_integration.py --live     # test via HTTP ke backend running
"""

from __future__ import annotations

import json
import sys
import os
import time
import traceback
from pathlib import Path

# ─── Color codes ─────────────────────────────────────────────────────────────
GREEN = "\033[0;32m"
RED = "\033[0;31m"
YELLOW = "\033[1;33m"
CYAN = "\033[0;36m"
BOLD = "\033[1m"
NC = "\033[0m"

PASS = f"{GREEN}✅ PASS{NC}"
FAIL = f"{RED}❌ FAIL{NC}"
WARN = f"{YELLOW}⚠️  WARN{NC}"
INFO = f"{CYAN}ℹ️{NC}"

results: list[dict] = []
errors: list[str] = []


def check(name: str, status: bool, detail: str = "") -> None:
    """Record a check result."""
    label = PASS if status else FAIL
    results.append({"name": name, "status": status, "detail": detail})
    print(f"  {label}  {BOLD}{name}{NC}")
    if detail:
        print(f"         {detail}")
    if not status:
        errors.append(name)


def check_warn(name: str, detail: str = "") -> None:
    """Record a warning (non-blocking)."""
    results.append({"name": name, "status": True, "detail": detail, "warn": True})
    print(f"  {WARN}  {BOLD}{name}{NC}")
    if detail:
        print(f"         {detail}")


# ══════════════════════════════════════════════════════════════════════════════
#  CHECK 1: Contract Manifest Registration (registry_builder.py)
# ══════════════════════════════════════════════════════════════════════════════


def check_contract_registration() -> None:
    print(f"\n{BOLD}{'='*60}{NC}")
    print(f"{BOLD}  CHECK 1: Contract Manifest Registration{NC}")
    print(f"{BOLD}{'='*60}{NC}\n")

    # Import registry_builder and validate contracts
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from api.registry_builder import (
        build_contracts_and_endpoint_map,
        build_required_endpoints,
        fe_required_endpoint_keys,
    )

    contract_version = "1.0.0"
    contract_hash = "test-hash"
    contracts, endpoint_map = build_contracts_and_endpoint_map(
        contract_version=contract_version,
        contract_hash=contract_hash,
    )

    # ── 1a. Contract definition exists ──
    expected_contract_ids = [
        "benchmarking_results_contract",
        "benchmarking_results_v1_contract",
        "benchmarking_results_target_contract",
        "benchmarking_v2_query_contract",
        "benchmarking_v2_snapshot_contract",
        "benchmarking_v2_snapshots_list_contract",
        "benchmarking_v2_snapshot_get_contract",
        "benchmarking_v2_snapshot_delete_contract",
        "benchmarking_v2_regenerate_contract",
    ]

    for cid in expected_contract_ids:
        exists = cid in contracts
        detail = ""
        if exists:
            ep = contracts[cid].get("endpoint", "?")
            detail = f"endpoint={ep}"
        check(
            f"Contract '{cid}' defined",
            exists,
            detail,
        )

    # ── 1b. Endpoint map entries exist ──
    expected_endpoint_keys = [
        "GET /api/reports/benchmarking-results",
        "GET /api/v1/reports/benchmarking-results",
        "GET /api/v1/reports/benchmarking-results/{target}",
    ]

    for ep_key in expected_endpoint_keys:
        exists = ep_key in endpoint_map
        detail = ""
        if exists:
            mid = endpoint_map[ep_key].get("manifest_id", "?")
            detail = f"manifest_id={mid}"
        check(
            f"Endpoint map key '{ep_key}' exists",
            exists,
            detail,
        )

    # ── 1c. required_endpoints includes benchmarking ──
    registry_manifest_id = "ecoaims-contract-v1"
    required_endpoints = build_required_endpoints(registry_manifest_id, endpoint_map)
    benchmarking_paths = [
        "/api/reports/benchmarking-results",
        "/api/v1/reports/benchmarking-results",
    ]
    for bpath in benchmarking_paths:
        in_required = bpath in required_endpoints
        check(
            f"Required endpoints includes '{bpath}'",
            in_required,
        )

    # ── 1d. fe_required_endpoint_keys includes benchmarking ──
    fe_keys = fe_required_endpoint_keys()
    fe_has_benchmarking = "GET /api/reports/benchmarking-results" in fe_keys
    check(
        "FE required endpoint keys includes benchmarking",
        fe_has_benchmarking,
    )

    # ── 1e. Validate required fields completeness ──
    for cid in expected_contract_ids:
        if cid in contracts:
            c = contracts[cid]
            rf = c.get("required_fields", [])
            # Verify contract_manifest_id, contract_manifest_version, contract_manifest_hash are present
            for req_field in ["contract_manifest_id", "contract_manifest_version", "contract_manifest_hash"]:
                has_field = req_field in rf or req_field in c.get("optional_fields", [])
                if not has_field:
                    check(
                        f"Contract '{cid}' missing required field '{req_field}'",
                        False,
                        f"required_fields={rf}",
                    )


# ══════════════════════════════════════════════════════════════════════════════
#  CHECK 2: Startup-Info Capabilities
# ══════════════════════════════════════════════════════════════════════════════


def check_startup_info(test_client=None, base_url: str | None = None) -> None:
    print(f"\n{BOLD}{'='*60}{NC}")
    print(f"{BOLD}  CHECK 2: Startup-Info Capabilities{NC}")
    print(f"{BOLD}{'='*60}{NC}\n")

    if test_client:
        # Use TestClient for FastAPI-style test
        try:
            resp = test_client.get("/api/startup-info")
            data = resp.json()
        except Exception as e:
            check("GET /api/startup-info via TestClient", False, str(e))
            return
    elif base_url:
        import urllib.request
        try:
            with urllib.request.urlopen(f"{base_url}/api/startup-info", timeout=5) as r:
                data = json.loads(r.read().decode())
        except Exception as e:
            check(f"GET /api/startup-info via HTTP ({base_url})", False, str(e))
            return
    else:
        check("No client or URL provided", False)
        return

    # Check backend_ready
    backend_ready = data.get("backend_ready", data.get("status"))
    check(
        "Startup-info reachable",
        True,
        f"backend_ready={backend_ready}",
    )

    # Check capabilities exist
    capabilities = data.get("capabilities", {})
    has_capabilities = isinstance(capabilities, dict) and len(capabilities) > 0
    check(
        "Capabilities section exists",
        has_capabilities,
        f"keys={list(capabilities.keys())}" if has_capabilities else "missing",
    )

    # Check benchmarking-related capability
    found_benchmarking = False
    for cap_key in capabilities:
        if "benchmark" in cap_key.lower() or "report" in cap_key.lower():
            found_benchmarking = True
            cap_detail = capabilities[cap_key]
            check(
                f"Capability '{cap_key}' mentions benchmarking",
                True,
                f"detail={cap_detail}",
            )
    if not found_benchmarking:
        check_warn(
            "No capability explicitly mentions 'benchmarking' or 'reports'",
            "This may be acceptable if capabilities are generic",
        )


# ══════════════════════════════════════════════════════════════════════════════
#  CHECK 3: Contract Index (check-contract equivalent)
# ══════════════════════════════════════════════════════════════════════════════


def check_contract_index(test_client=None, base_url: str | None = None) -> None:
    print(f"\n{BOLD}{'='*60}{NC}")
    print(f"{BOLD}  CHECK 3: Contract / Index Check{NC}")
    print(f"{BOLD}{'='*60}{NC}\n")

    if test_client:
        try:
            resp = test_client.get("/api/contracts/index")
            data = resp.json()
            check("GET /api/contracts/index status 200", resp.status_code == 200, f"status={resp.status_code}")
        except Exception as e:
            check("GET /api/contracts/index via TestClient", False, str(e))
            return
    elif base_url:
        import urllib.request
        try:
            with urllib.request.urlopen(f"{base_url}/api/contracts/index", timeout=5) as r:
                data = json.loads(r.read().decode())
            check(f"GET /api/contracts/index via HTTP", True, f"status={r.status}")
        except Exception as e:
            check(f"GET /api/contracts/index via HTTP ({base_url})", False, str(e))
            return
    else:
        check("No client or URL provided", False)
        return

    # Check structure
    registry_version = data.get("registry_version", "N/A")
    count = data.get("count", 0)
    manifests = data.get("manifests", [])
    endpoint_map_size = len(data.get("endpoint_map", {}))

    check("registry_version present", registry_version != "N/A", f"version={registry_version}")
    check("count > 0", isinstance(count, (int, float)) and count > 0, f"count={count}")
    check("manifests is list", isinstance(manifests, list), f"len={len(manifests)}")
    check("endpoint_map is dict", isinstance(data.get("endpoint_map"), dict), f"size={endpoint_map_size}")

    # Check endpoint_map contains benchmarking
    endpoint_map = data.get("endpoint_map", {})
    has_benchmarking_endpoint = any(
        "benchmarking" in str(v).lower()
        for v in endpoint_map.values()
    ) or any(
        "benchmarking" in k.lower()
        for k in endpoint_map
    )
    check(
        "Endpoint map includes benchmarking entries",
        has_benchmarking_endpoint,
        f"total_endpoints={endpoint_map_size}",
    )


# ══════════════════════════════════════════════════════════════════════════════
#  CHECK 4: Benchmarking API Endpoint Itself
# ══════════════════════════════════════════════════════════════════════════════


def check_benchmarking_endpoint(test_client=None, base_url: str | None = None) -> None:
    print(f"\n{BOLD}{'='*60}{NC}")
    print(f"{BOLD}  CHECK 4: Benchmarking API Endpoint{NC}")
    print(f"{BOLD}{'='*60}{NC}\n")

    endpoints = [
        ("GET /api/reports/benchmarking-results", "/api/reports/benchmarking-results"),
        ("GET /api/v1/reports/benchmarking-results", "/api/v1/reports/benchmarking-results"),
        ("GET /api/v1/reports/benchmarking-results/pv", "/api/v1/reports/benchmarking-results/pv"),
        ("GET /api/v1/reports/benchmarking-results/ranking", "/api/v1/reports/benchmarking-results/ranking"),
        ("GET /api/v1/reports/benchmarking-results/total", "/api/v1/reports/benchmarking-results/total"),
        ("GET /api/v1/reports/benchmarking-results/wt", "/api/v1/reports/benchmarking-results/wt"),
    ]

    for label, path in endpoints:
        if test_client:
            try:
                resp = test_client.get(path)
                status = resp.status_code
                is_200 = status == 200
                detail = f"status={status}"
                if is_200:
                    data = resp.json()
                    if "status" in data:
                        detail += f", body.status={data['status']}"
                    if "metadata" in data:
                        detail += f", metadata.test_period={data.get('metadata', {}).get('test_period', '?')}"
                check(f"{label} → 200 OK", is_200, detail)
            except Exception as e:
                check(f"{label}", False, str(e))
        elif base_url:
            import urllib.request
            try:
                with urllib.request.urlopen(f"{base_url}{path}", timeout=5) as r:
                    status = r.status
                    is_200 = status == 200
                    detail = f"status={status}"
                    if is_200:
                        body = json.loads(r.read().decode())
                        if "metadata" in body:
                            detail += f", test_period={body['metadata'].get('test_period', '?')}"
                    check(f"{label} → 200 OK", is_200, detail)
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    check(f"{label} → 200 OK", False, f"status={e.code} - NOT FOUND")
                else:
                    check(f"{label} → 200 OK", False, f"status={e.code}")
            except Exception as e:
                check(f"{label} → 200 OK", False, str(e))


# ══════════════════════════════════════════════════════════════════════════════
#  CHECK 5: eco-monitor.sh Integration
# ══════════════════════════════════════════════════════════════════════════════


def check_eco_monitor_integration() -> None:
    print(f"\n{BOLD}{'='*60}{NC}")
    print(f"{BOLD}  CHECK 5: eco-monitor.sh Integration{NC}")
    print(f"{BOLD}{'='*60}{NC}\n")

    monitor_path = Path(__file__).resolve().parents[1] / "eco-monitor.sh"
    if not monitor_path.exists():
        check("eco-monitor.sh exists", False, f"path={monitor_path}")
        return

    check("eco-monitor.sh exists", True)

    # Check if benchmarking endpoint is referenced
    content = monitor_path.read_text()
    has_benchmarking = "benchmarking" in content
    has_benchmarking_results = "benchmarking-results" in content

    check(
        "eco-monitor.sh references 'benchmarking'",
        has_benchmarking,
        f"found={has_benchmarking}, references: {content.count('benchmarking')}",
    )

    check(
        "eco-monitor.sh references 'benchmarking-results'",
        has_benchmarking_results,
        f"found={has_benchmarking_results}",
    )

    # Check the specific endpoint URL
    expected_url = "/api/reports/benchmarking-results"
    has_full_url = expected_url in content
    check(
        f"eco-monitor.sh has '{expected_url}' HTTP check",
        has_full_url,
    )

    # Scan for all endpoint http_check calls in full mode
    import re
    http_checks = re.findall(r'http_check_c\s+\"\$\{BASE_URL\}([^\"]+)\"', content)
    benchmarking_http_checks = [c for c in http_checks if "benchmarking" in c]
    check(
        f"Found {len(benchmarking_http_checks)} benchmarking http_check_c calls",
        len(benchmarking_http_checks) >= 1,
        f"checks={benchmarking_http_checks}",
    )


# ══════════════════════════════════════════════════════════════════════════════
#  MAIN
# ══════════════════════════════════════════════════════════════════════════════


def main() -> int:
    print(f"\n{BOLD}{'='*60}{NC}")
    print(f"{BOLD}  ECOAIMS Benchmarking Integration Validation{NC}")
    print(f"{BOLD}{'='*60}{NC}\n")

    use_live = "--live" in sys.argv

    # ── TestClient setup ──
    test_client = None
    base_url = None

    if use_live:
        base_url = os.environ.get("BASE_URL", "http://127.0.0.1:8008")
        print(f"{INFO}  Mode: LIVE  (base_url={base_url})")
    else:
        print(f"{INFO}  Mode: TestClient (FastAPI)")
        try:
            from starlette.testclient import TestClient
            from api.app_factory import create_app
            # Create app with auth disabled for testing
            app = create_app()
            test_client = TestClient(app)
        except Exception as e:
            print(f"\n{FAIL}  Failed to create TestClient: {e}")
            print(f"         Falling back to offline checks only.\n")
            test_client = None

    print()

    # ── Run checks ──
    check_contract_registration()
    check_startup_info(test_client=test_client, base_url=base_url)
    check_contract_index(test_client=test_client, base_url=base_url)
    check_benchmarking_endpoint(test_client=test_client, base_url=base_url)
    check_eco_monitor_integration()

    # ── Summary ──
    print(f"\n{BOLD}{'='*60}{NC}")
    print(f"{BOLD}  SUMMARY{NC}")
    print(f"{BOLD}{'='*60}{NC}\n")

    total = len(results)
    passed = sum(1 for r in results if r.get("status"))
    failed = total - passed

    print(f"  Total checks: {total}")
    print(f"  {GREEN}Passed: {passed}{NC}")
    if failed > 0:
        print(f"  {RED}Failed: {failed}{NC}")
    else:
        print(f"  {GREEN}Failed: 0 🎉{NC}")

    if errors:
        print(f"\n{RED}Failing checks:{NC}")
        for e in errors:
            print(f"  {RED}  • {e}{NC}")

    print()
    if failed == 0:
        print(f"  {GREEN}{BOLD}✅ Semua validasi integrasi benchmarking lulus!{NC}")
        print(f"  {INFO}  Endpoint /api/reports/benchmarking-results terintegrasi penuh.")
        return 0
    else:
        print(f"  {RED}{BOLD}❌ Ada {failed} check gagal. Perbaiki sebelum deploy.{NC}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
