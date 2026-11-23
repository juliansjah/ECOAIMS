"""
ai_forecast/features/forecast_schema.py
=======================================
Item 2.4 & 2.5 tracker (REVISI v7/v8, skema HYBRID AI + MPC):
"Definisikan skema fitur & TARGET FORECAST" untuk
    - 2.4  NOWCAST  : beberapa jam ke depan HARI INI
    - 2.5  DAY-AHEAD: H+24 (jam-jaman sampai besok)

AI di sini HANYA meramal KONDISI MENTAH:
    - suhu luar  (outdoor_temp_c, °C)
    - beban listrik (load_kw, kW)
AI TIDAK memprediksi should_precool / target_setpoint_c (itu tugas MPC/CEM/GA di
precooling/optimizer.py). Kelembaban (RH) BUKAN target (lihat item 2.5A).

File ini adalah SATU-SATUNYA sumber kebenaran skema. Item berikutnya WAJIB membaca
konstanta dari sini, jangan menulis ulang daftar fitur/target di tiap model:
    - 2.6  engineer_features(df)      -> pakai FEATURES / feature_columns()
    - 2.7  build_forecast_targets(df) -> pakai TARGETS / target_columns()
    - 2.9-2.19 kelima model           -> pakai feature_columns() & target_columns()

Konvensi waktu
--------------
- Resolusi 1 jam, timestamp naive dalam WIB (UTC+7). Nilai pada jam t = rata-rata
  periode [t, t+1jam). Data NASA (S_2006_2024.csv) berbasis jam lokal: puncak radiasi
  di HR=11-12, jadi dianggap setara WIB.
- t0 = "issue time" = jam terakhir yang datanya SUDAH lengkap saat ramalan dibuat.
- Target horizon h = nilai variabel pada jam t0 + h (h >= 1).
- ATURAN ANTI-LEAKAGE: setiap fitur hanya boleh memakai data observasi pada jam <= t0.
  Satu-satunya pengecualian adalah informasi yang memang SUDAH diketahui di t0 untuk
  masa depan (kalender: jam, hari, libur yang sudah diumumkan; prakiraan cuaca resmi
  yang diterbitkan <= t0). Nilai aktual masa depan TIDAK BOLEH dipakai sebagai
  pengganti prakiraan cuaca.

Cara cek cepat (mencetak skema + memvalidasi ke data asli):
    python ai_forecast/features/check_forecast_schema.py
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Literal

import numpy as np
import pandas as pd

SCHEMA_VERSION = "2.4-2.5/v1"

Task = Literal["nowcast", "dayahead"]
Variable = Literal["temp", "load"]

TASKS: tuple[Task, ...] = ("nowcast", "dayahead")
VARIABLES: tuple[Variable, ...] = ("temp", "load")

# ---------------------------------------------------------------------------
# Horizon
# ---------------------------------------------------------------------------
FREQ = "1h"
TIMEZONE_NOTE = "WIB (Asia/Jakarta, UTC+7), timestamp naive"

# 2.4 NOWCAST: 6 jam ke depan. Dipilih 6 karena (a) mencakup jendela precooling
# 04:00-08:00 + jam masuk kantor bila ramalan dibuat dini hari, (b) mendekati
# mpc_horizon_steps default PrecoolingEngineInput (8 langkah).
NOWCAST_HORIZONS: tuple[int, ...] = tuple(range(1, 7))

# 2.5 DAY-AHEAD: 24 jam ke depan secara bergulir (y+1 .. y+24, sesuai item 2.7).
# Ramalan yang dibuat t0 = 20:00 hari D otomatis mencakup jendela precooling dan jam
# kerja hari D+1, sehingga MPC bisa merencanakan precooling besok dari malam ini.
DAYAHEAD_HORIZONS: tuple[int, ...] = tuple(range(1, 25))

# Jam ramalan day-ahead "resmi" yang disuapkan ke MPC (Bulan 3). Saat evaluasi,
# metrik dihitung di SEMUA t0 (bergulir) dan dilaporkan juga khusus t0 = jam ini.
DAYAHEAD_OPERATIONAL_ISSUE_HOUR = 20

HORIZONS: dict[Task, tuple[int, ...]] = {
    "nowcast": NOWCAST_HORIZONS,
    "dayahead": DAYAHEAD_HORIZONS,
}

# Jam mulai kerja / okupansi (sama dengan precooling/scripts/train_precooling_ai.py)
OCCUPANCY_HOUR = 8


# ---------------------------------------------------------------------------
# TARGET
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class TargetSpec:
    variable: Variable
    column: str                 # nama kolom seri jam-an kanonik
    unit: str
    source: str                 # file sumber default
    source_column: str          # kolom mentah di file sumber
    aggregation: str            # cara mengubah data mentah menjadi nilai jam-an
    valid_range: tuple[float, float]
    alternative_sources: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


TARGETS: dict[Variable, TargetSpec] = {
    "temp": TargetSpec(
        variable="temp",
        column="outdoor_temp_c",
        unit="°C",
        source="ai_forecast/data/S_2006_2024.csv",
        source_column="T2M",
        aggregation="sudah per jam (YEAR, MO, DY, HR); dipakai apa adanya",
        valid_range=(10.0, 45.0),
        alternative_sources=(
            "ai_forecast/data/raw/weather_aws_brin/Temperatur AWS BRIN (...) - Hourly.xlsx "
            "kolom 'Suhu Udara (°C)' (stasiun lokal, 2025-02-05 s.d. 2026-04-30)",
        ),
        notes=(
            "Sumber default NASA karena historinya panjang (2006-2024, tanpa gap).",
            "Pilihan NASA vs AWS BRIN masih MENUNGGU keputusan pembimbing (item 2.3); "
            "ganti lewat argumen source di load_temp_series_*.",
            "Rata-rata T2M NASA (24.8 °C) lebih rendah ~2.3 °C dari AWS BRIN (27.2 °C) "
            "di periode berbeda; jangan dicampur tanpa koreksi bias.",
        ),
    ),
    "load": TargetSpec(
        variable="load",
        column="load_kw",
        unit="kW",
        source="ai_forecast/data/raw/demand_hioki/lt2_*.xlsx (HIOKI 3169, Lantai 2)",
        source_column="WP+_INTVL[Wh]_1",
        aggregation=(
            "energi aktif per interval 1 menit (Wh) -> kW = rata-rata(Wh_per_menit) * 60 / 1000 "
            "per jam; jam dianggap valid jika >= LOAD_MIN_SAMPLES_PER_HOUR sampel"
        ),
        valid_range=(0.0, 60.0),
        notes=(
            "JANGAN pakai P_AVE[W]_1: sebagian selnya ter-parse Excel 1000x terlalu besar "
            "('+13.847E+03' terbaca 13847000). WP+_INTVL[Wh]_1 seluruhnya tersimpan "
            "sebagai teks E-notation sehingga aman; cek: 230.8 Wh/menit x 60 = 13.85 kW "
            "= P_AVE teks.",
            "Jam yang tidak valid TETAP NaN (target tidak boleh diimputasi).",
            "lt3 tidak dipakai: banyak P negatif (arah CT terbalik?) dan bukan lantai target.",
        ),
    ),
}

# Ambang kelengkapan jam beban: 45 dari 60 sampel 1-menit (75%). Rata-rata diambil
# dari sampel yang ada, jadi jam parsial tetap terukur dalam kW yang benar.
LOAD_MIN_SAMPLES_PER_HOUR = 45


# Kebijakan nilai hilang (hasil check_forecast_schema.py pada lt2: jam 04-05 TIDAK PERNAH
# terukur dan jam 06-15 hanya ~50% hari, sehingga TIDAK ADA t0 dengan 24 target beban lengkap).
#   - target NaN  : di-MASK per horizon (baris dibuang hanya utk horizon itu saat training &
#                   evaluasi). Jangan buang t0 hanya karena salah satu horizon NaN.
#   - fitur NaN   : dibiarkan NaN untuk XGBoost/LightGBM; untuk MLP/LSTM/Prophet diimputasi
#                   di 2.6 (mis. profil rata-rata jam-dalam-minggu dari fold TRAIN saja)
#                   ditambah indikator load_kw_missing_24h.
TARGET_NAN_POLICY = "mask_per_horizon"
FEATURE_NAN_POLICY = "keep_for_trees_impute_train_profile_for_nn"


def target_col(variable: Variable, h: int) -> str:
    """Nama kolom target, mis. target_col('temp', 3) -> 'y_outdoor_temp_c_h03'."""
    return f"y_{TARGETS[variable].column}_h{h:02d}"


def target_columns(task: Task, variable: Variable | None = None) -> list[str]:
    """Daftar kolom target untuk satu task (dan opsional satu variabel)."""
    variables = VARIABLES if variable is None else (variable,)
    return [target_col(v, h) for v in variables for h in HORIZONS[task]]


# ---------------------------------------------------------------------------
# FITUR
# ---------------------------------------------------------------------------
Anchor = Literal["t0", "known_future", "exog_forecast"]


@dataclass(frozen=True)
class FeatureSpec:
    name: str
    group: str
    variables: tuple[Variable, ...]   # dipakai untuk meramal variabel apa
    tasks: tuple[Task, ...]
    anchor: Anchor                    # t0 = observasi <= t0; known_future = kalender; exog_forecast = prakiraan
    lookback_h: int                   # jam paling lama ke belakang yang dibutuhkan (0 = hanya t0)
    description: str
    source_column: str | None = None
    enabled: bool = True              # False = belum bisa dipakai (data belum ada)
    requires: str | None = None       # alasan kalau enabled=False


BOTH_TASKS: tuple[Task, ...] = ("nowcast", "dayahead")
BOTH_VARS: tuple[Variable, ...] = ("temp", "load")


def _cal(name: str, desc: str, tasks=BOTH_TASKS, variables=BOTH_VARS, anchor: Anchor = "t0") -> FeatureSpec:
    return FeatureSpec(name, "calendar", tuple(variables), tuple(tasks), anchor, 0, desc)


def _lags(var: Variable, lags: Iterable[int], tasks: tuple[Task, ...]) -> list[FeatureSpec]:
    col = TARGETS[var].column
    out = []
    for k in lags:
        out.append(FeatureSpec(
            name=f"{col}_lag{k}", group="lag", variables=(var,), tasks=tasks, anchor="t0",
            lookback_h=k, description=f"{col} pada jam t0-{k}" if k else f"{col} pada jam t0 (observasi terakhir)",
            source_column=col,
        ))
    return out


def _rolling(var: Variable, windows: Iterable[int], stats: Iterable[str], tasks: tuple[Task, ...]) -> list[FeatureSpec]:
    col = TARGETS[var].column
    return [
        FeatureSpec(
            name=f"{col}_roll{w}_{s}", group="rolling", variables=(var,), tasks=tasks, anchor="t0",
            lookback_h=w - 1, description=f"{s} {col} dalam {w} jam yang BERAKHIR di t0 (termasuk t0)",
            source_column=col,
        )
        for w in windows for s in stats
    ]


def _build_features() -> list[FeatureSpec]:
    nc: tuple[Task, ...] = ("nowcast",)
    da: tuple[Task, ...] = ("dayahead",)
    f: list[FeatureSpec] = []

    # --- Kalender pada t0 (kedua task, kedua variabel) ---
    f += [
        _cal("hour_sin", "sin(2*pi*jam(t0)/24)"),
        _cal("hour_cos", "cos(2*pi*jam(t0)/24)"),
        _cal("dow_sin", "sin(2*pi*hari_minggu(t0)/7), Senin=0"),
        _cal("dow_cos", "cos(2*pi*hari_minggu(t0)/7)"),
        _cal("doy_sin", "sin(2*pi*hari_ke(t0)/365.25), pola tahunan"),
        _cal("doy_cos", "cos(2*pi*hari_ke(t0)/365.25)"),
        _cal("is_workday", "1 jika t0 jatuh di hari kerja (Senin-Jumat, bukan libur nasional)"),
        _cal("is_holiday", "1 jika t0 libur nasional (NASA: tipe_hari=='holiday'; 2026: daftar libur resmi)"),
        _cal("is_rainy_season", "1 jika musim hujan (Okt-Mar, sama dgn kolom musim di S_2006_2024.csv)"),
    ]
    # --- Kalender masa depan yang SUDAH diketahui di t0 ---
    f += [
        _cal("hours_to_occupancy", f"jam menuju jam {OCCUPANCY_HOUR:02d}:00 berikutnya dari t0 (0-23)",
             tasks=nc, variables=("load",), anchor="known_future"),
        _cal("next_day_is_workday", "1 jika hari D+1 (besok dari t0) hari kerja",
             tasks=da, variables=("load",), anchor="known_future"),
        _cal("next_day_is_holiday", "1 jika hari D+1 libur nasional",
             tasks=da, variables=("load",), anchor="known_future"),
    ]

    # --- Riwayat variabel itu sendiri (autoregresif) ---
    for v in VARIABLES:
        col = TARGETS[v].column
        # Nowcast: dinamika jangka pendek
        f += _lags(v, (0, 1, 2, 3, 6), nc)
        f += _lags(v, (23,), nc)          # jam yang sama kemarin untuk h=1
        f += [
            FeatureSpec(f"{col}_delta1", "trend", (v,), nc, "t0", 1, f"{col}(t0) - {col}(t0-1)", col),
            FeatureSpec(f"{col}_delta3", "trend", (v,), nc, "t0", 3, f"{col}(t0) - {col}(t0-3)", col),
        ]
        f += _rolling(v, (3, 6), ("mean",), nc)
        # Day-ahead: profil 24 jam terakhir (lag0..lag23 = 'jam yang sama kemarin' untuk
        # setiap h di 1..24) + pola mingguan
        f += _lags(v, range(0, 24), da)
        f += _lags(v, (167,), da)         # jam yang sama minggu lalu untuk h=1
        # Kedua task: agregat harian/mingguan yang BERAKHIR di t0 (bukan agregat hari kalender!)
        f += _rolling(v, (24,), ("mean", "min", "max"), BOTH_TASKS)
        f += _rolling(v, (168,), ("mean",), da)

    # --- Eksogen cuaca TERAMATI (<= t0) untuk meramal suhu (kolom NASA) ---
    for name, src, desc in (
        ("rh_pct", "RH2M", "kelembaban relatif t0 (fitur INPUT saja, bukan target - item 2.5A)"),
        ("dewpoint_c", "T2MDEW", "titik embun t0"),
        ("ghi_w_m2", "ALLSKY_SFC_SW_DWN", "radiasi global horizontal t0"),
        ("clearsky_ghi_w_m2", "CLRSKY_SFC_SW_DWN", "radiasi langit cerah t0"),
        ("wind_speed_m_s", "WS10M", "kecepatan angin 10 m t0"),
        ("pressure_kpa", "PS", "tekanan permukaan t0"),
        ("precip_mm_h", "PRECTOTCORR", "curah hujan t0"),
    ):
        f.append(FeatureSpec(name, "weather_obs", ("temp",), BOTH_TASKS, "t0", 0, desc, src))
    f.append(FeatureSpec("ghi_w_m2_roll3_mean", "weather_obs", ("temp",), BOTH_TASKS, "t0", 2,
                         "rata-rata radiasi 3 jam berakhir di t0", "ALLSKY_SFC_SW_DWN"))

    # --- Eksogen untuk beban: suhu luar teramati di lokasi gedung ---
    f.append(FeatureSpec(
        "outdoor_temp_c_obs", "weather_obs", ("load",), BOTH_TASKS, "t0", 0,
        "suhu luar teramati pada t0 di jam yang sama dengan data beban",
        "outdoor_temp_c", enabled=False,
        requires="Belum ada data cuaca yang tumpang-tindih dgn HIOKI lt2 (AWS BRIN hanya 9 hari, "
                 "NASA berhenti 2024). Aktifkan setelah strategi overlap diputuskan pembimbing.",
    ))

    # --- Prakiraan cuaca resmi untuk jam target (item 2.5 'historis + prakiraan cuaca') ---
    f.append(FeatureSpec(
        "nwp_temp_c_fcst_hHH", "weather_forecast", BOTH_VARS, da, "exog_forecast", 0,
        "prakiraan suhu resmi (BMKG/Open-Meteo) untuk jam t0+h, diterbitkan <= t0 "
        "(satu kolom per h: nwp_temp_c_fcst_h01..h24)",
        enabled=False,
        requires="Butuh ARSIP prakiraan historis (bukan data aktual). Tanpa arsip, kolom ini "
                 "tidak boleh diisi nilai aktual masa depan (itu leakage/oracle).",
    ))

    # --- Indikator kualitas data beban (karena ada gap malam ~12 jam di lt2) ---
    f.append(FeatureSpec(
        "load_kw_missing_24h", "data_quality", ("load",), BOTH_TASKS, "t0", 23,
        "jumlah jam NaN pada load_kw dalam 24 jam berakhir di t0", "load_kw",
    ))
    return f


FEATURES: list[FeatureSpec] = _build_features()


def feature_columns(task: Task, variable: Variable, include_disabled: bool = False) -> list[str]:
    """Kolom fitur (urutan tetap) untuk satu task & satu variabel target."""
    return [
        s.name for s in FEATURES
        if task in s.tasks and variable in s.variables and (s.enabled or include_disabled)
    ]


def feature_specs(task: Task, variable: Variable, include_disabled: bool = False) -> list[FeatureSpec]:
    return [
        s for s in FEATURES
        if task in s.tasks and variable in s.variables and (s.enabled or include_disabled)
    ]


# Kolom NASA yang SENGAJA tidak dipakai (hasil inspeksi 2.3)
EXCLUDED_SOURCE_COLUMNS: dict[str, str] = {
    "ALLSKY_KT": "49% bernilai sentinel -999",
    "ALLSKY_SRF_ALB": "49% bernilai sentinel -999",
    "WSC": "31.6% NaN",
    "T2MWET, QV2M": "redundan dgn T2M + T2MDEW + RH2M",
    "WS50M, WD10M, WD50M": "redundan / arah angin tidak relevan utk skema awal",
    "ALLSKY_SFC_SW_DNI, ALLSKY_SFC_SW_DIFF": "redundan dgn ALLSKY_SFC_SW_DWN",
    "SZA": "deterministik dari jam & tanggal (sudah diwakili hour_*, doy_*)",
}


# ---------------------------------------------------------------------------
# Loader seri target jam-an (dipakai ulang oleh 2.6 / 2.7)
# ---------------------------------------------------------------------------
def load_temp_series_nasa(csv_path: str | Path) -> pd.DataFrame:
    """S_2006_2024.csv -> DataFrame index=timestamp jam-an, kolom outdoor_temp_c + kolom
    cuaca/kalender mentah yang dirujuk FEATURES (tidak membuat fitur turunan)."""
    raw = pd.read_csv(csv_path)
    ts = pd.to_datetime(dict(year=raw["YEAR"], month=raw["MO"], day=raw["DY"], hour=raw["HR"]))
    keep = sorted({s.source_column for s in FEATURES
                   if s.group == "weather_obs" and s.source_column in raw.columns})
    out = raw[keep + ["tipe_hari", "musim"]].copy()
    out.insert(0, TARGETS["temp"].column, raw[TARGETS["temp"].source_column].astype(float))
    out.index = pd.DatetimeIndex(ts, name="timestamp")
    return out.sort_index()


def _parse_hioki_number(v) -> float:
    """Sel HIOKI bisa berupa teks E-notation ('+00.2308E+03') atau angka."""
    if v is None:
        return np.nan
    if isinstance(v, str):
        v = v.strip()
        return float(v) if v else np.nan
    return float(v)


def load_load_series_hioki(xlsx_path: str | Path,
                           min_samples: int = LOAD_MIN_SAMPLES_PER_HOUR) -> pd.DataFrame:
    """Logger HIOKI 3169 (1 menit) -> seri load_kw jam-an sesuai TARGETS['load'].

    Kembalian: index=timestamp jam-an kontinu (jam kosong ikut muncul sbg NaN),
    kolom load_kw dan n_samples.
    """
    from openpyxl import load_workbook  # dependency opsional, hanya untuk xlsx

    spec = TARGETS["load"]
    wb = load_workbook(xlsx_path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    header = None
    rows = []
    for row in ws.iter_rows(values_only=True):
        if header is None:
            if row and row[0] == "DATE":
                header = list(row)
                i_date, i_time = header.index("DATE"), header.index("TIME")
                i_wh = header.index(spec.source_column)
            continue
        if not row or row[i_date] is None or row[i_time] is None or len(row) <= i_wh:
            continue
        if isinstance(row[2], str) and row[2].strip() in ("START", "STOP"):
            continue
        rows.append((row[i_date], row[i_time], row[i_wh]))
    wb.close()
    if header is None:
        raise ValueError(f"Header 'DATE' tidak ditemukan di {xlsx_path}")

    df = pd.DataFrame(rows, columns=["DATE", "TIME", "wh"])
    # DATE = serial Excel (hari sejak 1899-12-30), TIME = datetime.time
    date = pd.to_datetime(pd.to_numeric(df["DATE"], errors="coerce"), unit="D", origin="1899-12-30")
    tdelta = pd.to_timedelta(df["TIME"].astype(str), errors="coerce")
    df["timestamp"] = date + tdelta
    df["wh"] = df["wh"].map(_parse_hioki_number)
    df = df.dropna(subset=["timestamp"])
    # Sampel pertama setelah START berisi 0 kumulatif; tetap dihitung sbg sampel valid.
    df["kw"] = df["wh"] * 60.0 / 1000.0

    g = df.set_index("timestamp")["kw"].resample(FREQ)
    hourly = pd.DataFrame({"load_kw": g.mean(), "n_samples": g.count()})
    hourly.loc[hourly["n_samples"] < min_samples, "load_kw"] = np.nan
    lo, hi = spec.valid_range
    hourly.loc[(hourly["load_kw"] < lo) | (hourly["load_kw"] > hi), "load_kw"] = np.nan
    hourly.index.name = "timestamp"
    return hourly


def describe_schema() -> str:
    """Ringkasan skema dalam teks (untuk laporan / log)."""
    lines = [f"ECOAIMS ai_forecast schema {SCHEMA_VERSION}  ({TIMEZONE_NOTE}, freq={FREQ})", ""]
    for v, t in TARGETS.items():
        lines.append(f"TARGET {v}: {t.column} [{t.unit}] <- {t.source} :: {t.source_column}")
        lines.append(f"    agregasi: {t.aggregation}")
    lines.append("")
    for task in TASKS:
        hz = HORIZONS[task]
        lines.append(f"TASK {task}: h = {hz[0]}..{hz[-1]} jam  ({len(hz)} horizon)")
        for v in VARIABLES:
            cols = feature_columns(task, v)
            off = [s.name for s in feature_specs(task, v, include_disabled=True) if not s.enabled]
            lines.append(f"  {v}: {len(cols)} fitur aktif, {len(hz)} target "
                         f"({target_col(v, hz[0])} .. {target_col(v, hz[-1])})")
            if off:
                lines.append(f"      belum aktif: {', '.join(off)}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(describe_schema())
