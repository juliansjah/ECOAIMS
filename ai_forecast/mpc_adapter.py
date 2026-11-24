"""
ai_forecast/mpc_adapter.py  (v2, item 3.2)
==========================================
Menyusun PrecoolingEngineInput untuk MPC/CEM/GA dari data terukur + ramalan AI, mengikuti
keputusan pembimbing 19 Okt 2026:

    D1  Ramalan AI TIDAK menggantikan data cuaca terukur.
        weather[]       = data TERUKUR yang tersedia s.d. issue_time (t0). Jam sesudah t0 belum
                          terukur, jadi diisi PLACEHOLDER persistensi 24 jam (nilai jam yang sama
                          hari sebelumnya, juga <= t0) dan diberi label di provenance.
        ai_forecast     = blok TERPISAH berisi ramalan suhu luar (model terpilih 2.21) dan beban
                          (>= 0 kW). RH luar kosong (belum ada modelnya; 3.16 ditunda).
        Penggabungan (jam > t0 memakai ramalan) dilakukan engine di precooling/forecast_context.py.
    D2  Ramalan beban dibawa untuk perencanaan pasokan; tidak dipakai sebagai panas internal.
    D3-D5  KPI kenyamanan hanya jam operasional 07.30-16.00 Senin-Jumat (occupancy.working_hour).

Anti-bocor (diuji di tests/test_ai_forecast_mpc_adapter.py):
    - ramalan yang dipakai HANYA yang terbit tepat pada t0 (kolom t0 file prediksi == issue_time);
    - data terukur dipotong <= t0 sebelum dipakai (termasuk untuk placeholder dan RH);
    - semua timestamp keluaran ber-tz +07:00 (WIB).

Asumsi yang perlu diingat:
    - Timestamp NASA POWER (S_2006_2024.csv) dibaca sebagai WIB. Ini konvensi yang dipakai sejak
      Bulan 2; belum diverifikasi terhadap parameter unduhan NASA (LST/UTC).
    - Ramalan dibaca dari file prediksi TEST (backtest). Ini BUKAN jalur data live; ramalan "besok"
      untuk Okt 2026 belum bisa dibuat (lihat 3.21).
    - Kondisi awal ruangan bawaan 28,5 °C / RH 69 % = kondisi AC mati pada logger CHA01001
      (12-13 Okt 2026), diberi label placeholder. Untuk L0, isi dengan pembacaan logger <= t0.

Cara pakai cepat:
    from ai_forecast.mpc_adapter import AdapterConfig, build_payload, load_measured_weather
    w = load_measured_weather()
    payload, prov = build_payload(date(2024, 10, 15), AdapterConfig(), w)
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Iterator

import numpy as np
import pandas as pd

from ai_forecast.features import rh_source

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS_DIR = ROOT / "ai_forecast" / "artifacts"
NASA_CSV = ROOT / "ai_forecast" / "data" / "S_2006_2024.csv"
WIB = timezone(timedelta(hours=7))

WORK_START = time(7, 30)
WORK_END = time(16, 0)
MIN_WORK_FRACTION = 0.5            # langkah jam dihitung operasional bila >= 50 % terisi jam kerja
ZONE_OCCUPANCY = {"floor2_a": 25, "floor2_b": 0, "floor2_c": 15}   # agregat pembimbing 22 Okt
INDOOR_PLACEHOLDER = (28.5, 69.0)  # suhu °C, RH % (CHA01001, AC mati)


@dataclass
class AdapterConfig:
    zone_id: str = "floor2_a"
    optimizer_backend: str = "mpc"
    first_hour: int = 4                 # langkah pertama horizon (jam WIB)
    last_hour: int = 16                 # langkah terakhir (inklusif)
    issue_hour: int = 20                # ramalan day-ahead terbit jam 20:00 hari sebelumnya
    task: str = "dayahead"
    temp_model: str | None = None       # None = ambil dari model_selection (2.21)
    load_model: str | None = None
    holidays: tuple[date, ...] = ()
    indoor_initial: tuple[float, float] = INDOOR_PLACEHOLDER
    indoor_source: str = "placeholder_logger_CHA01001_ac_off"
    artifacts_dir: Path = field(default_factory=lambda: ARTIFACTS_DIR)


# ---------------------------------------------------------------------------
# Data terukur & ramalan
# ---------------------------------------------------------------------------
@lru_cache(maxsize=2)
def _load_nasa(path: str) -> pd.DataFrame:
    raw = pd.read_csv(path, usecols=["YEAR", "MO", "DY", "HR", "T2M", "RH2M", "ALLSKY_SFC_SW_DWN", "WS10M"])
    ts = pd.to_datetime(dict(year=raw["YEAR"], month=raw["MO"], day=raw["DY"], hour=raw["HR"]))
    df = pd.DataFrame({
        "outdoor_temp_c": raw["T2M"].astype(float).to_numpy(),
        "outdoor_rh_pct": rh_source.clean_rh(raw["RH2M"]).to_numpy(),
        "ghi_w_m2": raw["ALLSKY_SFC_SW_DWN"].astype(float).where(lambda s: s >= 0).to_numpy(),
        "wind_speed_m_s": raw["WS10M"].astype(float).where(lambda s: s >= 0).to_numpy(),
    }, index=pd.DatetimeIndex(ts, name="timestamp"))
    df = df[~df.index.duplicated(keep="first")].sort_index()
    df.loc[(df["outdoor_temp_c"] < -40) | (df["outdoor_temp_c"] > 60), "outdoor_temp_c"] = np.nan
    return df


def load_measured_weather(path: str | Path | None = None) -> pd.DataFrame:
    """Cuaca TERUKUR per jam (index naive = WIB): outdoor_temp_c, outdoor_rh_pct, ghi_w_m2, wind_speed_m_s."""
    return _load_nasa(str(path or NASA_CSV)).copy()


def selected_models(artifacts_dir: Path | None = None) -> dict[str, str]:
    """Model untuk MPC dari hasil 2.21 (model_selection.json); bila belum ada, dihitung dari metrics."""
    adir = Path(artifacts_dir or ARTIFACTS_DIR)
    p = adir / "compare" / "model_selection.json"
    if p.exists():
        return dict(json.loads(p.read_text(encoding="utf-8"))["models_for_mpc"])
    from ai_forecast.compare import select_best_model as sb
    from ai_forecast.compare.compare_forecast_models import load_metrics
    return dict(sb.select(load_metrics(adir))["models_for_mpc"])


@lru_cache(maxsize=8)
def _load_predictions(path: str, mtime: float) -> pd.DataFrame:
    df = pd.read_csv(path, usecols=["task", "variable", "t0", "target_time", "horizon", "predicted"],
                     parse_dates=["t0", "target_time"])
    return df


def load_model_forecast(model_name: str, variable: str, issue_time: pd.Timestamp, task: str = "dayahead",
                        artifacts_dir: Path | None = None) -> pd.Series:
    """Ramalan satu model yang TERBIT tepat pada issue_time (naive WIB). index = target_time.

    Ramalan beban di-clip >= 0 kW (syarat gerbang b; model pernah meramal negatif)."""
    p = Path(artifacts_dir or ARTIFACTS_DIR) / "predictions" / f"predictions_{model_name}.csv.gz"
    if not p.exists():
        raise FileNotFoundError(f"file prediksi tidak ada: {p}")
    df = _load_predictions(str(p), p.stat().st_mtime)
    sub = df[(df["task"] == task) & (df["variable"] == variable) & (df["t0"] == pd.Timestamp(issue_time))]
    s = sub.set_index("target_time")["predicted"].astype(float).sort_index()
    s = s[~s.index.duplicated(keep="first")]
    if variable == "load":
        s = s.clip(lower=0.0)
    return s


# ---------------------------------------------------------------------------
# Kalender & okupansi
# ---------------------------------------------------------------------------
def working_fraction(step_start: pd.Timestamp, step_hours: float = 1.0) -> float:
    a = step_start
    b = step_start + pd.Timedelta(hours=step_hours)
    ws = a.normalize() + pd.Timedelta(hours=WORK_START.hour, minutes=WORK_START.minute)
    we = a.normalize() + pd.Timedelta(hours=WORK_END.hour, minutes=WORK_END.minute)
    overlap = (min(b, we) - max(a, ws)).total_seconds()
    return max(0.0, overlap) / (step_hours * 3600.0)


# Hari tanpa kerja di kantor (0=Senin). Jumat tidak WFO: kebijakan penghematan energi K/L
# (konfirmasi pembimbing 24 Nov 2026; logger: semua Jumat tanpa AC dan CO2 rendah).
NON_WORKING_WEEKDAYS: tuple[int, ...] = (4, 5, 6)


def is_working_step(step_start: pd.Timestamp, holidays: Iterable[date] = (),
                    non_working_weekdays: Iterable[int] | None = None) -> bool:
    off = NON_WORKING_WEEKDAYS if non_working_weekdays is None else tuple(non_working_weekdays)
    if step_start.weekday() in off or step_start.date() in set(holidays):
        return False
    return working_fraction(step_start) >= MIN_WORK_FRACTION


# ---------------------------------------------------------------------------
# Payload
# ---------------------------------------------------------------------------
def _wib(ts: pd.Timestamp) -> datetime:
    return ts.to_pydatetime().replace(tzinfo=WIB)


def _persistence(series: pd.Series, targets: pd.DatetimeIndex, issue: pd.Timestamp) -> pd.Series:
    """Nilai jam yang sama k x 24 jam sebelumnya (k terkecil dengan waktu <= issue)."""
    out = {}
    s = series.dropna()
    for t in targets:
        k = 1
        v = np.nan
        while k <= 7:
            src = t - pd.Timedelta(hours=24 * k)
            if src <= issue and src in s.index:
                v = float(s[src])
                break
            k += 1
        out[t] = v
    return pd.Series(out)


def build_payload(day: date, cfg: AdapterConfig, measured: pd.DataFrame, use_ai: bool = True,
                  oracle_weather: bool = False):
    """PrecoolingEngineInput untuk satu hari + provenance (dict).

    use_ai=False      -> tanpa blok ai_forecast (planner memakai placeholder persistensi).
    oracle_weather    -> weather[] diisi cuaca AKTUAL hari itu (bukan skenario operasional; hanya
                         pembanding "cuaca diketahui sempurna" untuk verifikasi 3.3).
    """
    from precooling.contracts import AIForecastContext, ForecastPoint, IndoorPoint, OccupancyPoint, PrecoolingEngineInput

    d0 = pd.Timestamp(day)
    issue = d0 - pd.Timedelta(days=1) + pd.Timedelta(hours=cfg.issue_hour)
    steps = pd.date_range(d0 + pd.Timedelta(hours=cfg.first_hour), d0 + pd.Timedelta(hours=cfg.last_hour), freq="1h")

    # --- data terukur dipotong <= t0 (anti-bocor) ---
    past = measured.loc[:issue]
    if oracle_weather:
        temp = measured["outdoor_temp_c"].reindex(steps)
        rh = measured["outdoor_rh_pct"].reindex(steps)
        temp_prov = rh_prov = "observed_oracle"
        if temp.isna().any() or rh.isna().any():
            raise ValueError(f"cuaca aktual tidak lengkap untuk {day}")
    else:
        temp = _persistence(past["outdoor_temp_c"], steps, issue)
        if temp.isna().any():
            raise ValueError(f"suhu terukur untuk placeholder persistensi tidak tersedia ({day})")
        rh_df = rh_source.rh_for_timestamps(past["outdoor_rh_pct"], steps, allow_persistence=True)
        rh = rh_df[rh_source.RH_COLUMN]
        temp_prov = "persistence_24h_placeholder"
        rh_prov = ",".join(sorted(set(rh_df["rh_provenance"])))
    ghi = measured["ghi_w_m2"].reindex(steps) if oracle_weather else _persistence(past["ghi_w_m2"], steps, issue)

    weather = []
    for t in steps:
        p = {"timestamp": _wib(t), "outdoor_temp_c": float(temp[t]), "outdoor_rh_pct": float(rh[t])}
        if pd.notna(ghi.get(t)):
            p["ghi_w_m2"] = max(0.0, float(ghi[t]))
        weather.append(p)

    occ_n = ZONE_OCCUPANCY.get(cfg.zone_id, 0)
    occupancy = []
    for t in steps:
        wh = is_working_step(t, cfg.holidays)
        occupancy.append(OccupancyPoint(timestamp=_wib(t), occupancy_level=float(occ_n if wh else 0),
                                        working_hour=wh, holiday_flag=t.date() in set(cfg.holidays)))

    t_in, rh_in = cfg.indoor_initial
    indoor = [IndoorPoint(timestamp=_wib(steps[0]), zone_temp_c=float(t_in), zone_rh_pct=float(rh_in))]

    models = {}
    ai_ctx = None
    n_ai = 0
    if use_ai:
        sel = selected_models(cfg.artifacts_dir) if (cfg.temp_model is None or cfg.load_model is None) else {}
        models = {"temp": cfg.temp_model or sel.get("temp"), "load": cfg.load_model or sel.get("load")}
        ft = load_model_forecast(models["temp"], "temp", issue, cfg.task, cfg.artifacts_dir) if models["temp"] else pd.Series(dtype=float)
        try:
            fl = load_model_forecast(models["load"], "load", issue, cfg.task, cfg.artifacts_dir) if models["load"] else pd.Series(dtype=float)
        except FileNotFoundError:
            fl = pd.Series(dtype=float)
        points = []
        for t in steps:
            tv = ft.get(t)
            lv = fl.get(t)
            if (tv is None or pd.isna(tv)) and (lv is None or pd.isna(lv)):
                continue
            points.append(ForecastPoint(timestamp=_wib(t),
                                        outdoor_temp_c=None if tv is None or pd.isna(tv) else float(tv),
                                        load_kw=None if lv is None or pd.isna(lv) else max(0.0, float(lv))))
            n_ai += int(tv is not None and pd.notna(tv))
        ai_ctx = AIForecastContext(issue_time=_wib(issue), models=models, task=cfg.task, points=points,
                                   notes=["ramalan dari file prediksi TEST (backtest), bukan jalur live",
                                          "outdoor_rh_pct kosong: belum ada model RH (3.16 ditunda)",
                                          "load_kw = beban total lt2 termasuk AC; bukan panas internal (3.13)"])

    payload = PrecoolingEngineInput(
        zone_id=cfg.zone_id, optimizer_backend=cfg.optimizer_backend, scenario="optimized",
        weather=weather, indoor=indoor, occupancy=occupancy, ai_forecast=ai_ctx,
        comfort_temp_min_c=23.0, comfort_temp_max_c=26.0, comfort_rh_min_pct=40.0, comfort_rh_max_pct=60.0,
    )
    provenance = {
        "day": str(day), "zone_id": cfg.zone_id, "issue_time": _wib(issue).isoformat(),
        "steps": [_wib(t).isoformat() for t in steps],
        "weather_temp": temp_prov, "weather_rh": rh_prov,
        "measured_last_used": past.index.max().isoformat() if len(past) else None,
        "ai_models": models, "n_ai_temp_points": n_ai, "indoor_source": cfg.indoor_source,
        "working_steps": int(sum(o.working_hour for o in occupancy)),
    }
    return payload, provenance


def actual_temperature(measured: pd.DataFrame, payload) -> list[float]:
    """Suhu luar aktual pada langkah payload (untuk evaluasi; JANGAN dipakai di payload)."""
    idx = pd.DatetimeIndex([pd.Timestamp(w.timestamp).tz_convert(WIB).tz_localize(None) for w in payload.weather])
    return measured["outdoor_temp_c"].reindex(idx).tolist()


# ---------------------------------------------------------------------------
# Konfigurasi precooling terisolasi (untuk skrip verifikasi/backtest)
# ---------------------------------------------------------------------------
@contextmanager
def isolated_precooling_config(base_dir: str | Path) -> Iterator[None]:
    """Pakai konfigurasi bawaan (Permenkes 23-26 °C) di folder sementara, tanpa DB.

    Konfigurasi zona yang tersimpan di output/precooling (mis. floor2_a masih 21-25 °C) dan di DB
    tidak dibaca, sehingga hasil skrip dapat direproduksi di mesin lain."""
    import precooling.config_service as cs
    from precooling.config_store import PrecoolingConfigStore

    class _FileOnlyStore(PrecoolingConfigStore):
        def _load_db(self, key):  # noqa: D401
            return None

        def _save_db(self, key, settings):
            return None

    old = cs._CONFIG_SERVICE
    cs._CONFIG_SERVICE = cs.PrecoolingConfigService(_FileOnlyStore(str(base_dir)))
    try:
        yield
    finally:
        cs._CONFIG_SERVICE = old
