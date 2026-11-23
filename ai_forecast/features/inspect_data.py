"""
ai_forecast/features/inspect_data.py
====================================
Item 2.3 tracker: "Import & inspeksi data mentah".

Script ini MURNI untuk INSPEKSI / LAPORAN. Tidak ada training, tidak ada feature
engineering, dan tidak ada file yang diubah atau ditulis. Semua angka dicetak
apa adanya dari data; tidak ada yang diasumsikan.

Cara pakai (dari root project, folder yang berisi ai_forecast/ dan demand_forecasting/):
    python -m ai_forecast.features.inspect_data
atau:
    python ai_forecast/features/inspect_data.py
Opsional:
    python ai_forecast/features/inspect_data.py --root /path/ke/root/project

Bagian laporan:
    [A] Inspeksi ai_forecast/data/S_2006_2024.csv (data cuaca)
    [B] Pencarian dataset demand (beban listrik) di demand_forecasting/data/
    [C] Cek kemungkinan JOIN dan overlap tahun antara A dan B
    [D] Inspeksi logger daya HIOKI lt2 (xlsx, demand terukur; lt3 dengan --include-lt3)
    [E] Inspeksi data pendukung AWS BRIN (xlsx per jam)
    [F] Tumpang-tindih waktu antar semua sumber

Kebutuhan tambahan untuk [D]/[E]:  pip install openpyxl
Letak file yang dicari:
    ai_forecast/data/raw/demand_hioki/lt2*.xlsx  (dan lt3*.xlsx)
    ai_forecast/data/raw/weather_aws_brin/*.xlsx
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------------------
# Konfigurasi (hanya nama file/kolom yang diminta di tugas)
# ---------------------------------------------------------------------------
WEATHER_CSV_REL = Path("ai_forecast") / "data" / "S_2006_2024.csv"
DEMAND_DIR_NAME = "demand_forecasting"
DEMAND_DATA_SUBDIR = "data"
DEMAND_EXACT_NAME = "demand_canonical_clean.csv"

DATE_PARTS = ["YEAR", "MO", "DY", "HR"]
CATEGORICAL_COLS = ["tipe_hari", "musim"]
DESCRIBE_COLS = ["T2M", "RH2M"]

# Nama kolom yang biasanya dipakai untuk timestamp (dicek tanpa peduli huruf besar/kecil)
TIMESTAMP_CANDIDATES = ["timestamp", "datetime", "date_time", "datetime_utc", "tanggal", "date", "time", "waktu", "ts"]

LINE = "=" * 78
SUB = "-" * 78


def h1(title: str) -> None:
    print(f"\n{LINE}\n{title}\n{LINE}")


def h2(title: str) -> None:
    print(f"\n{SUB}\n{title}\n{SUB}")


# ---------------------------------------------------------------------------
# Lokasi root project
# ---------------------------------------------------------------------------
def find_root(cli_root: str | None) -> Path:
    """Root project = folder yang punya ai_forecast/. Default: 2 tingkat di atas file ini."""
    if cli_root:
        return Path(cli_root).resolve()
    here = Path(__file__).resolve()
    candidate = here.parents[2]  # .../<root>/ai_forecast/features/inspect_data.py
    if (candidate / "ai_forecast").is_dir():
        return candidate
    cwd = Path.cwd().resolve()
    for p in [cwd, *cwd.parents]:
        if (p / "ai_forecast").is_dir():
            return p
    return candidate


# ---------------------------------------------------------------------------
# Helper timestamp
# ---------------------------------------------------------------------------
def build_ts_from_parts(df: pd.DataFrame) -> pd.Series:
    """Gabungkan YEAR, MO, DY, HR menjadi datetime (coerce -> NaT kalau tidak valid)."""
    parts = df[DATE_PARTS].apply(pd.to_numeric, errors="coerce")
    return pd.to_datetime(
        {"year": parts["YEAR"], "month": parts["MO"], "day": parts["DY"], "hour": parts["HR"]},
        errors="coerce",
    )


def print_ts_summary(ts: pd.Series, label: str, freq: pd.Timedelta = pd.Timedelta(hours=1)) -> None:
    valid = ts.dropna()
    print(f"Timestamp ({label}): valid={len(valid):,} dari {len(ts):,} baris; NaT={ts.isna().sum():,}")
    if valid.empty:
        return
    print(f"  Paling awal : {valid.min()}")
    print(f"  Paling akhir: {valid.max()}")
    print(f"  Timestamp duplikat: {valid.duplicated().sum():,}")
    is_sorted = valid.is_monotonic_increasing
    print(f"  Terurut naik (sesuai urutan baris): {is_sorted}")
    unit = "jam" if freq == pd.Timedelta(hours=1) else ("menit" if freq == pd.Timedelta(minutes=1) else str(freq))
    expected = int((valid.max() - valid.min()) / freq) + 1
    print(f"  Jumlah {unit} yang 'seharusnya' ada di rentang ini (freq {freq}): {expected:,}")
    print(f"  Jumlah timestamp unik yang benar-benar ada                  : {valid.nunique():,}")
    print(f"  Selisih (celah/gap, dalam {unit})                            : {expected - valid.nunique():,}")
    if freq != pd.Timedelta(hours=1):
        print("  (timestamp logger tidak tepat di kelipatan menit penuh bila ada gap; angka ini hanya kasar)")


# ---------------------------------------------------------------------------
# [A] Inspeksi data cuaca
# ---------------------------------------------------------------------------
def inspect_weather(path: Path) -> pd.DataFrame | None:
    h1(f"[A] INSPEKSI DATA CUACA: {path}")
    if not path.is_file():
        print(f"ERROR: file tidak ditemukan: {path}")
        return None

    df = pd.read_csv(path)

    h2("A1. Ukuran data")
    print(f"Jumlah total baris   : {len(df):,}")
    print(f"Jumlah total kolom   : {df.shape[1]}")

    h2("A2. Nama kolom persis apa adanya (repr, supaya spasi/karakter tersembunyi terlihat)")
    for i, c in enumerate(df.columns):
        print(f"  {i:>2}. {c!r}")

    h2("A3. Tipe data (dtype) tiap kolom")
    print(df.dtypes.to_string())

    h2("A4. Rentang tanggal (kolom YEAR, MO, DY, HR)")
    missing_parts = [c for c in DATE_PARTS if c not in df.columns]
    if missing_parts:
        print(f"Kolom tanggal TIDAK ada: {missing_parts}")
    else:
        for c in DATE_PARTS:
            col = pd.to_numeric(df[c], errors="coerce")
            print(f"  {c:<5} min={col.min()}  max={col.max()}  (nilai unik: {col.nunique()})")
        first = df.iloc[0][DATE_PARTS].tolist()
        last = df.iloc[-1][DATE_PARTS].tolist()
        print(f"  Baris pertama file : YEAR={first[0]} MO={first[1]} DY={first[2]} HR={first[3]}")
        print(f"  Baris terakhir file: YEAR={last[0]} MO={last[1]} DY={last[2]} HR={last[3]}")
        print()
        print_ts_summary(build_ts_from_parts(df), "gabungan YEAR-MO-DY-HR")
        print("\n  Jumlah baris per tahun:")
        print(df["YEAR"].value_counts().sort_index().to_string())

    h2("A5. Missing value per kolom (NaN/kosong)")
    na = df.isna().sum()
    na_nonzero = na[na > 0]
    if na_nonzero.empty:
        print("Tidak ada missing value (NaN) di kolom manapun.")
    else:
        rep = pd.DataFrame({"jumlah_NaN": na_nonzero, "persen": (na_nonzero / len(df) * 100).round(3)})
        print(rep.to_string())
        print(f"\n(Kolom tanpa NaN: {int((na == 0).sum())} dari {len(na)})")

    h2("A6. Nilai sentinel -999 (bukan NaN, tapi biasanya berarti 'data tidak ada')")
    num = df.select_dtypes(include="number")
    sentinel = (num == -999).sum()
    sentinel_nonzero = sentinel[sentinel > 0]
    if sentinel_nonzero.empty:
        print("Tidak ada nilai -999 di kolom numerik manapun.")
    else:
        rep = pd.DataFrame({"jumlah_-999": sentinel_nonzero, "persen": (sentinel_nonzero / len(df) * 100).round(3)})
        print(rep.to_string())
        print("\nCATATAN: pandas TIDAK menganggap -999 sebagai missing. Di sini hanya dilaporkan,")
        print("tidak diubah. Keputusan penanganannya nanti di item 2.6.")

    h2("A7. Nilai unik kolom kategorikal")
    for c in CATEGORICAL_COLS:
        if c not in df.columns:
            print(f"Kolom {c!r} TIDAK ada di dataset.")
            continue
        vc = df[c].value_counts(dropna=False)
        print(f"Kolom {c!r}: {df[c].nunique(dropna=False)} nilai unik")
        print(vc.to_string())
        print()

    h2("A8. Statistik deskriptif (.describe())")
    for c in DESCRIBE_COLS:
        if c not in df.columns:
            print(f"Kolom {c!r} TIDAK ada di dataset.\n")
            continue
        print(f"Kolom {c!r}:")
        print(df[c].describe().to_string())
        print()

    return df


# ---------------------------------------------------------------------------
# [B] Cari dataset demand
# ---------------------------------------------------------------------------
def find_demand_file(root: Path) -> Path | None:
    h1("[B] PENCARIAN DATASET DEMAND (BEBAN LISTRIK)")
    demand_dir = root / DEMAND_DIR_NAME
    print(f"Root project yang dipakai: {root}")
    if not demand_dir.is_dir():
        print(f"Folder {DEMAND_DIR_NAME}/ TIDAK ditemukan di root: {demand_dir}")
        alt = [p for p in root.rglob(DEMAND_DIR_NAME) if p.is_dir()]
        if alt:
            print("Folder bernama sama ditemukan di tempat lain:")
            for p in alt:
                print(f"  - {p}")
        return None
    print(f"Folder {DEMAND_DIR_NAME}/ ditemukan: {demand_dir}")

    data_dir = demand_dir / DEMAND_DATA_SUBDIR
    if not data_dir.is_dir():
        print(f"Subfolder {DEMAND_DATA_SUBDIR}/ TIDAK ada di dalam {DEMAND_DIR_NAME}/.")
        return None

    h2(f"Isi {DEMAND_DIR_NAME}/{DEMAND_DATA_SUBDIR}/")
    entries = sorted(data_dir.iterdir())
    if not entries:
        print("(kosong)")
    for p in entries:
        kind = "DIR " if p.is_dir() else "FILE"
        size = f"{p.stat().st_size:,} bytes" if p.is_file() else ""
        print(f"  [{kind}] {p.name}  {size}")

    exact = data_dir / DEMAND_EXACT_NAME
    if exact.is_file():
        print(f"\nDitemukan file persis: {exact.name}")
        return exact

    print(f"\nFile persis {DEMAND_EXACT_NAME!r} TIDAK ada. Mencari yang 'sejenisnya' (hanya .csv di data/)...")
    csvs = [p for p in data_dir.glob("*.csv")]
    preferred = [p for p in csvs if "canonical" in p.name.lower()]
    preferred += [p for p in csvs if "demand" in p.name.lower() and p not in preferred]
    preferred += [p for p in csvs if p.name.upper().startswith("D_") and p not in preferred]
    if preferred:
        print("Kandidat yang mirip:")
        for p in preferred:
            print(f"  - {p.name}")
        print(f"Dipakai kandidat pertama: {preferred[0].name}")
        return preferred[0]

    print(f"TIDAK ada file .csv apa pun di {DEMAND_DIR_NAME}/{DEMAND_DATA_SUBDIR}/.")
    other_csv = sorted(p for p in demand_dir.rglob("*.csv") if data_dir not in p.parents)
    if other_csv:
        print(f"\nInfo saja: file .csv lain di dalam {DEMAND_DIR_NAME}/ (di luar data/), TIDAK dibaca otomatis:")
        for p in other_csv:
            print(f"  - {p.relative_to(root)}")
    print("\n=> Dataset demand (CSV) belum ada di project ini, jadi tidak ada yang bisa di-JOIN.")
    return None


# ---------------------------------------------------------------------------
# [B2/C] Inspeksi demand + cek JOIN
# ---------------------------------------------------------------------------
def detect_timestamp_col(df: pd.DataFrame) -> str | None:
    lower = {c.lower(): c for c in df.columns}
    for cand in TIMESTAMP_CANDIDATES:
        if cand in lower:
            return lower[cand]
    return None


def inspect_demand(path: Path, weather: pd.DataFrame | None) -> None:
    h1(f"[B2] INSPEKSI DATASET DEMAND: {path}")
    d = pd.read_csv(path)
    print(f"Jumlah baris: {len(d):,}    Jumlah kolom: {d.shape[1]}")

    h2("Nama kolom persis apa adanya")
    for i, c in enumerate(d.columns):
        print(f"  {i:>2}. {c!r}")

    h2("Tipe data (dtype)")
    print(d.dtypes.to_string())

    h2("Missing value per kolom")
    na = d.isna().sum()
    if (na > 0).any():
        print(na[na > 0].to_string())
    else:
        print("Tidak ada missing value (NaN).")

    h2("Kolom yang bisa dipakai untuk JOIN (sisi demand)")
    ts_col = detect_timestamp_col(d)
    has_parts = all(c in d.columns for c in DATE_PARTS)
    print(f"Kolom timestamp terdeteksi (berdasarkan nama)  : {ts_col!r}")
    print(f"Kolom YEAR/MO/DY/HR lengkap di sisi demand     : {has_parts}")

    d_ts: pd.Series | None = None
    if ts_col is not None:
        raw = d[ts_col]
        print(f"  dtype kolom {ts_col!r}: {raw.dtype};  contoh 3 nilai pertama: {raw.head(3).tolist()}")
        d_ts = pd.to_datetime(raw, errors="coerce")
        if getattr(d_ts.dt, "tz", None) is not None:
            print(f"  PERHATIAN: timestamp punya timezone ({d_ts.dt.tz}). Data cuaca tidak punya info timezone.")
            d_ts = d_ts.dt.tz_localize(None)
        print_ts_summary(d_ts, f"kolom {ts_col!r}")
    elif has_parts:
        d_ts = build_ts_from_parts(d)
        print_ts_summary(d_ts, "gabungan YEAR-MO-DY-HR")
    else:
        print("TIDAK ada kolom timestamp yang dikenali dan tidak ada YEAR-MO-DY-HR lengkap.")
        print("Cek daftar kolom di atas secara manual.")

    h1("[C] CEK KEMUNGKINAN JOIN DAN OVERLAP TAHUN (cuaca vs demand)")
    if d_ts is None or d_ts.dropna().empty:
        print("Tidak bisa cek overlap: timestamp demand tidak tersedia.")
        return
    if weather is None or not all(c in weather.columns for c in DATE_PARTS):
        print("Tidak bisa cek overlap: data cuaca tidak tersedia / tidak punya YEAR-MO-DY-HR.")
        return

    w_ts = build_ts_from_parts(weather).dropna()
    d_valid = d_ts.dropna()

    print(f"Cuaca : {w_ts.min()}  ->  {w_ts.max()}   ({len(w_ts):,} jam)")
    print(f"Demand: {d_valid.min()}  ->  {d_valid.max()}   ({len(d_valid):,} jam)")

    w_years = {int(y) for y in w_ts.dt.year.unique()}
    d_years = {int(y) for y in d_valid.dt.year.unique()}
    common_years = sorted(w_years & d_years)
    print(f"\nTahun di cuaca             : {min(w_years)}-{max(w_years)} ({len(w_years)} tahun)")
    print(f"Tahun di demand            : {min(d_years)}-{max(d_years)} ({len(d_years)} tahun)")
    print(f"Tahun yang sama (overlap)  : {common_years[0] if common_years else '-'}"
          f"{('-' + str(common_years[-1])) if common_years else ''} ({len(common_years)} tahun)")
    only_w = sorted(w_years - d_years)
    only_d = sorted(d_years - w_years)
    if only_w:
        print(f"Tahun hanya ada di cuaca   : {only_w}")
    if only_d:
        print(f"Tahun hanya ada di demand  : {only_d}")

    matched = w_ts.isin(set(d_valid))
    n_match = int(matched.sum())
    print(f"\nTimestamp cuaca yang punya pasangan persis di demand (join per jam): "
          f"{n_match:,} dari {len(w_ts):,} ({n_match / len(w_ts) * 100:.2f}%)")
    if n_match == 0 and len(common_years) > 0:
        print("PERINGATAN: tahun overlap tapi 0 timestamp cocok. Kemungkinan beda offset jam/timezone")
        print("atau beda format/tahun jam. Cek manual sebelum join.")
    elif n_match < len(w_ts):
        print("Sebagian timestamp tidak cocok (gap/beda rentang). Detail per tahun:")
        by_year = pd.DataFrame({"tahun": w_ts.dt.year, "cocok": matched.values})
        print(by_year.groupby("tahun")["cocok"].agg(["sum", "count"]).rename(
            columns={"sum": "cocok", "count": "total_cuaca"}).to_string())


# ---------------------------------------------------------------------------
# [D] Inspeksi logger daya HIOKI (xlsx)  -> data DEMAND terukur (lt2, opsional lt3)
# ---------------------------------------------------------------------------
HIOKI_DIR_REL = Path("ai_forecast") / "data" / "raw" / "demand_hioki"
AWS_DIR_REL = Path("ai_forecast") / "data" / "raw" / "weather_aws_brin"
FULL_HOUR_MIN_SAMPLES = 58  # satu jam dianggap "lengkap" bila >= 58 dari 60 sampel 1-menit
POWER_COLS_FOR_SCALE_CHECK = ["P_AVE[W]_1", "S_AVE[VA]_1"]


def _have_openpyxl() -> bool:
    try:
        import openpyxl  # noqa: F401
        return True
    except ImportError:
        print("ERROR: paket 'openpyxl' belum terpasang. Jalankan:  pip install openpyxl")
        return False


def find_hioki_files(root: Path, include_lt3: bool) -> dict[str, list[Path]]:
    tags = ["lt2"] + (["lt3"] if include_lt3 else [])
    base = root / HIOKI_DIR_REL
    data_dir = root / "ai_forecast" / "data"
    found: dict[str, list[Path]] = {}
    for tag in tags:
        cands: list[Path] = []
        if base.is_dir():
            cands = sorted(p for p in base.glob(f"{tag}*.xlsx") if not p.name.startswith("~$"))
        if not cands and data_dir.is_dir():  # fallback: cari di mana pun di bawah ai_forecast/data/
            cands = sorted(p for p in data_dir.rglob(f"{tag}*.xlsx") if not p.name.startswith("~$"))
        found[tag] = cands
    return found


def read_hioki(path: Path):
    """Baca xlsx logger HIOKI 3169. Kembalikan (meta_rows, header, start_stop_rows, df_body)."""
    import datetime as dt
    from openpyxl import load_workbook

    ws = load_workbook(path, read_only=True, data_only=True).worksheets[0]
    meta, marks, body = [], [], []
    header = None
    for row in ws.iter_rows(values_only=True):
        if header is None:
            if row and row[0] == "DATE":
                header = list(row)
            else:
                meta.append(row)
            continue
        if len(row) >= 3 and str(row[2]).strip() in ("START", "STOP"):
            marks.append(row)
        elif len(row) >= 2 and isinstance(row[1], dt.time):
            body.append(tuple(row[: len(header)]) + (None,) * (len(header) - len(row)))
    if header is None:
        raise ValueError("Baris header 'DATE' tidak ditemukan; ini bukan format logger HIOKI yang dikenal.")
    return meta, header, marks, pd.DataFrame(body, columns=header)


def hioki_timestamps(df: pd.DataFrame) -> pd.Series:
    d = pd.to_numeric(df["DATE"], errors="coerce")
    if d.notna().all():
        base = pd.to_datetime(d, unit="D", origin="1899-12-30")  # serial tanggal Excel
    else:
        base = pd.to_datetime(df["DATE"], errors="coerce")
    secs = df["TIME"].map(lambda t: t.hour * 3600 + t.minute * 60 + t.second)
    return base + pd.to_timedelta(secs, unit="s")


def _to_num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.map(lambda x: x.strip() if isinstance(x, str) else x), errors="coerce")


def inspect_hioki(path: Path, label: str) -> dict | None:
    h1(f"[D] INSPEKSI LOGGER HIOKI ({label}): {path.name}")
    print(f"Lokasi: {path}")
    if not _have_openpyxl():
        return None
    try:
        meta, header, marks, df = read_hioki(path)
    except Exception as e:  # noqa: BLE001 - laporan saja, tampilkan apa adanya
        print(f"ERROR membaca file: {type(e).__name__}: {e}")
        return None

    h2("D1. Metadata logger (baris sebelum header)")
    for r in meta:
        vals = list(r)
        while vals and vals[-1] is None:
            vals.pop()
        if vals:
            print("  ", vals)
    for r in marks:
        print("  ", [x for x in r if x is not None], "(penanda START/STOP di file)")

    h2("D2. Ukuran dan nama kolom persis")
    print(f"Jumlah baris data (tanpa START/STOP): {len(df):,}")
    print(f"Jumlah kolom: {len(header)}")
    for i, c in enumerate(header):
        print(f"  {i:>2}. {c!r}")

    ts = hioki_timestamps(df)
    h2("D3. Rentang waktu dan interval")
    print_ts_summary(ts, "DATE+TIME logger", freq=pd.Timedelta(minutes=1))
    dif = ts.diff().dropna()
    print("\n  Selisih antar baris berurutan (5 terbanyak):")
    print(dif.value_counts().head(5).to_string())

    h2("D4. Gap (celah > 2 menit) = periode TANPA data (bukan nol)")
    gap_mask = dif > pd.Timedelta(minutes=2)
    gaps = pd.DataFrame({
        "mulai_gap": ts.shift(1).loc[dif.index][gap_mask],
        "lanjut_lagi": ts.loc[dif.index][gap_mask],
        "lama": dif[gap_mask],
    })
    span_h = (ts.max() - ts.min()).total_seconds() / 3600
    lost_h = gaps["lama"].sum().total_seconds() / 3600 if len(gaps) else 0.0
    print(f"Jumlah gap: {len(gaps):,}")
    print(f"Total durasi gap: {lost_h:,.1f} jam dari rentang {span_h:,.1f} jam ({lost_h / span_h * 100:.1f}%)")
    if len(gaps):
        print("\n  10 gap terpanjang:")
        print(gaps.sort_values("lama", ascending=False).head(10).to_string(index=False))
        print("\n  Jam-dalam-hari saat gap DIMULAI (jumlah kejadian):")
        print(gaps["mulai_gap"].dt.hour.value_counts().sort_index().to_string())

    h2("D5. Kolom STATUS")
    st = df["STATUS"].value_counts(dropna=False)
    print(st.to_string())
    for val in st.index:
        if val == 0:
            continue
        m = df["STATUS"] == val
        print(f"  STATUS={val}: {int(m.sum()):,} baris, pertama {ts[m].min()}, terakhir {ts[m].max()}")
    print("(Arti kode STATUS TIDAK diasumsikan; cek manual HIOKI 3169.)")

    h2("D6. Format sel per kolom (teks vs angka) -- indikator masalah parsing Excel")
    cols = [c for c in header[4:] if c and "DATE" not in str(c) and "TIME" not in str(c)]
    rows = []
    for c in cols:
        s = df[c]
        n_str = int(s.map(lambda x: isinstance(x, str)).sum())
        n_none = int(s.isna().sum())
        rows.append({"kolom": c, "n_teks": n_str, "n_angka": len(s) - n_str - n_none, "n_kosong": n_none})
    audit = pd.DataFrame(rows)
    mixed = audit[(audit["n_teks"] > 0) & (audit["n_angka"] > 0)]
    print(f"Kolom dengan format CAMPURAN (sebagian teks, sebagian angka): {len(mixed)} dari {len(audit)}")
    if len(mixed):
        print(mixed.to_string(index=False))
    only_text = audit[(audit["n_teks"] > 0) & (audit["n_angka"] == 0)]
    only_num = audit[(audit["n_teks"] == 0) & (audit["n_angka"] > 0)]
    print(f"Kolom murni teks: {len(only_text)}; kolom murni angka: {len(only_num)}; "
          f"kolom seluruhnya kosong: {int((audit['n_kosong'] == len(df)).sum())}")

    h2("D7. Cek skala daya: |P| (atau S) dibanding 3 x Uave x Iave, dipisah per format sel")
    U, I = _to_num(df["Uave_AVE[V]"]), _to_num(df["Iave_AVE[A]_1"])
    s_calc = 3 * U * I
    for col in POWER_COLS_FOR_SCALE_CHECK:
        if col not in df.columns:
            continue
        is_str = df[col].map(lambda x: isinstance(x, str))
        val = _to_num(df[col])
        ok = (s_calc > 0) & (val != 0) & val.notna()
        ratio = (val.abs() / s_calc)[ok]
        g_str, g_num = ratio[is_str[ok]], ratio[~is_str[ok]]
        print(f"Kolom {col}:")
        print(f"  sel TEKS  : n={len(g_str):,}  median rasio={g_str.median():.4g}" if len(g_str) else "  sel TEKS  : tidak ada")
        print(f"  sel ANGKA : n={len(g_num):,}  median rasio={g_num.median():.4g}" if len(g_num) else "  sel ANGKA : tidak ada")
        if len(g_str) and len(g_num) and g_str.median() > 0:
            f = g_num.median() / g_str.median()
            print(f"  => sel ANGKA ~{f:,.0f}x lebih besar dari sel TEKS (orde 10^{round(pd.Series([f]).map(lambda v: __import__('math').log10(v)).iloc[0])}).")
            print("     Rasio fisik wajar mendekati <= 1 (faktor daya). Kemungkinan Excel salah parse notasi E+..;")
            print("     TIDAK dikoreksi di sini. Sebaiknya pakai file mentah logger asli.")
        print()

    meta_freq = None
    for r in meta:
        if r and r[0] == "FREQUENCY" and len(r) > 1:
            try:
                meta_freq = float(str(r[1]).lower().replace("hz", "").strip())
            except ValueError:
                pass
    if "F_AVE[Hz]" in df.columns and meta_freq:
        f_med = _to_num(df["F_AVE[Hz]"]).replace(0, float("nan")).median()
        print(f"Cek frekuensi: metadata FREQUENCY = {meta_freq:g} Hz; median F_AVE[Hz] mentah (tanpa nilai 0) = {f_med:,.1f}")
        print(f"  => rasio data/metadata = {f_med / meta_freq:,.1f}  (jika ~1000, kolom ini juga berskala 1000x)")
        print()

    h2("D8. Statistik mentah (belum dikoreksi skala) -- HANYA untuk melihat sebaran, jangan dipakai sebagai kW")
    for c in ["Uave_AVE[V]", "Iave_AVE[A]_1", "PF_AVE_1", "F_AVE[Hz]"]:
        if c in df.columns:
            print(f"{c}:")
            print(_to_num(df[c]).describe().round(3).to_string())
            print()
    if "P_AVE[W]_1" in df.columns:
        is_str = df["P_AVE[W]_1"].map(lambda x: isinstance(x, str))
        p = _to_num(df["P_AVE[W]_1"])
        print("P_AVE[W]_1 (sel teks):")
        print(p[is_str].describe().round(1).to_string())
        print("\nP_AVE[W]_1 (sel angka):")
        print(p[~is_str].describe().round(1).to_string())
        print(f"\nJumlah baris dengan P negatif (arah daya terbalik): {int((p < 0).sum()):,}")

    h2(f"D9. Kelengkapan per jam (jam lengkap = >= {FULL_HOUR_MIN_SAMPLES} dari 60 sampel)")
    cnt = ts.dt.floor("h").value_counts().sort_index()
    cnt = cnt.reindex(pd.date_range(cnt.index.min(), cnt.index.max(), freq="h"), fill_value=0)
    n_full = int((cnt >= FULL_HOUR_MIN_SAMPLES).sum())
    n_part = int(((cnt > 0) & (cnt < FULL_HOUR_MIN_SAMPLES)).sum())
    n_empty = int((cnt == 0).sum())
    print(f"Total jam di rentang : {len(cnt):,}")
    print(f"  jam lengkap        : {n_full:,} ({n_full / len(cnt) * 100:.1f}%)")
    print(f"  jam parsial        : {n_part:,}")
    print(f"  jam kosong         : {n_empty:,}")
    bad = cnt[cnt < FULL_HOUR_MIN_SAMPLES]
    if len(bad):
        print("\n  Jam-dalam-hari untuk jam TIDAK lengkap (jumlah):")
        print(bad.index.hour.value_counts().sort_index().to_string())
    full_days = (cnt >= FULL_HOUR_MIN_SAMPLES).groupby(cnt.index.date).sum()
    print(f"\nHari dengan 24 jam lengkap: {int((full_days == 24).sum())} dari {len(full_days)} hari tersentuh")

    return {"ts_min": ts.min(), "ts_max": ts.max(), "hour_counts": cnt}


# ---------------------------------------------------------------------------
# [E] Inspeksi data pendukung AWS BRIN (xlsx per jam)
# ---------------------------------------------------------------------------
def inspect_aws(root: Path) -> dict[str, tuple[pd.Timestamp, pd.Timestamp]]:
    h1("[E] INSPEKSI DATA PENDUKUNG: AWS BRIN (cuaca lokal)")
    base = root / AWS_DIR_REL
    files: list[Path] = []
    if base.is_dir():
        files = sorted(p for p in base.glob("*.xlsx") if not p.name.startswith("~$"))
    if not files and (root / "ai_forecast" / "data").is_dir():
        files = sorted(p for p in (root / "ai_forecast" / "data").rglob("*AWS*BRIN*.xlsx") if not p.name.startswith("~$"))
    if not files:
        print(f"Tidak ada file AWS BRIN (.xlsx) di {AWS_DIR_REL} maupun di bawah ai_forecast/data/. Bagian dilewati.")
        return {}
    if not _have_openpyxl():
        return {}
    out: dict[str, tuple[pd.Timestamp, pd.Timestamp]] = {}
    for f in files:
        h2(f.name)
        try:
            d = pd.read_excel(f)
        except Exception as e:  # noqa: BLE001
            print(f"ERROR membaca: {type(e).__name__}: {e}")
            continue
        print(f"Kolom persis: {[c for c in d.columns]}")
        tcol, vcol = d.columns[0], d.columns[1]
        ts = pd.to_datetime(d[tcol], errors="coerce")
        print(f"Jumlah baris: {len(d):,}   timestamp valid: {int(ts.notna().sum()):,}   NaT: {int(ts.isna().sum()):,}")
        v = ts.dropna()
        if v.empty:
            continue
        expected = int((v.max() - v.min()) / pd.Timedelta(hours=1)) + 1
        print(f"Rentang: {v.min()}  ->  {v.max()}")
        print(f"Duplikat timestamp: {int(v.duplicated().sum()):,}   jam yang seharusnya ada: {expected:,}   "
              f"jam unik ada: {v.nunique():,}   celah: {expected - v.nunique():,}")
        vals = pd.to_numeric(d[vcol], errors="coerce")
        print(f"Nilai kosong/non-angka di kolom {vcol!r}: {int(vals.isna().sum()):,}")
        print(vals.describe().round(3).to_string())
        out[f.name] = (v.min(), v.max())
    return out


# ---------------------------------------------------------------------------
# [F] Tumpang-tindih waktu antar sumber
# ---------------------------------------------------------------------------
def report_overlap(sources: dict[str, tuple[pd.Timestamp, pd.Timestamp]], lt2: dict | None) -> None:
    h1("[F] TUMPANG-TINDIH WAKTU ANTAR SUMBER DATA")
    if len(sources) < 2:
        print("Kurang dari 2 sumber tersedia; tidak ada yang dibandingkan.")
        return
    for name, (a, b) in sources.items():
        print(f"  {name:<34} {a}  ->  {b}")
    names = list(sources)
    print()
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            (a1, b1), (a2, b2) = sources[names[i]], sources[names[j]]
            lo, hi = max(a1, a2), min(b1, b2)
            if lo <= hi:
                days = (hi - lo).total_seconds() / 86400
                print(f"  {names[i]}  x  {names[j]}: {lo} -> {hi}  (~{days:.1f} hari)")
                if lt2 is not None and "HIOKI lt2" in (names[i], names[j]):
                    hc = lt2["hour_counts"]
                    win = hc[(hc.index >= lo.floor('h')) & (hc.index <= hi)]
                    full = int((win >= FULL_HOUR_MIN_SAMPLES).sum())
                    print(f"      jam lt2 LENGKAP di jendela ini: {full:,} dari {len(win):,} jam")
            else:
                print(f"  {names[i]}  x  {names[j]}: TIDAK ADA tumpang-tindih")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Inspeksi data mentah item 2.3 (laporan saja).")
    ap.add_argument("--root", default=None, help="Root project (yang berisi ai_forecast/ dan demand_forecasting/).")
    ap.add_argument("--include-lt3", action="store_true", help="Ikut inspeksi logger lt3 (default: hanya lt2).")
    args = ap.parse_args(argv)

    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 50)
    pd.set_option("display.max_rows", 200)

    root = find_root(args.root)
    print(f"Root project: {root}")

    weather = inspect_weather(root / WEATHER_CSV_REL)

    demand_path = find_demand_file(root)
    if demand_path is not None:
        inspect_demand(demand_path, weather)
    else:
        h1("[C] CEK KEMUNGKINAN JOIN DAN OVERLAP TAHUN")
        print("Dilewati: belum ada dataset demand CSV yang bisa dibaca (lihat [D] untuk data logger).")

    sources: dict[str, tuple[pd.Timestamp, pd.Timestamp]] = {}
    if weather is not None and all(c in weather.columns for c in DATE_PARTS):
        w_ts = build_ts_from_parts(weather).dropna()
        if not w_ts.empty:
            sources["Cuaca S_2006_2024.csv"] = (w_ts.min(), w_ts.max())

    lt2_result = None
    found = find_hioki_files(root, args.include_lt3)
    for tag, files in found.items():
        if not files:
            h1(f"[D] INSPEKSI LOGGER HIOKI ({tag})")
            print(f"File {tag}*.xlsx tidak ditemukan. Taruh di: {root / HIOKI_DIR_REL}")
            continue
        if len(files) > 1:
            print(f"\nPERHATIAN: ada {len(files)} file {tag}*.xlsx; hanya yang pertama dibaca: {files[0].name}")
        res = inspect_hioki(files[0], f"HIOKI {tag}")
        if res is not None:
            sources[f"HIOKI {tag}"] = (res["ts_min"], res["ts_max"])
            if tag == "lt2":
                lt2_result = res

    aws = inspect_aws(root)
    if aws:
        sources["AWS BRIN (gabungan)"] = (min(a for a, _ in aws.values()), max(b for _, b in aws.values()))

    report_overlap(sources, lt2_result)

    h1("SELESAI (script ini hanya melaporkan; tidak ada file yang diubah/ditulis)")
    return 0


if __name__ == "__main__":
    sys.exit(main())