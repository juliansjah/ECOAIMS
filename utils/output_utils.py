import os
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Any
import pandas as pd
import matplotlib.pyplot as plt
import pyarrow as pa
import pyarrow.parquet as pq
from .report_pdf import render_report, load_template

BASE_DIR = Path(__file__).resolve().parent

def ensure_output_dirs(base: Optional[str] = None) -> Path:
    """
    Pastikan hanya menggunakan folder 'output/' sebagai root dengan subfolder:
    - output/csv
    - output/images
    - output/pdf
    - output/logs
    - output/temp
    """
    b = Path(base) if base else BASE_DIR / "output"
    (b / "csv").mkdir(parents=True, exist_ok=True)
    (b / "images").mkdir(parents=True, exist_ok=True)
    (b / "pdf").mkdir(parents=True, exist_ok=True)
    (b / "logs").mkdir(parents=True, exist_ok=True)
    (b / "temp").mkdir(parents=True, exist_ok=True)
    return b

def _timestamp() -> str:
    return datetime.now(timezone.utc).astimezone().strftime("%Y%m%d_%H%M%S")

def _map_subfolder(subfolder: str) -> str:
    """
    Pemetaan subfolder lama ke struktur baru:
    - 'tables' -> 'csv'
    - 'visualizations' atau 'plots' -> 'images'
    - 'reports' -> 'pdf'
    - default -> 'csv'
    """
    s = (subfolder or "").lower()
    if s in ("tables", "csv"):
        return "csv"
    if s in ("visualizations", "plots", "images", "img"):
        return "images"
    if s in ("reports", "pdf"):
        return "pdf"
    if s in ("logs",):
        return "logs"
    if s in ("temp",):
        return "temp"
    return "csv"

def output_path(name: str, ext: str, subfolder: str, base: Optional[str] = None) -> Path:
    b = ensure_output_dirs(base)
    ts = _timestamp()
    safe_name = "".join([c if c.isalnum() or c in ("-", "_") else "_" for c in name])
    fname = f"{ts}_{safe_name}.{ext.lstrip('.')}"
    sub = _map_subfolder(subfolder)
    return b / sub / fname

def save_dataframe(df: pd.DataFrame, name: str, fmt: str = "csv", base: Optional[str] = None) -> Path:
    """
    Simpan DataFrame ke dalam output/csv atau sesuai format,
    dan catat log ke output/log.txt.
    """
    fmt = fmt.lower()
    if fmt == "csv":
        p = output_path(name, "csv", "csv", base)
        df.to_csv(p, index=False)
        _audit_log(p)
        return p
    if fmt in ("json", "ndjson"):
        p = output_path(name, "json", "csv", base)
        df.to_json(p, orient="records", lines=(fmt == "ndjson"))
        _audit_log(p)
        return p
    if fmt in ("xlsx", "excel"):
        p = output_path(name, "xlsx", "csv", base)
        with pd.ExcelWriter(p) as w:
            df.to_excel(w, index=False)
        _audit_log(p)
        return p
    raise ValueError("unsupported_format")

def save_json(data: Any, name: str, base: Optional[str] = None) -> Path:
    p = output_path(name, "json", "csv", base)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    _audit_log(p)
    return p

def save_figure(fig: plt.Figure, name: str, base: Optional[str] = None, ext: str = "png") -> Path:
    p = output_path(name, ext, "images", base)
    fig.savefig(p, bbox_inches="tight", dpi=150)
    plt.close(fig)
    _audit_log(p)
    return p

def _parse_pa_type(spec: Any) -> pa.DataType:
    if isinstance(spec, str):
        s = spec.lower()
        if s in ("string", "utf8"):
            return pa.string()
        if s in ("large_string", "largeutf8"):
            return pa.large_string()
        if s in ("int8", "int16", "int32", "int64"):
            return getattr(pa, s)()
        if s in ("uint8", "uint16", "uint32", "uint64"):
            return getattr(pa, s)()
        if s in ("float16", "float32", "float64"):
            return getattr(pa, s)()
        if s in ("bool", "boolean"):
            return pa.bool_()
        if s in ("timestamp_s", "timestamp_ms", "timestamp_us", "timestamp_ns"):
            unit = s.split("_", 1)[1]
            return pa.timestamp(unit)
        if s == "date32":
            return pa.date32()
        if s == "date64":
            return pa.date64()
        raise ValueError("unsupported_arrow_type")
    if isinstance(spec, dict):
        t = str(spec.get("type", "")).lower()
        if t == "list":
            return pa.list_(_parse_pa_type(spec["value_type"]))
        if t == "large_list":
            return pa.large_list(_parse_pa_type(spec["value_type"]))
        if t == "struct":
            fields = []
            for f in spec.get("fields", []):
                fields.append(pa.field(f["name"], _parse_pa_type(f["type"]), nullable=bool(f.get("nullable", True))))
            return pa.struct(fields)
        raise ValueError("unsupported_complex_arrow_type")
    raise ValueError("invalid_arrow_type_spec")

def _build_arrow_schema(schema_spec: Optional[dict]) -> Optional[pa.Schema]:
    if not schema_spec:
        return None
    fields = []
    for name, spec in schema_spec.items():
        nullable = True
        if isinstance(spec, dict) and "nullable" in spec and "type" in spec:
            nullable = bool(spec.get("nullable", True))
            spec = spec["type"]
        fields.append(pa.field(name, _parse_pa_type(spec), nullable=nullable))
    return pa.schema(fields)

def save_parquet(
    df: pd.DataFrame,
    name: str,
    base: Optional[str] = None,
    compression: str = "zstd",
    schema: Optional[dict] = None,
) -> Path:
    p = output_path(name, "parquet", "csv", base)
    pa_schema = _build_arrow_schema(schema)
    table = pa.Table.from_pandas(df, preserve_index=False, schema=pa_schema)
    pq.write_table(table, p, compression=compression)
    _audit_log(p)
    return p

def save_report_pdf(
    context: dict,
    name: str = "report",
    base: Optional[str] = None,
    template_path: Optional[str] = None,
) -> Path:
    p = output_path(name, "pdf", "pdf", base)
    template = load_template(template_path)
    render_report(str(p), context=context, template=template)
    _audit_log(p)
    return p

def _audit_log(path: Path):
    """
    Tulis entri audit: nama file, path penuh, timestamp ke output/log.txt
    """
    base = ensure_output_dirs(str(path.parent.parent))
    log_file = base / "logs" / "log.txt"
    entry = {
        "timestamp": _timestamp(),
        "filename": path.name,
        "path": str(path.resolve())
    }
    try:
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception:
        pass
