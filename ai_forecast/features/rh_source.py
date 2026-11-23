"""
ai_forecast/features/rh_source.py
=================================
Item 2.5A tracker: "Sourcing data KELEMBABAN (RH) -- BUKAN dari model AI mahasiswa".

outdoor_rh_pct WAJIB terisi di WeatherPoint (precooling/contracts.py, field tanpa default,
0..100). RH BUKAN target forecast 2.4/2.5, jadi nilainya harus dari data cuaca AKTUAL atau
prakiraan RESMI, tidak boleh dari 5 model AI Bulan 2 dan tidak boleh diturunkan dari suhu.

Sebelum modul ini, satu-satunya RH yang masuk ke MPC adalah angka contoh hard-coded
(precooling/api.py::_ensure_minimum_payload 75-82%, dashboard precooling_tab 70+0.4*i).

Sumber yang didukung:
    - "nasa"     : ai_forecast/data/S_2006_2024.csv kolom RH2M (2006-2024, per jam)
    - "aws_brin" : ai_forecast/data/raw/weather_aws_brin/Humidity*.xlsx kolom
                   'Kelembapan Udara (%)' (stasiun lokal, WIB, 2025-02-05..2026-04-30)
    - seri lain  : pd.Series apa pun dari data aktual / API resmi (mis. hasil
                   weather.aws_store.get_weather_observations_range kolom humidity, atau
                   prakiraan RH resmi BMKG) -> lewat argumen `official_forecast`.

Aturan:
    1. Nilai 100 < RH <= RH_SATURATION_TOLERANCE dianggap jenuh sensor -> dipotong ke 100
       (AWS BRIN punya 4 jam bernilai 100.7-102.9%). Di luar 0..tolerance -> NaN.
    2. Celah observasi <= MAX_INTERP_GAP_H jam boleh diinterpolasi linear (antar nilai aktual).
    3. Jam masa depan (setelah observasi terakhir) HARUS diisi prakiraan resmi. Tanpa itu
       fungsi menolak (RhUnavailableError), kecuali pemanggil mengizinkan secara eksplisit
       allow_persistence=True: RH aktual pada jam yang sama 24 jam sebelumnya.
    4. TIDAK ADA nilai default (mis. 75%). Kalau RH tidak tersedia, proses berhenti.
    5. Setiap nilai membawa label asal (rh_provenance) untuk audit trail.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Literal

import numpy as np
import pandas as pd

RH_COLUMN = "outdoor_rh_pct"
RH_SATURATION_TOLERANCE = 105.0
MAX_INTERP_GAP_H = 2

Provenance = Literal["observed", "interpolated", "official_forecast", "persistence_24h"]


class RhUnavailableError(ValueError):
    """RH aktual/resmi tidak tersedia untuk sebagian timestamp yang diminta."""


def clean_rh(series: pd.Series) -> pd.Series:
    """Bersihkan RH: 100<x<=tolerance -> 100, di luar 0..tolerance -> NaN."""
    s = pd.to_numeric(series, errors="coerce").astype(float)
    s = s.where((s >= 0) & (s <= RH_SATURATION_TOLERANCE))
    return s.clip(upper=100.0).rename(RH_COLUMN)


def load_rh_nasa(csv_path: str | Path) -> pd.Series:
    raw = pd.read_csv(csv_path, usecols=["YEAR", "MO", "DY", "HR", "RH2M"])
    ts = pd.to_datetime(dict(year=raw["YEAR"], month=raw["MO"], day=raw["DY"], hour=raw["HR"]))
    s = pd.Series(raw["RH2M"].to_numpy(), index=pd.DatetimeIndex(ts, name="timestamp"))
    return clean_rh(s).sort_index()


def load_rh_aws_brin(xlsx_path: str | Path) -> pd.Series:
    raw = pd.read_excel(xlsx_path)
    ts = pd.to_datetime(raw["Waktu (WIB)"])
    s = pd.Series(raw["Kelembapan Udara (%)"].to_numpy(), index=pd.DatetimeIndex(ts, name="timestamp"))
    s = s[~s.index.duplicated(keep="first")]
    return clean_rh(s).sort_index()


def load_rh_series(source: Literal["nasa", "aws_brin"], path: str | Path | None = None,
                   root: str | Path | None = None) -> pd.Series:
    """Muat seri RH jam-an dari salah satu sumber aktual bawaan."""
    root = Path(root) if root else Path(__file__).resolve().parents[2]
    if source == "nasa":
        return load_rh_nasa(path or root / "ai_forecast" / "data" / "S_2006_2024.csv")
    if source == "aws_brin":
        if path is None:
            cands = sorted((root / "ai_forecast" / "data" / "raw" / "weather_aws_brin").glob("Humidity*.xlsx"))
            if not cands:
                raise FileNotFoundError("Humidity*.xlsx AWS BRIN tidak ditemukan")
            path = cands[0]
        return load_rh_aws_brin(path)
    raise ValueError(f"sumber RH tidak dikenal: {source!r}")


def rh_for_timestamps(
    observed: pd.Series,
    timestamps: Iterable,
    official_forecast: pd.Series | None = None,
    allow_persistence: bool = False,
) -> pd.DataFrame:
    """Ambil RH untuk tiap timestamp (jam-an) dari data aktual / prakiraan resmi.

    Kembalian: DataFrame index=timestamp, kolom outdoor_rh_pct & rh_provenance.
    Raise RhUnavailableError bila ada jam yang tidak bisa diisi menurut aturan di atas.
    """
    idx = pd.DatetimeIndex(pd.to_datetime(list(timestamps))).floor("1h")
    obs = clean_rh(observed).dropna().sort_index()
    obs = obs[~obs.index.duplicated(keep="last")]
    out = pd.DataFrame(index=idx)
    out[RH_COLUMN] = np.nan
    out["rh_provenance"] = None

    # 1) observasi langsung
    hit = obs.reindex(idx)
    m = hit.notna().to_numpy()
    out.loc[m, RH_COLUMN] = hit[m].to_numpy()
    out.loc[m, "rh_provenance"] = "observed"

    # 2) interpolasi celah pendek DI DALAM rentang observasi
    if len(obs):
        full = obs.asfreq("1h")
        interp = full.interpolate(method="time", limit=MAX_INTERP_GAP_H, limit_area="inside")
        # buang interpolasi pada celah yang total panjangnya > MAX_INTERP_GAP_H
        gap_id = full.notna().cumsum()
        gap_len = full.isna().groupby(gap_id).transform("sum")
        interp = interp.where(full.notna() | (gap_len <= MAX_INTERP_GAP_H))
        cand = interp.reindex(idx)
        m = out[RH_COLUMN].isna().to_numpy() & cand.notna().to_numpy()
        out.loc[m, RH_COLUMN] = cand[m].to_numpy()
        out.loc[m, "rh_provenance"] = "interpolated"

    # 3) prakiraan resmi
    if official_forecast is not None:
        fc = clean_rh(official_forecast).dropna()
        fc.index = pd.DatetimeIndex(fc.index).floor("1h")
        fc = fc[~fc.index.duplicated(keep="last")].reindex(idx)
        m = out[RH_COLUMN].isna().to_numpy() & fc.notna().to_numpy()
        out.loc[m, RH_COLUMN] = fc[m].to_numpy()
        out.loc[m, "rh_provenance"] = "official_forecast"

    # 4) persistensi 24 jam (hanya jika diizinkan eksplisit)
    if allow_persistence and len(obs):
        prev = obs.reindex(idx - pd.Timedelta(hours=24))
        prev.index = idx
        m = out[RH_COLUMN].isna().to_numpy() & prev.notna().to_numpy()
        out.loc[m, RH_COLUMN] = prev[m].to_numpy()
        out.loc[m, "rh_provenance"] = "persistence_24h"

    missing = out.index[out[RH_COLUMN].isna()]
    if len(missing):
        raise RhUnavailableError(
            f"RH tidak tersedia untuk {len(missing)} jam (mis. {missing[0]}). "
            "Sediakan data aktual/prakiraan resmi; RH tidak boleh diisi dari model AI atau nilai default."
        )
    out[RH_COLUMN] = out[RH_COLUMN].astype(float)
    return out


def build_weather_points(
    temp_c: pd.Series,
    rh: pd.DataFrame,
    ghi_w_m2: pd.Series | None = None,
    wind_speed_m_s: pd.Series | None = None,
    validate: bool = True,
) -> list[dict]:
    """Gabungkan suhu (aktual atau forecast AI) + RH (dari rh_for_timestamps) menjadi list
    dict berformat WeatherPoint. Validasi ke precooling.contracts.WeatherPoint bila tersedia."""
    if RH_COLUMN not in rh or "rh_provenance" not in rh:
        raise ValueError("rh harus keluaran rh_for_timestamps() (kolom outdoor_rh_pct & rh_provenance)")
    idx = pd.DatetimeIndex(rh.index)
    t = temp_c.reindex(idx)
    if t.isna().any():
        raise ValueError(f"suhu kosong pada {int(t.isna().sum())} timestamp RH")
    points = []
    for ts in idx:
        p = {"timestamp": ts.to_pydatetime(), "outdoor_temp_c": float(t[ts]),
             "outdoor_rh_pct": float(rh.at[ts, RH_COLUMN])}
        if ghi_w_m2 is not None and pd.notna(ghi_w_m2.get(ts)):
            p["ghi_w_m2"] = max(0.0, float(ghi_w_m2[ts]))
        if wind_speed_m_s is not None and pd.notna(wind_speed_m_s.get(ts)):
            p["wind_speed_m_s"] = max(0.0, float(wind_speed_m_s[ts]))
        points.append(p)
    if validate:
        try:
            from precooling.contracts import WeatherPoint
        except ImportError:  # modul precooling / dependensinya tidak ada di environment ini
            WeatherPoint = None
        if WeatherPoint is not None:
            points = [WeatherPoint(**p).model_dump() for p in points]
    return points
