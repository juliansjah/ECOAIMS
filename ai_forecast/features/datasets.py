"""
ai_forecast/features/datasets.py
================================
Satu pintu untuk menyiapkan data latih bagi KELIMA model (2.9-2.19), supaya semua model
memakai sumber, fitur (2.6), target (2.7), dan split (2.8) yang IDENTIK.

    from ai_forecast.features.datasets import prepare_splits
    ds = prepare_splits("dayahead", "temp")
    ds.train[ds.feature_cols], ds.train[ds.target_cols]   # fold train
    ds.val, ds.test                                        # fold val / test

Sumber default (lihat forecast_schema.TARGETS):
    temp -> ai_forecast/data/S_2006_2024.csv (NASA T2M)
    load -> ai_forecast/data/raw/demand_hioki/lt2*.xlsx (HIOKI, WP+_INTVL[Wh]_1)
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

import pandas as pd

from ai_forecast.features.forecast_schema import (
    Task,
    Variable,
    feature_columns,
    load_load_series_hioki,
    load_temp_series_nasa,
    target_columns,
)
from ai_forecast.features.split import split_data
from ai_forecast.features.targets import build_dataset

ROOT = Path(__file__).resolve().parents[2]


@dataclass
class DatasetSplits:
    task: Task
    variable: Variable
    source: str
    feature_cols: list[str]
    target_cols: list[str]
    train: pd.DataFrame
    val: pd.DataFrame
    test: pd.DataFrame
    notes: list[str] = field(default_factory=list)

    def period(self, fold: str) -> str:
        part = getattr(self, fold)
        return f"{part.index.min()} -> {part.index.max()} ({len(part):,} baris)"


def load_source(variable: Variable, root: str | Path | None = None) -> tuple[pd.DataFrame, str]:
    """Muat seri jam-an mentah untuk satu variabel. Kembalian (df, path_sumber)."""
    root = Path(root) if root else ROOT
    if variable == "temp":
        path = root / "ai_forecast" / "data" / "S_2006_2024.csv"
        return load_temp_series_nasa(path), str(path)
    if variable == "load":
        cands = sorted((root / "ai_forecast" / "data" / "raw" / "demand_hioki").glob("lt2*.xlsx"))
        if not cands:
            raise FileNotFoundError("lt2*.xlsx tidak ditemukan di ai_forecast/data/raw/demand_hioki/")
        return load_load_series_hioki(cands[0]), str(cands[0])
    raise ValueError(f"variabel tidak dikenal: {variable!r}")


def prepare_splits(task: Task, variable: Variable, root: str | Path | None = None,
                   holiday_dates: Iterable | None = None,
                   source_df: pd.DataFrame | None = None) -> DatasetSplits:
    """Sumber -> build_dataset (fitur+target) -> split_data kronologis + embargo."""
    notes: list[str] = []
    if source_df is None:
        source_df, src = load_source(variable, root)
    else:
        src = "<dataframe>"
    if variable == "load" and not holiday_dates and "tipe_hari" not in source_df.columns:
        from ai_forecast.features.calendar_id import holiday_dates_2026
        holiday_dates = holiday_dates_2026()          # SKB 3 Menteri 2026 (libur + cuti bersama)
        msg = ("Data beban 2026: libur nasional + cuti bersama diambil otomatis dari SKB 3 Menteri 2026 "
               "(ai_forecast/features/calendar_id.py); Jumat dianggap bukan hari kerja (tidak WFO).")
        warnings.warn(msg)
        notes.append(msg)
    data = build_dataset(source_df, task, variable, holiday_dates=holiday_dates)
    train, val, test = split_data(data, task=task)
    return DatasetSplits(task, variable, src, feature_columns(task, variable),
                         target_columns(task, variable), train, val, test, notes)
