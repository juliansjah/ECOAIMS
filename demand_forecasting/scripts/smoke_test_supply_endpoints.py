#!/usr/bin/env python3
"""Smoke test for supply baseline and manifest endpoints — Tahap 3E-3E."""

import json
import sys
import urllib.request
import urllib.error

BASE_URL = "http://localhost:8008"
AUTH_URL = f"{BASE_URL}/api/v1/auth/login"
AUTH_CREDS = {"username": "energy_manager", "password": "EnergyMan123"}

ENDPOINTS = [
    ("Baseline Status",      "GET",  "/api/v1/forecast/supply/baseline/status"),
    ("Baseline Leaderboard", "GET",  "/api/v1/forecast/supply/baseline/leaderboard"),
    ("Baseline Test Pred",   "GET",  "/api/v1/forecast/supply/baseline/predictions/test"),
    ("Baseline Manifest",    "GET",  "/api/v1/forecast/supply/baseline/manifest"),
    ("Supply Leaderboard",   "GET",  "/api/v1/forecast/supply/leaderboard"),
    ("Supply Manifest",      "GET",  "/api/v1/forecast/supply/manifest"),
]

def fetch(url: str, token: str | None = None) -> tuple[int, str | dict | list | None, str | None]:
    """Make HTTP request and return (status_code, parsed_json_or_None, error_or_None)."""
    req = urllib.request.Request(url, method="GET")
    req.add_header("Accept", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read().decode("utf-8")
            status = resp.status
            try:
                parsed = json.loads(body)
                return status, parsed, None
            except json.JSONDecodeError:
                return status, None, f"Invalid JSON: {body[:200]}"
    except urllib.error.HTTPError as e:
        status = e.code
        body = e.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(body)
            return status, parsed, None
        except json.JSONDecodeError:
            return status, None, f"HTTP {status}: {body[:200]}"
    except Exception as e:
        return 0, None, str(e)


def main():
    # 1. Authenticate
    print("=== Tahap 3E-3E: Regression Test Ringan Endpoint Baseline dan Supply ===")
    print()

    req = urllib.request.Request(
        AUTH_URL,
        data=json.dumps(AUTH_CREDS).encode("utf-8"),
        method="POST",
    )
    req.add_header("Content-Type", "application/json")
    token = None
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            auth_body = json.loads(resp.read().decode("utf-8"))
            token = auth_body.get("access_token") or auth_body.get("token")
            if not token:
                print(f"[AUTH] WARNING: No token in response keys: {list(auth_body.keys())}")
                print(f"[AUTH] Response: {json.dumps(auth_body, indent=2)[:200]}")
                print()
    except Exception as e:
        print(f"[AUTH] FAILED: {e}")
        print()
        # Try without auth for health check
        token = None

    # Print the Bearer token status
    if token:
        print(f"[AUTH] Token acquired: {token[:30]}...")
    else:
        print("[AUTH] No token — endpoints may return 403/401")
    print()

    # 2. Test each endpoint
    results = []
    for label, method, path in ENDPOINTS:
        url = f"{BASE_URL}{path}"
        status, data, error = fetch(url, token)

        # Determine summary and notes
        is_valid_json = data is not None and error is None
        is_empty = False
        summary = ""
        notes = ""

        if error:
            summary = f"Error: {error[:120]}"
            notes = error
        elif status >= 400:
            if isinstance(data, dict):
                detail = data.get("detail", data.get("message", str(data)[:150]))
                if isinstance(detail, dict):
                    detail = json.dumps(detail)
                summary = f"HTTP {status}: {detail[:150]}"
                notes = f"HTTP {status}"
            else:
                summary = f"HTTP {status}"
                notes = f"HTTP {status}"
        else:
            if isinstance(data, list):
                summary = f"List of {len(data)} items"
                is_empty = len(data) == 0
                if not is_empty:
                    # For leaderboard, show models
                    if "leaderboard" in path.lower():
                        models = set()
                        for row in data:
                            if isinstance(row, dict):
                                for k in ["model", "model_name", "name", "Model"]:
                                    if k in row:
                                        models.add(str(row[k]))
                                        break
                        summary += f" | Models: {', '.join(sorted(models)) if models else 'N/A'}"
                    else:
                        # show first item keys
                        if isinstance(data[0], dict):
                            summary += f" | Keys: {list(data[0].keys())[:6]}"
            elif isinstance(data, dict):
                # Check for artifacts/manifest
                if "artifacts_available" in data:
                    summary = f"Artifacts: {data['artifacts_available']}/{data['total_artifacts']} available"
                if "manifest" in path.lower() or "manifest_available" in data:
                    manifest_info = data.get("metadata", data)
                    if isinstance(manifest_info, dict):
                        summary = f"Keys: {list(data.keys())[:8]}"
            else:
                summary = str(data)[:200]

            if is_empty and status == 200:
                notes = "Empty response (200 with [])"
            elif is_empty:
                notes = "Empty list"

        result = {
            "endpoint": label,
            "path": path,
            "status_code": status,
            "valid_json": is_valid_json,
            "is_empty": is_empty,
            "summary": summary,
            "notes": notes,
        }
        results.append(result)

        print(f"[{status}] {label:25s} | {path}")
        print(f"      JSON={'✓' if is_valid_json else '✗'} | Empty={'✓' if is_empty else '✗'} | {summary[:150]}")
        if notes:
            print(f"      Notes: {notes[:200]}")
        print()

    # 3. Print table
    print("=" * 100)
    print(f"{'| Endpoint':25s} | {'Status Code':11s} | {'Valid JSON':10s} | {'Ringkasan Isi':50s} | {'Catatan':30s}")
    print("-" * 100)
    for r in results:
        label = r["endpoint"][:24]
        sc = str(r["status_code"])
        vj = "✓" if r["valid_json"] else "✗"
        smry = r["summary"][:49]
        nt = r.get("notes", "")[:29] if r.get("notes") else "-"
        print(f"| {label:24s} | {sc:11s} | {vj:10s} | {smry:49s} | {nt:29s}")
    print("-" * 100)
    print()

    # 4. Verdict
    critical_fail = False
    partial_pass = False
    all_ok = True

    for r in results:
        if r["status_code"] == 0:
            critical_fail = True
        elif r["status_code"] >= 500:
            critical_fail = True
        elif r["status_code"] >= 400:
            all_ok = False
            if r["path"] in ("/api/v1/forecast/supply/baseline/leaderboard",
                             "/api/v1/forecast/supply/baseline/predictions/test",
                             "/api/v1/forecast/supply/baseline/manifest"):
                partial_pass = True
            else:
                critical_fail = True

    # New supply endpoints must respond (even if empty/404)
    new_endpoints_ok = all(
        r["status_code"] not in (0, 500, 501, 502, 503) for r in results
        if "Supply" in r["endpoint"]
    )

    if critical_fail:
        verdict = "FAIL"
        reason = "Endpoint baru supply (leaderboard/manifest) perlu perbaikan route/loader manifest."
    elif partial_pass:
        verdict = "PARTIAL PASS"
        reason = "Endpoint hidup tetapi ada metadata/artifact baseline belum lengkap (404)."
    elif all_ok:
        verdict = "PASS"
        reason = "Siap lanjut ke persiapan DLinear."
    else:
        verdict = "PARTIAL PASS"
        reason = "Beberapa endpoint memberikan 404, tetapi route dan loader berfungsi."

    print(f"VERDICT: {verdict}")
    print(f"Alasan: {reason}")
    print()

    # Save report to file
    report = {
        "test_name": "Tahap 3E-3E Regression Test Baseline dan Supply",
        "verdict": verdict,
        "reason": reason,
        "endpoints": results,
    }
    with open("docs/report_smoke_test_tahap_3e_3e.json", "w") as f:
        json.dump(report, f, indent=2)

    print("Report saved to docs/report_smoke_test_tahap_3e_3e.json")
    sys.exit(0 if verdict == "PASS" else 1 if verdict == "FAIL" else 2)


if __name__ == "__main__":
    main()