"""
Ekspor AWS BTN-2 BRIN Puspiptek (per jam, .xlsx) -> CSV berformat NASA POWER.

Dengan format yang sama, semua skrip yang menerima --weather (run_l0, kalibrasi, MPC) bisa langsung
memakai cuaca TERUKUR lokal.

Aturan
- nilai -9999 = hilang (NaN);
- cap waktu AWS adalah AKHIR jam (01:00 = rata-rata 00:00-01:00): digeser -1 jam agar sama dengan NASA
  (HR = awal jam). Dipilih dari korelasi dengan NASA: geser -1 jam r 0,849 vs tanpa geser 0,814;
- suhu di luar 10-45 °C, RH di luar 1-100 %, radiasi di luar 0-1500 W/m2 dibuang;
- tekanan hPa -> kPa (PS NASA).

    python -m weather.aws_hourly_export --xlsx "AWS_Serpong_2024-11-19_-2026-11-08-Hourly.xlsx" --out aws_serpong_hourly.csv
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

COLS = ["t", "rain_mm", "temp_c", "dewpoint_c", "rh_pct", "ghi_w_m2", "sunshine_h", "wind_m_s", "wind_dir_deg",
        "pressure_hpa", "temp_min_c", "temp_max_c"]
LIMITS = {"temp_c": (10, 45), "rh_pct": (1, 100), "ghi_w_m2": (0, 1500), "wind_m_s": (0, 60), "pressure_hpa": (900, 1100)}


def read_aws_xlsx(path, shift_hours: int = -1) -> pd.DataFrame:
    raw = pd.read_excel(path)
    df = raw.iloc[:, : len(COLS)].copy()
    df.columns = COLS
    df["t"] = pd.to_datetime(df["t"], errors="coerce")
    df = df.dropna(subset=["t"]).set_index("t").sort_index()
    df = df.apply(pd.to_numeric, errors="coerce").replace(-9999, np.nan)
    for c, (lo, hi) in LIMITS.items():
        df.loc[(df[c] < lo) | (df[c] > hi), c] = np.nan
    df = df[~df.index.duplicated(keep="first")]
    df.index = df.index + pd.Timedelta(hours=shift_hours)
    df.index.name = "timestamp"
    return df


def to_nasa_format(df: pd.DataFrame) -> pd.DataFrame:
    t = df.index
    return pd.DataFrame({
        "YEAR": t.year, "MO": t.month, "DY": t.day, "HR": t.hour,
        "T2M": df["temp_c"].to_numpy(), "RH2M": df["rh_pct"].to_numpy(),
        "ALLSKY_SFC_SW_DWN": df["ghi_w_m2"].to_numpy(), "WS10M": df["wind_m_s"].to_numpy(),
        "PRECTOTCORR": df["rain_mm"].to_numpy(), "PS": (df["pressure_hpa"] / 10.0).to_numpy(),
        "T2MDEW": df["dewpoint_c"].to_numpy(), "WD10M": df["wind_dir_deg"].to_numpy(),
    })


def quality_summary(df: pd.DataFrame) -> dict:
    full = pd.date_range(df.index.min(), df.index.max(), freq="h")
    t = df["temp_c"].reindex(full)
    na = t.isna()
    runs = na.groupby((na != na.shift()).cumsum()).agg(["first", "size"])
    gaps = runs[runs["first"]]["size"]
    return {"start": str(df.index.min()), "end": str(df.index.max()), "hours": len(full),
            "missing_temp_pct": round(100 * float(na.mean()), 2), "n_gaps": int(len(gaps)),
            "longest_gap_h": int(gaps.max()) if len(gaps) else 0}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--xlsx", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    df = read_aws_xlsx(a.xlsx)
    to_nasa_format(df).to_csv(a.out, index=False)
    q = quality_summary(df)
    Path(a.out).with_suffix(".quality.json").write_text(json.dumps(q, indent=2), encoding="utf-8")
    print(json.dumps(q, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
