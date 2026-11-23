"""
ECOAIMS — Demand Energy Forecasting
scripts/audit/run_audit_7a.py — Tahap 7A: Data Readiness Audit

Pipeline audit lengkap sesuai Kerangka Metodologis 7A v2.1:
  1. Load & validasi skema D_2006_2024.csv
  2. Build timestamp canonical
  3. Validasi kontinuitas & gap timestamp
  4. Statistik deskriptif + physical bounds check
  5. Missing value analysis & klasifikasi pola
  6. Outlier detection (IQR + Z-score)
  7. Stasionaritas: ADF, KPSS
  8. Distribusi tipe_hari & musim
  9. Chronological split summary
  10. Generate artefak wajib:
      - data/demand_canonical_clean.csv
      - data/audit_7a_statistics.json
      - docs/report_7a_demand_readiness_audit.md
  11. Evaluasi gate condition → PASS / HOLD

Usage:
    python scripts/audit/run_audit_7a.py

Requirements:
    pip install pandas numpy scipy statsmodels tabulate

Version: 1.0.0
Tahap: 7A
"""

import json
import logging
import sys
import warnings
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Path resolution — script bisa dijalankan dari mana saja
# ---------------------------------------------------------------------------
SCRIPT_DIR   = Path(__file__).resolve().parent
DEMAND_DIR   = SCRIPT_DIR.parent.parent       # demand_forecasting/
sys.path.insert(0, str(DEMAND_DIR))

from config import (
    RAW_DATA_PATH, CANONICAL_DATA_PATH, CANONICAL_TIMESTAMP_COL,
    RAW_COLUMNS, TARGET_COL, PHYSICAL_BOUNDS,
    TRAIN_START, TRAIN_END, VAL_START, VAL_END, TEST_START, TEST_END,
    MAX_MISSING_RATE_TARGET, MAX_MISSING_RATE_BLOCK, MAX_TIMESTAMP_GAP_RATE,
    DOCS_DIR, DATA_DIR, AUDIT_STATS_PATH, AUDIT_7A_PATH,
    ASHRAE_CV_RMSE_THRESHOLD, ASHRAE_NMBE_THRESHOLD,
    GIT_TAG_7A_PASS,
)
from loader_data import load_raw, build_timestamp
from splitter import chronological_split, split_summary

warnings.filterwarnings("ignore")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _section(title: str) -> None:
    log.info(f"\n{'─'*60}")
    log.info(f"  {title}")
    log.info(f"{'─'*60}")


def _try_import(package: str):
    try:
        return __import__(package)
    except ImportError:
        log.warning(f"Package '{package}' tidak tersedia — bagian terkait dilewati.")
        return None


# ---------------------------------------------------------------------------
# Step 1: Load & schema validation
# ---------------------------------------------------------------------------

def step1_load_and_validate(path: Path) -> pd.DataFrame:
    _section("STEP 1 — Load & Validasi Skema")
    if not path.exists():
        raise FileNotFoundError(
            f"File tidak ditemukan: {path}\n"
            "Pastikan D_2006_2024.csv sudah disalin ke demand_forecasting/data/"
        )
    df = load_raw(path)
    log.info(f"✅  File ditemukan: {path.name}")
    log.info(f"    Baris  : {len(df):,}")
    log.info(f"    Kolom  : {list(df.columns)}")

    # Tipe data
    for col in RAW_COLUMNS:
        log.info(f"    {col:<35} dtype={df[col].dtype}")

    return df


# ---------------------------------------------------------------------------
# Step 2: Build canonical timestamp
# ---------------------------------------------------------------------------

def step2_build_timestamp(df: pd.DataFrame) -> pd.DataFrame:
    _section("STEP 2 — Build Timestamp Canonical")
    df = build_timestamp(df)
    ts = df[CANONICAL_TIMESTAMP_COL]
    log.info(f"✅  Timestamp range : {ts.min()} → {ts.max()}")
    log.info(f"    Total records   : {len(df):,}")
    log.info(f"    Expected hourly : {(ts.max() - ts.min()).total_seconds() / 3600 + 1:.0f} jam")
    return df


# ---------------------------------------------------------------------------
# Step 3: Timestamp continuity & gap analysis
# ---------------------------------------------------------------------------

def step3_timestamp_continuity(df: pd.DataFrame) -> dict:
    _section("STEP 3 — Kontinuitas & Gap Timestamp")
    ts = df[CANONICAL_TIMESTAMP_COL].sort_values().reset_index(drop=True)

    diffs = ts.diff().dropna()
    expected_freq = pd.Timedelta("1h")
    gaps = diffs[diffs != expected_freq]
    gap_rate = len(gaps) / len(ts)

    duplicates = ts.duplicated().sum()

    result = {
        "total_records":     len(ts),
        "expected_freq":     "1h",
        "min_ts":            str(ts.min()),
        "max_ts":            str(ts.max()),
        "gap_count":         len(gaps),
        "gap_rate_pct":      round(gap_rate * 100, 4),
        "duplicate_count":   int(duplicates),
        "continuity_status": "PASS" if gap_rate <= MAX_TIMESTAMP_GAP_RATE else "FAIL",
    }

    log.info(f"    Gap count   : {result['gap_count']}")
    log.info(f"    Gap rate    : {result['gap_rate_pct']:.4f}%  (threshold: {MAX_TIMESTAMP_GAP_RATE*100}%)")
    log.info(f"    Duplicates  : {result['duplicate_count']}")
    log.info(f"    Status      : {result['continuity_status']}")
    return result


# ---------------------------------------------------------------------------
# Step 4: Descriptive statistics + physical bounds
# ---------------------------------------------------------------------------

def step4_descriptive_stats(df: pd.DataFrame) -> dict:
    _section("STEP 4 — Statistik Deskriptif & Physical Bounds")
    numeric_cols = ["kWh_per_jam", "suhu_jam", "fraksi_beban_normalisasi"]
    stats = {}
    bounds_violations = {}

    for col in numeric_cols:
        s = df[col]
        col_stats = {
            "mean":     round(float(s.mean()), 4),
            "median":   round(float(s.median()), 4),
            "std":      round(float(s.std()), 4),
            "min":      round(float(s.min()), 4),
            "max":      round(float(s.max()), 4),
            "skewness": round(float(s.skew()), 4),
            "kurtosis": round(float(s.kurtosis()), 4),
        }
        stats[col] = col_stats
        log.info(f"    {col}: mean={col_stats['mean']}, std={col_stats['std']}, "
                 f"min={col_stats['min']}, max={col_stats['max']}")

        # Physical bounds check
        if col in PHYSICAL_BOUNDS:
            bounds = PHYSICAL_BOUNDS[col]
            below = (s < bounds["min"]).sum()
            above = (s > bounds["max"]).sum()
            if below > 0 or above > 0:
                bounds_violations[col] = {
                    "below_min": int(below),
                    "above_max": int(above),
                    "bound_min": bounds["min"],
                    "bound_max": bounds["max"],
                }
                log.warning(f"    ⚠️  Bounds violation {col}: "
                            f"{below} di bawah {bounds['min']}, {above} di atas {bounds['max']}")
            else:
                log.info(f"    ✅  {col}: semua nilai dalam batas fisik")

    # Categorical distribution
    cat_stats = {}
    for col in ["tipe_hari", "musim"]:
        vc = df[col].value_counts().to_dict()
        cat_stats[col] = {k: int(v) for k, v in vc.items()}
        log.info(f"    {col}: {cat_stats[col]}")

    return {
        "numeric": stats,
        "categorical": cat_stats,
        "physical_bounds_violations": bounds_violations,
    }


# ---------------------------------------------------------------------------
# Step 5: Missing value analysis
# ---------------------------------------------------------------------------

def step5_missing_values(df: pd.DataFrame) -> dict:
    _section("STEP 5 — Analisis Missing Values")
    numeric_cols = ["kWh_per_jam", "suhu_jam", "fraksi_beban_normalisasi"]
    results = {}
    overall_pass = True

    for col in numeric_cols:
        n_missing = int(df[col].isna().sum())
        missing_rate = n_missing / len(df)
        pct = round(missing_rate * 100, 4)

        if missing_rate == 0:
            status = "PASS"
            pattern = "N/A (no missing)"
        elif missing_rate <= MAX_MISSING_RATE_TARGET:
            status = "PASS"
            pattern = "MCAR_likely"    # < 5%, perlu Little's test untuk konfirmasi
        elif missing_rate <= MAX_MISSING_RATE_BLOCK:
            status = "WARN"
            pattern = "MAR_possible"   # 5–20%, conditional imputation
        else:
            status = "HOLD"
            pattern = "MNAR_risk"      # > 20%, blokir 7B
            overall_pass = False

        results[col] = {
            "n_missing":      n_missing,
            "missing_rate":   missing_rate,
            "missing_pct":    pct,
            "pattern":        pattern,
            "status":         status,
        }
        log.info(f"    {col:<35}: {n_missing} missing ({pct:.4f}%) → {status}")

    results["overall_pass"] = overall_pass
    return results


# ---------------------------------------------------------------------------
# Step 6: Outlier detection
# ---------------------------------------------------------------------------

def step6_outlier_detection(df: pd.DataFrame) -> dict:
    _section("STEP 6 — Outlier Detection (IQR + Z-Score)")
    cols = ["kWh_per_jam", "suhu_jam", "fraksi_beban_normalisasi"]
    results = {}

    for col in cols:
        s = df[col].dropna()

        # IQR method
        Q1, Q3 = s.quantile(0.25), s.quantile(0.75)
        IQR = Q3 - Q1
        lower_iqr = Q1 - 1.5 * IQR
        upper_iqr = Q3 + 1.5 * IQR
        n_iqr = int(((s < lower_iqr) | (s > upper_iqr)).sum())

        # Z-score method
        z_scores = np.abs((s - s.mean()) / s.std())
        n_zscore = int((z_scores > 3).sum())

        results[col] = {
            "iqr_outliers": n_iqr,
            "iqr_pct":      round(n_iqr / len(s) * 100, 3),
            "iqr_bounds":   {"lower": round(lower_iqr, 3), "upper": round(upper_iqr, 3)},
            "zscore_outliers": n_zscore,
            "zscore_pct":      round(n_zscore / len(s) * 100, 3),
        }
        log.info(f"    {col}: IQR={n_iqr} ({results[col]['iqr_pct']}%), "
                 f"Z-score={n_zscore} ({results[col]['zscore_pct']}%)")

    return results


# ---------------------------------------------------------------------------
# Step 7: Stationarity tests (ADF, KPSS)
# ---------------------------------------------------------------------------

def step7_stationarity(df: pd.DataFrame) -> dict:
    _section("STEP 7 — Uji Stasionaritas (ADF & KPSS)")
    statsmodels = _try_import("statsmodels")
    if statsmodels is None:
        return {"status": "SKIPPED", "reason": "statsmodels not installed"}

    from statsmodels.tsa.stattools import adfuller, kpss

    # Gunakan sample harian (mean per hari) untuk efisiensi komputasi
    df_daily = (
        df.set_index(CANONICAL_TIMESTAMP_COL)["kWh_per_jam"]
          .resample("D").mean()
          .dropna()
    )

    results = {}

    # ADF test
    try:
        adf_result = adfuller(df_daily, autolag="AIC")
        adf_stat, adf_pval = adf_result[0], adf_result[1]
        adf_stationary = adf_pval < 0.05

        results["adf"] = {
            "statistic":   round(float(adf_stat), 4),
            "p_value":     round(float(adf_pval), 6),
            "is_stationary": adf_stationary,
            "interpretation": "Stasioner (tolak H0 unit root)" if adf_stationary
                              else "Non-stasioner (gagal tolak H0)",
        }
        log.info(f"    ADF  : stat={adf_stat:.4f}, p={adf_pval:.6f} → "
                 f"{'STASIONER ✅' if adf_stationary else 'NON-STASIONER ⚠️'}")
    except Exception as e:
        results["adf"] = {"error": str(e)}
        log.warning(f"    ADF gagal: {e}")

    # KPSS test
    try:
        kpss_result = kpss(df_daily, regression="c", nlags="auto")
        kpss_stat, kpss_pval = kpss_result[0], kpss_result[1]
        kpss_stationary = kpss_pval > 0.05   # H0 KPSS = stasioner

        results["kpss"] = {
            "statistic":     round(float(kpss_stat), 4),
            "p_value":       round(float(kpss_pval), 6),
            "is_stationary": kpss_stationary,
            "interpretation": "Stasioner (gagal tolak H0)" if kpss_stationary
                              else "Non-stasioner (tolak H0)",
        }
        log.info(f"    KPSS : stat={kpss_stat:.4f}, p={kpss_pval:.6f} → "
                 f"{'STASIONER ✅' if kpss_stationary else 'NON-STASIONER ⚠️'}")
    except Exception as e:
        results["kpss"] = {"error": str(e)}
        log.warning(f"    KPSS gagal: {e}")

    # Interpretasi gabungan
    adf_s = results.get("adf", {}).get("is_stationary", None)
    kpss_s = results.get("kpss", {}).get("is_stationary", None)
    if adf_s is True and kpss_s is True:
        verdict = "STATIONARY"
    elif adf_s is False and kpss_s is False:
        verdict = "NON_STATIONARY_differencing_required"
    else:
        verdict = "AMBIGUOUS_further_analysis_needed"

    results["verdict"] = verdict
    log.info(f"    Verdict : {verdict}")
    return results


# ---------------------------------------------------------------------------
# Step 8: Split summary
# ---------------------------------------------------------------------------

def step8_split_summary(df: pd.DataFrame) -> dict:
    _section("STEP 8 — Chronological Split Summary")
    df_train, df_val, df_test = chronological_split(df)
    summary = split_summary(df_train, df_val, df_test)

    for split_name, info in summary.items():
        log.info(f"    {split_name:<8}: {info['start']} → {info['end']} "
                 f"({info['n_rows']:,} baris)")

    return summary


# ---------------------------------------------------------------------------
# Step 9: Gate condition evaluation
# ---------------------------------------------------------------------------

def step9_gate_condition(
    ts_result: dict,
    missing_result: dict,
    stat_result: dict,
) -> tuple[str, list]:
    _section("STEP 9 — Gate Condition Evaluation (7A → 7B)")
    violations = []

    # G1: Continuity
    if ts_result.get("continuity_status") != "PASS":
        violations.append(f"G1 FAIL: Gap timestamp {ts_result['gap_rate_pct']}% > threshold {MAX_TIMESTAMP_GAP_RATE*100}%")

    # G2: Missing values
    if not missing_result.get("overall_pass", True):
        for col, info in missing_result.items():
            if isinstance(info, dict) and info.get("status") == "HOLD":
                violations.append(f"G2 FAIL: Missing {col} = {info['missing_pct']}% > 20%")

    # G3: Duplicate timestamps
    if ts_result.get("duplicate_count", 0) > 0:
        violations.append(f"G3 FAIL: {ts_result['duplicate_count']} timestamp duplikat")

    # G4: Stationarity (jika non-stasioner, dokumentasikan — bukan blokir)
    if stat_result.get("verdict") == "NON_STATIONARY_differencing_required":
        log.warning("    ⚠️  G4 WARN: Non-stasioner → differencing diperlukan di 7B (bukan blokir)")

    gate_status = "PASS" if not violations else "HOLD"

    if gate_status == "PASS":
        log.info(f"\n  🟢  GATE 7A → 7B : PASS")
        log.info(f"      Semua kriteria terpenuhi.")
        log.info(f"      Tag git berikutnya: {GIT_TAG_7A_PASS}")
    else:
        log.warning(f"\n  🔴  GATE 7A → 7B : HOLD")
        for v in violations:
            log.warning(f"      {v}")

    return gate_status, violations


# ---------------------------------------------------------------------------
# Step 10: Save canonical CSV
# ---------------------------------------------------------------------------

def step10_save_canonical(df: pd.DataFrame) -> None:
    _section("STEP 10 — Simpan demand_canonical_clean.csv")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(CANONICAL_DATA_PATH, index=False)
    size_kb = CANONICAL_DATA_PATH.stat().st_size / 1024
    log.info(f"✅  Disimpan: {CANONICAL_DATA_PATH}")
    log.info(f"    Ukuran : {size_kb:.1f} KB")
    log.info(f"    Baris  : {len(df):,}")


# ---------------------------------------------------------------------------
# Step 11: Save audit JSON
# ---------------------------------------------------------------------------

def step11_save_audit_json(audit_data: dict) -> None:
    _section("STEP 11 — Simpan audit_7a_statistics.json")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(AUDIT_STATS_PATH, "w") as f:
        json.dump(audit_data, f, indent=2, default=str)
    log.info(f"✅  Disimpan: {AUDIT_STATS_PATH}")


# ---------------------------------------------------------------------------
# Step 12: Generate Markdown report
# ---------------------------------------------------------------------------

def step12_generate_report(audit_data: dict) -> None:
    _section("STEP 12 — Generate report_7a_demand_readiness_audit.md")
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    gate = audit_data["gate_condition"]
    ts   = audit_data["timestamp_continuity"]
    miss = audit_data["missing_values"]
    stat = audit_data["stationarity"]
    split = audit_data["split_summary"]
    desc = audit_data["descriptive_stats"]["numeric"]

    gate_badge = "🟢 **PASS**" if gate["status"] == "PASS" else "🔴 **HOLD**"

    lines = [
        f"# Data Readiness Audit Report — ECOAIMS Tahap 7A",
        f"",
        f"| Metadata | Detail |",
        f"|---|---|",
        f"| **Generated** | {audit_data['generated_at']} |",
        f"| **Dataset** | D_2006_2024.csv |",
        f"| **Gate Status** | {gate_badge} |",
        f"| **Tahap** | 7A → 7B |",
        f"",
        f"---",
        f"",
        f"## 1. Ringkasan Dataset",
        f"",
        f"- **File sumber:** `D_2006_2024.csv`",
        f"- **Periode data:** {ts['min_ts']} hingga {ts['max_ts']}",
        f"- **Total records:** {ts['total_records']:,} baris (hourly)",
        f"- **Gap timestamp:** {ts['gap_count']} ({ts['gap_rate_pct']}%) → Status: `{ts['continuity_status']}`",
        f"- **Duplikat timestamp:** {ts['duplicate_count']}",
        f"",
        f"---",
        f"",
        f"## 2. Statistik Deskriptif",
        f"",
        f"| Variabel | Mean | Std | Min | Max | Skewness |",
        f"|---|---|---|---|---|---|",
    ]

    for col, s in desc.items():
        lines.append(
            f"| `{col}` | {s['mean']} | {s['std']} | {s['min']} | {s['max']} | {s['skewness']} |"
        )

    lines += [
        f"",
        f"---",
        f"",
        f"## 3. Analisis Missing Values",
        f"",
        f"| Variabel | Missing (N) | Missing (%) | Pola | Status |",
        f"|---|---|---|---|---|",
    ]

    for col in ["kWh_per_jam", "suhu_jam", "fraksi_beban_normalisasi"]:
        if col in miss:
            m = miss[col]
            lines.append(
                f"| `{col}` | {m['n_missing']} | {m['missing_pct']}% | {m['pattern']} | `{m['status']}` |"
            )

    adf  = stat.get("adf", {})
    kpss = stat.get("kpss", {})

    lines += [
        f"",
        f"---",
        f"",
        f"## 4. Uji Stasionaritas",
        f"",
        f"| Uji | Statistik | p-value | Stasioner? |",
        f"|---|---|---|---|",
        f"| ADF  | {adf.get('statistic', 'N/A')} | {adf.get('p_value', 'N/A')} | {'Ya ✅' if adf.get('is_stationary') else 'Tidak ⚠️'} |",
        f"| KPSS | {kpss.get('statistic', 'N/A')} | {kpss.get('p_value', 'N/A')} | {'Ya ✅' if kpss.get('is_stationary') else 'Tidak ⚠️'} |",
        f"",
        f"**Verdict:** `{stat.get('verdict', 'N/A')}`",
        f"",
        f"---",
        f"",
        f"## 5. Chronological Split",
        f"",
        f"| Subset | Start | End | Baris |",
        f"|---|---|---|---|",
        f"| Train | {split['train']['start']} | {split['train']['end']} | {split['train']['n_rows']:,} |",
        f"| Val   | {split['val']['start']}   | {split['val']['end']}   | {split['val']['n_rows']:,} |",
        f"| Test  | {split['test']['start']}  | {split['test']['end']}  | {split['test']['n_rows']:,} |",
        f"",
        f"---",
        f"",
        f"## 6. Gate Condition: 7A → 7B",
        f"",
        f"**Status: {gate_badge}**",
        f"",
    ]

    if gate["status"] == "PASS":
        lines += [
            f"Semua kriteria gate terpenuhi. Pipeline Tahap 7B dapat diinisiasi.",
            f"",
            f"```bash",
            f"git tag {audit_data.get('git_tag', 'demand-7a-audit-passed')}",
            f"```",
        ]
    else:
        lines += [f"**Violations:**", f""]
        for v in gate.get("violations", []):
            lines.append(f"- {v}")

    lines += [
        f"",
        f"---",
        f"",
        f"*Laporan ini dihasilkan secara otomatis oleh `scripts/audit/run_audit_7a.py`*  ",
        f"*ECOAIMS — Demand Energy Forecasting Tahap 7A*",
    ]

    AUDIT_7A_PATH.write_text("\n".join(lines))
    log.info(f"✅  Disimpan: {AUDIT_7A_PATH}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    log.info("\n" + "=" * 60)
    log.info("  ECOAIMS — Tahap 7A: Demand Data Readiness Audit")
    log.info("=" * 60)

    # Step 1–2: Load
    df = step1_load_and_validate(RAW_DATA_PATH)
    df = step2_build_timestamp(df)

    # Step 3–8: Analysis
    ts_result      = step3_timestamp_continuity(df)
    desc_result    = step4_descriptive_stats(df)
    missing_result = step5_missing_values(df)
    outlier_result = step6_outlier_detection(df)
    stat_result    = step7_stationarity(df)
    split_result   = step8_split_summary(df)

    # Step 9: Gate evaluation
    gate_status, violations = step9_gate_condition(ts_result, missing_result, stat_result)

    # Aggregate audit data
    audit_data = {
        "generated_at":        datetime.now().isoformat(),
        "dataset":             str(RAW_DATA_PATH.name),
        "gate_condition":      {"status": gate_status, "violations": violations},
        "git_tag":             GIT_TAG_7A_PASS if gate_status == "PASS" else None,
        "timestamp_continuity": ts_result,
        "descriptive_stats":   desc_result,
        "missing_values":      missing_result,
        "outliers":            outlier_result,
        "stationarity":        stat_result,
        "split_summary":       split_result,
        "ashrae_thresholds": {
            "cv_rmse_max": ASHRAE_CV_RMSE_THRESHOLD,
            "nmbe_abs_max": ASHRAE_NMBE_THRESHOLD,
        },
    }

    # Step 10–12: Save artifacts
    step10_save_canonical(df)
    step11_save_audit_json(audit_data)
    step12_generate_report(audit_data)

    # Final summary
    log.info("\n" + "=" * 60)
    log.info(f"  AUDIT 7A SELESAI — Gate: {gate_status}")
    log.info("=" * 60)
    log.info(f"  Artifacts:")
    log.info(f"    ✅  {CANONICAL_DATA_PATH}")
    log.info(f"    ✅  {AUDIT_STATS_PATH}")
    log.info(f"    ✅  {AUDIT_7A_PATH}")

    if gate_status == "PASS":
        log.info(f"\n  🟢  Lanjutkan ke Tahap 7B:")
        log.info(f"      python scripts/train/train_baselines_7b.py")
    else:
        log.warning(f"\n  🔴  HOLD — Selesaikan violations sebelum Tahap 7B:")
        for v in violations:
            log.warning(f"      {v}")
        sys.exit(1)


if __name__ == "__main__":
    main()
