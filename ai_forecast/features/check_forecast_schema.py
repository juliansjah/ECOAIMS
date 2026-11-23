"""
ai_forecast/features/check_forecast_schema.py
=============================================
Bukti item 2.4 & 2.5: mencetak skema (forecast_schema.py) lalu mengujinya ke data asli:
    - apakah seri target suhu & beban bisa dibangun sesuai definisi,
    - berapa banyak issue time t0 yang PUNYA target lengkap untuk tiap task,
    - berapa yang juga punya riwayat (lookback) lengkap untuk fitur lag.

Tidak ada training dan tidak ada file yang ditulis.

Cara pakai (dari root backend):
    python ai_forecast/features/check_forecast_schema.py
    python ai_forecast/features/check_forecast_schema.py --lt2 "ai_forecast/data/raw/demand_hioki/lt2_xxx.xlsx"
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ai_forecast.features.forecast_schema import (  # noqa: E402
    HORIZONS,
    TARGETS,
    TASKS,
    DAYAHEAD_OPERATIONAL_ISSUE_HOUR,
    describe_schema,
    feature_specs,
    load_load_series_hioki,
    load_temp_series_nasa,
)


def coverage(series: pd.Series, task: str, variable: str) -> dict:
    """Hitung kelayakan data untuk satu task.

    - t0_target_lengkap      : t0 yang SEMUA horizon targetnya valid (multi-output tanpa masking)
    - pasangan_valid         : pasangan (t0, h) dgn observasi t0 valid DAN target t0+h valid
                               (dipakai bila target NaN di-mask per horizon)
    - pasangan_min_per_h     : jumlah pasangan valid pada horizon paling jarang
    - t0_riwayat_lengkap     : t0 yang semua lag/rolling (sampai lookback_jam) tidak NaN
    """
    s = series.asfreq("1h")
    valid = s.notna()
    hz = HORIZONS[task]
    tgt = pd.concat([valid.shift(-h, fill_value=False) for h in hz], axis=1).astype(bool)
    lookback = max(spec.lookback_h for spec in feature_specs(task, variable)
                   if spec.source_column == TARGETS[variable].column)
    hist_ok = valid.astype(int).rolling(lookback + 1, min_periods=lookback + 1).sum().eq(lookback + 1)
    pairs = tgt.mul(valid, axis=0)
    out = {
        "t0_total": int(len(s)),
        "t0_target_lengkap": int(tgt.all(axis=1).sum()),
        "pasangan_valid": int(pairs.values.sum()),
        "pasangan_min_per_h": int(pairs.sum().min()),
        "t0_riwayat_lengkap": int(hist_ok.sum()),
        "lookback_jam": int(lookback),
    }
    if task == "dayahead":
        both = tgt.all(axis=1) & hist_ok
        out["t0_20h_target+riwayat_lengkap"] = int(both[both.index.hour == DAYAHEAD_OPERATIONAL_ISSUE_HOUR].sum())
    return out


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    ap = argparse.ArgumentParser()
    ap.add_argument("--nasa", default=str(root / "ai_forecast" / "data" / "S_2006_2024.csv"))
    ap.add_argument("--lt2", default=None, help="path xlsx HIOKI lt2 (default: cari lt2*.xlsx)")
    args = ap.parse_args()

    print(describe_schema())
    print("\n" + "=" * 78)

    temp = load_temp_series_nasa(args.nasa)[TARGETS["temp"].column]
    print(f"\n[SUHU] {args.nasa}")
    print(f"  {temp.index.min()} -> {temp.index.max()}, {len(temp):,} jam, NaN={int(temp.isna().sum())}")
    print(f"  min/mean/max = {temp.min():.2f} / {temp.mean():.2f} / {temp.max():.2f} °C")
    for task in TASKS:
        print(f"  {task:9s}: {coverage(temp, task, 'temp')}")

    lt2 = args.lt2
    if lt2 is None:
        cands = sorted((root / "ai_forecast" / "data" / "raw" / "demand_hioki").glob("lt2*.xlsx"))
        lt2 = str(cands[0]) if cands else None
    if lt2 is None:
        print("\n[BEBAN] file lt2*.xlsx tidak ditemukan, dilewati.")
        return 0

    load = load_load_series_hioki(lt2)
    s = load["load_kw"]
    print(f"\n[BEBAN] {lt2}")
    print(f"  {s.index.min()} -> {s.index.max()}, {len(s):,} jam, valid={int(s.notna().sum()):,} "
          f"({s.notna().mean():.1%})")
    print(f"  min/median/max = {s.min():.2f} / {s.median():.2f} / {s.max():.2f} kW")
    by_hour = s.notna().groupby(s.index.hour).mean().mul(100).round(0).astype(int)
    print("  % jam valid per jam-dalam-hari:")
    print("   " + " ".join(f"{h:02d}" for h in by_hour.index))
    print("   " + " ".join(f"{v:>2d}" if v < 100 else "**" for v in by_hour.values) + "   (** = 100%)")
    for task in TASKS:
        print(f"  {task:9s}: {coverage(s, task, 'load')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
