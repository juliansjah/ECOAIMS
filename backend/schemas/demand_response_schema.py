"""
ECOAIMS — backend/schemas/demand_response_schema.py
Kontrak data output standar untuk seluruh 12 model Demand Forecasting.

Semua model WAJIB menghasilkan output yang conform dengan schema ini
sebelum data dikirim ke frontend/dashboard.
"""
from __future__ import annotations

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, field_validator, model_validator


class ModelMetadata(BaseModel):
    """Metadata model yang aktif saat inferensi."""
    id: str = Field(..., description="ID unik model dari manifest")
    name: str = Field(..., description="Nama deskriptif model")
    type: str = Field(..., description="Tipe model: Statistical/ML/Deep Learning/Hybrid")
    mape: float = Field(..., ge=0.0, le=1.0, description="MAPE dari evaluasi historis")
    inference_time: float = Field(..., ge=0.0, description="Waktu inferensi dalam detik")
    compliance_rate: float = Field(..., ge=0.0, le=1.0,
                                   description="Tingkat kepatuhan terhadap constraint operasional (0–1)")
    is_production_ready: bool = Field(..., description="True hanya untuk Hybrid-Cascade")
    is_hybrid: bool = Field(default=False, description="True jika model memiliki MILP layer")
    constraint_capacity_kw: float = Field(default=280.0,
                                          description="Batas kapasitas operasional dalam kW")


class ConstraintStatus(BaseModel):
    """Status constraint per titik waktu."""
    timestamp: str = Field(..., description="Timestamp ISO 8601")
    predicted_load_kw: float = Field(..., description="Beban prediksi dalam kW")
    capacity_limit_kw: float = Field(..., description="Batas kapasitas sistem")
    violation: bool = Field(..., description="True jika prediksi melampaui batas kapasitas")
    violation_margin_kw: float = Field(default=0.0,
                                       description="Selisih pelanggaran dalam kW (0 jika tidak melanggar)")

    @model_validator(mode="after")
    def compute_violation_margin(self) -> "ConstraintStatus":
        if self.violation:
            self.violation_margin_kw = max(
                0.0, self.predicted_load_kw - self.capacity_limit_kw
            )
        return self


class AnomalyDetail(BaseModel):
    """Detail hasil deteksi anomali dari anomaly_detector.py."""
    anomaly_detected: bool
    anomaly_indices: List[int] = Field(default_factory=list)
    anomaly_values: List[float] = Field(default_factory=list)
    method_used: str = Field(default="zscore")
    statistics: Dict[str, float] = Field(default_factory=dict)


class DemandResponseSchema(BaseModel):
    """
    Kontrak data output standar — WAJIB dipatuhi oleh semua 12 model.

    Frontend dashboard membaca schema ini. Jika ada field yang hilang,
    grafik akan error. Gunakan schema ini sebagai satu-satunya sumber
    kebenaran format data antara backend dan frontend.
    """
    # ── Identitas respons ──────────────────────────────────────────────────
    model_metadata: ModelMetadata = Field(
        ..., description="Metadata model yang menghasilkan prediksi ini"
    )

    # ── Data time-series prediksi ──────────────────────────────────────────
    timestamp: List[str] = Field(
        ..., min_length=1,
        description="Array timestamp ISO 8601 dengan interval 15 menit (96 titik/hari)"
    )
    predicted_load: List[float] = Field(
        ..., min_length=1,
        description="Array beban prediksi dalam kW (harus sejajar dengan timestamp)"
    )
    actual_load: Optional[List[float]] = Field(
        default=None,
        description="Array beban aktual dalam kW (tersedia jika data historis ada)"
    )

    # ── Constraint & compliance ────────────────────────────────────────────
    constraint_violation_flag: List[bool] = Field(
        ..., min_length=1,
        description="Array boolean — True jika prediksi melanggar kapasitas"
    )
    constraint_details: Optional[List[ConstraintStatus]] = Field(
        default=None,
        description="Detail constraint per titik waktu (opsional, untuk drill-down)"
    )
    total_violations: int = Field(
        default=0, ge=0,
        description="Jumlah total titik waktu yang melanggar constraint"
    )
    compliance_rate_realtime: float = Field(
        default=1.0, ge=0.0, le=1.0,
        description="Compliance rate pada run saat ini (bisa berbeda dari metrik historis)"
    )

    # ── Anomali ───────────────────────────────────────────────────────────
    anomaly_detected: bool = Field(
        default=False,
        description="True jika anomali terdeteksi pada data prediksi"
    )
    anomaly_details: Optional[AnomalyDetail] = Field(
        default=None,
        description="Detail anomali (hanya ada jika anomaly_detected=True)"
    )

    # ── Confidence ────────────────────────────────────────────────────────
    confidence_score: Optional[float] = Field(
        default=None, ge=0.0, le=1.0,
        description="Skor kepercayaan prediksi (opsional, dari model yang mendukung)"
    )

    # ── Validators ────────────────────────────────────────────────────────
    @field_validator("predicted_load")
    @classmethod
    def validate_non_negative_load(cls, v: List[float]) -> List[float]:
        if any(x < 0 for x in v):
            raise ValueError("predicted_load tidak boleh bernilai negatif")
        return v

    @model_validator(mode="after")
    def validate_array_lengths(self) -> "DemandResponseSchema":
        n = len(self.timestamp)
        if len(self.predicted_load) != n:
            raise ValueError(
                f"Panjang predicted_load ({len(self.predicted_load)}) "
                f"harus sama dengan timestamp ({n})"
            )
        if len(self.constraint_violation_flag) != n:
            raise ValueError(
                f"Panjang constraint_violation_flag ({len(self.constraint_violation_flag)}) "
                f"harus sama dengan timestamp ({n})"
            )
        if self.actual_load is not None and len(self.actual_load) != n:
            raise ValueError(
                f"Panjang actual_load ({len(self.actual_load)}) "
                f"harus sama dengan timestamp ({n})"
            )
        return self

    @model_validator(mode="after")
    def compute_compliance_stats(self) -> "DemandResponseSchema":
        """Auto-hitung total_violations dan compliance_rate_realtime."""
        violations = sum(self.constraint_violation_flag)
        self.total_violations = violations
        n = len(self.constraint_violation_flag)
        self.compliance_rate_realtime = (n - violations) / n if n > 0 else 1.0
        return self
