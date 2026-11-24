import numpy as np
import pandas as pd

from weather.aws_hourly_export import COLS, quality_summary, read_aws_xlsx, to_nasa_format


def _xlsx(tmp_path):
    t = pd.date_range("2026-01-01 01:00", periods=6, freq="h")
    rows = []
    for i, ts in enumerate(t):
        rows.append([ts, 0, 25 + i, 23, 90, 0 if i < 3 else 300, 0, 0.5, 90, 1001.0, 24, 26])
    rows[2][2] = -9999          # suhu hilang
    rows[4][4] = 140            # RH tidak masuk akal
    df = pd.DataFrame(rows, columns=["Waktu (WIB)"] + COLS[1:])
    p = tmp_path / "aws.xlsx"
    df.to_excel(p, index=False)
    return p


def test_read_marks_missing_and_shifts_to_hour_start(tmp_path):
    df = read_aws_xlsx(_xlsx(tmp_path))
    assert df.index[0] == pd.Timestamp("2026-01-01 00:00")
    assert np.isnan(df["temp_c"].iloc[2]) and np.isnan(df["rh_pct"].iloc[4])


def test_nasa_format_loads_with_mpc_adapter(tmp_path):
    from ai_forecast.mpc_adapter import _load_nasa
    out = tmp_path / "aws.csv"
    to_nasa_format(read_aws_xlsx(_xlsx(tmp_path))).to_csv(out, index=False)
    w = _load_nasa(str(out))
    assert list(w.columns[:2]) == ["outdoor_temp_c", "outdoor_rh_pct"] and len(w) == 6
    assert w["outdoor_temp_c"].iloc[0] == 25.0


def test_quality_summary(tmp_path):
    q = quality_summary(read_aws_xlsx(_xlsx(tmp_path)))
    assert q["hours"] == 6 and q["n_gaps"] == 1 and q["longest_gap_h"] == 1
