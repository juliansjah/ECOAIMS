"""
shadow/ac_event_log.py -- catatan kejadian remote AC (oleh OB/pegawai) -> deret setpoint_aktual.

Pembimbing 22 Okt 2026: pencatatan setpoint oleh OB "boleh dan memang diperlukan"; satu baris per
kejadian (tanggal, jam, zona, aksi, setpoint, mode, nama pencatat) + foto layar remote.
(Catatan: apakah pencatatan ini benar-benar perlu masih ditanyakan ke pembimbing.)

Format formulir (sheet 'Catatan_AC', atau CSV dengan kolom yang sama; nama kolom tidak peka huruf):
    tanggal (YYYY-MM-DD) | jam (HH:MM) | zona (floor2_a/b/c) | aksi (nyala/mati/ubah_setpoint)
    | setpoint_c | mode (cool/dry/fan/auto) | pencatat | foto (opsional) | catatan (opsional)
Sheet kedua 'Okupansi_Harian': tanggal | zona | jumlah_orang  (AGREGAT, tanpa nama individu).

Aturan anti-bocor: setpoint_aktual pada waktu t HANYA ditentukan kejadian dengan waktu <= t.
Sebelum kejadian pertama status 'unknown' (bukan diasumsikan mati/nyala).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ZONES = ("floor2_a", "floor2_b", "floor2_c")
ACTIONS = ("nyala", "mati", "ubah_setpoint")
MODES = ("cool", "dry", "fan", "auto")
SETPOINT_RANGE = (16.0, 30.0)   # rentang remote AC umum; di luar ini dianggap salah tulis
EVENT_COLUMNS = ["tanggal", "jam", "zona", "aksi", "setpoint_c", "mode", "pencatat", "foto", "catatan"]
OCC_COLUMNS = ["tanggal", "zona", "jumlah_orang"]


class EventLogError(ValueError):
    """Formulir tidak valid; pesan menyebut baris yang bermasalah."""


def _norm_cols(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    return df


def _read_sheet(path: str | Path, sheet: str) -> pd.DataFrame:
    p = Path(path)
    if p.suffix.lower() == ".csv":
        return pd.read_csv(p, dtype=str)
    try:
        return pd.read_excel(p, sheet_name=sheet, dtype=str)
    except ValueError:
        return pd.read_excel(p, sheet_name=0, dtype=str)


def read_events(path: str | Path) -> pd.DataFrame:
    """Baca & validasi formulir; kembalikan DataFrame terurut berkolom timestamp."""
    df = _norm_cols(_read_sheet(path, "Catatan_AC")).dropna(how="all")
    missing = [c for c in ("tanggal", "jam", "zona", "aksi") if c not in df.columns]
    if missing:
        raise EventLogError(f"kolom wajib tidak ada: {missing}")
    for c in EVENT_COLUMNS:
        if c not in df.columns:
            df[c] = None
    return validate_events(df)


def validate_events(df: pd.DataFrame) -> pd.DataFrame:
    df = _norm_cols(df)
    errors = []
    tanggal = df["tanggal"].astype(str).str.strip().str[:10]
    jam = df["jam"].astype(str).str.strip().str[:5]
    ts = pd.to_datetime(tanggal + " " + jam, format="%Y-%m-%d %H:%M", errors="coerce")
    sp = pd.to_numeric(df["setpoint_c"], errors="coerce")
    aksi = df["aksi"].astype(str).str.strip().str.lower()
    zona = df["zona"].astype(str).str.strip().str.lower()
    mode = df["mode"].fillna("").astype(str).str.strip().str.lower()
    for i in range(len(df)):
        row = i + 2  # nomor baris di lembar kerja (baris 1 = header)
        if pd.isna(ts.iloc[i]):
            errors.append(f"baris {row}: tanggal/jam tidak terbaca")
        if zona.iloc[i] not in ZONES:
            errors.append(f"baris {row}: zona '{zona.iloc[i]}' bukan {ZONES}")
        if aksi.iloc[i] not in ACTIONS:
            errors.append(f"baris {row}: aksi '{aksi.iloc[i]}' bukan {ACTIONS}")
        if aksi.iloc[i] in ("nyala", "ubah_setpoint"):
            if pd.isna(sp.iloc[i]):
                errors.append(f"baris {row}: setpoint wajib untuk aksi '{aksi.iloc[i]}'")
            elif not SETPOINT_RANGE[0] <= sp.iloc[i] <= SETPOINT_RANGE[1]:
                errors.append(f"baris {row}: setpoint {sp.iloc[i]} di luar {SETPOINT_RANGE}")
        if mode.iloc[i] and mode.iloc[i] not in MODES:
            errors.append(f"baris {row}: mode '{mode.iloc[i]}' bukan {MODES}")
    if errors:
        raise EventLogError("; ".join(errors))
    out = pd.DataFrame({"timestamp": ts, "zona": zona, "aksi": aksi, "setpoint_c": sp.astype(float),
                        "mode": mode.replace("", None), "pencatat": df["pencatat"], "foto": df["foto"],
                        "catatan": df["catatan"]})
    return out.sort_values("timestamp", kind="stable").reset_index(drop=True)


def ac_state_at(events: pd.DataFrame, zone: str, times) -> pd.DataFrame:
    """Status AC & setpoint_aktual pada tiap waktu, HANYA dari kejadian <= waktu itu.

    Kolom: ac_status (on/off/unknown), setpoint_aktual (NaN bila off/unknown), last_event_time."""
    idx = pd.DatetimeIndex(pd.to_datetime(list(times)))
    ev = events[events["zona"] == zone].sort_values("timestamp", kind="stable")
    status, sp_out, last_t = [], [], []
    ev_t = ev["timestamp"].to_numpy()
    for t in idx:
        k = np.searchsorted(ev_t, np.datetime64(t), side="right")   # kejadian dengan waktu <= t
        if k == 0:
            status.append("unknown"); sp_out.append(np.nan); last_t.append(pd.NaT)
            continue
        # telusuri mundur: setpoint terakhir yang diketahui sejak AC dinyalakan
        cur_status, cur_sp = "unknown", np.nan
        for j in range(k):
            a = ev["aksi"].iloc[j]
            if a == "mati":
                cur_status, cur_sp = "off", np.nan
            elif a == "nyala":
                cur_status, cur_sp = "on", float(ev["setpoint_c"].iloc[j])
            elif a == "ubah_setpoint":
                cur_sp = float(ev["setpoint_c"].iloc[j])
                cur_status = "on"  # mengubah setpoint lewat remote berarti AC menyala
        status.append(cur_status)
        sp_out.append(cur_sp if cur_status == "on" else np.nan)
        last_t.append(ev["timestamp"].iloc[k - 1])
    return pd.DataFrame({"ac_status": status, "setpoint_aktual": sp_out, "last_event_time": last_t}, index=idx)


def read_occupancy(path: str | Path) -> pd.DataFrame:
    """Okupansi harian agregat per zona (tanpa identitas)."""
    df = _norm_cols(_read_sheet(path, "Okupansi_Harian")).dropna(how="all")
    miss = [c for c in OCC_COLUMNS if c not in df.columns]
    if miss:
        raise EventLogError(f"kolom okupansi tidak ada: {miss}")
    extra = [c for c in df.columns if c in ("nama", "name", "nip")]
    if extra:
        raise EventLogError(f"okupansi harus agregat; kolom identitas tidak boleh ada: {extra}")
    out = pd.DataFrame({"tanggal": pd.to_datetime(df["tanggal"].str[:10]).dt.date,
                        "zona": df["zona"].str.strip().str.lower(),
                        "jumlah_orang": pd.to_numeric(df["jumlah_orang"], errors="coerce")})
    if (out["jumlah_orang"] < 0).any() or out["jumlah_orang"].isna().any():
        raise EventLogError("jumlah_orang harus angka >= 0")
    return out


def write_template(path: str | Path) -> Path:
    """Buat formulir kosong (xlsx) dengan dropdown zona/aksi/mode dan validasi setpoint."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = Workbook()
    ws = wb.active
    ws.title = "Catatan_AC"
    ws.append(EVENT_COLUMNS)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDEBF7")
    widths = [12, 8, 11, 15, 11, 8, 16, 18, 30]
    for i, w in enumerate(widths):
        ws.column_dimensions[chr(65 + i)].width = w
    dv_z = DataValidation(type="list", formula1='"' + ",".join(ZONES) + '"', allow_blank=False)
    dv_a = DataValidation(type="list", formula1='"' + ",".join(ACTIONS) + '"', allow_blank=False)
    dv_m = DataValidation(type="list", formula1='"' + ",".join(MODES) + '"', allow_blank=True)
    dv_s = DataValidation(type="decimal", operator="between", formula1=str(SETPOINT_RANGE[0]),
                          formula2=str(SETPOINT_RANGE[1]), allow_blank=True)
    for dv, col in ((dv_z, "C"), (dv_a, "D"), (dv_s, "E"), (dv_m, "F")):
        ws.add_data_validation(dv)
        dv.add(f"{col}2:{col}1000")
    ws2 = wb.create_sheet("Okupansi_Harian")
    ws2.append(OCC_COLUMNS)
    for c in ws2[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="E2EFDA")
    dv_z2 = DataValidation(type="list", formula1='"' + ",".join(ZONES) + '"', allow_blank=False)
    ws2.add_data_validation(dv_z2)
    dv_z2.add("B2:B1000")
    ws3 = wb.create_sheet("Petunjuk")
    for line in [
        "Satu baris = satu kejadian remote AC. Tanggal YYYY-MM-DD, jam HH:MM (WIB).",
        "aksi: nyala (isi setpoint), ubah_setpoint (isi setpoint baru), mati (setpoint boleh kosong).",
        "Foto layar remote: tulis nama berkas foto di kolom 'foto'.",
        "Okupansi_Harian: jumlah orang per zona per hari (angka saja, TANPA nama).",
    ]:
        ws3.append([line])
    ws3.column_dimensions["A"].width = 100
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    wb.save(p)
    return p
