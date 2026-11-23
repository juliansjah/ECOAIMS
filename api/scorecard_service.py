import json
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd


def find_latest_date(output_dir: Path) -> str | None:
    files = list(output_dir.glob("qa_scorecard_*.json")) + list(output_dir.glob("qa_scorecard_*.csv"))
    dates = []
    for f in files:
        suffix = f.stem.replace("qa_scorecard_", "")
        if len(suffix) == 8 and suffix.isdigit():
            dates.append(suffix)
    return max(dates) if dates else None


def list_available_dates(output_dir: Path) -> list[str]:
    files = list(output_dir.glob("qa_scorecard_*.json")) + list(output_dir.glob("qa_scorecard_*.csv"))
    dates = set()
    for f in files:
        suffix = f.stem.replace("qa_scorecard_", "")
        if len(suffix) == 8 and suffix.isdigit():
            dates.add(suffix)
    return sorted(dates, reverse=True)


def list_scorecard_metadata(output_dir: Path, date_str: str | None = None) -> list[dict]:
    by_date: dict[str, dict] = {}
    for ext in ("json", "csv"):
        for file_path in output_dir.glob(f"qa_scorecard_*.{ext}"):
            suffix = file_path.stem.replace("qa_scorecard_", "")
            if not (len(suffix) == 8 and suffix.isdigit()):
                continue
            stat = file_path.stat()
            last_modified = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat()
            row = by_date.setdefault(suffix, {"date": suffix, "formats": {}})
            row["formats"][ext] = {
                "filename": file_path.name,
                "size_bytes": int(stat.st_size),
                "last_modified": last_modified,
            }
    rows = list(by_date.values())
    rows.sort(key=lambda r: r["date"], reverse=True)
    if date_str:
        rows = [r for r in rows if r["date"] == date_str]
    return rows


def resolve_scorecard_path(output_dir: Path, date_str: str | None, fmt: str) -> Path:
    chosen_date = date_str or find_latest_date(output_dir)
    if not chosen_date:
        raise FileNotFoundError("qa_scorecard file not found")
    ext = "json" if fmt == "json" else "csv"
    preferred = output_dir / f"qa_scorecard_{chosen_date}.{ext}"
    if preferred.exists():
        return preferred
    alt_ext = "csv" if ext == "json" else "json"
    alt = output_dir / f"qa_scorecard_{chosen_date}.{alt_ext}"
    if alt.exists():
        return alt
    raise FileNotFoundError(f"qa_scorecard_{chosen_date}.json/csv not found")


def read_scorecard_content(path: Path) -> tuple[str, str]:
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        return "application/json; charset=utf-8", json.dumps(data, ensure_ascii=False)
    df = pd.read_csv(path)
    return "text/csv; charset=utf-8", df.to_csv(index=False)


def read_scorecard_json(path: Path):
    if path.suffix.lower() == ".json":
        return json.loads(path.read_text(encoding="utf-8"))
    df = pd.read_csv(path)
    return df.to_dict(orient="records")
