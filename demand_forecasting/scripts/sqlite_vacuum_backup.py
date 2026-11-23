from __future__ import annotations

import argparse
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def _now_tag() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--db-path", default=None)
    p.add_argument("--out", default=None)
    args = p.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    run_dir = repo_root / ".run"
    db_path = Path(args.db_path or (run_dir / "ecoaims.db"))
    out_path = Path(args.out or (run_dir / f"ecoaims.backup.{_now_tag()}.db"))
    out_path.parent.mkdir(parents=True, exist_ok=True)

    uri = f"file:{db_path.as_posix()}?mode=rw"
    conn = sqlite3.connect(uri, uri=True, check_same_thread=False, timeout=30)
    try:
        conn.execute("PRAGMA busy_timeout=5000;")
        quoted = conn.execute("SELECT quote(?)", (str(out_path),)).fetchone()[0]
        conn.execute(f"VACUUM INTO {quoted};")
    finally:
        conn.close()
    os.chmod(out_path, 0o600)
    print(str(out_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
