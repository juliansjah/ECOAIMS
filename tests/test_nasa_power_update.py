"""Tes weather/nasa_power_update.py dengan respons NASA POWER tiruan (tanpa internet)."""

from datetime import date

import pandas as pd

from weather import nasa_power_update as npu

COLS = ["YEAR", "MO", "DY", "HR", "tipe_hari", "musim", "ALLSKY_SFC_SW_DWN", "T2M", "RH2M", "WS10M"]


def _old(tmp_path):
    rows = [[2026, 11, d, h, "weekday", "hujan", 0.0, 25.0 + h / 10, 80.0, None] for d in (4, 5) for h in range(24)]
    p = tmp_path / "nasa.csv"
    pd.DataFrame(rows, columns=COLS).to_csv(p, index=False)
    return p


def _api_text():
    lines = ["-BEGIN HEADER-", "NASA/POWER Source Native Resolution Hourly Data", "-999 = missing", "-END HEADER-",
             "YEAR,MO,DY,HR,ALLSKY_SFC_SW_DWN,T2M,RH2M,WS10M"]
    for d in (3, 4, 5, 6, 7):
        for h in range(24):
            t2m = -999 if (d == 7 and h >= 12) else 26.0          # jam terakhir belum tersedia
            rad = -999 if d >= 6 else 100.0                         # radiasi lebih terlambat
            lines.append(f"2026,11,{d},{h},{rad},{t2m},70.0,-999")
    return "\n".join(lines)


class _Resp:
    def __init__(self, text, status_code=200):
        self.text = text
        self.status_code = status_code

    def raise_for_status(self):
        pass


def test_parse_header_dan_nilai_kosong():
    df = npu.parse_power_csv(_api_text())
    assert list(df.columns)[:4] == npu.KEY and df["WS10M"].isna().all() and len(df) == 120


def test_update_menambah_baris_baru_dan_merevisi(tmp_path):
    p = _old(tmp_path)
    urls = []
    res = npu.update(p, today=date(2026, 11, 7), get=lambda u: urls.append(u) or _Resp(_api_text()))
    assert "start=20261103" in urls[0] and "time-standard=LST" in urls[0] and "latitude=-6.36" in urls[0]
    out = pd.read_csv(p)
    assert list(out.columns) == COLS
    assert res["last_temperature"] == "2026-11-07 11:00" and res["last_radiation"] == "2026-11-05 23:00"
    assert len(out) == 24 * 4 + 12                                   # 3,4,5,6 penuh + 7 sampai jam 11
    assert (out.loc[(out.DY == 5), "T2M"] == 26.0).all()             # baris lama direvisi data baru
    sat = out[(out.DY == 7)].iloc[0]
    assert sat["tipe_hari"] == "saturday" and sat["musim"] == "hujan"
    assert (tmp_path / "nasa.csv.bak").exists()
    assert out.duplicated(npu.KEY).sum() == 0


def test_parameter_ditolak_dilewati_dan_dipecah():
    full = npu.parse_power_csv(_api_text())
    seen = []

    def get(url):
        ps = url.split("parameters=")[1].split("&")[0].split(",")
        seen.append(len(ps))
        if "WSC" in ps:
            return _Resp('{"messages":["WSC tidak valid"]}', 422)
        cols = npu.KEY + [p for p in ps if p in full.columns]
        return _Resp("YEAR,MO,DY,HR," + ",".join(cols[4:]) + "\n" + full[cols].to_csv(index=False, header=False))

    df = npu.fetch(["ALLSKY_SFC_SW_DWN", "T2M", "RH2M", "WSC"], date(2026, 11, 3), date(2026, 11, 7), get=get, chunk=3)
    assert df.attrs["skipped"] == ["WSC"] and {"T2M", "RH2M", "ALLSKY_SFC_SW_DWN"} <= set(df.columns)
    assert len(df) == 120 and max(seen) <= 3
