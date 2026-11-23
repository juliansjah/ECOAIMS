"""
Konfigurasi Modul Forecasting Supply (PV & WT)
================================================

Modul ini menyediakan konfigurasi default untuk:
  1. Path data (CSV S_2006_2024.csv dan output artifacts)
  2. Mapping kolom CSV sumber daya (NASA POWER / AWS)
  3. Parameter fisik PV (Photovoltaic)
  4. Parameter fisik WT (Wind Turbine)

Semua nilai dapat di-override saat runtime via SupplyConfig(..., param=value).
"""

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class SupplyConfig:
    # ── Path default ──────────────────────────────────────────────────────
    data_path: str = "S_2006_2024.csv"
    output_dir: str = "supply_forecasting/artifacts"

    # ── Mapping kolom CSV ─────────────────────────────────────────────────
    year_col: str = "YEAR"
    month_col: str = "MO"
    day_col: str = "DY"
    hour_col: str = "HR"

    # Kolom sumber daya NASA / AWS
    ghi_col: str = "ALLSKY_SFC_SW_DWN"
    temp_col: str = "T2M"
    humidity_col: str = "RH2M"
    wind_col: str = "WS10M"

    # ── Parameter default PV ──────────────────────────────────────────────
    pv_capacity_kwp: float = 50.0
    performance_ratio: float = 0.78
    inverter_efficiency: float = 0.96
    loss_factor: float = 0.95

    # ── Parameter default WT ──────────────────────────────────────────────
    wt_capacity_kw: float = 20.0
    hub_height_m: float = 30.0
    wind_reference_height_m: float = 10.0
    alpha: float = 0.14
    cut_in_speed: float = 3.0
    rated_speed: float = 12.0
    cut_out_speed: float = 25.0

    # ── Split date boundaries (YYYY-MM-DD) ────────────────────────────────
    train_end: str = "2018-12-31 23:00:00"
    val_end: str = "2021-12-31 23:00:00"

    # ── Derived path helpers ──────────────────────────────────────────────
    @property
    def output_path(self) -> Path:
        return Path(self.output_dir)

    @property
    def data_filepath(self) -> Path:
        return Path(self.data_path)


# Singleton instance untuk импорт cepat
DEFAULT_CONFIG = SupplyConfig()