#!/usr/bin/env python3
"""
LSTM subprocess trainer for ECOAIMS.

This script is invoked as a subprocess by the FastAPI endpoint to avoid
the macOS threading deadlock that occurs when TensorFlow is imported
after pandas/numpy in the same process (uvicorn worker).

Usage:
    python3 scripts/lstm_subprocess_train.py <input_json_path> <output_json_path>

The input JSON contains:
    {
        "end_use_cols": [...],
        "sequence_length": 24,
        "forecast_horizon": 1,
        "model_type": "lstm",
        "scaler_type": "standard",
        "bootstrap_rows": [...],
        "epochs": 1,
        "batch_size": 32,
        "verbose": 0,
        "validation_split": 0.0,
        "patience": 3
    }

The output JSON contains:
    {
        "success": true/false,
        "backend": "lstm" or "linear_sequence",
        "loss_history": [...],
        "error": "..." (if failed)
    }
"""

import json
import os
import sys

# TensorFlow MUST be imported FIRST, before any other imports
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
import tensorflow as tf  # noqa: E402

# Now safe to import pandas/numpy
import pandas as pd  # noqa: E402
import numpy as np  # noqa: E402

# Import the forecasting module
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ai_models.forecasting import MultiEndUseForecaster  # noqa: E402


def main():
    if len(sys.argv) < 3:
        print("Usage: lstm_subprocess_train.py <input_json> <output_json>", file=sys.stderr)
        sys.exit(1)

    input_path = sys.argv[1]
    output_path = sys.argv[2]

    with open(input_path, "r") as f:
        params = json.load(f)

    try:
        # Create forecaster
        model = MultiEndUseForecaster(
            end_use_cols=params["end_use_cols"],
            sequence_length=params["sequence_length"],
            forecast_horizon=params["forecast_horizon"],
            model_type=params["model_type"],
            scaler_type=params["scaler_type"],
        )

        # Build DataFrame from bootstrap rows
        bootstrap_df = pd.DataFrame(params["bootstrap_rows"])

        # Train
        result = model.train(
            bootstrap_df,
            epochs=params.get("epochs", 1),
            batch_size=params.get("batch_size", 32),
            verbose=params.get("verbose", 0),
            validation_split=params.get("validation_split", 0.0),
            patience=params.get("patience", 3),
        )

        output = {
            "success": True,
            "backend": result.get("backend"),
            "loss_history": result.get("loss_history", []),
        }
    except Exception as e:
        output = {
            "success": False,
            "backend": None,
            "loss_history": [],
            "error": f"{type(e).__name__}: {e}",
        }

    with open(output_path, "w") as f:
        json.dump(output, f)


if __name__ == "__main__":
    main()
