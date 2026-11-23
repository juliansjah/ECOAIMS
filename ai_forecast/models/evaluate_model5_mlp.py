"""
ai_forecast/models/evaluate_model5_mlp.py
=========================================
Item 2.19 tracker: "MODEL #5 -- evaluasi & simpan hasil" (sama persis dengan 2.10/2.12/2.15/2.17).

- Memuat 60 model hasil 2.18 dari ai_forecast/artifacts/model5_mlp/<task>_<variable>.joblib.
- Prediksi fold TEST saja; MAE/RMSE/R2 dihitung dengan ai_forecast/models/evaluation.py (sama dgn model lain).
- Menyimpan ai_forecast/artifacts/metrics_model5_mlp.json (headline = 6 angka, task dayahead)
  dan ai_forecast/artifacts/predictions/predictions_model5_mlp.csv.gz (untuk grafik FE).

Cara pakai (dari folder root backend, .venv aktif, SETELAH 2.18 dijalankan):
    python -m ai_forecast.models.evaluate_model5_mlp
"""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ai_forecast.models import model5_mlp as m5  # noqa: E402
from ai_forecast.models.evaluate_test import run_evaluation  # noqa: E402

ALGORITHM = "MLPRegressor scikit-learn (direct, 1 model per horizon; imputer+z-score dari train, early stopping di VAL)"


def main(argv=None) -> int:
    return run_evaluation(m5, model_number=5, algorithm=ALGORITHM, train_item="2.18", argv=argv)


if __name__ == "__main__":
    raise SystemExit(main())
