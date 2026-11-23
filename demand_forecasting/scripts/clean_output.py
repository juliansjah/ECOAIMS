import argparse
from datetime import datetime, timezone, timedelta
from pathlib import Path
import shutil
import sys

def clean(base: str, days: int, yes: bool):
    b = Path(base)
    if not b.exists():
        print("no_output_dir")
        return
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    targets = []
    for sub in ["tables", "visualizations", "reports", "temp"]:
        p = b / sub
        if not p.exists():
            continue
        for f in p.iterdir():
            if f.is_file():
                ts = datetime.fromtimestamp(f.stat().st_mtime, tz=timezone.utc)
                if ts < cutoff:
                    targets.append(f)
    if not targets:
        print("nothing_to_delete")
        return
    if not yes:
        print("to_delete:")
        for f in targets:
            print(str(f))
        ans = input("delete_files? [y/N]: ").strip().lower()
        if ans not in ("y", "yes"):
            print("aborted")
            return
    for f in targets:
        try:
            f.unlink()
        except Exception:
            pass
    print(f"deleted: {len(targets)}")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-dir", default="output")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--yes", action="store_true")
    args = ap.parse_args()
    clean(args.output_dir, args.days, args.yes)

if __name__ == "__main__":
    main()
