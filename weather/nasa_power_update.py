"""
weather/nasa_power_update.py -- perbarui berkas cuaca NASA POWER (format S_2025_2026_ekstensi.csv) sampai data terbaru.

Dipakai untuk L0 "tertunda": cuaca luar dari NASA POWER, kondisi dalam ruang dari logger Extech SD800.
NASA POWER punya jeda sekitar 2-3 hari untuk meteorologi dan 5-7 hari untuk radiasi matahari
(power.larc.nasa.gov/docs/faqs/data). Radiasi yang belum tersedia dibiarkan kosong; MPC tetap jalan.

Langkah:
  1. baca berkas lama, cari jam terakhir yang suhunya (T2M) terisi;
  2. unduh data jam-an NASA POWER (waktu lokal LST, sama dengan berkas lama) dari hari itu sampai hari ini;
  3. ganti baris yang tumpang-tindih (data NRT bisa direvisi), tambahkan baris baru;
  4. isi kolom tipe_hari (weekday/friday/saturday/sunday) dan musim (hujan Okt-Mar, kemarau Apr-Sep);
  5. simpan cadangan <berkas>.bak lalu tulis ulang berkas.

    python -m weather.nasa_power_update --csv "D:\\BRIN ECOAIMS\\dataset\\S_2025_2026_ekstensi.csv"
"""
from __future__ import annotations

import argparse
import io
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

LAT, LON = -6.36, 106.67          # Puspiptek Serpong (sama dengan precooling/heat_gains.py)
API = "https://power.larc.nasa.gov/api/temporal/hourly/point"
KEY = ["YEAR", "MO", "DY", "HR"]
RAINY = (10, 11, 12, 1, 2, 3)
DAYTYPE = {4: "friday", 5: "saturday", 6: "sunday"}


def api_url(params: list[str], start: date, end: date) -> str:
    return (f"{API}?parameters={','.join(params)}&community=RE&longitude={LON}&latitude={LAT}"
            f"&start={start:%Y%m%d}&end={end:%Y%m%d}&format=CSV&time-standard=LST")


def parse_power_csv(text: str) -> pd.DataFrame:
    """CSV NASA POWER: blok header -BEGIN HEADER- ... -END HEADER-, lalu tabel; -999 = kosong."""
    lines = text.splitlines()
    if lines and lines[0].startswith("-BEGIN HEADER-"):
        end = next(i for i, ln in enumerate(lines) if ln.startswith("-END HEADER-"))
        lines = lines[end + 1:]
    df = pd.read_csv(io.StringIO("\n".join(lines)))
    return df.replace([-999, -999.0], np.nan)


def add_labels(df: pd.DataFrame) -> pd.DataFrame:
    ts = pd.to_datetime(dict(year=df["YEAR"], month=df["MO"], day=df["DY"]))
    df = df.copy()
    df["tipe_hari"] = [DAYTYPE.get(d, "weekday") for d in ts.dt.dayofweek]
    df["musim"] = np.where(df["MO"].isin(RAINY), "hujan", "kemarau")
    return df


def last_complete(old: pd.DataFrame) -> pd.Timestamp:
    ok = old[old["T2M"].notna()]
    return pd.Timestamp(year=int(ok["YEAR"].iloc[-1]), month=int(ok["MO"].iloc[-1]), day=int(ok["DY"].iloc[-1]))


def merge(old: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """Baris baru menggantikan baris lama pada jam yang sama; kolom mengikuti berkas lama."""
    new = add_labels(new)
    for c in old.columns:
        if c not in new.columns:
            new[c] = np.nan
    new = new.loc[new["T2M"].notna(), old.columns]                  # jam yang belum ada datanya dibuang
    out = pd.concat([old, new], ignore_index=True).drop_duplicates(KEY, keep="last")
    return out.sort_values(KEY).reset_index(drop=True)


def _get_text(url: str, get) -> tuple[int, str]:
    r = get(url)
    return getattr(r, "status_code", 200), r.text


def fetch(params: list[str], start: date, end: date, get=None, chunk: int = 10) -> pd.DataFrame:
    """Unduh per kelompok <= 10 parameter (batas API jam-an 15). Parameter yang ditolak API (422) dilewati."""
    if get is None:
        import requests
        get = lambda url: requests.get(url, timeout=180)            # noqa: E731
    frames, skipped = [], []

    def one(ps: list[str]) -> None:
        code, text = _get_text(api_url(ps, start, end), get)
        if code == 200:
            frames.append(parse_power_csv(text).set_index(KEY))
        elif code == 422 and len(ps) > 1:
            for p in ps:                                          # cari parameter yang ditolak
                one([p])
        elif code == 422:
            skipped.append(ps[0])
        else:
            raise RuntimeError(f"NASA POWER menjawab {code}: {text[:300]}")

    for i in range(0, len(params), chunk):
        one(params[i:i + chunk])
    if not frames:
        raise RuntimeError(f"semua parameter ditolak NASA POWER: {skipped}")
    out = pd.concat(frames, axis=1).reset_index()
    out = out.loc[:, ~out.columns.duplicated()]
    out.attrs["skipped"] = skipped
    return out


def update(csv_path: Path, today: date | None = None, get=None) -> dict:
    csv_path = Path(csv_path)
    old = pd.read_csv(csv_path)
    params = [c for c in old.columns if c not in KEY + ["tipe_hari", "musim"]]
    start = last_complete(old).date() - timedelta(days=2)           # ulang 2 hari terakhir (revisi NRT)
    end = today or date.today()
    new = fetch(params, start, end, get=get)
    out = merge(old, new)
    shutil.copy2(csv_path, csv_path.with_suffix(csv_path.suffix + ".bak"))
    out.to_csv(csv_path, index=False)
    last = out[out["T2M"].notna()].iloc[-1]
    rad = out[out["ALLSKY_SFC_SW_DWN"].notna()].iloc[-1] if "ALLSKY_SFC_SW_DWN" in out else None
    return {"rows_before": len(old), "rows_after": len(out), "downloaded": len(new),
            "skipped_params": ", ".join(new.attrs.get("skipped", [])) or "-",
            "last_temperature": f"{int(last.YEAR)}-{int(last.MO):02d}-{int(last.DY):02d} {int(last.HR):02d}:00",
            "last_radiation": None if rad is None else
            f"{int(rad.YEAR)}-{int(rad.MO):02d}-{int(rad.DY):02d} {int(rad.HR):02d}:00"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", required=True, help="berkas cuaca NASA yang diperbarui (format S_2025_2026_ekstensi.csv)")
    a = ap.parse_args(argv)
    res = update(Path(a.csv))
    for k, v in res.items():
        print(f"{k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
