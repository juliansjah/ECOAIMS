"""
shadow/hashing.py -- sidik jari berkas mentah (syarat replay i, pembimbing 22 Okt 2026).

Berkas logger disalin APA ADANYA (byte demi byte, tidak dibuka lalu disimpan ulang) lalu di-hash
sha256. Manifest JSON mencatat nama, ukuran, hash, dan waktu salin; verify_manifest() memeriksa
apakah berkas masih utuh sebelum replay dijalankan.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

CHUNK = 1 << 20


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def file_record(path: str | Path) -> dict:
    p = Path(path)
    return {"name": p.name, "size_bytes": p.stat().st_size, "sha256": sha256_file(p)}


def copy_raw(src: str | Path, dst_dir: str | Path) -> dict:
    """Salin byte demi byte, verifikasi hash sumber == hash salinan. Tidak menimpa salinan berbeda."""
    src = Path(src)
    dst_dir = Path(dst_dir)
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = dst_dir / src.name
    h_src = sha256_file(src)
    if dst.exists():
        if sha256_file(dst) != h_src:
            raise FileExistsError(f"{dst} sudah ada dengan isi berbeda; tidak ditimpa")
    else:
        shutil.copyfile(src, dst)
    h_dst = sha256_file(dst)
    if h_dst != h_src:  # pragma: no cover - hanya bila disk bermasalah
        raise IOError(f"hash salinan berbeda: {src} -> {dst}")
    rec = file_record(dst)
    rec["copied_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rec["source_path"] = str(src)
    return rec


def write_manifest(paths: Iterable[str | Path], out_path: str | Path, note: str = "") -> dict:
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "note": note,
        "files": [file_record(p) for p in paths],
    }
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def verify_manifest(manifest_path: str | Path, base_dir: str | Path | None = None) -> list[str]:
    """Kembalikan daftar masalah (kosong = semua berkas utuh)."""
    mp = Path(manifest_path)
    base = Path(base_dir) if base_dir else mp.parent
    m = json.loads(mp.read_text(encoding="utf-8"))
    problems = []
    for f in m.get("files", []):
        p = base / f["name"]
        if not p.exists():
            problems.append(f"hilang: {f['name']}")
            continue
        if sha256_file(p) != f["sha256"]:
            problems.append(f"berubah (hash beda): {f['name']}")
    return problems
