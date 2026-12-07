"""
Peramal suhu luar dari model yang dilatih dengan NASA POWER, dengan masukan NASA POWER terbaru.

Dipakai jalur L0/L1 setelah data AWS berhenti (8 Nov 2026):
    python -m shadow.run_l0 ... --weather S_2025_2026_ekstensi.csv --temp-forecast nasa_model

Hanya data <= t0 yang dipakai (fitur baris t0 dibangun dari lag/rolling masa lalu).
Radiasi NASA tertunda (5-7 hari, kadang lebih lama). Radiasi cerah yang kosong diisi rumus Haurwitz
(dihitung dari posisi matahari, tidak bocor), radiasi aktual yang kosong diisi imputer median per jam
bawaan model.
"""
from __future__ import annotations

import importlib
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from ai_forecast.features.forecast_schema import load_temp_series_nasa, target_columns

ARTIFACTS = Path(__file__).resolve().parent / "artifacts"


def nasa_source(nasa_csv) -> pd.DataFrame:
    """CSV NASA (format S_2025_2026_ekstensi) -> sumber fitur, radiasi cerah kosong diisi Haurwitz."""
    from ai_forecast.finetune.aws_finetune import _clear_sky_ghi

    src = load_temp_series_nasa(nasa_csv)
    col = "CLRSKY_SFC_SW_DWN"
    if col in src and src[col].isna().any():
        miss = src[col].isna().to_numpy()
        src.loc[miss, col] = _clear_sky_ghi(src.index[miss])
    return src


class NASAForecaster:
    def __init__(self, nasa_csv, model_name: str = "model5_mlp", task: str = "dayahead",
                 base_root=ARTIFACTS, model_module=None):
        from ai_forecast.features.targets import build_dataset

        if "lstm" in model_name:          # hanya model LSTM yang butuh torch; MLP memakai scikit-learn
            import torch  # noqa: F401
        self.model_name, self.task = model_name, task
        self.name = f"{model_name} NASA ({task})"
        self.mod = model_module or importlib.import_module(f"ai_forecast.models.{model_name}")
        ext = getattr(self.mod, "BUNDLE_EXT", ".joblib")
        loader = getattr(self.mod, "load_bundle", joblib.load)
        self.bundle = loader(Path(base_root) / model_name / f"{task}_temp{ext}")
        self.data = build_dataset(nasa_source(nasa_csv), task, "temp")
        self.fcols = self.bundle["feature_cols"]
        self.tcols = target_columns(task, "temp")

    def forecast_from(self, t0: pd.Timestamp) -> pd.Series:
        """Ramalan jam t0+1 .. t0+H (t0 dibulatkan ke bawah ke jam penuh)."""
        t0 = pd.Timestamp(t0).floor("h")
        if t0 not in self.data.index:
            raise KeyError(f"tidak ada fitur NASA untuk {t0}")
        row = self.data.loc[[t0]]
        if getattr(self.mod, "USES_HISTORY", False):
            pred = self.mod.predict(self.bundle, row, history=self.data.loc[:t0 - pd.Timedelta(hours=1)].tail(96))
        else:
            pred = self.mod.predict(self.bundle, row)
        return pd.Series({t0 + pd.Timedelta(hours=k): float(pred[col].iloc[0])
                          for k, col in enumerate(self.tcols, start=1) if col in pred})

    def __call__(self, t0, steps) -> pd.Series:
        return self.forecast_from(t0).reindex(pd.DatetimeIndex(steps))
