"""
shadow/logger_koreksi_jam.py -- periksa dan koreksi jam logger Extech SD800 yang mundur.

Latar belakang: pada unduhan CHA01001 bagian 5, logger sempat berhenti merekam lalu jamnya kembali ke waktu lama.
Mulai Position 4846 (tercatat 23 Nov 2026 12:43:10) jam logger tertinggal 2 hari 3 jam 20 menit dari waktu
sebenarnya. Besar koreksi didapat dari jam AC mulai menyala setiap pagi (sekitar 06.00 sebelum dan sesudah koreksi),
pola Sabtu-Minggu tanpa AC, dan data terakhir yang jatuh tepat pada waktu pengunduhan (7 Des 2026 08.43).

Langkah:
  1. jalankan tanpa --from-pos untuk melihat titik jam mundur atau celah besar;
  2. tentukan besar koreksi (lihat jam AC menyala pagi hari dan waktu unduh), lalu jalankan dengan
     --from-pos dan --shift-min;
  3. pakai CSV hasilnya untuk analisis (misalnya shadow.uji_setpoint26).

Contoh (bagian 5):
    python -m shadow.logger_koreksi_jam --xls "D:\\BRIN ECOAIMS\\dataset\\CHA01001_bagian_5_26.XLS" \\
        --from-pos 4846 --shift-min 3080 --out "D:\\BRIN ECOAIMS\\dataset\\CHA01001_bagian_5_jam_dikoreksi.csv"
(3080 menit = 2 hari 3 jam 20 menit.) Supaya tidak terulang, setel ulang jam logger setiap kali data diunduh.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Optional

import pandas as pd

from shadow.indoor_logger import read_logger


def ke_tabel(path) -> pd.DataFrame:
    df = read_logger(path).reset_index()
    df = df.rename(columns={"timestamp": "ts", "temp_c": "t", "rh_pct": "rh", "co2_ppm": "co2"})
    if "position" not in df:
        df["position"] = range(1, len(df) + 1)
    return df


def cari_lompatan(df: pd.DataFrame, interval_min: float = 10.0, celah_min: float = 60.0) -> list[dict]:
    """Titik jam mundur (selisih < 0) atau celah besar menurut urutan Position."""
    d = df.sort_values("position").reset_index(drop=True)
    dt = d["ts"].diff().dt.total_seconds() / 60.0
    hasil = []
    for i in d.index[1:]:
        if dt[i] < 0 or dt[i] > celah_min:
            hasil.append({"position": int(d.loc[i, "position"]), "sebelum": d.loc[i - 1, "ts"].isoformat(),
                          "sesudah": d.loc[i, "ts"].isoformat(), "selisih_menit": round(float(dt[i]), 1),
                          "jenis": "jam mundur" if dt[i] < 0 else "celah"})
    return hasil


def koreksi(df: pd.DataFrame, from_pos: Optional[int] = None, shift_min: float = 0.0) -> pd.DataFrame:
    d = df.copy()
    if from_pos is not None and shift_min:
        m = d["position"] >= from_pos
        d.loc[m, "ts"] = d.loc[m, "ts"] + pd.Timedelta(minutes=shift_min)
    d = d.sort_values("ts").reset_index(drop=True)
    if "co2" in d:
        d = d[d["co2"].isna() | (d["co2"] > 0)]
    return d


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--xls", required=True, help="berkas unduhan logger (.XLS teks tab)")
    ap.add_argument("--from-pos", type=int, help="Position pertama yang jamnya salah")
    ap.add_argument("--shift-min", type=float, default=0.0, help="menit yang ditambahkan (positif = maju)")
    ap.add_argument("--out", help="CSV keluaran (kolom ts,t,rh,co2)")
    a = ap.parse_args(argv)
    df = ke_tabel(a.xls)
    print(f"{len(df)} baris, {df['ts'].min()} sampai {df['ts'].max()} (sebelum koreksi)")
    lo = cari_lompatan(df)
    print("Titik jam mundur atau celah > 60 menit:" if lo else "Tidak ada jam mundur atau celah > 60 menit.")
    for x in lo:
        print(f"  Position {x['position']}: {x['sebelum']} -> {x['sesudah']} ({x['jenis']}, {x['selisih_menit']} menit)")
    if a.out:
        d = koreksi(df, a.from_pos, a.shift_min)
        cols = [c for c in ("ts", "t", "rh", "co2") if c in d]
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        d[cols].to_csv(a.out, index=False)
        print(f"Tersimpan {a.out}: {len(d)} baris, {d['ts'].min()} sampai {d['ts'].max()}, "
              f"urut waktu {d['ts'].is_monotonic_increasing}")


if __name__ == "__main__":
    main()
