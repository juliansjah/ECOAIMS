"""
ai_forecast/models/model3_lstm.py
=================================
Item 2.14 tracker: "MODEL #3 -- bangun & latih arsitektur LSTM/GRU".

Framework: PyTorch (keputusan di ai_forecast/requirements.txt -- konsisten dengan
demand_forecasting yang sudah memakai torch; tensorflow TIDAK dipakai di sini).

Arsitektur (multi-step, multi-output -- BUKAN sigmoid/binary):
    input  (batch, window=24 jam, n_fitur)      <- jendela dari features/sequences.py (2.13)
    LSTM/GRU (hidden_size, num_layers, batch_first) -> keadaan tersembunyi di timestep t0
    Dropout -> Linear(hidden_size, n_horizon)
    output (batch, n_horizon)  = ramalan H+1..H+6 (nowcast) / H+1..H+24 (dayahead) sekaligus,
                                 dalam skala z-score target; dikembalikan ke °C / kW oleh scaler.
Jadi SATU model per (task, variabel) = 4 model (beda dgn Model #1/#2 yang 1 model per horizon),
karena output multi-step memang sifat alami model sequence.

Data & aturan sama persis dgn Model #1/#2:
    - prepare_splits (fitur 2.6, target 2.7, split 2.8) -> build_all_sequences (2.13);
      imputer + scaler hanya dari fold train;
    - loss = MSE ter-mask per horizon (target NaN diabaikan, TARGET_NAN_POLICY);
    - fold VAL hanya untuk early stopping (MAE val dalam satuan asli); fold TEST tidak disentuh
      (evaluasi test + metrics_model3_lstm.json = item 2.15).

Keluaran (ai_forecast/artifacts/model3_lstm/):
    <task>_<variable>.joblib    bundle: bobot (numpy), scaler, metadata, metrik val, riwayat epoch
    <task>_<variable>.pt        state_dict PyTorch (format .pt sesuai tracker 2.15)
    train_summary.json          metrik VAL per horizon (format sama dgn Model #1/#2)

Cara pakai (dari folder root backend, .venv aktif):
    python -m ai_forecast.models.model3_lstm                         # semua (4 kombinasi)
    python -m ai_forecast.models.model3_lstm --task nowcast --variable load
    python -m ai_forecast.models.model3_lstm --cell gru              # varian GRU
    python -m ai_forecast.models.model3_lstm --epochs 5 --threads 4  # coba cepat
"""

from __future__ import annotations

# PENTING (Windows): torch dimuat PALING AWAL, sebelum numpy/pandas/scikit-learn -- kalau
# dimuat belakangan bisa crash "access violation / WinError 1114 c10.dll" (konflik runtime
# OpenMP). Dibungkus try agar modul tetap bisa di-import tanpa torch (pesan jelas di _torch()).
try:  # noqa: SIM105
    import torch as _torch_early  # noqa: F401
except Exception:  # pragma: no cover
    _torch_early = None

import argparse
import copy
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import joblib  # noqa: E402

from ai_forecast.features.datasets import DatasetSplits, prepare_splits  # noqa: E402
from ai_forecast.features.forecast_schema import (  # noqa: E402
    HORIZONS,
    SCHEMA_VERSION,
    TARGETS,
    TASKS,
    VARIABLES,
)
from ai_forecast.features.sequences import (  # noqa: E402
    DEFAULT_WINDOW,
    SequenceData,
    SequenceScaler,
    build_all_sequences,
    build_sequences,
)
from ai_forecast.models.evaluation import metrics  # noqa: E402

MODEL_NAME = "model3_lstm"
ARTIFACT_DIR = Path(__file__).resolve().parents[1] / "artifacts" / MODEL_NAME
SEED = 42
WINDOW = DEFAULT_WINDOW          # 24 jam (tracker 2.13)
USES_HISTORY = True              # predict() butuh riwayat fold sebelumnya (dipakai evaluate_test.py)
BUNDLE_EXT = ".joblib"

# Hiperparameter awal (belum di-tuning). Beban lt2 (±1 ribu jendela) dibuat kecil & lebih
# teregularisasi supaya tidak overfit; suhu NASA (±114 ribu jendela) lebih besar.
PARAMS = {
    "temp": dict(cell="lstm", hidden_size=64, num_layers=2, dropout=0.1, lr=1e-3,
                 weight_decay=0.0, batch_size=256, max_epochs=40, patience=6, grad_clip=1.0),
    "load": dict(cell="lstm", hidden_size=32, num_layers=1, dropout=0.1, lr=2e-3,
                 weight_decay=1e-4, batch_size=64, max_epochs=300, patience=25, grad_clip=1.0),
}
CELLS = ("lstm", "gru")


def _torch():
    """Import torch malas: modul ini tetap bisa di-import (mis. untuk membaca bundle /
    metadata) di lingkungan tanpa torch."""
    try:
        import torch  # noqa: WPS433
        from torch import nn  # noqa: WPS433
    except ImportError as e:  # pragma: no cover
        raise ImportError("Model #3 butuh PyTorch (torch>=2.4, sudah ada di requirements.txt utama "
                          "backend). Pasang: pip install torch") from e
    except OSError as e:  # pragma: no cover  (Windows: WinError 1114 c10.dll)
        raise ImportError(
            "torch terpasang tapi DLL-nya gagal dimuat (biasanya build CUDA tanpa driver, VC++ "
            "Redistributable belum ada, atau Python dari Microsoft Store). Pasang ulang build CPU:\n"
            "    pip uninstall -y torch\n"
            "    pip install torch --index-url https://download.pytorch.org/whl/cpu") from e
    return torch, nn


def build_model(n_features: int, n_horizons: int, cell: str = "lstm", hidden_size: int = 64,
                num_layers: int = 2, dropout: float = 0.1):
    """Bangun nn.Module: RNN (LSTM/GRU) -> Dropout -> Linear(n_horizon)."""
    torch, nn = _torch()
    if cell not in CELLS:
        raise ValueError(f"cell harus salah satu {CELLS}, bukan {cell!r}")

    class SeqRegressor(nn.Module):
        def __init__(self):
            super().__init__()
            rnn_cls = nn.LSTM if cell == "lstm" else nn.GRU
            self.rnn = rnn_cls(n_features, hidden_size, num_layers=num_layers, batch_first=True,
                               dropout=dropout if num_layers > 1 else 0.0)
            self.drop = nn.Dropout(dropout)
            self.head = nn.Linear(hidden_size, n_horizons)

        def forward(self, x):            # x: (batch, window, n_fitur)
            out, _ = self.rnn(x)         # (batch, window, hidden)
            return self.head(self.drop(out[:, -1, :]))   # keadaan di t0 -> (batch, n_horizon)

    return SeqRegressor()


def masked_mse(pred, y, mask):
    """MSE hanya pada target yang terukur (mask True). y boleh berisi NaN di posisi mask False."""
    torch, _ = _torch()
    diff = (pred - torch.nan_to_num(y))[mask]
    return (diff * diff).mean()


def _predict_scaled(model, seq: SequenceData, batch_size: int = 1024) -> np.ndarray:
    """Prediksi (n, n_horizon) dalam skala z-score, batch demi batch (tanpa materialisasi X penuh)."""
    torch, _ = _torch()
    model.eval()
    out = []
    with torch.no_grad():
        for start in range(0, len(seq), batch_size):
            idx = np.arange(start, min(start + batch_size, len(seq)))
            xb = torch.from_numpy(seq.batch(idx))
            out.append(model(xb).cpu().numpy())
    if not out:
        return np.empty((0, seq.n_horizons), dtype=np.float32)
    return np.concatenate(out, axis=0)


def _val_metrics_per_horizon(seq: SequenceData, pred_raw: np.ndarray, horizons, n_train_per_h) -> dict:
    out = {}
    for j, h in enumerate(horizons):
        m = seq.mask[:, j]
        out[h] = {**metrics(seq.Y_raw[m, j], pred_raw[m, j]), "n_train": int(n_train_per_h[j])}
    return out


def train_lstm(ds: DatasetSplits, params: dict | None = None, window: int = WINDOW,
               seed: int = SEED, threads: int | None = None, verbose: bool = True) -> dict:
    """Latih satu LSTM/GRU multi-output untuk (ds.task, ds.variable). Kembalian: bundle."""
    torch, _ = _torch()
    params = {**PARAMS[ds.variable], **(params or {})}
    if threads:
        torch.set_num_threads(int(threads))
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)

    t_start = time.time()
    scaler, seqs = build_all_sequences(ds, window=window)
    tr, va = seqs["train"], seqs["val"]          # seqs["test"] TIDAK dipakai di 2.14
    horizons = list(HORIZONS[ds.task])
    if verbose:
        print(f"    train : {tr.describe()}\n    val   : {va.describe()}")

    model = build_model(tr.n_features, tr.n_horizons, params["cell"], params["hidden_size"],
                        params["num_layers"], params["dropout"])
    opt = torch.optim.Adam(model.parameters(), lr=params["lr"], weight_decay=params["weight_decay"])
    bs = int(params["batch_size"])

    best = {"val_mae": np.inf, "epoch": 0, "state": None, "pred": None}
    history, bad = [], 0
    for epoch in range(1, int(params["max_epochs"]) + 1):
        model.train()
        perm = rng.permutation(len(tr))
        losses = []
        for start in range(0, len(tr), bs):
            idx = perm[start:start + bs]
            mb = torch.from_numpy(tr.mask[idx])
            if not bool(mb.any()):
                continue
            xb = torch.from_numpy(tr.batch(idx))
            yb = torch.from_numpy(tr.Y[idx])
            opt.zero_grad()
            loss = masked_mse(model(xb), yb, mb)
            loss.backward()
            if params.get("grad_clip"):
                torch.nn.utils.clip_grad_norm_(model.parameters(), params["grad_clip"])
            opt.step()
            losses.append(float(loss.item()))

        pred_va = scaler.inverse_transform_targets(_predict_scaled(model, va))
        val_mae = float(np.mean(np.abs(pred_va - va.Y_raw)[va.mask]))   # satuan asli, semua horizon
        if not losses:
            raise RuntimeError("tidak ada batch train dengan target terukur; cek mask/target")
        history.append({"epoch": epoch, "train_loss_scaled": float(np.mean(losses)), "val_mae": val_mae})
        improved = val_mae < best["val_mae"] - 1e-6
        if improved:
            best = {"val_mae": val_mae, "epoch": epoch, "state": copy.deepcopy(model.state_dict()),
                    "pred": pred_va}
            bad = 0
        else:
            bad += 1
        if verbose:
            print(f"    epoch {epoch:3d}  loss={history[-1]['train_loss_scaled']:.4f}  "
                  f"val MAE={val_mae:.3f} {TARGETS[ds.variable].unit}{'  *' if improved else ''}")
        if bad >= int(params["patience"]):
            if verbose:
                print(f"    early stopping (tidak membaik {bad} epoch); terbaik epoch {best['epoch']}")
            break

    model.load_state_dict(best["state"])
    n_train_per_h = tr.mask.sum(axis=0)
    val_metrics = _val_metrics_per_horizon(va, best["pred"], horizons, n_train_per_h)
    state_np = {k: v.detach().cpu().numpy() for k, v in model.state_dict().items()}
    if verbose:
        for h, v in val_metrics.items():
            print(f"    h={h:02d}  train={v['n_train']:>7,}  val MAE={v['mae']:.3f}  "
                  f"RMSE={v['rmse']:.3f}  R2={v['r2']:.3f}")
    return {
        "model_name": MODEL_NAME,
        "task": ds.task,
        "variable": ds.variable,
        "schema_version": SCHEMA_VERSION,
        "feature_cols": ds.feature_cols,
        "target_cols": ds.target_cols,
        "horizons": horizons,
        "window": int(window),
        "n_features": tr.n_features,
        "params": params,
        "state_dict": state_np,          # numpy -> bundle bisa dibaca tanpa torch
        "scaler": scaler,
        "source": ds.source,
        "train_period": ds.period("train"),
        "val_period": ds.period("val"),
        "test_period": ds.period("test"),
        "val_metrics": val_metrics,
        "best_epoch": best["epoch"],
        "epochs_run": len(history),
        "history": history,
        "n_parameters": int(sum(p.numel() for p in model.parameters())),
        "notes": list(ds.notes) + tr.notes,
        "torch_version": torch.__version__,
        "trained_at": datetime.now().isoformat(timespec="seconds"),
        "train_seconds": round(time.time() - t_start, 1),
    }


def model_from_bundle(bundle: dict):
    """Bangun ulang nn.Module dari bundle dan muat bobotnya (mode eval)."""
    torch, _ = _torch()
    p = bundle["params"]
    model = build_model(bundle["n_features"], len(bundle["horizons"]), p["cell"], p["hidden_size"],
                        p["num_layers"], p["dropout"])
    model.load_state_dict({k: torch.tensor(np.asarray(v)) for k, v in bundle["state_dict"].items()})
    model.eval()
    return model


def predict(bundle: dict, features: pd.DataFrame, history: pd.DataFrame | None = None) -> pd.DataFrame:
    """Prediksi semua horizon -> DataFrame kolom y_<var>_hHH (satuan asli), index = t0 `features`.

    `features` = DataFrame fold (fitur, boleh tanpa kolom target). `history` = fold-fold
    sebelumnya (observasi masa lalu) untuk mengisi jendela sampel awal; tanpa history,
    24 jam pertama jendelanya diimputasi.
    """
    scaler: SequenceScaler = bundle["scaler"]
    tcols = bundle["target_cols"]
    df = features
    missing = [c for c in tcols if c not in df.columns]
    if missing:
        df = df.copy()
        for c in missing:
            df[c] = np.nan
    seq = build_sequences(df, bundle["feature_cols"], tcols, bundle["window"], scaler, history=history)
    model = model_from_bundle(bundle)
    pred = scaler.inverse_transform_targets(_predict_scaled(model, seq))
    # seq.t0 = index fold terurut waktu; kembalikan ke urutan index `features` semula
    return pd.DataFrame(pred, index=seq.t0, columns=tcols).reindex(features.index)


def save_bundle(bundle: dict, out_dir: Path) -> tuple[Path, Path]:
    """Simpan <task>_<variable>.joblib (bundle lengkap) + <task>_<variable>.pt (state_dict torch)."""
    torch, _ = _torch()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{bundle['task']}_{bundle['variable']}"
    jpath = out_dir / f"{stem}{BUNDLE_EXT}"
    joblib.dump(bundle, jpath)
    ppath = out_dir / f"{stem}.pt"
    torch.save({k: torch.tensor(np.asarray(v)) for k, v in bundle["state_dict"].items()}, ppath)
    return jpath, ppath


def load_bundle(path: str | Path) -> dict:
    return joblib.load(path)


def _summary_row(bundle: dict) -> dict:
    vm = bundle["val_metrics"]
    agg = {k: float(np.mean([v[k] for v in vm.values()])) for k in ("mae", "rmse", "r2")}
    return {
        "task": bundle["task"], "variable": bundle["variable"],
        "val_mean_over_horizons": agg,
        "val_per_horizon": {f"h{h:02d}": v for h, v in vm.items()},
        "train_period": bundle["train_period"], "val_period": bundle["val_period"],
        "train_seconds": bundle["train_seconds"], "params": bundle["params"],
        "window": bundle["window"], "best_epoch": bundle["best_epoch"], "epochs_run": bundle["epochs_run"],
        "n_parameters": bundle["n_parameters"], "torch_version": bundle["torch_version"],
        "notes": bundle["notes"],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Item 2.14 -- latih Model #3 LSTM/GRU (PyTorch)")
    ap.add_argument("--task", choices=TASKS, nargs="*", default=list(TASKS))
    ap.add_argument("--variable", choices=VARIABLES, nargs="*", default=list(VARIABLES))
    ap.add_argument("--holidays", help="file teks berisi tanggal libur 2026 (YYYY-MM-DD per baris)")
    ap.add_argument("--out", default=str(ARTIFACT_DIR))
    ap.add_argument("--cell", choices=CELLS, help="lstm (default) atau gru")
    ap.add_argument("--window", type=int, default=WINDOW, help="jam per jendela (default 24)")
    ap.add_argument("--epochs", type=int, help="batas epoch (override max_epochs)")
    ap.add_argument("--threads", type=int, help="torch.set_num_threads")
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args(argv)

    holidays = None
    if args.holidays:
        holidays = [ln.strip() for ln in Path(args.holidays).read_text().splitlines() if ln.strip()]
    override = {}
    if args.cell:
        override["cell"] = args.cell
    if args.epochs:
        override["max_epochs"] = args.epochs

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    summary_path = out / "train_summary.json"
    summary = json.loads(summary_path.read_text()) if summary_path.exists() else {}

    for variable in args.variable:
        for task in args.task:
            print(f"\n=== Model #3 {(args.cell or PARAMS[variable]['cell']).upper()} | {task} | {variable} ===")
            ds = prepare_splits(task, variable, holiday_dates=holidays)
            print(f"  train: {ds.period('train')}\n  val  : {ds.period('val')}\n"
                  f"  test : {ds.period('test')}  (TIDAK dipakai di 2.14)")
            bundle = train_lstm(ds, params=override, window=args.window, seed=args.seed, threads=args.threads)
            jpath, ppath = save_bundle(bundle, out)
            row = _summary_row(bundle)
            summary[f"{task}_{variable}"] = row
            a = row["val_mean_over_horizons"]
            print(f"  -> rata-rata VAL: MAE={a['mae']:.3f}  RMSE={a['rmse']:.3f}  R2={a['r2']:.3f}"
                  f"  ({bundle['train_seconds']} detik, epoch terbaik {bundle['best_epoch']}/"
                  f"{bundle['epochs_run']})  disimpan: {jpath} + {ppath.name}")

    summary_path.write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    print(f"\nRingkasan training: {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
