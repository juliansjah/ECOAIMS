"""
shadow/l0_scheduler.py -- penjadwal L0 "live" (tracker 3.5).

Setiap putaran:
  1. ambil berkas logger TERBARU di folder logger (berkas unduhan logger CHA01001 yang disalin ke sana);
  2. ambil berkas cuaca terbaru (satu berkas, atau berkas terbaru di folder cuaca);
  3. bila kedua berkas tidak berubah sejak putaran sebelumnya, lewati (tidak menghitung ulang);
  4. jalankan shadow.run_l0 dengan mode "live" untuk N hari terakhir yang tercakup logger;
  5. catat putaran di <out>/scheduler_log.csv dan keadaan terakhir di <out>/scheduler_state.json.

Hasil masuk ke results/<out>/l0_live.csv + summary_live.json, sehingga langsung muncul di tab L0 Shadow
dan bisa diputuskan operator di panel L1. Mode live tidak pernah dicampur dengan replay (berkas terpisah).
Tidak ada perintah yang dikirim ke AC.

Contoh L0 tertunda (cuaca NASA POWER, diperbarui dulu dengan weather.nasa_power_update):
    python -m shadow.l0_scheduler --logger-dir "D:\\BRIN ECOAIMS\\dataset\\logger_live" \\
        --weather "D:\\BRIN ECOAIMS\\dataset\\S_2025_2026_ekstensi.csv" --out results\\l0_live_krke \\
        --params krke --calibration auto
Hari yang belum punya cuaca lengkap dilewati otomatis.

Berulang tiap 60 menit (biarkan jendela terminal terbuka, Ctrl+C untuk berhenti):
    python -m shadow.l0_scheduler ... --every-minutes 60
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shadow import hashing, indoor_logger as il  # noqa: E402

LOGGER_PATTERNS = ("*.XLS", "*.xls", "*.xlsx", "*.csv", "*.CSV")
WEATHER_PATTERNS = ("*.csv", "*.CSV")
LOG_COLUMNS = ["ran_at", "status", "logger", "weather", "start", "end", "n_steps", "n_recommendations",
               "passes", "catatan"]


def newest_file(path: Path, patterns) -> Path:
    """Berkas itu sendiri, atau berkas terbaru (waktu ubah) di folder yang cocok dengan pola."""
    p = Path(path)
    if p.is_file():
        return p
    if not p.is_dir():
        raise FileNotFoundError(f"folder atau berkas tidak ada: {p}")
    files = {f for pat in patterns for f in p.glob(pat) if f.is_file() and not f.name.startswith("~$")}
    if not files:
        raise FileNotFoundError(f"tidak ada berkas {', '.join(patterns)} di {p}")
    return max(files, key=lambda f: (f.stat().st_mtime, f.name))


def window_from_logger(logger_path: Path, days: int) -> tuple[str, str]:
    """Rentang tanggal: N hari terakhir yang tercakup logger (tanggal awal tidak sebelum data pertama)."""
    idx = il.read_logger(logger_path).index
    if not len(idx):
        raise ValueError(f"logger {logger_path.name} kosong")
    end = pd.Timestamp(idx.max()).normalize()
    start = max(pd.Timestamp(idx.min()).normalize(), end - pd.Timedelta(days=max(int(days), 1) - 1))
    return start.date().isoformat(), end.date().isoformat()


def weather_last_day(path: Path) -> Optional[str]:
    """Tanggal terakhir yang suhu luarnya (T2M) lengkap 24 jam pada berkas cuaca format NASA; None bila format lain."""
    try:
        w = pd.read_csv(path, usecols=["YEAR", "MO", "DY", "HR", "T2M"])
    except (ValueError, OSError):
        return None
    w = w[w["T2M"].notna()]
    if w.empty:
        return None
    full = w.groupby(["YEAR", "MO", "DY"]).size()
    full = full[full >= 24]
    if full.empty:
        return None
    y, m, d = full.index[-1]
    return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"


def _main_reason(csv_path: Path) -> str:
    """Alasan paling sering langkah tanpa rekomendasi (mis. cuaca terukur belum diperbarui)."""
    try:
        notes = pd.read_csv(csv_path, usecols=["catatan"])["catatan"].dropna().astype(str)
    except (OSError, ValueError):
        return "lihat l0_live.csv"
    notes = notes.str.replace("tidak ada rekomendasi: ", "", regex=False).str.replace(r"<= .*? tidak", "<= t0 tidak", regex=True)
    return notes.mode().iloc[0] if len(notes) else "lihat l0_live.csv"


def _append_log(out: Path, row: dict) -> None:
    p = out / "scheduler_log.csv"
    new = not p.exists()
    with p.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=LOG_COLUMNS)
        if new:
            w.writeheader()
        w.writerow({k: row.get(k, "") for k in LOG_COLUMNS})


def run_once(logger_dir, weather, out, days: int = 14, extra: Optional[list[str]] = None, force: bool = False,
             runner: Optional[Callable[[list[str]], int]] = None) -> dict:
    """Satu putaran penjadwal. Kembalian: ringkasan putaran (status ran, skipped, atau error)."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    state_p = out / "scheduler_state.json"
    row = {"ran_at": datetime.now().isoformat(timespec="seconds")}
    try:
        lg = newest_file(Path(logger_dir), LOGGER_PATTERNS)
        wx = newest_file(Path(weather), WEATHER_PATTERNS)
        key = f"{hashing.sha256_file(lg)}:{hashing.sha256_file(wx)}:{days}"
        row.update(logger=lg.name, weather=wx.name)
        state = json.loads(state_p.read_text(encoding="utf-8")) if state_p.exists() else {}
        if not force and state.get("key") == key:
            row.update(status="skipped", catatan="berkas logger dan cuaca belum berubah")
            _append_log(out, row)
            return row
        start, end = window_from_logger(lg, days)
        wx_end = weather_last_day(wx)
        if wx_end and wx_end < end:      # cuaca NASA tertunda 2-3 hari: jangan hitung hari tanpa cuaca
            end = max(wx_end, start)
        row.update(start=start, end=end)
        argv = ["--logger", str(lg), "--weather", str(wx), "--start", start, "--end", end, "--out", str(out),
                "--mode", "live", *(extra or [])]
        if runner is None:
            from shadow.run_l0 import main as runner
        rc = runner(argv)
        summ_p = out / "summary_live.json"
        summ = json.loads(summ_p.read_text(encoding="utf-8")) if summ_p.exists() else {}
        note = "" if rc == 0 else f"run_l0 keluar dengan kode {rc} (cek keselamatan tidak lolos)"
        if summ.get("n_steps") and not summ.get("n_recommendations"):
            note = (note + " " if note else "") + "tidak ada rekomendasi: " + _main_reason(out / "l0_live.csv")
        row.update(status="ran", n_steps=summ.get("n_steps"), n_recommendations=summ.get("n_recommendations"),
                   passes=(summ.get("safety") or {}).get("passes"), catatan=note)
        state_p.write_text(json.dumps({"key": key, **row}, indent=2), encoding="utf-8")
    except Exception as e:  # noqa: BLE001 -- satu putaran gagal tidak boleh menghentikan penjadwal
        row.update(status="error", catatan=f"{type(e).__name__}: {e}")
    _append_log(out, row)
    return row


def main(argv=None, sleep: Callable[[float], None] = time.sleep, max_loops: Optional[int] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--logger-dir", required=True, help="folder berisi unduhan logger (atau satu berkas logger)")
    ap.add_argument("--weather", required=True, help="berkas cuaca format NASA/AWS, atau folder (dipakai yang terbaru)")
    ap.add_argument("--out", required=True, help="folder hasil, sebaiknya di results/ agar tampil di tab L0")
    ap.add_argument("--days", type=int, default=14, help="jumlah hari terakhir yang dihitung (bawaan 14)")
    ap.add_argument("--every-minutes", type=float, default=0, help="0 = sekali jalan; >0 = ulang tiap N menit")
    ap.add_argument("--force", action="store_true", help="hitung ulang walau berkas belum berubah")
    a, extra = ap.parse_known_args(argv)          # sisanya diteruskan ke shadow.run_l0 (--params, --nasa, ...)
    loops = 0
    while True:
        r = run_once(a.logger_dir, a.weather, a.out, a.days, extra, force=a.force and loops == 0)
        print(json.dumps(r, ensure_ascii=False, default=str), flush=True)
        loops += 1
        if a.every_minutes <= 0 or (max_loops is not None and loops >= max_loops):
            return 0 if r.get("status") in ("ran", "skipped") else 1
        sleep(a.every_minutes * 60)


if __name__ == "__main__":
    raise SystemExit(main())
