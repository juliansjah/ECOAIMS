"""
Kalender kerja Indonesia untuk fitur beban dan jadwal L0.

- Libur nasional + cuti bersama 2026: SKB 3 Menteri No. 1497/2025, 2/2025, 5/2025 (Kemensetneg, 19 Sep 2025).
- Jumat tidak WFO: kebijakan penghematan energi K/L (konfirmasi pembimbing 24 Nov 2026). Data HIOKI lt2
  menunjukkan beban Jumat ±3 kW (Senin-Kamis ±13 kW) sejak data pertama (Mei 2026), jadi dianggap berlaku
  sejak FRIDAY_NO_WFO_FROM. Tanggal mulai resmi belum diketahui; ubah di sini bila sudah pasti.
"""
from __future__ import annotations

import pandas as pd

HOLIDAYS_2026 = [
    # libur nasional
    "2026-01-01", "2026-01-16", "2026-02-17", "2026-03-19", "2026-03-21", "2026-03-22", "2026-04-03",
    "2026-04-05", "2026-05-01", "2026-05-14", "2026-05-27", "2026-05-31", "2026-06-01", "2026-06-16",
    "2026-08-17", "2026-08-25", "2026-12-25",
    # cuti bersama
    "2026-02-16", "2026-03-18", "2026-03-20", "2026-03-23", "2026-03-24", "2026-05-15", "2026-05-28",
    "2026-12-24",
]
FRIDAY_NO_WFO_FROM = pd.Timestamp("2026-01-01")


def holiday_dates_2026() -> list[pd.Timestamp]:
    return list(pd.to_datetime(HOLIDAYS_2026))


def friday_no_wfo(days: pd.DatetimeIndex) -> "pd.Index":
    """True untuk hari Jumat sejak kebijakan tidak WFO berlaku."""
    d = pd.DatetimeIndex(days).normalize()
    return pd.Index((d.dayofweek == 4) & (d >= FRIDAY_NO_WFO_FROM))
