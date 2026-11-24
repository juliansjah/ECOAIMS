"""Kalender kerja: libur SKB 2026 dan Jumat tidak WFO."""
import pandas as pd

from ai_forecast.features.calendar_id import HOLIDAYS_2026, friday_no_wfo
from ai_forecast.features.engineer_features import _calendar


def test_skb_2026_has_25_dates():
    assert len(set(HOLIDAYS_2026)) == 25


def test_friday_2026_is_not_workday_but_2024_friday_is():
    idx = pd.DatetimeIndex(["2026-05-08 10:00", "2026-05-07 10:00", "2024-05-10 10:00", "2026-05-14 10:00"])
    cal = _calendar(idx, set(pd.to_datetime(HOLIDAYS_2026)))
    assert cal["is_workday"].tolist() == [0, 1, 1, 0]     # Jumat 2026, Kamis, Jumat 2024, libur Kenaikan
    assert list(friday_no_wfo(idx)) == [True, False, False, False]


def test_thursday_next_day_friday_not_workday():
    cal = _calendar(pd.DatetimeIndex(["2026-11-05 20:00"]), set())
    assert cal["next_day_is_workday"].iloc[0] == 0
