"""
ECOAIMS — Demand Energy Forecasting
loader_data.py — Raw Data Loader & Canonical Preprocessor

Mengonversi D_2006_2024.csv (format NASA: YEAR, MO, DY, HR) ke DataFrame
dengan kolom timestamp (datetime64) yang siap untuk audit 7A dan feature engineering.

Status: STUB — implementasi penuh di Tahap 7A.
"""
import pandas as pd
from pathlib import Path
from config import RAW_DATA_PATH, CANONICAL_DATA_PATH, RAW_COLUMNS, CANONICAL_TIMESTAMP_COL


def load_raw(path: Path = RAW_DATA_PATH) -> pd.DataFrame:
    """Load D_2006_2024.csv dan validasi kolom wajib."""
    df = pd.read_csv(path)
    missing = [c for c in RAW_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Kolom wajib tidak ditemukan: {missing}")
    return df


def build_timestamp(df: pd.DataFrame) -> pd.DataFrame:
    """Konversi YEAR/MO/DY/HR → kolom timestamp datetime64."""
    df = df.copy()
    df[CANONICAL_TIMESTAMP_COL] = pd.to_datetime(
        df[["YEAR", "MO", "DY", "HR"]].rename(
            columns={"YEAR": "year", "MO": "month", "DY": "day", "HR": "hour"}
        )
    )
    return df.sort_values(CANONICAL_TIMESTAMP_COL).reset_index(drop=True)


def load_canonical(path: Path = CANONICAL_DATA_PATH) -> pd.DataFrame:
    """Load dataset canonical yang sudah diproses oleh audit 7A."""
    if not path.exists():
        raise FileNotFoundError(
            f"Dataset canonical belum tersedia: {path}\n"
            "Jalankan scripts/audit/run_audit_7a.py terlebih dahulu."
        )
    df = pd.read_csv(path, parse_dates=[CANONICAL_TIMESTAMP_COL])
    return df
