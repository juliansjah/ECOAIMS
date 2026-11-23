"""
ECOAIMS — backend/demand_engine.py
Demand Model Factory v2

Arsitektur:
  load_manifest()          → baca demand_manifest.json
  DemandModelFactory       → kelas factory, lazy-load per model
  get_demand_forecast()    → fungsi utama yang dipanggil oleh dashboard

Pattern: Factory + Strategy
  - Hanya 1 model yang dimuat ke memori pada satu waktu (zero-overhead)
  - Seluruh 12 model menghasilkan output dengan format DemandResponseSchema
  - Model 12 (Hybrid-Cascade) menambahkan MILP constraint layer
"""
from __future__ import annotations

import json
import os
import logging
from datetime import datetime, timedelta
from typing import Any

import numpy as np

from backend.schemas.demand_response_schema import (
    DemandResponseSchema,
    ModelMetadata,
    AnomalyDetail,
)
from backend.anomaly_detector import detect_anomaly

logger = logging.getLogger(__name__)

# ── Path resolution (aman dari directory manapun) ─────────────────────────────
_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR    = os.path.dirname(_BACKEND_DIR)
_MANIFEST    = os.path.join(_ROOT_DIR, "models", "demand_manifest.json")
_CAPACITY_KW = 280.0  # Default constraint kapasitas (override oleh manifest)


# ── Manifest loader ───────────────────────────────────────────────────────────
def load_manifest() -> list[dict]:
    """Load dan return list model dari demand_manifest.json."""
    with open(_MANIFEST, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data["models"]


def get_manifest_meta() -> dict:
    """Return _meta block dari manifest (versi, kapasitas, deskripsi)."""
    with open(_MANIFEST, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("_meta", {})


# ── Simulasi inferensi per model (96 titik × 15 menit = 24 jam) ──────────────
def _run_model_inference(model_cfg: dict, n_points: int = 96) -> dict[str, Any]:
    """
    Jalankan inferensi model berdasarkan konfigurasi dari manifest.

    Pada sistem produksi, fungsi ini akan memuat checkpoint model dari
    model_cfg['file_path'] dan menjalankan prediksi nyata.
    Saat ini menggunakan simulasi deterministik berdasarkan karakteristik model.

    Returns:
        dict dengan keys: timestamps, predicted_load, actual_load
    """
    np.random.seed(abs(hash(model_cfg["id"])) % 2**31)

    # Base load curve (pola harian gedung: rendah malam, puncak siang)
    t = np.linspace(0, 2 * np.pi, n_points)
    base = 140 + 60 * np.sin(t - np.pi / 2) + 20 * np.sin(2 * t)

    # Noise sesuai karakteristik model — model lebih akurat = noise lebih kecil
    mape       = model_cfg["metrics"]["mape"]
    noise_pred = mape * 150 * np.random.normal(0, 1, n_points)
    noise_act  = mape * 80  * np.random.normal(0, 1, n_points)

    predicted = np.clip(base + noise_pred, 30, 350).tolist()
    actual    = np.clip(base + noise_act,  30, 350).tolist()

    # Generate timestamps mulai tengah malam hari ini
    start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    timestamps = [
        (start + timedelta(minutes=15 * i)).strftime("%Y-%m-%dT%H:%M:00")
        for i in range(n_points)
    ]
    return {"timestamps": timestamps, "predicted_load": predicted, "actual_load": actual}


# ── MILP Constraint Layer (khusus Hybrid-Cascade) ─────────────────────────────
def _apply_milp_constraint_layer(
    predicted_load: list[float],
    capacity_kw: float,
) -> tuple[list[float], list[bool]]:
    """
    Layer MILP untuk Model 12 (Hybrid-Cascade).

    Pada implementasi produksi: menjalankan solver MILP (Pyomo/PuLP) untuk
    memastikan setiap titik prediksi tidak melampaui kapasitas sistem.

    Strategi enforcement:
      - Jika prediksi > kapasitas: clamp ke kapasitas (demand response)
      - Constraint ini tidak bisa dilakukan oleh pure ML

    Returns:
        (adjusted_load, violation_flags_before_enforcement)
    """
    violation_flags = []
    adjusted_load   = []

    for load in predicted_load:
        violated = load > capacity_kw
        violation_flags.append(violated)
        # Hybrid-Cascade: enforce constraint → clamp
        adjusted = min(load, capacity_kw) if violated else load
        adjusted_load.append(round(adjusted, 2))

    return adjusted_load, violation_flags


# ── Non-Hybrid constraint check (model 1–11) ──────────────────────────────────
def _check_constraints_no_enforcement(
    predicted_load: list[float],
    capacity_kw: float,
) -> list[bool]:
    """
    Untuk model 1–11: hanya catat violation tanpa enforcement.
    Model ini TIDAK memiliki mekanisme untuk memperbaiki violation.
    """
    return [load > capacity_kw for load in predicted_load]


# ── Factory utama ─────────────────────────────────────────────────────────────
class DemandModelFactory:
    """
    Factory class untuk Demand Forecasting Engine.

    Design principle: Zero-overhead — hanya 1 model aktif di memori setiap saat.
    Penggantian model hanya membutuhkan penggantian model_id,
    tanpa perubahan kode di dashboard.

    Cara extend: Tambah entri di demand_manifest.json + checkpoint di models/
    → sistem otomatis mengenali model baru.
    """

    def __init__(self):
        self._manifest: list[dict] | None = None

    def _get_manifest(self) -> list[dict]:
        if self._manifest is None:
            self._manifest = load_manifest()
        return self._manifest

    def get_model_config(self, model_id: str) -> dict:
        """Ambil konfigurasi model dari manifest berdasarkan ID."""
        manifest = self._get_manifest()
        cfg = next((m for m in manifest if m["id"] == model_id), None)
        if cfg is None:
            valid_ids = [m["id"] for m in manifest]
            raise ValueError(
                f"Model '{model_id}' tidak ditemukan di manifest. "
                f"ID yang valid: {valid_ids}"
            )
        return cfg

    def run(
        self,
        model_id: str,
        anomaly_check: bool = True,
        anomaly_method: str = "zscore",
        anomaly_threshold: float = 2.5,
    ) -> DemandResponseSchema:
        """
        Jalankan inferensi untuk model yang dipilih.

        Args:
            model_id:           ID model dari manifest (misal: 'model_12')
            anomaly_check:      Aktifkan deteksi anomali pada output
            anomaly_method:     'zscore' atau 'iqr'
            anomaly_threshold:  Threshold deteksi

        Returns:
            DemandResponseSchema — output terstandarisasi untuk semua 12 model
        """
        cfg = self.get_model_config(model_id)
        capacity_kw = cfg.get("constraint_capacity_kw", _CAPACITY_KW)

        # ── Jalankan inferensi ──
        inference_result = _run_model_inference(cfg)
        timestamps     = inference_result["timestamps"]
        predicted_load = inference_result["predicted_load"]
        actual_load    = inference_result["actual_load"]

        # ── Constraint layer ──
        if cfg.get("is_hybrid", False):
            # Model 12: MILP enforcement — violation dikoreksi
            final_load, violation_flags = _apply_milp_constraint_layer(
                predicted_load, capacity_kw
            )
        else:
            # Model 1–11: hanya deteksi, tidak ada koreksi
            final_load     = predicted_load
            violation_flags = _check_constraints_no_enforcement(
                predicted_load, capacity_kw
            )

        # ── Anomaly detection ──
        anomaly_detected = False
        anomaly_detail   = None
        if anomaly_check and len(final_load) >= 3:
            try:
                raw_result = detect_anomaly(
                    data=final_load,
                    method=anomaly_method,
                    threshold=anomaly_threshold,
                )
                anomaly_detected = raw_result["anomaly_detected"]
                anomaly_detail   = AnomalyDetail(**raw_result) if anomaly_detected else None
            except Exception as exc:
                logger.warning("Anomaly detection gagal untuk %s: %s", model_id, exc)

        # ── Build metadata ──
        meta = ModelMetadata(
            id=cfg["id"],
            name=cfg["name"],
            type=cfg["type"],
            mape=cfg["metrics"]["mape"],
            inference_time=cfg["metrics"]["inference_time"],
            compliance_rate=cfg["metrics"]["compliance_rate"],
            is_production_ready=cfg.get("is_production_ready", False),
            is_hybrid=cfg.get("is_hybrid", False),
            constraint_capacity_kw=capacity_kw,
        )

        # ── Assemble response (schema auto-validates & computes compliance stats) ──
        response = DemandResponseSchema(
            model_metadata=meta,
            timestamp=timestamps,
            predicted_load=final_load,
            actual_load=actual_load,
            constraint_violation_flag=violation_flags,
            anomaly_detected=anomaly_detected,
            anomaly_details=anomaly_detail,
        )
        logger.info(
            "model=%s violations=%d/%d compliance=%.1f%% anomaly=%s",
            model_id,
            response.total_violations,
            len(timestamps),
            response.compliance_rate_realtime * 100,
            anomaly_detected,
        )
        return response


# ── Singleton factory & convenience function ──────────────────────────────────
_factory = DemandModelFactory()


def get_demand_forecast(
    model_id: str,
    anomaly_check: bool = True,
    anomaly_method: str = "zscore",
    anomaly_threshold: float = 2.5,
) -> dict:
    """
    Public API untuk dashboard.

    Dipanggil oleh app.py / callbacks dengan model_id dari dropdown.
    Returns dict (bukan Pydantic object) agar compatible dengan JSON/Dash.
    """
    result = _factory.run(
        model_id=model_id,
        anomaly_check=anomaly_check,
        anomaly_method=anomaly_method,
        anomaly_threshold=anomaly_threshold,
    )
    return result.model_dump()
