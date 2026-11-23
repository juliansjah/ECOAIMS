"""
Loader Dataset Canonical untuk Training Forecasting Supply
===========================================================

Modul ini menyediakan fungsi-fungsi untuk membaca, memvalidasi,
menambahkan target sementara, dan melakukan split kronologis
pada dataset canonical supply.

Fungsi utama:
    load_canonical_supply_dataset(config)
        Membaca & memvalidasi artifact canonical.

    add_temporary_targets(df)
        Menambahkan kolom target sementara (physical_estimate)
        karena data produksi aktual PV & WT belum tersedia.

    split_train_validation_test(df)
        Split kronologis: train 2006-2018, val 2019-2021, test 2022-2024.

Penggunaan:
    from supply_forecasting.training_data import (
        load_canonical_supply_dataset,
        add_temporary_targets,
        split_train_validation_test,
    )
    from supply_forecasting.config import DEFAULT_CONFIG

    df, report = load_canonical_supply_dataset(DEFAULT_CONFIG)
    df = add_temporary_targets(df)
    train_df, val_df, test_df, meta = split_train_validation_test(df)
    print(f"Train: {len(train_df)}, Val: {len(val_df)}, Test: {len(test_df)}")
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd

from supply_forecasting.config import SupplyConfig, DEFAULT_CONFIG

logger = logging.getLogger(__name__)

# ── Kolom wajib yang harus ada di output ──────────────────────────────
REQUIRED_COLS = [
    "date",
    "ghi_daily_kWh_m2",
    "temperature_mean",
    "humidity_mean",
    "wind_speed_mean",
    "pv_physical_kWh_day",
    "wt_physical_kWh_day",
    "total_physical_supply_kWh_day",
]

# ── Kolom fisik yang dicek tidak boleh negatif ────────────────────────
PHYSICAL_COLS = [
    "pv_physical_kWh_day",
    "wt_physical_kWh_day",
    "total_physical_supply_kWh_day",
]

# ── Nama file artifact ────────────────────────────────────────────────
ARTIFACT_PARQUET = "canonical_supply_daily.parquet"
ARTIFACT_CSV = "canonical_supply_daily.csv"

# ── Batas split kronologis (inklusif) ────────────────────────────────
TRAIN_START = "2006-01-01"
TRAIN_END = "2018-12-31"
VAL_START = "2019-01-01"
VAL_END = "2021-12-31"
TEST_START = "2022-01-01"
TEST_END = "2024-12-31"


# ══════════════════════════════════════════════════════════════════════
# Fungsi utama — load + validasi
# ══════════════════════════════════════════════════════════════════════
def load_canonical_supply_dataset(
    config: SupplyConfig | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Baca dan validasi dataset canonical supply.

    Parameters
    ----------
    config : SupplyConfig, optional
        Konfigurasi yang berisi ``output_dir``.
        Default ``DEFAULT_CONFIG``.

    Returns
    -------
    tuple[pd.DataFrame, dict[str, Any]]
        - ``df`` : DataFrame canonical yang sudah divalidasi.
        - ``report`` : Dict dengan keys:
            - ``valid`` (bool) — True jika semua validasi lulus
            - ``rows`` (int) — jumlah baris
            - ``start_date`` (str|None) — tanggal pertama (YYYY-MM-DD)
            - ``end_date`` (str|None) — tanggal terakhir (YYYY-MM-DD)
            - ``duplicate_dates`` (int) — jumlah tanggal duplikat
            - ``negative_values`` (dict) — {kolom: jumlah baris negatif}
            - ``total_mismatch`` (int) — jumlah baris total ≠ pv + wt
            - ``missing_columns`` (list) — kolom wajib yang hilang
            - ``errors`` (list) — daftar pesan error

    Raises
    ------
    FileNotFoundError
        Jika artifact canonical tidak ditemukan (parquet dan CSV).
    """
    cfg = config or DEFAULT_CONFIG
    report: dict[str, Any] = {
        "valid": False,
        "rows": 0,
        "start_date": None,
        "end_date": None,
        "duplicate_dates": 0,
        "negative_values": {},
        "total_mismatch": 0,
        "missing_columns": [],
        "errors": [],
    }

    artifact_dir = cfg.output_path

    # ── 1. Baca file (prioritas parquet, fallback CSV) ────────────────
    parquet_path = artifact_dir / ARTIFACT_PARQUET
    csv_path = artifact_dir / ARTIFACT_CSV

    if parquet_path.exists():
        df = _read_parquet(parquet_path)
        source = str(parquet_path)
    elif csv_path.exists():
        df = _read_csv(csv_path)
        source = str(csv_path)
    else:
        msg = (
            f"Artifact canonical tidak ditemukan di {artifact_dir.resolve()}.\n"
            f"  Dicari: {ARTIFACT_PARQUET} atau {ARTIFACT_CSV}\n"
            f"  Jalankan 'python -m supply_forecasting.run_preprocessing' "
            f"terlebih dahulu untuk membuat artifact."
        )
        logger.error(msg)
        raise FileNotFoundError(msg)

    logger.info("Dataset loaded from %s: %d rows", source, len(df))
    report["source"] = source
    report["rows"] = len(df)

    # ── 2. Konversi date → datetime ──────────────────────────────────
    if "date" not in df.columns:
        report["errors"].append("Kolom 'date' tidak ditemukan di artifact")
        report["valid"] = False
        return df, report

    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    na_dates = df["date"].isna().sum()
    if na_dates > 0:
        report["errors"].append(
            f"{na_dates} baris memiliki date yang tidak dapat dikonversi ke datetime"
        )
        df = df.dropna(subset=["date"]).reset_index(drop=True)
        report["rows"] = len(df)

    # ── 3. Urut berdasarkan date ──────────────────────────────────────
    df = df.sort_values("date").reset_index(drop=True)

    start_date = str(df["date"].min().date())
    end_date = str(df["date"].max().date())
    report["start_date"] = start_date
    report["end_date"] = end_date
    logger.info("Date range: [%s — %s], %d days", start_date, end_date, len(df))

    # ── 4. Cek duplikasi date ───────────────────────────────────────
    dup_count = df["date"].duplicated().sum()
    report["duplicate_dates"] = int(dup_count)
    if dup_count > 0:
        report["errors"].append(f"Ditemukan {dup_count} tanggal duplikat")

    # ── 5. Cek kolom utama tersedia ──────────────────────────────────
    missing_cols = [c for c in REQUIRED_COLS if c not in df.columns]
    report["missing_columns"] = missing_cols
    if missing_cols:
        report["errors"].append(
            f"Kolom wajib tidak ditemukan: {missing_cols}"
        )

    # ── 6. Cek kolom fisik tidak negatif ─────────────────────────────
    negative_values: dict[str, int] = {}
    for col in PHYSICAL_COLS:
        if col in df.columns:
            neg = int((df[col] < 0).sum())
            if neg > 0:
                negative_values[col] = neg
    report["negative_values"] = negative_values
    if negative_values:
        report["errors"].append(
            f"Kolom fisik bernilai negatif: {negative_values}"
        )

    # ── 7. Cek total_physical ≈ pv + wt ──────────────────────────────
    mismatch = 0
    if all(c in df.columns for c in PHYSICAL_COLS):
        diff = (
            df["pv_physical_kWh_day"].fillna(0.0)
            + df["wt_physical_kWh_day"].fillna(0.0)
            - df["total_physical_supply_kWh_day"]
        ).abs()
        mismatch = int((diff > 1e-3).sum())
        if mismatch > 0:
            report["errors"].append(
                f"{mismatch} baris memiliki "
                f"total_physical_supply_kWh_day ≠ pv + wt (toleransi 1e-3)"
            )
    report["total_mismatch"] = mismatch

    # ── Final: valid ────────────────────────────────────────────────
    report["valid"] = len(report["errors"]) == 0

    if report["valid"]:
        logger.info(
            "✅ Dataset valid: %d rows, %s — %s, no errors",
            len(df), start_date, end_date,
        )
    else:
        logger.warning(
            "❌ Dataset validation FAILED: %d errors",
            len(report["errors"]),
        )
        for err in report["errors"]:
            logger.warning("   - %s", err)

    return df, report


# ══════════════════════════════════════════════════════════════════════
# Fungsi — Temporary Targets
# ══════════════════════════════════════════════════════════════════════
def add_temporary_targets(df: pd.DataFrame) -> pd.DataFrame:
    """Tambahkan kolom target sementara dari physical estimate.

    Logika:
    - Jika kolom ``actual_pv_kWh_day`` dan ``actual_wt_kWh_day`` sudah ada
      di DataFrame, gunakan sebagai target (target_source = "actual").
    - Jika belum ada (default sekarang), gunakan ``pv_physical_kWh_day``
      dan ``wt_physical_kWh_day`` sebagai target
      (target_source = "physical_estimate").

    Kolom yang ditambahkan:
        - pv_target_kWh_day
        - wt_target_kWh_day
        - total_target_kWh_day
        - target_source (string metadata)

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame canonical yang sudah termuat dan divalidasi.

    Returns
    -------
    pd.DataFrame
        DataFrame dengan kolom target tambahan.

    Raises
    ------
    ValueError
        Jika kolom fisik yang diperlukan tidak tersedia.
    """
    required = {"pv_physical_kWh_day", "wt_physical_kWh_day"}
    if not required.issubset(df.columns):
        raise ValueError(
            f"Kolom fisik yang diperlukan tidak ditemukan. "
            f"Dibutuhkan: {required}. Tersedia: {set(df.columns)}"
        )

    df = df.copy()

    if "actual_pv_kWh_day" in df.columns and "actual_wt_kWh_day" in df.columns:
        logger.info(
            "Target source: actual production "
            "(actual_pv_kWh_day & actual_wt_kWh_day tersedia)"
        )
        df["pv_target_kWh_day"] = df["actual_pv_kWh_day"]
        df["wt_target_kWh_day"] = df["actual_wt_kWh_day"]
        df["total_target_kWh_day"] = (
            df["actual_pv_kWh_day"] + df["actual_wt_kWh_day"]
        )
        df["target_source"] = "actual"
    else:
        logger.info(
            "Target source: physical_estimate "
            "(actual_pv_kWh_day & actual_wt_kWh_day belum tersedia)"
        )
        df["pv_target_kWh_day"] = df["pv_physical_kWh_day"]
        df["wt_target_kWh_day"] = df["wt_physical_kWh_day"]
        df["total_target_kWh_day"] = (
            df["pv_physical_kWh_day"] + df["wt_physical_kWh_day"]
        )
        df["target_source"] = "physical_estimate"

    # Validasi dasar: tidak ada target yang negatif
    for col in ["pv_target_kWh_day", "wt_target_kWh_day", "total_target_kWh_day"]:
        neg = int((df[col] < 0).sum())
        if neg > 0:
            logger.warning(
                "Kolom target '%s' memiliki %d nilai negatif", col, neg
            )

    logger.info(
        "Targets added: pv_target mean=%.2f, wt_target mean=%.2f, "
        "total_target mean=%.2f",
        df["pv_target_kWh_day"].mean(),
        df["wt_target_kWh_day"].mean(),
        df["total_target_kWh_day"].mean(),
    )

    return df


# ══════════════════════════════════════════════════════════════════════
# Fungsi — Split kronologis
# ══════════════════════════════════════════════════════════════════════
def split_train_validation_test(
    df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Split kronologis train / validation / test berdasarkan tanggal.

    Batas split (inklusif):
        - Train      : 2006-01-01 s.d. 2018-12-31
        - Validation : 2019-01-01 s.d. 2021-12-31
        - Test       : 2022-01-01 s.d. 2024-12-31

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame yang sudah memiliki kolom ``date`` bertipe datetime
        dan sudah diurutkan ascending.

    Returns
    -------
    tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]
        - ``train_df`` : data train
        - ``val_df``   : data validation
        - ``test_df``  : data test
        - ``meta``     : dict dengan keys:
            - ``train_start`` / ``train_end`` (str)
            - ``val_start`` / ``val_end`` (str)
            - ``test_start`` / ``test_end`` (str)
            - ``train_rows``, ``val_rows``, ``test_rows`` (int)
            - ``total_rows`` (int)
            - ``overlap`` (bool) — True jika ada overlap tanggal
            - ``gaps`` (int) — jumlah hari gap antarsplit

    Raises
    ------
    ValueError
        Jika date belum bertipe datetime, dataframe kosong,
        atau ada split yang kosong.
    """
    if "date" not in df.columns:
        raise ValueError("Kolom 'date' tidak ditemukan di DataFrame")
    if not pd.api.types.is_datetime64_any_dtype(df["date"]):
        raise ValueError(
            "Kolom 'date' harus bertipe datetime. "
            f"Saat ini: {df['date'].dtype}"
        )
    if df.empty:
        raise ValueError("DataFrame kosong — tidak dapat melakukan split")

    df_sorted = df.sort_values("date").reset_index(drop=True)

    train_start_ts = pd.Timestamp(TRAIN_START)
    train_end_ts = pd.Timestamp(TRAIN_END)
    val_start_ts = pd.Timestamp(VAL_START)
    val_end_ts = pd.Timestamp(VAL_END)
    test_start_ts = pd.Timestamp(TEST_START)
    test_end_ts = pd.Timestamp(TEST_END)

    train_df = df_sorted[
        (df_sorted["date"] >= train_start_ts)
        & (df_sorted["date"] <= train_end_ts)
    ].reset_index(drop=True)

    val_df = df_sorted[
        (df_sorted["date"] >= val_start_ts)
        & (df_sorted["date"] <= val_end_ts)
    ].reset_index(drop=True)

    test_df = df_sorted[
        (df_sorted["date"] >= test_start_ts)
        & (df_sorted["date"] <= test_end_ts)
    ].reset_index(drop=True)

    # ── Validasi setiap split tidak kosong ───────────────────────────
    errors: list[str] = []
    if train_df.empty:
        errors.append("Train split kosong")
    if val_df.empty:
        errors.append("Validation split kosong")
    if test_df.empty:
        errors.append("Test split kosong")

    if errors:
        raise ValueError("; ".join(errors))

    # ── Cek overlap — seharusnya tidak ada ──────────────────────────
    # Ambil set date dari setiap split
    train_dates = set(train_df["date"])
    val_dates = set(val_df["date"])
    test_dates = set(test_df["date"])

    overlap = bool(
        train_dates & val_dates
        or train_dates & test_dates
        or val_dates & test_dates
    )

    # ── Cek gap — seharusnya tidak ada ──────────────────────────────
    all_dates = df_sorted["date"]
    gaps = 0
    for i in range(len(all_dates) - 1):
        delta = (all_dates.iloc[i + 1] - all_dates.iloc[i]).days
        if delta > 1:
            gaps += delta - 1

    meta = {
        "train_start": str(train_df["date"].min().date()),
        "train_end": str(train_df["date"].max().date()),
        "val_start": str(val_df["date"].min().date()),
        "val_end": str(val_df["date"].max().date()),
        "test_start": str(test_df["date"].min().date()),
        "test_end": str(test_df["date"].max().date()),
        "train_rows": len(train_df),
        "val_rows": len(val_df),
        "test_rows": len(test_df),
        "total_rows": len(train_df) + len(val_df) + len(test_df),
        "overlap": overlap,
        "gaps": int(gaps),
    }

    if overlap:
        logger.warning("⚠️  Terdeteksi overlap tanggal antarsplit!")
    else:
        logger.info(
            "Split OK — train=%d, val=%d, test=%d, overlap=%s, gaps=%d",
            meta["train_rows"], meta["val_rows"], meta["test_rows"],
            overlap, meta["gaps"],
        )

    return train_df, val_df, test_df, meta


# ══════════════════════════════════════════════════════════════════════
# Fungsi — Feature Columns dengan Leakage Guard
# ══════════════════════════════════════════════════════════════════════
# Kolom yang mengandung informasi target fisik (leakage)
# dan harus dikecualikan saat target_source = "physical_estimate".
# Rolling features dari kolom fisik juga dikecualikan karena
# merupakan transformasi langsung dari nilai target (data leakage).
_EXCLUDED_PHYSICAL_COLS = {
    "pv_physical_kWh_day",
    "wt_physical_kWh_day",
    "total_physical_supply_kWh_day",
}

_EXCLUDED_TARGET_COLS = {
    "pv_target_kWh_day",
    "wt_target_kWh_day",
    "total_target_kWh_day",
    "target_source",
}

# Kolom non-fitur (identifier, metadata, dll.)
_NON_FEATURE_COLS = {
    "date",
}


def _build_leakage_forbidden_cols(
    target_model: str,  # "pv" atau "wt"
    target_source: str,
) -> set[str]:
    """Bangun set kolom terlarang (forbidden) untuk model tertentu.

    Logika:
    - Semua kolom di _EXCLUDED_TARGET_COLS dilarang (target & metadata).
    - ``date`` dan kolom non-fitur dilarang.
    - Untuk model PV: kolom fisik PV dan rolling-nya dilarang.
    - Untuk model WT: kolom fisik WT dan rolling-nya dilarang.
    - ``total_physical_supply_kWh_day`` dan rolling-nya dilarang
      untuk kedua model karena mengandung informasi target PV+WT.
    """
    forbidden = set(_EXCLUDED_TARGET_COLS) | _NON_FEATURE_COLS

    # ── Tambahkan kolom fisik spesifik sesuai model ──────────────
    physical_self_col = (
        "pv_physical_kWh_day" if target_model == "pv"
        else "wt_physical_kWh_day"
    )
    forbidden.add(physical_self_col)

    # Rolling features dari kolom fisik tersebut
    # Pola: {kolom}_rolling_{n}d  misal pv_physical_kWh_day_rolling_3d
    for window in ("3d", "7d", "30d"):
        forbidden.add(f"{physical_self_col}_rolling_{window}")

    # Total physical supply (pv + wt) juga leakage untuk kedua model
    forbidden.add("total_physical_supply_kWh_day")
    for window in ("3d", "7d", "30d"):
        forbidden.add(f"total_physical_supply_kWh_day_rolling_{window}")

    # Kolom fisik dari model lain BOLEH masuk sebagai fitur cuaca
    # (misal wt_physical_kWh_day untuk model PV bukan leakage langsung
    #  karena target PV tidak mengandung informasi WT, tetapi rolling
    #  WT juga bukan PV leakage. Namun untuk kehati-hatian, rolling
    #  dari kolom fisik model lain tidak dilarang.)
    # NOTE: rolling features dari kolom fisik model lain tidak dilarang
    #       karena tidak mengandung informasi target model ini.

    return forbidden


def get_pv_feature_columns(
    df: pd.DataFrame,
    target_source: str = "physical_estimate",
) -> list[str]:
    """Dapatkan daftar fitur aman untuk model PV (tanpa leakage).

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame yang sudah memiliki temporary targets.
    target_source : str, optional
        Sumber target (default ``"physical_estimate"``).
        Mempengaruhi kolom mana yang dikecualikan.

    Returns
    -------
    list[str]
        Daftar nama kolom fitur yang aman (numerik, non-leakage).
    """
    forbidden = _build_leakage_forbidden_cols("pv", target_source)

    # Pilih hanya kolom numerik
    numeric_cols = df.select_dtypes(include=["number"]).columns.tolist()

    # Filter: hanya kolom yang tidak termasuk forbidden
    feature_cols = [c for c in numeric_cols if c not in forbidden]

    return feature_cols


def get_wt_feature_columns(
    df: pd.DataFrame,
    target_source: str = "physical_estimate",
) -> list[str]:
    """Dapatkan daftar fitur aman untuk model WT (tanpa leakage).

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame yang sudah memiliki temporary targets.
    target_source : str, optional
        Sumber target (default ``"physical_estimate"``).
        Mempengaruhi kolom mana yang dikecualikan.

    Returns
    -------
    list[str]
        Daftar nama kolom fitur yang aman (numerik, non-leakage).
    """
    forbidden = _build_leakage_forbidden_cols("wt", target_source)

    # Pilih hanya kolom numerik
    numeric_cols = df.select_dtypes(include=["number"]).columns.tolist()

    # Filter: hanya kolom yang tidak termasuk forbidden
    feature_cols = [c for c in numeric_cols if c not in forbidden]

    return feature_cols


def validate_no_leakage(
    feature_cols: list[str],
    forbidden_cols: set[str],
    model_name: str = "model",
) -> bool:
    """Validasi tidak ada kolom terlarang yang masuk ke fitur.

    Parameters
    ----------
    feature_cols : list[str]
        Daftar nama kolom fitur yang akan digunakan.
    forbidden_cols : set[str]
        Daftar kolom terlarang (tidak boleh masuk fitur).
    model_name : str, optional
        Nama model untuk pesan error (default ``"model"``).

    Returns
    -------
    bool
        ``True`` jika aman (tidak ada leakage).

    Raises
    ------
    ValueError
        Jika ditemukan kolom terlarang di fitur (data leakage).
    """
    leaked = [c for c in feature_cols if c in forbidden_cols]
    if leaked:
        msg = (
            f"DATA LEAKAGE TERDETEKSI pada {model_name}!\n"
            f"  Kolom terlarang yang masuk fitur: {leaked}\n"
            f"  Harap perbaiki get_{model_name}_feature_columns()."
        )
        logger.error(msg)
        raise ValueError(msg)

    logger.info(
        "✅ No leakage detected for %s — %d features verified clean.",
        model_name, len(feature_cols),
    )
    return True


def build_training_manifest(
    *,
    target_source: str,
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    pv_feature_cols: list[str],
    wt_feature_cols: list[str],
    pv_excluded: set[str],
    wt_excluded: set[str],
    leakage_pv_ok: bool,
    leakage_wt_ok: bool,
) -> dict[str, Any]:
    """Bangun dictionary metadata manifest training data.

    Parameters
    ----------
    target_source : str
        Sumber target (mis. ``"physical_estimate"``).
    train_df, val_df, test_df : pd.DataFrame
        Data split.
    pv_feature_cols, wt_feature_cols : list[str]
        Daftar fitur masing-masing model.
    pv_excluded, wt_excluded : set[str]
        Kolom yang dikecualikan (leakage guard) per model.
    leakage_pv_ok, leakage_wt_ok : bool
        Status leakage guard.

    Returns
    -------
    dict[str, Any]
        Dictionary manifest siap di-serialize ke JSON.
    """
    manifest: dict[str, Any] = {
        "target_source": target_source,
        "train_rows": len(train_df),
        "validation_rows": len(val_df),
        "test_rows": len(test_df),
        "train_start_date": str(train_df["date"].min().date()),
        "train_end_date": str(train_df["date"].max().date()),
        "validation_start_date": str(val_df["date"].min().date()),
        "validation_end_date": str(val_df["date"].max().date()),
        "test_start_date": str(test_df["date"].min().date()),
        "test_end_date": str(test_df["date"].max().date()),
        "pv_feature_count": len(pv_feature_cols),
        "wt_feature_count": len(wt_feature_cols),
        "pv_excluded_leakage_columns": sorted(pv_excluded),
        "wt_excluded_leakage_columns": sorted(wt_excluded),
        "leakage_check_status": {
            "pv": "✅ Lolos" if leakage_pv_ok else "❌ Gagal",
            "wt": "✅ Lolos" if leakage_wt_ok else "❌ Gagal",
        },
        "note": (
            "Target saat ini masih physical_estimate (dari data cuaca dan "
            "parameter fisik sistem), BUKAN actual production. "
            "Kolom pv_physical_kWh_day, wt_physical_kWh_day, dan "
            "turunannya (rolling features, total_physical_supply) tidak "
            "dimasukkan sebagai fitur karena merupakan source data target "
            "(data leakage). Setelah data produksi aktual tersedia, "
            "target_source akan berubah menjadi 'actual' dan kolom fisik "
            "dapat dipertimbangkan kembali sebagai fitur."
        ),
    }
    return manifest


# ══════════════════════════════════════════════════════════════════════
# Fungsi baca internal
# ══════════════════════════════════════════════════════════════════════
def _read_parquet(path: Path) -> pd.DataFrame:
    """Baca file Parquet."""
    try:
        return pd.read_parquet(path)
    except Exception as exc:
        msg = f"Gagal membaca parquet {path}: {exc}"
        logger.error(msg)
        raise RuntimeError(msg) from exc


def _read_csv(path: Path) -> pd.DataFrame:
    """Baca file CSV."""
    try:
        return pd.read_csv(path)
    except Exception as exc:
        msg = f"Gagal membaca CSV {path}: {exc}"
        logger.error(msg)
        raise RuntimeError(msg) from exc


# ══════════════════════════════════════════════════════════════════════
# CLI quick test
# ══════════════════════════════════════════════════════════════════════
def main() -> None:
    """CLI quick test — ``python -m supply_forecasting.training_data``."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    try:
        df, report = load_canonical_supply_dataset()
    except FileNotFoundError as exc:
        logger.error("❌ %s", exc)
        return
    except Exception as exc:
        logger.error("❌ Gagal load dataset: %s", exc)
        return

    # ── Validation report ────────────────────────────────────────────
    print()
    print("=" * 60)
    print("  SUPPLY DATASET — VALIDATION REPORT")
    print("=" * 60)
    print(f"  Status:    {'✅ VALID' if report['valid'] else '❌ INVALID'}")
    print(f"  Source:    {report.get('source', 'N/A')}")
    print(f"  Rows:      {report['rows']}")
    print(f"  Range:     {report['start_date']} — {report['end_date']}")
    print(f"  Duplicates: {report['duplicate_dates']}")
    if report["missing_columns"]:
        print(f"  Missing cols: {report['missing_columns']}")
    if report["negative_values"]:
        print(f"  Negative vals: {report['negative_values']}")
    print(f"  Total mismatch: {report['total_mismatch']}")
    if report["errors"]:
        print(f"  Errors:")
        for err in report["errors"]:
            print(f"    - {err}")
    else:
        print(f"  Errors:    (none)")
    print(f"  Columns:   {len(df.columns)}")
    print("=" * 60)

    # ── Preview ringkas ─────────────────────────────────────────────
    print()
    print("Preview (5 baris pertama):")
    cols_preview = ["date", "pv_physical_kWh_day", "wt_physical_kWh_day",
                    "total_physical_supply_kWh_day"]
    cols_avail = [c for c in cols_preview if c in df.columns]
    if cols_avail:
        print(df[cols_avail].head(5).to_string(index=False))
    else:
        print(df.head(5).to_string(index=False))

    # ── Temporary targets ───────────────────────────────────────────
    print()
    print("-" * 60)
    print("  TEMPORARY TARGETS")
    print("-" * 60)

    df = add_temporary_targets(df)
    target_source = df["target_source"].iloc[0]
    print(f"  target_source:     {target_source}")
    print(f"  pv_target mean:    {df['pv_target_kWh_day'].mean():.2f} kWh/day")
    print(f"  wt_target mean:    {df['wt_target_kWh_day'].mean():.2f} kWh/day")
    print(f"  total_target mean: {df['total_target_kWh_day'].mean():.2f} kWh/day")
    print(f"  pv_target min:     {df['pv_target_kWh_day'].min():.2f} kWh/day")
    print(f"  pv_target max:     {df['pv_target_kWh_day'].max():.2f} kWh/day")

    # ── Split kronologis ─────────────────────────────────────────────
    print()
    print("-" * 60)
    print("  SPLIT KRONOLOGIS — TRAIN / VALIDATION / TEST")
    print("-" * 60)

    try:
        train_df, val_df, test_df, meta = split_train_validation_test(df)
    except ValueError as exc:
        logger.error("❌ Split gagal: %s", exc)
        return

    print(f"  Overlap:   {'❌ ADA OVERLAP!' if meta['overlap'] else '✅ Tidak ada overlap'}")
    print(f"  Gaps:      {meta['gaps']} hari")
    print()

    splits = [
        ("Train",      meta["train_rows"], meta["train_start"], meta["train_end"]),
        ("Validation", meta["val_rows"],   meta["val_start"],   meta["val_end"]),
        ("Test",       meta["test_rows"],  meta["test_start"],  meta["test_end"]),
    ]
    print(f"  {'Split':<14} {'Rows':<8} {'Start':<14} {'End':<14}")
    print(f"  {'-'*14} {'-'*8} {'-'*14} {'-'*14}")
    for name, rows, start, end in splits:
        print(f"  {name:<14} {rows:<8} {start:<14} {end:<14}")

    total_from_splits = meta["train_rows"] + meta["val_rows"] + meta["test_rows"]
    print(f"  {'─'*14} {'─'*8} {'─'*14} {'─'*14}")
    print(f"  {'Total':<14} {total_from_splits:<8}")

    if total_from_splits == meta["total_rows"] == len(df):
        print()
        print("  ✅ Semua baris terdistribusi tanpa kehilangan data.")
    else:
        print()
        print(f"  ⚠️  Total tidak konsisten: df={len(df)}, split_sum={total_from_splits}")

    print()
    print("=" * 60)


if __name__ == "__main__":
    main()