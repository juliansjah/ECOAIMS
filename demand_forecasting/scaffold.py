"""
ECOAIMS — Demand Energy Forecasting
scaffold.py — Directory Structure Initializer

Jalankan sekali untuk membuat seluruh struktur folder demand_forecasting/
mengikuti pola supply_forecasting/ yang sudah production-stable.

Usage:
    python demand_forecasting/scaffold.py

Version: 1.0.0
Tahap: 7A — Scaffold & Config
"""

import json
import logging
from datetime import datetime
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Struktur direktori yang akan dibuat
# ---------------------------------------------------------------------------

STRUCTURE = {
    # Artifacts (output model)
    "artifacts/predictions":        "Prediksi CSV per model (leakage-safe test split)",
    "artifacts/metrics":            "Metrics JSON per model (RMSE, R², CV-RMSE, NMBE, PLE)",
    "artifacts/model_artifacts":    "Checkpoint model terlatih (.pt, .pkl, .joblib)",
    # Data
    "data":                         "Dataset canonical dan artefak audit 7A",
    # Dokumentasi & laporan audit
    "docs":                         "Laporan audit per sub-tahap (7A–7F) dalam format Markdown",
    # Scripts training & evaluasi
    "scripts/train":                "Skrip training per model (satu file per model)",
    "scripts/evaluate":             "Skrip evaluasi & benchmarking",
    "scripts/audit":                "Skrip audit data (7A): stasionaritas, Granger, missing",
    "scripts/utils":                "Utilitas bersama: split, scaler, metrics, leakage guard",
    # Tests
    "tests":                        "Unit test & smoke test per komponen demand",
}

# ---------------------------------------------------------------------------
# File placeholder yang dibuat untuk setiap direktori
# ---------------------------------------------------------------------------

PLACEHOLDER_FILES = {
    "artifacts/predictions":     ".gitkeep",
    "artifacts/metrics":         ".gitkeep",
    "artifacts/model_artifacts": ".gitkeep",
    "data":                      ".gitkeep",
    "docs":                      ".gitkeep",
    "scripts/train":             ".gitkeep",
    "scripts/evaluate":          ".gitkeep",
    "scripts/audit":             ".gitkeep",
    "scripts/utils":             ".gitkeep",
    "tests":                     ".gitkeep",
}

# ---------------------------------------------------------------------------
# File Python stub yang dibuat di root demand_forecasting/
# ---------------------------------------------------------------------------

PYTHON_STUBS = {
    "__init__.py": '"""ECOAIMS — Demand Energy Forecasting Module."""\n',

    "loader_data.py": '''"""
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
            f"Dataset canonical belum tersedia: {path}\\n"
            "Jalankan scripts/audit/run_audit_7a.py terlebih dahulu."
        )
    df = pd.read_csv(path, parse_dates=[CANONICAL_TIMESTAMP_COL])
    return df
''',

    "loader_leaderboard.py": '''"""
ECOAIMS — Demand Energy Forecasting
loader_leaderboard.py — Leaderboard Loader

Membaca demand_model_leaderboard.csv dan mengekspos data untuk API endpoint.
Replikasi pola supply_forecasting/loader_leaderboard.py.

Status: STUB — aktif setelah Tahap 7B selesai.
"""
import pandas as pd
from pathlib import Path
from config import LEADERBOARD_PATH


def load_leaderboard() -> list[dict]:
    """Load leaderboard dan kembalikan sebagai list of dicts (JSON-serializable)."""
    if not LEADERBOARD_PATH.exists():
        return []
    df = pd.read_csv(LEADERBOARD_PATH)
    return df.to_dict(orient="records")
''',

    "loader_manifest.py": '''"""
ECOAIMS — Demand Energy Forecasting
loader_manifest.py — Manifest Loader

Membaca demand_manifest.json dan mengekspos metadata artifacts untuk API.
Replikasi pola supply_forecasting/loader_manifest.py.

Status: STUB — aktif setelah Tahap 7B selesai.
"""
import json
from pathlib import Path
from config import MANIFEST_PATH


def load_manifest() -> dict:
    """Load manifest JSON artifacts demand forecasting."""
    if not MANIFEST_PATH.exists():
        return {"status": "not_available", "message": "Demand pipeline belum dijalankan."}
    with open(MANIFEST_PATH) as f:
        return json.load(f)
''',

    "metrics.py": '''"""
ECOAIMS — Demand Energy Forecasting
metrics.py — Evaluation Metrics (ASHRAE G14 & IPMVP Option C)

Semua metrik dihitung pada skala fisik asli (inverse-transformed kWh/hour).
Tidak ada metrik yang dihitung pada data yang masih di-scale.

Referensi:
    ASHRAE Guideline 14-2014 — §4.1.2 (CV-RMSE, NMBE)
    IPMVP Option C (PLE)
    Hyndman & Athanasopoulos (2021) — sMAPE
"""
import numpy as np
from config import (
    ASHRAE_CV_RMSE_THRESHOLD, ASHRAE_NMBE_THRESHOLD,
    IPMVP_PLE_THRESHOLD, TARGET_R2_MIN
)


def rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Root Mean Squared Error."""
    return float(np.sqrt(np.mean((y_true - y_pred) ** 2)))


def mae(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Mean Absolute Error."""
    return float(np.mean(np.abs(y_true - y_pred)))


def mbe(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Mean Bias Error (positif = overprediksi, negatif = underprediksi)."""
    return float(np.mean(y_pred - y_true))


def r2(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Coefficient of Determination (R²)."""
    ss_res = np.sum((y_true - y_pred) ** 2)
    ss_tot = np.sum((y_true - np.mean(y_true)) ** 2)
    return float(1 - ss_res / ss_tot) if ss_tot > 0 else 0.0


def smape(y_true: np.ndarray, y_pred: np.ndarray, eps: float = 1e-8) -> float:
    """Symmetric Mean Absolute Percentage Error (robust terhadap nilai mendekati nol)."""
    denom = (np.abs(y_true) + np.abs(y_pred)) / 2 + eps
    return float(np.mean(np.abs(y_true - y_pred) / denom) * 100)


def cv_rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """CV(RMSE) — Coefficient of Variation of RMSE [ASHRAE G14].
    CV(RMSE) = RMSE / mean(y_true) * 100  [%]
    """
    mean_actual = np.mean(y_true)
    if mean_actual == 0:
        return float("inf")
    return float(rmse(y_true, y_pred) / mean_actual * 100)


def nmbe(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Normalized Mean Bias Error [ASHRAE G14].
    NMBE = MBE / mean(y_true) * 100  [%]
    """
    mean_actual = np.mean(y_true)
    if mean_actual == 0:
        return float("inf")
    return float(mbe(y_true, y_pred) / mean_actual * 100)


def peak_load_error(y_true: np.ndarray, y_pred: np.ndarray, top_pct: float = 0.05) -> float:
    """Peak Load Error (PLE) [IPMVP Option C].
    Dihitung pada 5% teratas beban aktual.
    PLE = |mean(y_pred_peak) - mean(y_true_peak)| / mean(y_true_peak) * 100  [%]
    """
    n_peak = max(1, int(len(y_true) * top_pct))
    peak_idx = np.argsort(y_true)[-n_peak:]
    y_true_peak = y_true[peak_idx]
    y_pred_peak = y_pred[peak_idx]
    mean_actual_peak = np.mean(y_true_peak)
    if mean_actual_peak == 0:
        return float("inf")
    return float(np.abs(np.mean(y_pred_peak) - mean_actual_peak) / mean_actual_peak * 100)


def compute_all_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    """Hitung semua metrik dan tentukan status ASHRAE compliance."""
    _cv_rmse = cv_rmse(y_true, y_pred)
    _nmbe    = nmbe(y_true, y_pred)
    _ple     = peak_load_error(y_true, y_pred)
    _r2      = r2(y_true, y_pred)

    ashrae_pass = (
        _cv_rmse <= ASHRAE_CV_RMSE_THRESHOLD
        and abs(_nmbe) <= ASHRAE_NMBE_THRESHOLD
        and _ple <= IPMVP_PLE_THRESHOLD
        and _r2 >= TARGET_R2_MIN
    )

    return {
        "rmse":          rmse(y_true, y_pred),
        "mae":           mae(y_true, y_pred),
        "mbe":           mbe(y_true, y_pred),
        "r2":            _r2,
        "smape":         smape(y_true, y_pred),
        "cv_rmse":       _cv_rmse,
        "nmbe":          _nmbe,
        "ple":           _ple,
        "ashrae_compliant": ashrae_pass,
        "ashrae_thresholds": {
            "cv_rmse_max": ASHRAE_CV_RMSE_THRESHOLD,
            "nmbe_abs_max": ASHRAE_NMBE_THRESHOLD,
            "ple_max": IPMVP_PLE_THRESHOLD,
            "r2_min": TARGET_R2_MIN,
        },
    }
''',

    "splitter.py": '''"""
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
            f"LEAKAGE DETECTED — Overlap antar split:\\n"
            f"  Train∩Val  : {len(overlap_tv)} tanggal\\n"
            f"  Val∩Test   : {len(overlap_vt)} tanggal\\n"
            f"  Train∩Test : {len(overlap_tt)} tanggal\\n"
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
''',
}


# ---------------------------------------------------------------------------
# Scaffold executor
# ---------------------------------------------------------------------------

def create_directories(base: Path) -> None:
    for rel_path, description in STRUCTURE.items():
        full_path = base / rel_path
        full_path.mkdir(parents=True, exist_ok=True)

        # .gitkeep
        gitkeep = full_path / ".gitkeep"
        if not gitkeep.exists():
            gitkeep.write_text("")

        # README per folder
        readme = full_path / "README.md"
        if not readme.exists():
            readme.write_text(f"# {rel_path}\n\n{description}\n")

        log.info(f"  ✅  {rel_path}/")


def create_python_stubs(base: Path) -> None:
    for filename, content in PYTHON_STUBS.items():
        target = base / filename
        if not target.exists():
            target.write_text(content)
            log.info(f"  📄  {filename}")
        else:
            log.info(f"  ⏭️   {filename} (sudah ada, skip)")


def create_artifacts_manifest(base: Path) -> None:
    """Inisialisasi manifest JSON kosong."""
    manifest_path = base / "artifacts" / "demand_manifest.json"
    if not manifest_path.exists():
        manifest = {
            "version": "1.0.0",
            "created_at": datetime.now().isoformat(),
            "status": "scaffold_initialized",
            "tahap_active": "7A",
            "production_model": None,
            "models": {},
            "artifacts": {
                "predictions": [],
                "metrics": [],
                "leaderboard": str(base / "artifacts" / "demand_model_leaderboard.csv"),
            },
            "gate_conditions": {
                "7A": "PENDING",
                "7B": "PENDING",
                "7C": "PENDING",
                "7D": "PENDING",
                "7E": "PENDING",
                "7F": "PENDING",
            },
        }
        with open(manifest_path, "w") as f:
            json.dump(manifest, f, indent=2)
        log.info("  📋  artifacts/demand_manifest.json")


def create_gitignore(base: Path) -> None:
    gitignore = base / ".gitignore"
    content = """# Demand Forecasting — gitignore
# Model checkpoints (besar, simpan di artifact store)
artifacts/model_artifacts/*.pt
artifacts/model_artifacts/*.ckpt
artifacts/model_artifacts/*.pkl
artifacts/model_artifacts/*.joblib

# Data mentah (sensitif / besar)
data/D_2006_2024.csv

# Cache Python
__pycache__/
*.pyc
.pytest_cache/

# Env
.env
"""
    gitignore.write_text(content)
    log.info("  🔒  .gitignore")


def run_scaffold(base_path: str = ".") -> None:
    base = Path(base_path).resolve()
    log.info(f"\n{'='*60}")
    log.info(f"ECOAIMS — Demand Forecasting Scaffold")
    log.info(f"Target : {base}")
    log.info(f"{'='*60}\n")

    log.info("📂 Membuat struktur direktori...")
    create_directories(base)

    log.info("\n📄 Membuat Python stubs...")
    create_python_stubs(base)

    log.info("\n📋 Membuat manifest awal...")
    create_artifacts_manifest(base)

    log.info("\n🔒 Membuat .gitignore...")
    create_gitignore(base)

    log.info(f"\n{'='*60}")
    log.info("✅  SCAFFOLD SELESAI")
    log.info(f"{'='*60}")
    log.info("\nLangkah berikutnya:")
    log.info("  1. Salin D_2006_2024.csv ke demand_forecasting/data/")
    log.info("  2. Jalankan: python scripts/audit/run_audit_7a.py")
    log.info("  3. Verifikasi gate condition 7A di docs/report_7a_demand_readiness_audit.md")
    log.info("  4. Jika PASS → lanjut ke Tahap 7B (baseline models)\n")


if __name__ == "__main__":
    import sys
    target = sys.argv[1] if len(sys.argv) > 1 else "."
    run_scaffold(target)
