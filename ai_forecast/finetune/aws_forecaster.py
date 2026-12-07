"""
Peramal suhu luar operasional: model dasar NASA + koreksi sisa AWS + pilihan hibrida per horizon.

Dipakai jalur L0 (shadow.run_l0 --temp-forecast aws_finetuned). Hanya data <= t0 yang dipakai:
fitur baris t0 dibangun dari lag/rolling masa lalu, baseline hibrida = nilai 24 jam sebelum jam target.
"""
from __future__ import annotations

try:  # Windows: torch sebelum numpy/pandas (lihat aws_finetune.py)
    import torch  # noqa: F401
except Exception:
    pass

import importlib
from pathlib import Path

import joblib
import warnings

import numpy as np
import pandas as pd

from ai_forecast.finetune.aws_finetune import ARTIFACTS, load_aws_source
from ai_forecast.features.forecast_schema import TARGETS, target_columns


class AWSFineTunedForecaster:
    def __init__(self, aws_csv, nasa_csv=None, model_name: str = "model5_mlp", task: str = "dayahead",
                 base_root=ARTIFACTS, finetune_dir=ARTIFACTS / "finetune_aws", model_module=None):
        from ai_forecast.features.targets import build_dataset

        self.model_name, self.task = model_name, task
        self.name = f"{model_name} fine-tuning AWS + hibrida ({task})"
        self.mod = model_module or importlib.import_module(f"ai_forecast.models.{model_name}")
        ext = getattr(self.mod, "BUNDLE_EXT", ".joblib")
        loader = getattr(self.mod, "load_bundle", joblib.load)
        self.bundle = loader(Path(base_root) / model_name / f"{task}_temp{ext}")
        ft = joblib.load(Path(finetune_dir) / f"{model_name}_{task}_temp_residual.joblib")
        self.residual, self.choice = ft["residual_models"], ft.get("hybrid_choice", {})
        src, _ = load_aws_source(aws_csv, nasa_csv)
        self.series = src[TARGETS["temp"].column]
        self.data = build_dataset(src, task, "temp")
        self.fcols = self.bundle["feature_cols"]
        self.tcols = target_columns(task, "temp")

    def forecast_from(self, t0: pd.Timestamp) -> pd.Series:
        """Ramalan jam t0+1 .. t0+H (t0 dibulatkan ke bawah ke jam penuh)."""
        t0 = pd.Timestamp(t0).floor("h")
        if t0 not in self.data.index:
            raise KeyError(f"tidak ada fitur AWS untuk {t0}")
        row = self.data.loc[[t0]]
        if getattr(self.mod, "USES_HISTORY", False):
            base = self.mod.predict(self.bundle, row, history=self.data.loc[:t0 - pd.Timedelta(hours=1)].tail(96))
        else:
            base = self.mod.predict(self.bundle, row)
        X = np.column_stack([row[self.fcols].to_numpy(float), np.zeros((1, 1))])
        out = {}
        for k, col in enumerate(self.tcols, start=1):
            tgt = t0 + pd.Timedelta(hours=k)
            b = float(base[col].iloc[0])
            X[0, -1] = b
            with warnings.catch_warnings():  # sisa LightGBM dilatih dari array, peringatan nama fitur tidak relevan
                warnings.filterwarnings("ignore", message="X does not have valid feature names")
                model_val = b + float(self.residual[col].predict(X)[0])
            if self.choice.get(col, "model") == "baseline":
                naive = self.series.get(tgt - pd.Timedelta(hours=24), np.nan)
                out[tgt] = float(naive) if np.isfinite(naive) else model_val
            else:
                out[tgt] = model_val
        return pd.Series(out)

    def __call__(self, t0, steps) -> pd.Series:
        return self.forecast_from(t0).reindex(pd.DatetimeIndex(steps))
