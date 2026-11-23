"""ECOAIMS FastAPI application entry point.

TensorFlow di-import paling awal untuk menghindari macOS threading deadlock
yang terjadi ketika TensorFlow di-import setelah pandas/numpy dalam proses yang sama.

Jika tensorflow tidak tersedia (misalnya NumPy 2.x tidak kompatibel), import
dilewati agar server tetap bisa berjalan. Fungsi yang membutuhkan tensorflow
(seperti LSTM forecasting) akan menangani ketidakhadiran tensorflow secara
internal di ai_models/forecasting.py melalui lazy import.
"""
import os

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
try:
    import tensorflow as tf  # noqa: F401
except (ImportError, OSError):
    tf = None  # type: ignore[assignment]

from pipelines.end_to_end import EcoAIMSEndToEndPipeline  # noqa: E402

from api.app_factory import create_app  # noqa: E402

app = create_app()

@app.get("/crash")
def crash_endpoint():
    import logging
    logging.getLogger("test.crash").error("This is an internal error")
    raise ValueError("Intentional crash")


