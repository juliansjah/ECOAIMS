"""
Tempat data L0/L1 live dan unggahan dari tab L0 Shadow.

Susunan folder (sama dengan folder dataset di laptop):
    <DATA_DIR>/logger_live/                 berkas logger Extech SD800 (XLS/XLSX/CSV); penjadwal memakai yang terbaru
    <DATA_DIR>/nasa_l0_live/nasa_l0_live_krke.csv   cuaca NASA khusus L0 (terpisah dari data latih model)
    <DATA_DIR>/formulir_ob_ac.csv           formulir setting AC oleh OB (pembanding, bukan masukan rekomendasi)
DATA_DIR = env ECOAIMS_L0_DATA_DIR; bila kosong: folder 'dataset' di samping repo BE (D:\\BRIN ECOAIMS\\dataset)
bila ada, selain itu <repo>/data_l0_live.

Setiap unggahan divalidasi dengan pembaca yang sama dengan penjadwal sebelum disimpan. Cuaca NASA:
baris sampai 2024 dibuang (data latih/validasi/uji model) supaya pemisahan data tetap terjaga, lalu
digabung per jam dengan berkas lama (nilai baru menggantikan jam yang sama). Berkas lama dicadangkan .bak.
Penjadwal dan pembaruan NASA dijalankan sebagai proses terpisah supaya konfigurasi engine di BE tidak terganggu.
"""
from __future__ import annotations

import base64
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from datetime import datetime
from pathlib import Path

import pandas as pd

BE_ROOT = Path(__file__).resolve().parents[1]
MODEL_DATA_END = pd.Timestamp("2024-12-31 23:00")     # akhir data latih/validasi/uji model suhu NASA
MAX_BYTES = 30 * 1024 * 1024
KINDS = ("logger", "nasa", "formulir")
NASA_REQUIRED = ("YEAR", "MO", "DY", "HR", "T2M", "RH2M")


class StoreError(ValueError):
    """Unggahan tidak sah (format, isi, atau ukuran)."""


def data_dir() -> Path:
    env = os.environ.get("ECOAIMS_L0_DATA_DIR", "").strip()
    if env:
        return Path(env)
    side = BE_ROOT.parent / "dataset"
    return side if side.is_dir() else BE_ROOT / "data_l0_live"


def paths(base: Path | None = None) -> dict:
    b = Path(base) if base else data_dir()
    return {"logger_dir": b / "logger_live", "nasa": b / "nasa_l0_live" / "nasa_l0_live_krke.csv",
            "formulir": b / "formulir_ob_ac.csv"}


def _decode(content: str) -> bytes:
    """Isi dari dcc.Upload ('data:...;base64,xxxx') atau base64 polos."""
    if "," in content[:200] and content.startswith("data:"):
        content = content.split(",", 1)[1]
    try:
        raw = base64.b64decode(content, validate=False)
    except Exception as e:  # noqa: BLE001
        raise StoreError(f"isi berkas tidak bisa dibaca: {e}") from e
    if not raw:
        raise StoreError("berkas kosong")
    if len(raw) > MAX_BYTES:
        raise StoreError(f"berkas lebih dari {MAX_BYTES // (1024 * 1024)} MB")
    return raw


def _safe_name(name: str) -> str:
    name = Path(name or "berkas").name
    return re.sub(r"[^\w.\- ()]", "_", name)[:120] or "berkas"


def _backup(p: Path) -> None:
    if p.exists():
        shutil.copy2(p, p.with_suffix(p.suffix + ".bak"))


# ---------------------------------------------------------------- unggahan
def save_logger(filename: str, content: str, base: Path | None = None) -> dict:
    from shadow import indoor_logger as il

    name = _safe_name(filename)
    if Path(name).suffix.lower() not in (".xls", ".xlsx", ".csv"):
        raise StoreError("logger harus berkas .XLS, .XLSX, atau .CSV dari Extech SD800")
    raw = _decode(content)
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp) / name
        t.write_bytes(raw)
        try:
            df = il.read_logger(t)
        except Exception as e:  # noqa: BLE001
            raise StoreError(f"bukan berkas logger yang valid: {e}") from e
    if df.empty:
        raise StoreError("berkas logger tidak berisi data")
    d = paths(base)["logger_dir"]
    d.mkdir(parents=True, exist_ok=True)
    dest = d / name
    if dest.exists():
        dest = d / f"{Path(name).stem}_unggah_{datetime.now():%Y%m%d_%H%M%S}{Path(name).suffix}"
    dest.write_bytes(raw)
    return {"jenis": "logger", "berkas": str(dest), "n_baris": int(len(df)),
            "mulai": df.index.min().isoformat(), "sampai": df.index.max().isoformat(),
            "kolom": [c for c in ("temp_c", "rh_pct", "co2_ppm") if c in df.columns]}


def _nasa_frame(raw: bytes) -> pd.DataFrame:
    try:
        df = pd.read_csv(io.BytesIO(raw))
    except Exception as e:  # noqa: BLE001
        raise StoreError(f"CSV NASA tidak bisa dibaca: {e}") from e
    miss = [c for c in NASA_REQUIRED if c not in df.columns]
    if miss:
        raise StoreError(f"kolom NASA wajib tidak ada: {miss} (format S_2025_2026_ekstensi.csv)")
    df["_t"] = pd.to_datetime(dict(year=df["YEAR"], month=df["MO"], day=df["DY"], hour=df["HR"]), errors="coerce")
    return df.dropna(subset=["_t"])


def save_nasa(filename: str, content: str, base: Path | None = None) -> dict:
    if Path(_safe_name(filename)).suffix.lower() != ".csv":
        raise StoreError("cuaca NASA harus berkas .csv")
    new = _nasa_frame(_decode(content))
    n_in = len(new)
    new = new[new["_t"] > MODEL_DATA_END]
    dropped = n_in - len(new)
    if new.empty:
        raise StoreError("semua baris sampai 2024 (data model); tidak ada data baru untuk L0")
    p = paths(base)["nasa"]
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        old = pd.read_csv(p)
        old["_t"] = pd.to_datetime(dict(year=old["YEAR"], month=old["MO"], day=old["DY"], hour=old["HR"]), errors="coerce")
        cols = list(old.columns)
        for c in new.columns:
            if c not in cols:
                cols.append(c)
        merged = pd.concat([old, new], ignore_index=True)
        merged = merged.drop_duplicates("_t", keep="last").sort_values("_t")[cols]
    else:
        merged = new.sort_values("_t")
    _backup(p)
    merged.drop(columns="_t").to_csv(p, index=False)
    return {"jenis": "nasa", "berkas": str(p), "baris_baru": int(len(new)), "baris_2024_dibuang": int(dropped),
            "mulai": merged["_t"].min().isoformat(), "sampai": merged["_t"].max().isoformat()}


def save_formulir(filename: str, content: str, base: Path | None = None) -> dict:
    from shadow.ac_event_log import read_events

    if Path(_safe_name(filename)).suffix.lower() != ".csv":
        raise StoreError("formulir OB harus .csv (kolom tanggal, jam, zona, aksi, setpoint_c, mode, ...)")
    raw = _decode(content)
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp) / "formulir.csv"
        t.write_bytes(raw)
        try:
            ev = read_events(t)
        except Exception as e:  # noqa: BLE001
            raise StoreError(f"formulir OB tidak valid: {e}") from e
    p = paths(base)["formulir"]
    p.parent.mkdir(parents=True, exist_ok=True)
    _backup(p)
    p.write_bytes(raw)
    ts = pd.to_datetime(ev["timestamp"]) if "timestamp" in ev else pd.Series(dtype="datetime64[ns]")
    return {"jenis": "formulir", "berkas": str(p), "n_kejadian": int(len(ev)),
            "mulai": ts.min().isoformat() if len(ts) else None, "sampai": ts.max().isoformat() if len(ts) else None}


def save_upload(kind: str, filename: str, content: str, base: Path | None = None) -> dict:
    if kind not in KINDS:
        raise StoreError(f"jenis unggahan harus salah satu {KINDS}")
    return {"logger": save_logger, "nasa": save_nasa, "formulir": save_formulir}[kind](filename, content, base)


# ---------------------------------------------------------------- status data
def data_status(base: Path | None = None) -> dict:
    p = paths(base)
    out = {"data_dir": str(Path(base) if base else data_dir())}
    lg = sorted((f for pat in ("*.XLS", "*.xls", "*.xlsx", "*.csv", "*.CSV") for f in p["logger_dir"].glob(pat)),
                key=lambda f: f.stat().st_mtime) if p["logger_dir"].is_dir() else []
    lg = list(dict.fromkeys(lg))
    out["logger"] = {"folder": str(p["logger_dir"]), "berkas_terbaru": lg[-1].name if lg else None,
                     "jumlah_berkas": len(lg),
                     "diubah": datetime.fromtimestamp(lg[-1].stat().st_mtime).isoformat(timespec="seconds") if lg else None}
    if p["nasa"].exists():
        try:
            n = pd.read_csv(p["nasa"], usecols=["YEAR", "MO", "DY", "HR", "T2M"])
            t = pd.to_datetime(dict(year=n.YEAR, month=n.MO, day=n.DY, hour=n.HR))
            last_t2m = t[n["T2M"].notna()].max()
            out["nasa"] = {"berkas": str(p["nasa"]), "mulai": t.min().isoformat(), "suhu_sampai": last_t2m.isoformat()}
        except Exception as e:  # noqa: BLE001
            out["nasa"] = {"berkas": str(p["nasa"]), "galat": str(e)}
    else:
        out["nasa"] = {"berkas": str(p["nasa"]), "ada": False}
    out["formulir"] = {"berkas": str(p["formulir"]), "ada": p["formulir"].exists(),
                       "diubah": datetime.fromtimestamp(p["formulir"].stat().st_mtime).isoformat(timespec="seconds")
                       if p["formulir"].exists() else None}
    return out


# ---------------------------------------------------------------- proses latar (penjadwal, pembaruan NASA)
_JOBS: dict = {}
_LOCK = threading.Lock()


def scheduler_argv(results_dir: Path, base: Path | None = None, run: str = "l0_live_krke") -> list[str]:
    p = paths(base)
    argv = [sys.executable, "-m", "shadow.l0_scheduler", "--logger-dir", str(p["logger_dir"]),
            "--weather", str(p["nasa"]), "--out", str(Path(results_dir) / run), "--params", "krke",
            "--calibration", "auto", "--temp-forecast", "nasa_model", "--weather-delay-h", "1", "--force"]
    if p["formulir"].exists():
        argv += ["--ac-log", str(p["formulir"])]
    return argv


def nasa_update_argv(base: Path | None = None) -> list[str]:
    return [sys.executable, "-m", "weather.nasa_power_update", "--csv", str(paths(base)["nasa"])]


def start_job(name: str, argv: list[str], log_dir: Path) -> dict:
    """Jalankan perintah sebagai proses terpisah; satu pekerjaan per nama pada satu waktu."""
    with _LOCK:
        job = _JOBS.get(name)
        if job and job["proc"].poll() is None:
            raise StoreError(f"{name} masih berjalan sejak {job['mulai']}")
        log_dir.mkdir(parents=True, exist_ok=True)
        log = log_dir / f"{name}_terakhir.log"
        fh = open(log, "w", encoding="utf-8")  # noqa: SIM115 - ditutup saat status dibaca setelah selesai
        proc = subprocess.Popen(argv, cwd=str(BE_ROOT), stdout=fh, stderr=subprocess.STDOUT)
        _JOBS[name] = {"proc": proc, "fh": fh, "log": log, "mulai": datetime.now().isoformat(timespec="seconds"),
                       "argv": argv}
        return job_status(name)


def job_status(name: str) -> dict:
    job = _JOBS.get(name)
    if not job:
        return {"nama": name, "status": "belum pernah dijalankan"}
    rc = job["proc"].poll()
    if rc is not None and not job["fh"].closed:
        job["fh"].close()
    tail = ""
    try:
        tail = "\n".join(job["log"].read_text(encoding="utf-8", errors="replace").splitlines()[-15:])
    except OSError:
        pass
    status = "berjalan" if rc is None else ("selesai" if rc == 0 else f"gagal (kode {rc})")
    return {"nama": name, "status": status, "mulai": job["mulai"], "log_akhir": tail}
