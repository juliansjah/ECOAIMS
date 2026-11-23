"""
ai_forecast/features/sequences.py
=================================
Item 2.13 tracker: "MODEL #3 (LSTM/GRU) -- siapkan windowing time-series".

Model sequence (LSTM/GRU, item 2.14) butuh input berbentuk JENDELA WAKTU: `window` jam
data ke belakang (termasuk t0) menjadi SATU sampel, yaitu array 3 dimensi
(samples, timesteps, fitur). Modul ini mengubah DataFrame hasil `prepare_splits`
(fitur 2.6 + target 2.7 + split 2.8 -- data yang IDENTIK dengan Model #1/#2) menjadi
bentuk itu, tanpa membuat fitur baru.

    from ai_forecast.features.datasets import prepare_splits
    from ai_forecast.features.sequences import fit_sequence_scaler, build_sequences
    ds = prepare_splits("dayahead", "temp")
    scaler = fit_sequence_scaler(ds.train, ds.feature_cols, ds.target_cols)        # train SAJA
    seq_tr = build_sequences(ds.train, ds.feature_cols, ds.target_cols, window=24, scaler=scaler)
    seq_va = build_sequences(ds.val, ds.feature_cols, ds.target_cols, window=24, scaler=scaler,
                             history=ds.train)
    seq_tr.X.shape   # (samples, 24, n_fitur)   seq_tr.Y.shape -> (samples, n_horizon)

Aturan (sama dengan model lain, supaya adil dibandingkan):
    - Fitur per timestep = feature_columns(task, variable) dari skema 2.4/2.5, urutan tetap.
      Tidak ada fitur tambahan; LSTM hanya melihat `window` baris fitur yang sama dengan
      yang dilihat XGBoost/LightGBM pada satu baris.
    - Timestep = JAM, bukan baris. Fold hasil split bisa punya jam yang hilang (lt2 nowcast:
      baris t0 yang semua targetnya NaN dibuang di build_dataset). Jendela disusun di index
      jam-an KONTINU, jam yang hilang -> NaN -> diimputasi (lihat bawah). Jadi jendela
      [t0-23 .. t0] selalu persis 24 jam berurutan.
    - Imputasi & skala (standardisasi z-score) di-fit HANYA dari fold train
      (fit_imputer 2.6 + mean/std train). Fold val/test hanya di-transform.
    - Target = kolom y_<var>_hHH dari 2.7 (NaN TETAP NaN -> mask per horizon, sama dengan
      TARGET_NAN_POLICY). Target ikut distandardisasi dengan mean/std variabel di train
      supaya loss LSTM stabil; kembalikan ke satuan asli dengan inverse_transform_targets().
    - Anti-leakage: jendela hanya berisi jam <= t0 (riwayat). Jam sebelum awal fold boleh
      diambil dari fold sebelumnya lewat argumen `history` (train untuk val, train+val untuk
      test) -- itu observasi masa LALU, sama seperti fitur lag Model #1/#2 yang juga melihat
      jam sebelum batas fold. Jam yang tidak tersedia (awal data / baris embargo 2.8 yang
      dibuang) diisi imputer; jumlahnya dicatat di `n_padded`.

Fungsi `buat_sequence` = alias `build_sequences` (nama sesuai tracker 2.13).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from ai_forecast.features.engineer_features import apply_imputer, fit_imputer
from ai_forecast.features.forecast_schema import FREQ

DEFAULT_WINDOW = 24  # jam ke belakang per sampel (tracker 2.13: window=24)


# ---------------------------------------------------------------------------
# Scaler (fit dari train saja)
# ---------------------------------------------------------------------------
@dataclass
class SequenceScaler:
    """Imputer (2.6) + standardisasi fitur & target, dipelajari HANYA dari fold train.
    Bisa di-pickle (joblib) bersama model."""

    feature_cols: list[str]
    target_cols: list[str]
    imputer: dict
    x_mean: np.ndarray            # (n_fitur,)
    x_std: np.ndarray             # (n_fitur,), std 0 -> 1
    y_mean: float
    y_std: float
    n_train_rows: int = 0

    def transform_features(self, features: pd.DataFrame) -> np.ndarray:
        """DataFrame fitur (index jam-an) -> array float32 (T, n_fitur) tanpa NaN, ter-standardisasi."""
        X = apply_imputer(features[self.feature_cols], self.imputer)
        arr = (X.to_numpy(dtype=np.float64) - self.x_mean) / self.x_std
        return np.ascontiguousarray(arr, dtype=np.float32)

    def transform_targets(self, Y) -> np.ndarray:
        """Target (DataFrame/array) -> float32 ter-standardisasi; NaN dibiarkan NaN."""
        return np.asarray((np.asarray(Y, dtype=np.float64) - self.y_mean) / self.y_std, dtype=np.float32)

    def inverse_transform_targets(self, Y_scaled) -> np.ndarray:
        """Kebalikan transform_targets -> satuan asli (°C / kW), float64."""
        return np.asarray(Y_scaled, dtype=np.float64) * self.y_std + self.y_mean


def fit_sequence_scaler(train: pd.DataFrame, feature_cols: list[str], target_cols: list[str]) -> SequenceScaler:
    """Pelajari imputer + mean/std fitur + mean/std target dari fold TRAIN saja.

    Panggil SETELAH split_data (2.8). Jangan pernah memberi fold val/test ke fungsi ini.
    """
    feats = train[feature_cols]
    imputer = fit_imputer(feats)
    filled = apply_imputer(feats, imputer).to_numpy(dtype=np.float64)
    x_mean = filled.mean(axis=0)
    x_std = filled.std(axis=0)
    x_std = np.where(x_std > 1e-8, x_std, 1.0)  # fitur konstan (mis. is_holiday semua 0)
    y = train[target_cols].to_numpy(dtype=np.float64)
    if not np.isfinite(y).any():
        raise ValueError("semua target train NaN; tidak bisa fit scaler")
    y_mean = float(np.nanmean(y))
    y_std = float(np.nanstd(y))
    if not y_std > 1e-8:
        y_std = 1.0
    return SequenceScaler(list(feature_cols), list(target_cols), imputer, x_mean, x_std,
                          y_mean, y_std, n_train_rows=int(len(train)))


# ---------------------------------------------------------------------------
# Windowing
# ---------------------------------------------------------------------------
@dataclass
class SequenceData:
    """Hasil windowing satu fold.

    Jendela TIDAK langsung dimaterialisasi semuanya (NASA train: 113.928 x 24 x 46 float32
    ~ 500 MB). `matrix` menyimpan fitur jam-an kontinu (T, n_fitur) sekali saja; `pos`
    adalah posisi t0 tiap sampel di `matrix`. Ambil batch dengan `batch(idx)`, atau
    seluruhnya lewat properti `X` (materialisasi penuh, dipakai di data kecil / test).
    """

    matrix: np.ndarray          # (T, n_fitur) float32 kontinu per jam, sudah imputasi+skala
    times: pd.DatetimeIndex     # jam tiap baris matrix (panjang T)
    pos: np.ndarray             # (n,) posisi baris t0 sampel ke-i di matrix
    window: int
    Y: np.ndarray               # (n, n_horizon) float32 target (ter-skala bila scaler ada), NaN dibiarkan
    Y_raw: np.ndarray           # (n, n_horizon) float64 target satuan asli, NaN dibiarkan
    mask: np.ndarray            # (n, n_horizon) bool, True = target terukur
    t0: pd.DatetimeIndex        # (n,) jam ramalan dibuat (= index fold)
    feature_cols: list[str]
    target_cols: list[str]
    n_padded: int = 0           # sampel yang jendelanya menjangkau jam sebelum data tersedia
    notes: list[str] = field(default_factory=list)

    def __len__(self) -> int:
        return int(len(self.pos))

    @property
    def n_features(self) -> int:
        return int(self.matrix.shape[1])

    @property
    def n_horizons(self) -> int:
        return int(self.Y.shape[1])

    @property
    def shape(self) -> tuple[int, int, int]:
        """(samples, timesteps, fitur) -- bentuk array 3D yang diminta 2.13."""
        return (len(self), self.window, self.n_features)

    def batch(self, idx) -> np.ndarray:
        """Jendela untuk sampel `idx` -> array (len(idx), window, n_fitur) float32."""
        idx = np.asarray(idx, dtype=np.int64)
        # offsets (window,) : t0-window+1 .. t0 ; broadcasting -> (len(idx), window)
        rows = self.pos[idx][:, None] + np.arange(-self.window + 1, 1)[None, :]
        return self.matrix[rows]

    @property
    def X(self) -> np.ndarray:
        """Semua jendela: (samples, timesteps, fitur) float32. Hati-hati memori di data besar."""
        if len(self) == 0:
            return np.empty((0, self.window, self.n_features), dtype=np.float32)
        win = sliding_window_view(self.matrix, self.window, axis=0)      # (T-W+1, F, W) view
        X = win[self.pos - (self.window - 1)]                             # (n, F, W)
        return np.ascontiguousarray(np.transpose(X, (0, 2, 1)))           # (n, W, F)

    def describe(self) -> str:
        n, w, f = self.shape
        valid = int(self.mask.sum())
        return (f"{n:,} sampel x {w} jam x {f} fitur; {self.n_horizons} horizon, "
                f"{valid:,} target valid ({valid / max(1, self.mask.size):.1%}); "
                f"t0 {self.t0.min()} -> {self.t0.max()}; {self.n_padded} sampel jendela terpotong")


def _check_history(history: pd.DataFrame, fold: pd.DataFrame, feature_cols: list[str]) -> None:
    if not isinstance(history.index, pd.DatetimeIndex):
        raise TypeError("history harus ber-index DatetimeIndex")
    missing = [c for c in feature_cols if c not in history.columns]
    if missing:
        raise KeyError(f"history tidak punya kolom fitur: {missing[:5]}")
    if len(history) and history.index.max() >= fold.index.min():
        raise ValueError("history harus seluruhnya SEBELUM fold (anti-leakage): "
                         f"history sampai {history.index.max()}, fold mulai {fold.index.min()}")


def build_sequences(
    fold: pd.DataFrame,
    feature_cols: list[str],
    target_cols: list[str],
    window: int = DEFAULT_WINDOW,
    scaler: SequenceScaler | None = None,
    history: pd.DataFrame | None = None,
) -> SequenceData:
    """Ubah satu fold (DataFrame fitur+target, index t0 jam-an) menjadi jendela 3D.

    fold         : hasil prepare_splits (ds.train / ds.val / ds.test)
    feature_cols : feature_columns(task, variable) -- urutan tetap
    target_cols  : target_columns(task, variable)
    window       : jumlah jam per jendela (termasuk t0)
    scaler       : SequenceScaler dari fit_sequence_scaler(train). None = tanpa imputasi/skala
                   (NaN dibiarkan; hanya untuk inspeksi/test, LSTM tidak menerima NaN).
    history      : fold sebelumnya (observasi masa lalu) untuk mengisi jendela sampel-sampel
                   awal fold. Harus seluruhnya < fold.index.min().

    Kembalian SequenceData: X (samples, window, fitur) via .X / .batch(), Y (samples, horizon).
    """
    if window < 1:
        raise ValueError("window harus >= 1")
    if not isinstance(fold.index, pd.DatetimeIndex):
        raise TypeError("fold harus ber-index DatetimeIndex jam-an")
    if fold.index.has_duplicates:
        raise ValueError("index fold duplikat")
    missing = [c for c in list(feature_cols) + list(target_cols) if c not in fold.columns]
    if missing:
        raise KeyError(f"kolom tidak ada di fold: {missing[:5]}")
    if scaler is not None and list(scaler.feature_cols) != list(feature_cols):
        raise ValueError("feature_cols != kolom yang dipakai scaler (urutan harus sama)")
    fold = fold.sort_index()
    notes: list[str] = []

    frames = [fold[list(feature_cols)]]
    if history is not None and len(history):
        _check_history(history, fold, list(feature_cols))
        frames.insert(0, history.sort_index()[list(feature_cols)])
    feats = pd.concat(frames)
    if feats.index.has_duplicates:
        raise ValueError("history dan fold punya jam yang sama")

    # index jam-an kontinu, dimulai (window-1) jam sebelum data pertama supaya SETIAP t0
    # punya jendela penuh `window` baris (jam yang tidak ada -> NaN -> imputer)
    start = feats.index.min().floor("h") - pd.Timedelta(hours=window - 1)
    end = fold.index.max().floor("h")
    full = pd.date_range(start, end, freq=FREQ, name=fold.index.name)
    feats = feats.reindex(full)

    if scaler is None:
        matrix = np.ascontiguousarray(feats.to_numpy(dtype=np.float64), dtype=np.float32)
        notes.append("tanpa scaler: NaN dibiarkan (hanya untuk inspeksi)")
    else:
        matrix = scaler.transform_features(feats)

    pos = full.get_indexer(fold.index)
    if (pos < 0).any():
        raise RuntimeError("t0 fold tidak ditemukan di index kontinu (index bukan jam bulat?)")
    # baris 0..window-2 di `full` adalah padding buatan (sebelum data pertama). Sampel di
    # posisi p memakai baris p-window+1..p, jadi menyentuh padding bila p-window+1 < window-1.
    n_padded = int((pos < 2 * (window - 1)).sum())
    if n_padded:
        notes.append(f"{n_padded} sampel awal fold jendelanya menjangkau jam sebelum data tersedia "
                     f"(diisi imputer)")

    Y_raw = fold[list(target_cols)].to_numpy(dtype=np.float64)
    mask = np.isfinite(Y_raw)
    Y = scaler.transform_targets(Y_raw) if scaler is not None else Y_raw.astype(np.float32)
    return SequenceData(matrix, full, pos.astype(np.int64), int(window), Y, Y_raw, mask,
                        pd.DatetimeIndex(fold.index), list(feature_cols), list(target_cols),
                        n_padded, notes)


# Nama sesuai tracker 2.13 ("buat_sequence(df, window=24)")
buat_sequence = build_sequences


def build_all_sequences(ds, window: int = DEFAULT_WINDOW) -> tuple[SequenceScaler, dict[str, SequenceData]]:
    """Satu pintu untuk Model #3: scaler dari train, lalu jendela train/val/test dengan riwayat
    fold sebelumnya (val <- train, test <- train+val). `ds` = DatasetSplits dari prepare_splits."""
    scaler = fit_sequence_scaler(ds.train, ds.feature_cols, ds.target_cols)
    seqs = {
        "train": build_sequences(ds.train, ds.feature_cols, ds.target_cols, window, scaler),
        "val": build_sequences(ds.val, ds.feature_cols, ds.target_cols, window, scaler, history=ds.train),
        "test": build_sequences(ds.test, ds.feature_cols, ds.target_cols, window, scaler,
                                history=pd.concat([ds.train, ds.val])),
    }
    return scaler, seqs
