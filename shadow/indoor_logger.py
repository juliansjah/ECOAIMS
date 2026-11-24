"""
shadow/indoor_logger.py -- pembaca & pemeriksa kualitas berkas logger dalam ruangan (CHA01001 dkk.).

Format berkas (diperiksa pada CHA01001.XLS asli, 24 Okt 2026):
    - TEKS, bukan Excel, walau ber-ekstensi .XLS -> JANGAN pakai pd.read_excel;
    - pemisah kolom TAB, pemisah baris CR (\\r, gaya Mac lama);
    - header: Position, Date, Time, Ch1_Value, Ch1_Unit, Ch2_Value, Ch2_unit, Ch3_Value, Ch3_unit;
    - satuan ditulis di SETIAP baris ('%RH', 'DEGREE C', 'PPM'), nilai ber-nol depan ('000049.3');
    - tanggal 'YYYY/MM/DD', jam 'HH:MM:SS', diasumsikan WIB (jam logger harus disinkronkan).
Kanal dikenali dari SATUAN, bukan dari nomor kanal, supaya logger lain dengan urutan kanal berbeda
tetap terbaca benar.

Pemeriksaan kualitas (syarat gerbang a: celah <= 2 %, tiap celah dicatat sebabnya):
    - interval nominal 10 menit; selisih > 1,5 x interval = CELAH (jumlah sampel hilang dihitung);
    - selisih tidak beraturan tetapi < 1,5 x interval = "restart/geser fase" (logger diunduh lalu
      dijalankan ulang); sampel pertama sesudahnya ditandai karena sering melonjak (sensor RH
      belum stabil);
    - rentang wajar per kanal, cap waktu ganda;
    - tabel celah punya kolom 'penyebab' kosong untuk diisi manual.
"""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pandas as pd

UNIT_TO_COLUMN = {"%RH": "rh_pct", "DEGREE C": "temp_c", "°C": "temp_c", "DEG C": "temp_c", "PPM": "co2_ppm"}
VALID_RANGE = {"temp_c": (10.0, 45.0), "rh_pct": (0.0, 100.0), "co2_ppm": (300.0, 5000.0)}
EXPECTED_INTERVAL_MIN = 10.0
GAP_FACTOR = 1.5
TOLERANCE_MIN = 1.0
MAX_GAP_PCT = 2.0
SPIKE_RH = 5.0


class LoggerFormatError(ValueError):
    """Berkas tidak sesuai format logger yang dikenal."""


def _read_text(path: str | Path) -> str:
    raw = Path(path).read_bytes()
    for enc in ("utf-8", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:  # pragma: no cover
            continue
    return text.replace("\r\n", "\n").replace("\r", "\n")


def read_logger(path: str | Path) -> pd.DataFrame:
    """DataFrame index=timestamp (naive, WIB), kolom rh_pct, temp_c, co2_ppm, position."""
    text = _read_text(path)
    df = pd.read_csv(io.StringIO(text), sep="\t", dtype=str, skip_blank_lines=True)
    df.columns = [c.strip() for c in df.columns]
    low = {c.lower(): c for c in df.columns}
    for need in ("date", "time"):
        if need not in low:
            raise LoggerFormatError(f"kolom '{need}' tidak ada; header terbaca: {list(df.columns)}")
    ts = pd.to_datetime(df[low["date"]].str.strip() + " " + df[low["time"]].str.strip(),
                        format="%Y/%m/%d %H:%M:%S", errors="coerce")
    if ts.isna().any():
        bad = df.loc[ts.isna(), [low["date"], low["time"]]].head(3).values.tolist()
        raise LoggerFormatError(f"cap waktu tidak terbaca, contoh: {bad}")

    out = pd.DataFrame(index=pd.DatetimeIndex(ts, name="timestamp"))
    n_ch = 0
    for k in range(1, 10):
        vcol, ucol = low.get(f"ch{k}_value"), low.get(f"ch{k}_unit")
        if vcol is None or ucol is None:
            continue
        units = df[ucol].str.strip().str.upper().unique().tolist()
        if len(units) != 1:
            raise LoggerFormatError(f"kanal {k} memakai lebih dari satu satuan: {units}")
        col = UNIT_TO_COLUMN.get(units[0])
        if col is None:
            raise LoggerFormatError(f"satuan kanal {k} tidak dikenal: {units[0]!r}")
        if col in out:
            raise LoggerFormatError(f"dua kanal bersatuan sama ({units[0]})")
        out[col] = pd.to_numeric(df[vcol].str.strip(), errors="coerce").to_numpy(dtype=float)
        n_ch += 1
    if n_ch == 0:
        raise LoggerFormatError("tidak ada kolom ChN_Value/ChN_Unit")
    if "position" in low:
        out["position"] = pd.to_numeric(df[low["position"]], errors="coerce").to_numpy()
    return out


def quality_report(df: pd.DataFrame, expected_interval_min: float = EXPECTED_INTERVAL_MIN,
                   max_gap_pct: float = MAX_GAP_PCT) -> dict:
    """Ringkasan kualitas + daftar celah & restart. Tidak mengubah data."""
    idx = df.index
    dup = int(idx.duplicated().sum())
    s = df[~idx.duplicated(keep="first")].sort_index()
    dt = s.index.to_series().diff().dt.total_seconds().div(60.0)
    gaps, restarts = [], []
    missing_total = 0
    for i in range(1, len(s)):
        d = float(dt.iloc[i])
        if d > GAP_FACTOR * expected_interval_min:
            miss = int(round(d / expected_interval_min)) - 1
            missing_total += miss
            gaps.append({"from": s.index[i - 1].isoformat(), "to": s.index[i].isoformat(),
                         "duration_min": round(d, 1), "missing_samples": miss, "penyebab": ""})
        elif abs(d - expected_interval_min) > TOLERANCE_MIN:
            restarts.append({"at": s.index[i].isoformat(), "interval_min": round(d, 1)})
    # sampel pertama sesudah celah/restart: sering melonjak (sensor belum stabil)
    after = [g["to"] for g in gaps] + [r["at"] for r in restarts]
    suspects = []
    if "rh_pct" in s:
        for t in after:
            ts = pd.Timestamp(t)
            pos = s.index.get_loc(ts)
            if pos + 1 < len(s):
                jump = abs(float(s["rh_pct"].iloc[pos]) - float(s["rh_pct"].iloc[pos + 1]))
                if jump > SPIKE_RH:
                    suspects.append({"at": t, "channel": "rh_pct", "value": float(s["rh_pct"].iloc[pos]),
                                     "next_value": float(s["rh_pct"].iloc[pos + 1])})
    out_of_range = {}
    for col, (lo, hi) in VALID_RANGE.items():
        if col in s:
            v = s[col]
            out_of_range[col] = int(((v < lo) | (v > hi) | v.isna()).sum())
    expected = len(s) + missing_total
    gap_pct = 100.0 * missing_total / expected if expected else 0.0
    return {
        "n_samples": int(len(s)),
        "start": s.index.min().isoformat() if len(s) else None,
        "end": s.index.max().isoformat() if len(s) else None,
        "median_interval_min": float(dt.median()) if len(dt.dropna()) else None,
        "duplicates": dup,
        "gaps": gaps,
        "missing_samples": missing_total,
        "gap_pct": round(gap_pct, 2),
        "max_gap_pct": max_gap_pct,
        "passes_gap_limit": gap_pct <= max_gap_pct,
        "restarts": restarts,
        "suspect_after_restart": suspects,
        "out_of_range": out_of_range,
        "gaps_without_cause": sum(1 for g in gaps if not g["penyebab"]),
    }


def gaps_table(report: dict) -> pd.DataFrame:
    """Tabel celah siap diisi kolom 'penyebab' (simpan ke CSV, isi, lampirkan)."""
    cols = ["from", "to", "duration_min", "missing_samples", "penyebab"]
    return pd.DataFrame(report["gaps"], columns=cols)


def operational_kpi(df: pd.DataFrame, holidays=(), start="07:30", end="16:00") -> pd.DataFrame:
    """KPI Permenkes per hari kerja: % sampel jam operasional dengan suhu 23-26 °C, RH 40-60 %,
    CO2 <= 1000 ppm. Hari Jumat (tidak WFO), Sabtu, Minggu, dan libur tidak dihitung."""
    s = df[~df.index.duplicated(keep="first")].sort_index()
    t = s.index
    from ai_forecast.mpc_adapter import NON_WORKING_WEEKDAYS
    mask = ~pd.Index(t.weekday).isin(list(NON_WORKING_WEEKDAYS)) & ~pd.Index(t.date).isin(list(holidays))
    hm = t.strftime("%H:%M")
    mask &= (hm >= start) & (hm < end)
    w = s[mask]
    if w.empty:
        return pd.DataFrame(columns=["n", "temp_ok_pct", "rh_ok_pct", "co2_ok_pct", "temp_min", "temp_max", "co2_max"])
    g = w.groupby(w.index.date)
    res = pd.DataFrame({
        "n": g.size(),
        "temp_ok_pct": g["temp_c"].apply(lambda x: 100 * x.between(23, 26).mean()) if "temp_c" in w else np.nan,
        "rh_ok_pct": g["rh_pct"].apply(lambda x: 100 * x.between(40, 60).mean()) if "rh_pct" in w else np.nan,
        "co2_ok_pct": g["co2_ppm"].apply(lambda x: 100 * (x <= 1000).mean()) if "co2_ppm" in w else np.nan,
        "temp_min": g["temp_c"].min() if "temp_c" in w else np.nan,
        "temp_max": g["temp_c"].max() if "temp_c" in w else np.nan,
        "co2_max": g["co2_ppm"].max() if "co2_ppm" in w else np.nan,
    })
    res.index.name = "date"
    return res


def hourly_mean(df: pd.DataFrame, min_samples: int = 4) -> pd.DataFrame:
    """Rata-rata per jam (label = awal jam); jam dengan < min_samples sampel dibuat NaN."""
    num = df.select_dtypes("number").drop(columns=["position"], errors="ignore")
    num = num[~num.index.duplicated(keep="first")]
    g = num.resample("1h")
    m = g.mean()
    m[g.count().min(axis=1) < min_samples] = np.nan
    return m
