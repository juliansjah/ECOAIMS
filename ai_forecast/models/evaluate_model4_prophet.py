"""
ai_forecast/models/evaluate_model4_prophet.py
=============================================
Item 2.17 tracker: "MODEL #4 -- evaluasi & simpan hasil" (sama persis dengan 2.10/2.12/2.15).

- Memuat 4 bundle hasil 2.16 dari ai_forecast/artifacts/model4_prophet/<task>_<variable>.joblib.
- Prediksi fold TEST saja (ramalan bergulir Prophet + koreksi residual AR(1), tanpa refit);
  MAE/RMSE/R2 dihitung dengan ai_forecast/models/evaluation.py (sama dgn model lain), termasuk per
  horizon, subset terbit 20:00, dan baseline.
- Menyimpan ai_forecast/artifacts/metrics_model4_prophet.json (headline = 6 angka, task dayahead)
  dan ai_forecast/artifacts/predictions/predictions_model4_prophet.csv.gz (untuk grafik FE).

Cara pakai (dari folder root backend, .venv aktif, SETELAH 2.16 dijalankan):
    python -m ai_forecast.models.evaluate_model4_prophet
"""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ai_forecast.models import model4_prophet as m4  # noqa: E402
from ai_forecast.models.evaluate_test import run_evaluation  # noqa: E402

ALGORITHM = "Prophet (tren + musiman harian/mingguan/tahunan) + koreksi residual AR(1), ramalan bergulir tanpa refit"


def main(argv=None) -> int:
    return run_evaluation(m4, model_number=4, algorithm=ALGORITHM, train_item="2.16", argv=argv)


if __name__ == "__main__":
    raise SystemExit(main())
