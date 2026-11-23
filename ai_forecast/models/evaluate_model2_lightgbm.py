"""
ai_forecast/models/evaluate_model2_lightgbm.py
==============================================
Item 2.12 tracker: "MODEL #2 -- evaluasi & simpan hasil" (sama persis dengan 2.10 untuk Model #1).

- Memuat 60 model hasil 2.11 dari ai_forecast/artifacts/model2_lightgbm/<task>_<variable>.joblib.
- Prediksi fold TEST saja; MAE/RMSE/R2 dihitung dengan ai_forecast/models/evaluation.py (sama dgn Model #1).
- Menyimpan ai_forecast/artifacts/metrics_model2_lightgbm.json (headline = 6 angka, task dayahead)
  dan ai_forecast/artifacts/predictions/predictions_model2_lightgbm.csv.gz (untuk grafik FE).

Cara pakai (dari folder root backend, .venv aktif, SETELAH 2.11 dijalankan):
    python -m ai_forecast.models.evaluate_model2_lightgbm
"""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ai_forecast.models import model2_lightgbm as m2  # noqa: E402
from ai_forecast.models.evaluate_test import run_evaluation  # noqa: E402

ALGORITHM = "LGBMRegressor (direct, 1 model per horizon)"


def main(argv=None) -> int:
    return run_evaluation(m2, model_number=2, algorithm=ALGORITHM, train_item="2.11", argv=argv)


if __name__ == "__main__":
    raise SystemExit(main())
