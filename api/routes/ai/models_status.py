"""
Endpoint status model untuk mengecek ketersediaan LSTM / TensorFlow.

Memberikan informasi real-time kepada frontend tentang model apa yang tersedia
dan rekomendasi model yang harus digunakan.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter

logger = logging.getLogger(__name__)

router = APIRouter(tags=["models"])


def _check_lstm_availability() -> dict[str, Any]:
    """Memeriksa ketersediaan LSTM/TensorFlow dan mengembalikan status."""
    # Cek tf_keras (legacy Keras 2)
    try:
        import tf_keras as keras  # noqa: F401
        import tensorflow as tf

        return {
            "lstm_available": True,
            "tensorflow_version": tf.__version__,
            "keras_backend": "tf_keras",
            "fallback_reason": None,
            "recommended_model": "lstm",
        }
    except ImportError:
        pass
    except Exception as exc:
        return {
            "lstm_available": False,
            "tensorflow_version": None,
            "keras_backend": None,
            "fallback_reason": f"TensorFlow gagal dimuat: {type(exc).__name__}: {exc}",
            "recommended_model": "linear",
        }

    # Cek tf.keras (TensorFlow bawaan)
    try:
        import tensorflow as tf

        return {
            "lstm_available": True,
            "tensorflow_version": tf.__version__,
            "keras_backend": "tf.keras",
            "fallback_reason": None,
            "recommended_model": "lstm",
        }
    except ImportError:
        return {
            "lstm_available": False,
            "tensorflow_version": None,
            "keras_backend": None,
            "fallback_reason": (
                "TensorFlow tidak terinstall. "
                "LSTM tidak tersedia. "
                "Install: pip install tensorflow tf-keras"
            ),
            "recommended_model": "linear",
        }
    except Exception as exc:
        return {
            "lstm_available": False,
            "tensorflow_version": None,
            "keras_backend": None,
            "fallback_reason": f"TensorFlow gagal dimuat: {type(exc).__name__}: {exc}",
            "recommended_model": "linear",
        }


@router.get("/api/models/status")
def get_models_status() -> dict[str, Any]:
    """Mengembalikan status ketersediaan model forecasting.

    Frontend dapat memanggil endpoint ini saat startup untuk menampilkan
    peringatan jika LSTM tidak tersedia, dan merekomendasikan model alternatif.
    """
    status = _check_lstm_availability()
    logger.info(
        "models_status lstm_available=%s tf_version=%s recommended=%s",
        status["lstm_available"],
        status["tensorflow_version"],
        status["recommended_model"],
    )
    return status
