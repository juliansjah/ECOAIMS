"""
ai_forecast/features/split.py
=============================
Item 2.8 tracker: "Implementasi split data kronologis (reusable)".

split_data(df) membagi data berdasarkan URUTAN WAKTU (tidak acak) menjadi train / val / test.
Dipakai ulang oleh kelima model supaya semua dievaluasi di periode test yang SAMA.

Dua mode batas:
    - tahun (default untuk suhu NASA 2006-2024): train 2006-2021, val 2022, test 2023-2024 (arahan pembimbing 24 Nov 2026)
      (sama dgn split lama precooling/scripts/train_precooling_ai.py, supaya hasil sebanding)
    - fraksi waktu (default untuk beban lt2 yang hanya ~69 hari): 70% / 15% / 15% rentang waktu

Embargo (purge): target day-ahead melihat sampai 24 jam ke depan. Baris train yang t0-nya
< 24 jam sebelum awal val punya target yang JATUH DI periode val -> bocor. Karena itu
`embargo_h` jam terakhir dari train dan dari val dibuang (default = horizon maksimum task).

Statistik apa pun yang "dipelajari" dari data (imputer 2.6, ambang P30/P70 2.7A, scaler)
WAJIB di-fit hanya dari fold train hasil fungsi ini.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from ai_forecast.features.forecast_schema import HORIZONS, Task

NASA_TRAIN_END_YEAR = 2021  # pembimbing 24 Nov 2026: latih 2006-2021, validasi 2022, uji 2023-2024
NASA_VAL_END_YEAR = 2022
DEFAULT_FRACTIONS = (0.70, 0.15, 0.15)


@dataclass(frozen=True)
class SplitBounds:
    train_end: pd.Timestamp   # inklusif
    val_end: pd.Timestamp     # inklusif
    embargo_h: int

    def describe(self) -> str:
        return (f"train <= {self.train_end}, val ({self.train_end}, {self.val_end}], "
                f"test > {self.val_end}, embargo {self.embargo_h} jam")


def bounds_by_year(train_end_year: int = NASA_TRAIN_END_YEAR, val_end_year: int = NASA_VAL_END_YEAR,
                   embargo_h: int = 0) -> SplitBounds:
    return SplitBounds(pd.Timestamp(f"{train_end_year}-12-31 23:00"),
                       pd.Timestamp(f"{val_end_year}-12-31 23:00"), embargo_h)


def bounds_by_fraction(index: pd.DatetimeIndex, fractions=DEFAULT_FRACTIONS, embargo_h: int = 0) -> SplitBounds:
    if abs(sum(fractions) - 1.0) > 1e-9 or any(f <= 0 for f in fractions):
        raise ValueError("fractions harus 3 angka positif berjumlah 1")
    start, end = index.min(), index.max()
    span = end - start
    train_end = (start + span * fractions[0]).floor("h")
    val_end = (start + span * (fractions[0] + fractions[1])).floor("h")
    return SplitBounds(train_end, val_end, embargo_h)


def split_data(
    df: pd.DataFrame,
    task: Task | None = None,
    bounds: SplitBounds | None = None,
    embargo_h: int | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Split kronologis -> (train, val, test).

    - bounds None: pakai batas tahun NASA kalau data mencakup 2006..2022+, selain itu fraksi 70/15/15.
    - embargo_h None: = horizon maksimum task (6 nowcast / 24 dayahead), 0 kalau task None.
    """
    if not isinstance(df.index, pd.DatetimeIndex):
        raise TypeError("df harus ber-index DatetimeIndex")
    df = df.sort_index()
    if embargo_h is None:
        embargo_h = max(HORIZONS[task]) if task else 0
    if bounds is None:
        covers_nasa = df.index.min().year <= NASA_TRAIN_END_YEAR and df.index.max().year > NASA_VAL_END_YEAR
        bounds = bounds_by_year(embargo_h=embargo_h) if covers_nasa else bounds_by_fraction(df.index, embargo_h=embargo_h)
    else:
        bounds = SplitBounds(bounds.train_end, bounds.val_end, embargo_h)

    emb = pd.Timedelta(hours=bounds.embargo_h)
    idx = df.index
    train = df[idx <= bounds.train_end - emb]
    val = df[(idx > bounds.train_end) & (idx <= bounds.val_end - emb)]
    test = df[idx > bounds.val_end]

    for name, part in (("train", train), ("val", val), ("test", test)):
        if part.empty:
            raise ValueError(f"fold {name} kosong ({bounds.describe()})")
    # urutan waktu wajib: semua train < semua val < semua test
    assert train.index.max() < val.index.min() and val.index.max() < test.index.min()
    return train, val, test


def split_report(train: pd.DataFrame, val: pd.DataFrame, test: pd.DataFrame) -> str:
    rows = []
    total = len(train) + len(val) + len(test)
    for name, part in (("train", train), ("val", val), ("test", test)):
        rows.append(f"  {name:5s}: {len(part):>7,} baris ({len(part) / total:5.1%})  "
                    f"{part.index.min()} -> {part.index.max()}")
    return "\n".join(rows)
