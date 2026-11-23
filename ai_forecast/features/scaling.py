"""
ai_forecast/features/scaling.py
===============================
Pra-pemrosesan fitur untuk model yang TIDAK menerima NaN (Model #5 MLP; MLP/LSTM/Prophet menurut
FEATURE_NAN_POLICY skema): imputer 2.6 (median per jam-dalam-hari) + standardisasi z-score,
keduanya di-fit HANYA dari fold train (setelah split 2.8).

Diletakkan di modul sendiri (bukan di script training) supaya objek yang di-pickle ke bundle
.joblib bisa dimuat kembali dari skrip lain (kalau didefinisikan di script yang dijalankan sebagai
`python -m ...`, pickle menyimpannya sebagai __main__.FeatureScaler dan gagal dimuat di evaluasi).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ai_forecast.features.engineer_features import apply_imputer, fit_imputer

class FeatureScaler:
    """Imputer 2.6 (median per jam, dari train) + standardisasi z-score fitur (dari train)."""

    def __init__(self, feature_cols: list[str]):
        self.feature_cols = list(feature_cols)
        self.imputer = None
        self.mean = None
        self.std = None

    def fit(self, train_features: pd.DataFrame) -> "FeatureScaler":
        X = train_features[self.feature_cols]
        self.imputer = fit_imputer(X)
        filled = apply_imputer(X, self.imputer).to_numpy(dtype=np.float64)
        self.mean = filled.mean(axis=0)
        std = filled.std(axis=0)
        self.std = np.where(std > 1e-8, std, 1.0)
        return self

    def transform(self, features: pd.DataFrame) -> np.ndarray:
        X = apply_imputer(features[self.feature_cols], self.imputer).to_numpy(dtype=np.float64)
        return np.ascontiguousarray((X - self.mean) / self.std)

