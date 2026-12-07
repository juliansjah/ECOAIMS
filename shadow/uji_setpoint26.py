"""
shadow/uji_setpoint26.py -- bandingkan uji setpoint 26 °C dengan periode setpoint OB, sekaligus suhu luar NASA POWER.

Pertanyaan yang dijawab: apakah ruang KRKE tetap nyaman saat AC disetel 26 °C, dan apakah hasilnya
bukan sekadar karena cuaca luar lebih sejuk pada minggu uji.

Aturan pemilihan data (sama dengan laporan Subbab 4.9):
  * jam kerja 07.00 sampai 16.00 pada hari Senin sampai Jumat;
  * AC dianggap menyala bila RH ruang < 60 % (RH naik di atas 60 % saat AC mati);
  * hari dipakai bila AC menyala paling sedikit 6 jam dan data logger paling sedikit 45 baris (interval 10 menit).

Masukan:
  --logger  CSV logger yang jamnya sudah dikoreksi (kolom ts,t,rh,co2), misalnya
            dataset\\CHA01001_bagian_5_jam_dikoreksi.csv
  --weather CSV NASA POWER format S_2025_2026_ekstensi.csv (kolom YEAR,MO,DY,HR,T2M, waktu lokal LST).
            Perbarui dulu dengan:  python -m weather.nasa_power_update --csv <berkas>

Keluaran di --out (bawaan results\\uji26):
  per_hari.csv     ringkasan per hari (suhu ruang, suhu luar, RH, CO2, jam AC, dipakai atau tidak)
  ringkasan.json   ringkasan per periode dan selisih setelah memperhitungkan suhu luar

Contoh:
    python -m shadow.uji_setpoint26 --logger "D:\\BRIN ECOAIMS\\dataset\\CHA01001_bagian_5_jam_dikoreksi.csv" \\
        --weather "D:\\BRIN ECOAIMS\\dataset\\S_2025_2026_ekstensi.csv"
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

BASELINE = ("2026-11-10", "2026-11-19")   # setpoint OB 20 sampai 24 °C
UJI = ("2026-11-30", "2026-12-06")        # setpoint 26 °C sepanjang hari
JAM_MULAI, JAM_SELESAI = 7, 16            # 07.00 <= jam < 16.00
RH_AC_ON = 60.0
MIN_AC_JAM = 6.0
MIN_BARIS = 45
NYAMAN = (23.0, 26.0)


def baca_logger(path) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["ts"] = pd.to_datetime(df["ts"])
    for c in ("t", "rh", "co2"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["ts", "t", "rh"]).sort_values("ts").reset_index(drop=True)
    if "co2" in df:
        df = df[(df["co2"].isna()) | (df["co2"] > 0)]
    return df


def baca_cuaca(path) -> pd.DataFrame:
    w = pd.read_csv(path)
    w = w[["YEAR", "MO", "DY", "HR", "T2M"] + (["ALLSKY_SFC_SW_DWN"] if "ALLSKY_SFC_SW_DWN" in w else [])].copy()
    w["T2M"] = pd.to_numeric(w["T2M"], errors="coerce")
    w.loc[w["T2M"] < -50, "T2M"] = np.nan                     # -999 = kosong pada NASA POWER
    if "ALLSKY_SFC_SW_DWN" in w:
        w["ALLSKY_SFC_SW_DWN"] = pd.to_numeric(w["ALLSKY_SFC_SW_DWN"], errors="coerce")
        w.loc[w["ALLSKY_SFC_SW_DWN"] < 0, "ALLSKY_SFC_SW_DWN"] = np.nan
    w["jam"] = pd.to_datetime(dict(year=w.YEAR, month=w.MO, day=w.DY, hour=w.HR))
    return w.drop(columns=["YEAR", "MO", "DY", "HR"]).drop_duplicates("jam", keep="last")


def per_jam(logger: pd.DataFrame, cuaca: Optional[pd.DataFrame]) -> pd.DataFrame:
    x = logger.copy()
    x["jam"] = x["ts"].dt.floor("h")
    x = x[(x["jam"].dt.dayofweek < 5) & (x["jam"].dt.hour >= JAM_MULAI) & (x["jam"].dt.hour < JAM_SELESAI)]
    x["ac_on"] = x["rh"] < RH_AC_ON
    x["nyaman"] = x["t"].between(*NYAMAN)
    x["lebih"] = (x["t"] - NYAMAN[1]).clip(lower=0) / 6.0     # K·jam untuk satu baris 10 menit
    h = x.groupby("jam").agg(t=("t", "mean"), tmax=("t", "max"), rh=("rh", "mean"), co2=("co2", "mean"),
                             n=("t", "size"), ac_on=("ac_on", "sum"), nyaman=("nyaman", "sum"),
                             lebih=("lebih", "sum")).reset_index()
    if cuaca is not None:
        h = h.merge(cuaca, on="jam", how="left")
    else:
        h["T2M"] = np.nan
    return h


def per_hari(h: pd.DataFrame) -> pd.DataFrame:
    h = h.copy()
    h["tanggal"] = h["jam"].dt.normalize()
    agg = dict(t_ruang=("t", "mean"), t_ruang_maks=("tmax", "max"), rh=("rh", "mean"), co2=("co2", "mean"),
               baris=("n", "sum"), ac_baris=("ac_on", "sum"), nyaman_baris=("nyaman", "sum"),
               lebih_kjam=("lebih", "sum"), t_luar=("T2M", "mean"), t_luar_maks=("T2M", "max"),
               jam_cuaca=("T2M", "count"))
    if "ALLSKY_SFC_SW_DWN" in h:
        agg["radiasi"] = ("ALLSKY_SFC_SW_DWN", "mean")
    d = h.groupby("tanggal").agg(**agg)
    d["jam_ac"] = d["ac_baris"] / 6.0
    d["nyaman_pct"] = 100.0 * d["nyaman_baris"] / d["baris"]
    d["dipakai"] = (d["jam_ac"] >= MIN_AC_JAM) & (d["baris"] >= MIN_BARIS)
    return d.drop(columns=["ac_baris", "nyaman_baris"])


def _f(v, nd=2):
    return None if v is None or (isinstance(v, float) and not np.isfinite(v)) else round(float(v), nd)


def ringkas(d: pd.DataFrame, a: str, b: str) -> dict:
    x = d.loc[a:b]
    x = x[x["dipakai"]]
    out = {"hari": [t.strftime("%Y-%m-%d") for t in x.index], "n_hari": int(len(x)),
           "t_ruang_c": _f(x["t_ruang"].mean()), "t_ruang_maks_c": _f(x["t_ruang_maks"].max(), 1),
           "nyaman_pct": _f(x["nyaman_pct"].mean(), 1), "lebih_kjam_per_hari": _f(x["lebih_kjam"].mean()),
           "rh_pct": _f(x["rh"].mean(), 1), "co2_ppm": _f(x["co2"].mean(), 0),
           "t_luar_c": _f(x["t_luar"].mean()), "t_luar_maks_c": _f(x["t_luar_maks"].max(), 1),
           "hari_tanpa_cuaca_lengkap": [t.strftime("%Y-%m-%d") for t in x.index[x["jam_cuaca"] < (JAM_SELESAI - JAM_MULAI)]]}
    ada = x[x["jam_cuaca"] > 0]                                # selisih hanya pada hari yang punya suhu luar
    out["n_hari_dengan_cuaca"] = int(len(ada))
    out["t_ruang_hari_dengan_cuaca_c"] = _f(ada["t_ruang"].mean()) if len(ada) else None
    out["selisih_ruang_luar_c"] = _f((ada["t_ruang"] - ada["t_luar"]).mean()) if len(ada) else None
    if "radiasi" in x:
        out["radiasi_w_m2"] = _f(x["radiasi"].mean(), 0)
    return out


def koreksi_suhu_luar(h: pd.DataFrame, d: pd.DataFrame, base: tuple, uji: tuple) -> dict:
    """Regresi suhu ruang terhadap suhu luar per jam pada periode OB, lalu dipakai untuk menebak suhu ruang
    minggu uji bila setpoint tetap seperti OB. Selisih aktual dikurangi tebakan = pengaruh setpoint 26 °C."""
    hh = h.copy()
    hh["tanggal"] = hh["jam"].dt.normalize()
    pakai = set(d.index[d["dipakai"]])
    hh = hh[hh["tanggal"].isin(pakai)].dropna(subset=["T2M"])
    B = hh[(hh["tanggal"] >= base[0]) & (hh["tanggal"] <= base[1])]
    U = hh[(hh["tanggal"] >= uji[0]) & (hh["tanggal"] <= uji[1])]
    if len(B) < 10 or len(U) < 5:
        return {"tersedia": False, "catatan": "Suhu luar belum lengkap. Perbarui NASA POWER dulu.",
                "jam_baseline": int(len(B)), "jam_uji": int(len(U))}
    b, a = np.polyfit(B["T2M"], B["t"], 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = float(np.corrcoef(B["T2M"], B["t"])[0, 1])
    r = round(r, 2) if np.isfinite(r) else None
    tebak = a + b * U["T2M"]
    return {"tersedia": True, "jam_baseline": int(len(B)), "jam_uji": int(len(U)),
            "kemiringan_c_per_c": round(float(b), 3), "r": r,
            "t_ruang_uji_aktual_c": round(float(U["t"].mean()), 2),
            "t_ruang_uji_bila_setpoint_ob_c": round(float(tebak.mean()), 2),
            "pengaruh_setpoint26_c": round(float((U["t"] - tebak).mean()), 2),
            "catatan": "Regresi sederhana satu variabel. Bila r kecil, suhu luar hanya sedikit menjelaskan suhu ruang."}


def jalankan(logger_csv, weather_csv=None, out="results/uji26", base=BASELINE, uji=UJI) -> dict:
    lg = baca_logger(logger_csv)
    cu = baca_cuaca(weather_csv) if weather_csv else None
    h = per_jam(lg, cu)
    d = per_hari(h)
    res = {"baseline_setpoint_ob": ringkas(d, *base), "uji_setpoint26": ringkas(d, *uji),
           "koreksi_suhu_luar": koreksi_suhu_luar(h, d, base, uji),
           "aturan": {"jam": f"{JAM_MULAI:02d}.00-{JAM_SELESAI:02d}.00 Senin-Jumat", "ac_on": f"RH < {RH_AC_ON:g} %",
                      "hari_dipakai": f"AC >= {MIN_AC_JAM:g} jam dan >= {MIN_BARIS} baris", "nyaman": "23-26 °C"},
           "periode": {"baseline": list(base), "uji": list(uji)},
           "data_logger": [lg["ts"].min().isoformat(), lg["ts"].max().isoformat()]}
    if cu is not None:
        ada = cu.dropna(subset=["T2M"])
        res["data_cuaca_sampai"] = ada["jam"].max().isoformat() if len(ada) else None
    o = Path(out); o.mkdir(parents=True, exist_ok=True)
    d.round(3).to_csv(o / "per_hari.csv", index_label="tanggal")
    (o / "ringkasan.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    return res


def _cetak(res: dict) -> None:
    B, U, K = res["baseline_setpoint_ob"], res["uji_setpoint26"], res["koreksi_suhu_luar"]
    baris = [("Jumlah hari", "n_hari"), ("Suhu ruang rata-rata (°C)", "t_ruang_c"), ("Suhu ruang tertinggi (°C)", "t_ruang_maks_c"),
             ("Waktu nyaman 23-26 °C (%)", "nyaman_pct"), ("Kelebihan > 26 °C (K·jam/hari)", "lebih_kjam_per_hari"),
             ("RH rata-rata (%)", "rh_pct"), ("CO2 rata-rata (ppm)", "co2_ppm"),
             ("Hari dengan suhu luar", "n_hari_dengan_cuaca"), ("Suhu ruang pada hari itu (°C)", "t_ruang_hari_dengan_cuaca_c"),
             ("Suhu luar rata-rata NASA (°C)", "t_luar_c"), ("Suhu luar tertinggi NASA (°C)", "t_luar_maks_c"),
             ("Selisih ruang - luar (°C)", "selisih_ruang_luar_c"), ("Radiasi matahari (W/m²)", "radiasi_w_m2")]
    print(f"{'Ukuran':34s} {'Setpoint OB':>12s} {'Setpoint 26':>12s}")
    for lab, k in baris:
        print(f"{lab:34s} {str(B.get(k)):>12s} {str(U.get(k)):>12s}")
    print("Hari tanpa cuaca lengkap:", B["hari_tanpa_cuaca_lengkap"] + U["hari_tanpa_cuaca_lengkap"] or "-")
    print("Data cuaca sampai:", res.get("data_cuaca_sampai"))
    print("Koreksi suhu luar:", json.dumps(K, ensure_ascii=False))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--logger", required=True, help="CSV logger yang jamnya sudah dikoreksi (ts,t,rh,co2)")
    ap.add_argument("--weather", help="CSV NASA POWER (YEAR,MO,DY,HR,T2M); tanpa ini suhu luar dikosongkan")
    ap.add_argument("--out", default="results/uji26")
    ap.add_argument("--baseline", nargs=2, default=list(BASELINE), metavar=("MULAI", "SELESAI"))
    ap.add_argument("--uji", nargs=2, default=list(UJI), metavar=("MULAI", "SELESAI"))
    a = ap.parse_args(argv)
    res = jalankan(a.logger, a.weather, a.out, tuple(a.baseline), tuple(a.uji))
    _cetak(res)
    print(f"\nHasil: {Path(a.out) / 'ringkasan.json'} dan per_hari.csv")


if __name__ == "__main__":
    main()
