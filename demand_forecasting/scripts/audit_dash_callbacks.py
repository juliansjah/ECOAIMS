from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class OutputRef:
    component_id: str
    component_property: str
    allow_duplicate: bool
    file: str
    line: int


def _safe_str(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _kw_bool(node: ast.Call, name: str, default: bool = False) -> bool:
    for kw in node.keywords:
        if kw.arg == name and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, bool):
            return bool(kw.value.value)
    return default


def _extract_outputs(call_node: ast.Call, file: str) -> list[OutputRef]:
    outs: list[OutputRef] = []
    if not call_node.args:
        return outs
    first = call_node.args[0]
    allow_dup = False
    if isinstance(first, ast.Call) and isinstance(first.func, ast.Name) and first.func.id == "Output":
        allow_dup = _kw_bool(first, "allow_duplicate", False)
        if len(first.args) >= 2:
            cid = _safe_str(first.args[0])
            prop = _safe_str(first.args[1])
            if cid is not None and prop is not None:
                outs.append(OutputRef(cid, prop, allow_dup, file, first.lineno))
        return outs
    if isinstance(first, (ast.List, ast.Tuple)):
        for elt in first.elts:
            if isinstance(elt, ast.Call) and isinstance(elt.func, ast.Name) and elt.func.id == "Output":
                allow_dup = _kw_bool(elt, "allow_duplicate", False)
                if len(elt.args) >= 2:
                    cid = _safe_str(elt.args[0])
                    prop = _safe_str(elt.args[1])
                    if cid is not None and prop is not None:
                        outs.append(OutputRef(cid, prop, allow_dup, file, elt.lineno))
    return outs


def _is_dash_callback_decorator(expr: ast.AST) -> ast.Call | None:
    if not isinstance(expr, ast.Call):
        return None
    func = expr.func
    if isinstance(func, ast.Attribute) and func.attr == "callback":
        return expr
    return None


def scan_callbacks(root: Path) -> list[OutputRef]:
    results: list[OutputRef] = []
    for path in sorted(root.rglob("*.py")):
        if any(part in {".venv", "venv", "__pycache__", "build", "output"} for part in path.parts):
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if not node.decorator_list:
                continue
            for dec in node.decorator_list:
                call = _is_dash_callback_decorator(dec)
                if call is None:
                    continue
                results.extend(_extract_outputs(call, str(path)))
    return results


def main() -> int:
    root = Path(__file__).resolve().parents[1] / "dashboard"
    outputs = scan_callbacks(root)
    by_key: dict[tuple[str, str], list[OutputRef]] = {}
    for out in outputs:
        by_key.setdefault((out.component_id, out.component_property), []).append(out)
    conflicts = {k: v for k, v in by_key.items() if len(v) > 1 and not all(o.allow_duplicate for o in v)}
    print(f"scanned_outputs={len(outputs)} unique_outputs={len(by_key)}")
    if not conflicts:
        print("no_duplicate_callback_outputs_detected")
        return 0
    print(f"duplicate_callback_outputs={len(conflicts)}")
    for (cid, prop), refs in sorted(conflicts.items()):
        print(f"- {cid}.{prop}")
        for r in sorted(refs, key=lambda x: (x.file, x.line)):
            print(f"  - {r.file}:{r.line} allow_duplicate={r.allow_duplicate}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
