"""
ECOAIMS — Demand Energy Forecasting
splitter.py — Leakage-Safe Chronological Splitter

Protokol split identik dengan supply_forecasting:
  Train : 2006–2018
  Val   : 2019–2021
  Test  : 2022–2024 (hold-out, tidak disentuh sampai evaluasi final)

CRITICAL: Scaler/imputer hanya boleh di-fit pada subset train.
Referensi: Kaufman et al. (2012) — Leakage in Data Mining.
"""
import pandas as pd
from config import (
    CANONICAL_TIMESTAMP_COL,
    TRAIN_START, TRAIN_END,
    VAL_START,   VAL_END,
    TEST_START,  TEST_END,
)


def chronological_split(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Split DataFrame ke train / val / test secara kronologis.

    Returns:
        (df_train, df_val, df_test)
    """
    ts = CANONICAL_TIMESTAMP_COL
    df = df.sort_values(ts).reset_index(drop=True)

    df_train = df[(df[ts] >= TRAIN_START) & (df[ts] <= TRAIN_END)].copy()
    df_val   = df[(df[ts] >= VAL_START)   & (df[ts] <= VAL_END)].copy()
    df_test  = df[(df[ts] >= TEST_START)  & (df[ts] <= TEST_END)].copy()

    _validate_no_overlap(df_train, df_val, df_test, ts)

    return df_train, df_val, df_test


def _validate_no_overlap(train, val, test, ts_col: str) -> None:
    """Guard: pastikan tidak ada irisan antar split."""
    train_dates = set(train[ts_col].dt.date)
    val_dates   = set(val[ts_col].dt.date)
    test_dates  = set(test[ts_col].dt.date)

    overlap_tv = train_dates & val_dates
    overlap_vt = val_dates   & test_dates
    overlap_tt = train_dates & test_dates

    if overlap_tv or overlap_vt or overlap_tt:
        raise RuntimeError(
            f"LEAKAGE DETECTED — Overlap antar split:\n"
            f"  Train∩Val  : {len(overlap_tv)} tanggal\n"
            f"  Val∩Test   : {len(overlap_vt)} tanggal\n"
            f"  Train∩Test : {len(overlap_tt)} tanggal\n"
            "Periksa konfigurasi TRAIN_END / VAL_START / VAL_END / TEST_START di config.py."
        )


def split_summary(df_train, df_val, df_test) -> dict:
    """Ringkasan split untuk laporan audit."""
    ts = CANONICAL_TIMESTAMP_COL
    return {
        "train": {
            "start": str(df_train[ts].min().date()),
            "end":   str(df_train[ts].max().date()),
            "n_rows": len(df_train),
        },
        "val": {
            "start": str(df_val[ts].min().date()),
            "end":   str(df_val[ts].max().date()),
            "n_rows": len(df_val),
        },
        "test": {
            "start": str(df_test[ts].min().date()),
            "end":   str(df_test[ts].max().date()),
            "n_rows": len(df_test),
        },
    }
