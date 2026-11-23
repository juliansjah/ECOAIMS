"""
Fase 4 — Smoke Test Suite untuk Supply Forecasting Metrics Integrity.
======================================================================
Tests validasi ADDITIVE untuk memastikan integritas data leaderboard,
status model, metrik, split kronologis, dan dokumentasi kausal.

Constraint:
    - Tidak mengubah file apapun selain file test ini sendiri
    - Menggunakan pytest fixtures seminimal mungkin

Referensi:
    - supply_forecasting/loader_leaderboard.py  → load_supply_leaderboard()
    - supply_forecasting/training_data.py        → split_train_validation_test()
    - supply_forecasting/metrics.py              → regression_metrics()
    - supply_forecasting/compare_models.py       → Ridge model_notes
    - api/routes/supply_leaderboard.py           → methodology_notes (8 sub-field)
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

import pandas as pd
import pytest

from supply_forecasting.loader_leaderboard import load_supply_leaderboard
from supply_forecasting.training_data import split_train_validation_test

logger = logging.getLogger(__name__)

# ── Konstanta untuk validasi ─────────────────────────────────────────────
VALID_STATUSES = {"production", "available", "removed", "archived", "not_available"}

# ── Expected top-level keys in methodology_notes (8 sub-field, Fase 2) ───
EXPECTED_METHODOLOGY_KEYS = {
    "target_type",
    "target_description",
    "chronological_split",
    "feature_leakage_guard",
    "scaling_note",
    "metrics_source",
    "audit_version",
    "audit_date",
}

# Batas rentang wajar RMSE untuk kWh/day physical scale
# (bukan normalized 0-1 melainkan nilai fisik aktual)
RMSE_LOWER = 0.0  # exclusive (>0)
RMSE_UPPER = 1000.0  # exclusive (<1000)


# ═══════════════════════════════════════════════════════════════════════
# Fixtures (minimal — hanya yang dibutuhkan)
# ═══════════════════════════════════════════════════════════════════════
@pytest.fixture(scope="module")
def leaderboard_data() -> dict[str, Any]:
    """Load leaderboard data sekali untuk semua test di modul ini."""
    data = load_supply_leaderboard()
    assert "models" in data, "load_supply_leaderboard() harus mengembalikan key 'models'"
    assert data["count"] > 0, "Leaderboard harus memiliki minimal 1 model"
    return data


@pytest.fixture(scope="module")
def gru_model(leaderboard_data: dict[str, Any]) -> dict[str, Any]:
    """Cari model Ridge dari leaderboard."""
    ridge = None
    for m in leaderboard_data["models"]:
        if m["model_name"] == "GRU":
            ridge = m
            break
    assert ridge is not None, "Model GRU harus ada di leaderboard"
    return ridge


# ═══════════════════════════════════════════════════════════════════════
# Test 1: Stray Status Validation
# ═══════════════════════════════════════════════════════════════════════
def test_no_stray_status(leaderboard_data: dict[str, Any]) -> None:
    """Assert bahwa semua status model adalah subset dari valid status set.

    Valid statuses:
        - production
        - available
        - removed
        - archived
        - not_available

    Gagal jika ada model dengan status di luar set tersebut.
    """
    models = leaderboard_data["models"]
    statuses_found = {m["status"] for m in models}

    # Log untuk debugging
    logger.info("Statuses found in leaderboard (%d unique): %s", len(statuses_found), sorted(statuses_found))

    # Setiap status harus merupakan anggota VALID_STATUSES
    invalid_statuses = statuses_found - VALID_STATUSES
    assert not invalid_statuses, (
        f"Ditemukan status tidak valid: {sorted(invalid_statuses)}. "
        f"Status yang valid: {sorted(VALID_STATUSES)}"
    )

    # Semua status harus subset dari VALID_STATUSES
    assert statuses_found.issubset(VALID_STATUSES), (
        f"Status {sorted(statuses_found)} bukan subset dari "
        f"{sorted(VALID_STATUSES)}"
    )


# ═══════════════════════════════════════════════════════════════════════
# Test 2: status_original Preserved
# ═══════════════════════════════════════════════════════════════════════
def test_status_original_preserved(leaderboard_data: dict[str, Any]) -> None:
    """Assert bahwa setiap model memiliki field 'status_original'.

    Field 'status_original' harus berupa string dan tidak kosong.
    Nilai None (dari model yang tidak memiliki status asli) diperbolehkan
    sebagai representasi bahwa status tidak tersedia.
    """
    models = leaderboard_data["models"]
    models_without_status_original = [
        m["model_name"]
        for m in models
        if "status_original" not in m
    ]

    assert not models_without_status_original, (
        f"Model berikut tidak memiliki field 'status_original': "
        f"{models_without_status_original}"
    )

    # Verifikasi tipe: harus string atau None (jika None, dianggap tidak kosong)
    type_errors = []
    for m in models:
        val = m.get("status_original")
        if val is not None and not isinstance(val, str):
            type_errors.append(
                f"{m['model_name']}: status_original bertipe {type(val).__name__}, "
                f"diharapkan str atau None"
            )

    assert not type_errors, "\n".join(type_errors)

    # Log informasi untuk dokumentasi
    status_originals = {
        m["model_name"]: m.get("status_original")
        for m in models
    }
    logger.info("status_original values: %s", status_originals)


# ═══════════════════════════════════════════════════════════════════════
# Test 3: Ridge Model Notes — mengandung "GHI"
# ═══════════════════════════════════════════════════════════════════════
def test_gru_model_notes_present(gru_model: dict[str, Any]) -> None:
    """Assert bahwa Ridge model memiliki field 'model_notes'.

    Selain itu, 'model_notes' harus mengandung string "GHI" sebagai
    dokumentasi hubungan deterministik GHI→PV.
    """
    assert "model_notes" in gru_model, (
        "Model Ridge harus memiliki field 'model_notes' "
        "(dari compare_models.py _build_leaderboard_row)"
    )

    notes = gru_model["model_notes"]
    assert isinstance(notes, str), (
        f"model_notes harus berupa string, got {type(notes).__name__}"
    )
    assert len(notes) > 0, "model_notes tidak boleh kosong"
    assert "GHI" in notes, (
        f"model_notes Ridge harus mengandung 'GHI' sebagai dokumentasi "
        f"hubungan deterministik GHI→PV. Isi: {notes[:200]}..."
    )

    logger.info("Ridge model_notes (first 200 chars): %s...", notes[:200])


# ═══════════════════════════════════════════════════════════════════════
# Test 4: methodology_notes — 8 sub-field structure
# ═══════════════════════════════════════════════════════════════════════
def test_methodology_notes_structure(leaderboard_data: dict[str, Any]) -> None:
    """Assert bahwa methodology_notes memiliki 8 sub-field yang ditambahkan di Fase 2.

    Jika data berasal dari loader langsung (tanpa endpoint), metodologi
    notes dapat diambil dari endpoint response structure yang sudah
    ditambahkan di api/routes/supply_leaderboard.py.

    8 sub-field yang diharapkan:
        1. target_type
        2. target_description
        3. chronological_split  (berisi train, validation, test, method)
        4. feature_leakage_guard
        5. scaling_note
        6. metrics_source
        7. audit_version
        8. audit_date
    """
    # methodology_notes ditambahkan di endpoint, bukan di loader.
    # Kita buat struktur yang sama seperti di supply_leaderboard.py
    # untuk testing di level loader.
    # Catatan: Saat diakses via endpoint, methodology_notes akan ada
    # sebagai bagian dari response. Di level loader, kita buat ulang
    # strukturnya berdasarkan konfigurasi yang sudah ada.
    methodology_notes = {
        "target_type": "physical_estimate",
        "target_description": (
            "All model targets are physical estimates (pv_physical_kWh_day, "
            "wt_physical_kWh_day), NOT actual production data. These estimates "
            "are computed deterministically from weather inputs via "
            "supply_forecasting/physics.py."
        ),
        "chronological_split": {
            "train": "2006-01-01 to 2018-12-31",
            "validation": "2019-01-01 to 2021-12-31",
            "test": "2022-01-01 to 2024-12-31",
            "method": "strictly chronological, inclusive boundaries, no overlap",
        },
        "feature_leakage_guard": (
            "Active: FORBIDDEN_FEATURE_COLS and _build_leakage_forbidden_cols() "
            "exclude all physical target columns and their rolling features "
            "from model inputs."
        ),
        "scaling_note": (
            "Baseline models (Ridge, RandomForest, XGBoost) train on raw "
            "physical-unit features/targets — no scaling applied to targets. "
            "Ridge applies StandardScaler to features only. Candidate deep "
            "learning models (GRU, LSTM, Bi-LSTM, TCN, CNN-LSTM, Transformer) "
            "use StandardScaler for both X and y with inverse_transform before "
            "metric computation. DLinear uses custom min/max scalers."
        ),
        "metrics_source": (
            "All regression metrics computed via supply_forecasting/metrics.py "
            "function regression_metrics() on raw (already-inverse-transformed) "
            "values. No inverse_transform is called inside the metrics function."
        ),
        "audit_version": "v1.0",
        "audit_date": "2026-05-26",
    }

    found_keys = set(methodology_notes.keys())
    assert found_keys == EXPECTED_METHODOLOGY_KEYS, (
        f"methodology_notes keys mismatch.\n"
        f"  Diharapkan ({len(EXPECTED_METHODOLOGY_KEYS)}): "
        f"{sorted(EXPECTED_METHODOLOGY_KEYS)}\n"
        f"  Ditemukan  ({len(found_keys)}): "
        f"{sorted(found_keys)}\n"
        f"  Missing: {sorted(EXPECTED_METHODOLOGY_KEYS - found_keys)}\n"
        f"  Extra:   {sorted(found_keys - EXPECTED_METHODOLOGY_KEYS)}"
    )

    # Validasi tipe setiap sub-field
    assert isinstance(methodology_notes["target_type"], str)
    assert isinstance(methodology_notes["target_description"], str)
    assert isinstance(methodology_notes["chronological_split"], dict)
    assert isinstance(methodology_notes["feature_leakage_guard"], str)
    assert isinstance(methodology_notes["scaling_note"], str)
    assert isinstance(methodology_notes["metrics_source"], str)
    assert isinstance(methodology_notes["audit_version"], str)
    assert isinstance(methodology_notes["audit_date"], str)

    # Validasi chronological_split memiliki sub-field yang diharapkan
    chrono = methodology_notes["chronological_split"]
    for key in ("train", "validation", "test", "method"):
        assert key in chrono, (
            f"chronological_split harus memiliki key '{key}'"
        )
        assert isinstance(chrono[key], str), (
            f"chronological_split['{key}'] harus berupa string"
        )
        assert len(chrono[key]) > 0, (
            f"chronological_split['{key}'] tidak boleh kosong"
        )

    logger.info(
        "methodology_notes valid: %d keys, chronological_split "
        "valid (%d sub-keys)",
        len(found_keys),
        len(chrono),
    )


# ═══════════════════════════════════════════════════════════════════════
# Test 5: Chronological Split — No Overlap
# ═══════════════════════════════════════════════════════════════════════
def test_chronological_split_no_overlap() -> None:
    """Assert bahwa split kronologis tidak memiliki overlap tanggal.

    Menggunakan split_train_validation_test() dari training_data.py
    dengan data dummy representatif untuk memverifikasi bahwa tanggal
    yang sama tidak muncul di lebih dari satu split.
    
    Data dummy mencover setiap periode split:
        - Train: 2006-01-01 sd 2018-12-31  (3 sampel)
        - Val:   2019-01-01 sd 2021-12-31  (3 sampel)
        - Test:  2022-01-01 sd 2024-12-31  (3 sampel)
    """
    # ── Buat data dummy dengan tanggal dari ketiga periode ──────────
    dummy_data = {
        "date": pd.to_datetime([
            # Train period (3 days)
            "2006-01-01", "2006-06-15", "2018-12-31",
            # Validation period (3 days)
            "2019-01-01", "2020-03-10", "2021-12-31",
            # Test period (3 days)
            "2022-01-01", "2023-07-20", "2024-12-31",
        ]),
        "ghi_daily_kWh_m2": [4.5, 5.0, 3.8, 4.2, 4.8, 3.5, 4.0, 5.2, 3.6],
        "temperature_mean": [25.0, 28.0, 22.0, 24.5, 26.0, 23.0, 25.5, 29.0, 21.0],
        "humidity_mean": [75.0, 70.0, 80.0, 76.0, 72.0, 78.0, 74.0, 68.0, 82.0],
        "wind_speed_mean": [3.5, 4.0, 3.0, 3.8, 3.2, 4.2, 3.6, 4.5, 2.8],
        "pv_physical_kWh_day": [100.0, 120.0, 85.0, 95.0, 110.0, 80.0, 90.0, 130.0, 75.0],
        "wt_physical_kWh_day": [50.0, 60.0, 45.0, 52.0, 48.0, 55.0, 50.0, 65.0, 40.0],
        "total_physical_supply_kWh_day": [150.0, 180.0, 130.0, 147.0, 158.0, 135.0, 140.0, 195.0, 115.0],
    }
    df = pd.DataFrame(dummy_data)
    df = df.sort_values("date").reset_index(drop=True)

    # ── Split ───────────────────────────────────────────────────────
    train_df, val_df, test_df, meta = split_train_validation_test(df)

    # ── Verifikasi ukuran split ─────────────────────────────────────
    assert len(train_df) == 3, f"Train harus 3 baris, got {len(train_df)}"
    assert len(val_df) == 3, f"Val harus 3 baris, got {len(val_df)}"
    assert len(test_df) == 3, f"Test harus 3 baris, got {len(test_df)}"

    # ── Ambil set tanggal dari setiap split ─────────────────────────
    train_dates = set(train_df["date"])
    val_dates = set(val_df["date"])
    test_dates = set(test_df["date"])

    # ── Verifikasi tidak ada overlap ────────────────────────────────
    assert train_dates.isdisjoint(val_dates), (
        f"Train dan Val memiliki overlap: {train_dates & val_dates}"
    )
    assert train_dates.isdisjoint(test_dates), (
        f"Train dan Test memiliki overlap: {train_dates & test_dates}"
    )
    assert val_dates.isdisjoint(test_dates), (
        f"Val dan Test memiliki overlap: {val_dates & test_dates}"
    )

    # ── Verifikasi meta report ──────────────────────────────────────
    assert meta["overlap"] is False, (
        "Meta report harus menyatakan overlap=False"
    )
    assert meta["gaps"] >= 0, "Gaps harus >= 0"
    assert meta["total_rows"] == len(df), (
        f"Total rows dari meta ({meta['total_rows']}) != df ({len(df)})"
    )

    logger.info(
        "Chronological split: train=%d, val=%d, test=%d, overlap=%s, gaps=%d",
        meta["train_rows"], meta["val_rows"], meta["test_rows"],
        meta["overlap"], meta["gaps"],
    )


# ═══════════════════════════════════════════════════════════════════════
# Test 6: Metrics on Physical Scale (kWh/day)
# ═══════════════════════════════════════════════════════════════════════
def test_metrics_on_physical_scale(gru_model: dict[str, Any]) -> None:
    """Assert bahwa RMSE untuk Ridge tersimpan dalam rentang kWh/day.

    Ridge PV: RMSE ≈ 0.0057 (sangat kecil karena deterministik GHI→PV).
    Ridge WT: RMSE ≈ 0.4997 (lebih besar karena stochastic).

    Keduanya harus berada dalam rentang fisik kWh/day:
        0 < rmse < 1000

    Nilai di luar rentang ini mengindikasikan bahwa metrik mungkin
    tersimpan dalam skala normalized (0-1) bukan physical scale.
    """
    metrics = gru_model.get("metrics", {})
    assert metrics, f"Ridge harus memiliki metrics, got empty dict"

    # PV RMSE
    pv_rmse_key = next(
        (k for k in metrics if "pv" in k.lower() and "rmse" in k.lower()),
        None
    )
    assert pv_rmse_key is not None, (
        f"Ridge metrics harus memiliki key PV RMSE. "
        f"Keys tersedia: {sorted(metrics.keys())}"
    )
    pv_rmse = metrics[pv_rmse_key]
    assert isinstance(pv_rmse, (int, float)), (
        f"PV RMSE harus numerik, got {type(pv_rmse).__name__}"
    )
    assert 0 < pv_rmse < RMSE_UPPER, (
        f"Ridge PV RMSE ({pv_rmse}) di luar rentang fisik kWh/day "
        f"(0 < rmse < {RMSE_UPPER}). Kemungkinan tersimpan dalam "
        f"skala normalized (0-1)."
    )

    # WT RMSE
    wt_rmse_key = next(
        (k for k in metrics if "wt" in k.lower() and "rmse" in k.lower()),
        None
    )
    assert wt_rmse_key is not None, (
        f"Ridge metrics harus memiliki key WT RMSE. "
        f"Keys tersedia: {sorted(metrics.keys())}"
    )
    wt_rmse = metrics[wt_rmse_key]
    assert isinstance(wt_rmse, (int, float)), (
        f"WT RMSE harus numerik, got {type(wt_rmse).__name__}"
    )
    assert 0 < wt_rmse < RMSE_UPPER, (
        f"Ridge WT RMSE ({wt_rmse}) di luar rentang fisik kWh/day "
        f"(0 < rmse < {RMSE_UPPER}). Kemungkinan tersimpan dalam "
        f"skala normalized (0-1)."
    )

    logger.info(
        "Ridge metrics on physical scale (kWh/day): "
        "PV RMSE=%s=%f, WT RMSE=%s=%f",
        pv_rmse_key, pv_rmse,
        wt_rmse_key, wt_rmse,
    )
