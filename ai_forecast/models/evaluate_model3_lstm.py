"""
ai_forecast/models/evaluate_model3_lstm.py
==========================================
Item 2.15 tracker: "MODEL #3 -- evaluasi & simpan hasil" (sama persis dengan 2.10/2.12).

- Memuat 4 bundle hasil 2.14 dari ai_forecast/artifacts/model3_lstm/<task>_<variable>.joblib
  (bobot juga tersimpan sebagai <task>_<variable>.pt).
- Jendela TEST disusun dengan window yang SAMA dengan saat training (tersimpan di bundle), dengan
  riwayat train+val untuk sampel-sampel awal test (USES_HISTORY, lihat evaluate_test.py).
- Prediksi fold TEST saja; MAE/RMSE/R2 dihitung dengan ai_forecast/models/evaluation.py (sama dgn
  Model #1/#2), termasuk per horizon, subset terbit 20:00, dan baseline.
- Menyimpan ai_forecast/artifacts/metrics_model3_lstm.json (headline = 6 angka, task dayahead)
  dan ai_forecast/artifacts/predictions/predictions_model3_lstm.csv.gz (untuk grafik FE).

Cara pakai (dari folder root backend, .venv aktif, SETELAH 2.14 dijalankan):
    python -m ai_forecast.models.evaluate_model3_lstm
"""

from __future__ import annotations

# PENTING (Windows): torch dimuat PALING AWAL, sebelum numpy/pandas/scikit-learn -- kalau
# dimuat belakangan bisa crash "access violation / WinError 1114 c10.dll" (konflik runtime
# OpenMP). Dibungkus try agar modul tetap bisa di-import tanpa torch (pesan jelas di _torch()).
try:  # noqa: SIM105
    import torch as _torch_early  # noqa: F401
except Exception:  # pragma: no cover
    _torch_early = None

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ai_forecast.models import model3_lstm as m3  # noqa: E402
from ai_forecast.models.evaluate_test import run_evaluation  # noqa: E402

ALGORITHM = "LSTM/GRU PyTorch (window 24 jam, multi-output semua horizon sekaligus)"


def main(argv=None) -> int:
    return run_evaluation(m3, model_number=3, algorithm=ALGORITHM, train_item="2.14", argv=argv)


if __name__ == "__main__":
    raise SystemExit(main())
