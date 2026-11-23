import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class CmdResult:
    argv: list[str]
    exit_code: int
    stdout: str
    stderr: str


def _run(argv: list[str]) -> CmdResult:
    p = subprocess.run(argv, capture_output=True, text=True)
    return CmdResult(argv=argv, exit_code=p.returncode, stdout=p.stdout, stderr=p.stderr)


def _git(args: list[str]) -> str:
    r = _run(["git", *args])
    if r.exit_code != 0:
        raise RuntimeError(r.stderr.strip() or "git_failed")
    return r.stdout.strip()


def _count_ruff_findings() -> dict[str, Any]:
    r = _run([sys.executable, "-m", "ruff", "check", ".", "--output-format", "json"])
    details: dict[str, Any] = {
        "tool": "ruff",
        "exit_code": r.exit_code,
    }
    if r.exit_code == 0:
        details["counts"] = {"total": 0, "bug": 0, "code_smell": 0}
        return details

    try:
        items = json.loads(r.stdout or "[]")
    except json.JSONDecodeError:
        details["parse_error"] = True
        details["stdout_preview"] = (r.stdout or "")[:500]
        details["stderr_preview"] = (r.stderr or "")[:500]
        return details

    total = 0
    bug = 0
    code_smell = 0
    for it in items:
        code = str(it.get("code") or "")
        total += 1
        if code.startswith("F"):
            bug += 1
        else:
            code_smell += 1

    details["counts"] = {"total": total, "bug": bug, "code_smell": code_smell}
    return details


def _pytest_summary() -> dict[str, Any]:
    r = _run([sys.executable, "-m", "pytest", "tests", "-q"])
    return {
        "tool": "pytest",
        "exit_code": r.exit_code,
        "stdout_tail": (r.stdout or "").splitlines()[-20:],
        "stderr_tail": (r.stderr or "").splitlines()[-20:],
    }


def _diff_stats(baseline_ref: str | None) -> dict[str, Any]:
    if not baseline_ref:
        return {"baseline_ref": None, "available": False}

    try:
        _git(["rev-parse", "--verify", baseline_ref])
    except Exception as e:
        return {"baseline_ref": baseline_ref, "available": False, "error": str(e)}

    numstat = _run(["git", "diff", "--numstat", f"{baseline_ref}..HEAD"])
    if numstat.exit_code != 0:
        return {"baseline_ref": baseline_ref, "available": False, "error": numstat.stderr.strip()}

    added = 0
    deleted = 0
    files = 0
    for line in (numstat.stdout or "").splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        a, d, _path = parts[0], parts[1], parts[2]
        files += 1
        if a.isdigit():
            added += int(a)
        if d.isdigit():
            deleted += int(d)

    changed_files = _run(["git", "diff", "--name-only", f"{baseline_ref}..HEAD"])
    changed_files_count = len([x for x in (changed_files.stdout or "").splitlines() if x.strip()])

    return {
        "baseline_ref": baseline_ref,
        "available": True,
        "changed_files": changed_files_count,
        "lines_added": added,
        "lines_deleted": deleted,
        "numstat_files": files,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    baseline_ref = os.environ.get("BASELINE_REF") or None

    now = dt.datetime.now(dt.timezone.utc).isoformat()
    head_short = _git(["rev-parse", "--short", "HEAD"])
    head_full = _git(["rev-parse", "HEAD"])
    branch = _git(["branch", "--show-current"]) or "detached"

    report: dict[str, Any] = {
        "timestamp_utc": now,
        "repo": {"branch": branch, "head_short": head_short, "head_full": head_full},
        "baseline": _diff_stats(baseline_ref),
        "results": {
            "overall": {},
            "new_code": {},
        },
        "toolchain_mapping": {
            "bug": ["ruff(F*)", "pytest(exit_code!=0)"],
            "vulnerability": ["bandit(optional)", "pip-audit(optional)", "semgrep(optional)"],
            "code_smell": ["ruff(non-F codes)"],
        },
    }

    ruff_details = _count_ruff_findings()
    pytest_details = _pytest_summary()

    report["results"]["overall"] = {
        "ruff": ruff_details,
        "pytest": pytest_details,
    }
    report["results"]["new_code"] = {
        "baseline_ref": baseline_ref,
        "note": "new_code scoping is captured as git diff stats in baseline section; tool findings are reported overall unless a differential scan is implemented",
    }

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    sys.stdout.write(str({"ok": True, "out": str(out_path), "head": head_short, "baseline_ref": baseline_ref}) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
