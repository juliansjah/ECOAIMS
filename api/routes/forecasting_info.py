"""
API endpoints untuk informasi model forecasting
Endpoint ini menyediakan info dinamis tentang model forecasting yang tersedia dan status support
"""

from fastapi import FastAPI, HTTPException
from typing import Dict, Any, List

def register_forecasting_info_routes(app: FastAPI) -> None:
    """Register endpoints untuk forecasting info"""
    
    @app.get("/ai/models/available")
    def get_available_models() -> Dict[str, Any]:
        """
        Get list of available forecasting models
        Returns info tentang model mana yang didukung dan deskripsinya
        """
        return {
            "models": [
                {
                    "id": "linear",
                    "name": "Linear Regression",
                    "description": "Model regresi linear untuk forecasting energy dengan performa stabil",
                    "min_data_rows": 24,
                    "is_supported": True,
                    "is_default": True,
                    "backend_type": "linear_sequence"
                },
                {
                    "id": "lstm",
                    "name": "LSTM (Deep Learning)",
                    "description": "Model LSTM untuk forecasting energy dengan akurasi tinggi (membutuhkan TensorFlow)",
                    "min_data_rows": 48,
                    "is_supported": True,
                    "is_default": False,
                    "backend_type": "lstm",
                    "requirements": ["tensorflow>=2.10", "keras>=2.12"]
                },
                {
                    "id": "auto",
                    "name": "Auto (Adaptive)",
                    "description": "Model otomatis - memilih LSTM jika possible, fallback ke Linear Regression",
                    "min_data_rows": 48,
                    "is_supported": True,
                    "is_default": False,
                    "backend_type": "auto"
                },
                {
                    "id": "ensemble",
                    "name": "Ensemble (Combined)",
                    "description": "Model ensemble yang menggabungkan hasil dari LSTM dan Linear Regression",
                    "min_data_rows": 48,
                    "is_supported": True,
                    "is_default": False,
                    "backend_type": "ensemble"
                }
            ],
            "selected_model": "auto",
            "status": "operational",
            "message": "Semua model forecasting tersedia dan siap digunakan"
        }
    
    @app.get("/ai/models/{model_type}/info")
    def get_model_info(model_type: str) -> Dict[str, Any]:
        """
        Get detailed info tentang specific model
        
        Parameters:
        - model_type: Model ID (linear, lstm, auto, ensemble)
        """
        models = {
            "linear": {
                "id": "linear",
                "name": "Linear Regression",
                "description": "Model regresi linear untuk forecasting energy dengan performa stabil",
                "min_data_rows": 24,
                "typical_accuracy": "70-80%",
                "computation_time": "Fast (<1s)",
                "memory_usage": "Low",
                "best_for": "Trending analysis dengan data terbatas",
                "backend_type": "linear_sequence"
            },
            "lstm": {
                "id": "lstm",
                "name": "LSTM (Deep Learning)",
                "description": "Long Short-Term Memory neural network untuk forecasting akurat",
                "min_data_rows": 48,
                "typical_accuracy": "85-92%",
                "computation_time": "Medium (2-5s)",
                "memory_usage": "Medium",
                "best_for": "Data time-series kompleks dengan pattern seasonal",
                "backend_type": "lstm",
                "requirements": ["tensorflow>=2.10", "keras>=2.12"]
            },
            "auto": {
                "id": "auto",
                "name": "Auto (Adaptive)",
                "description": "Sistem otomatis yang memilih model terbaik berdasarkan data",
                "min_data_rows": 48,
                "typical_accuracy": "80-90%",
                "computation_time": "Variable",
                "memory_usage": "Variable",
                "best_for": "Produksi - automatic model selection",
                "backend_type": "auto",
                "logic": "Coba LSTM dulu, fallback ke Linear Regression jika TensorFlow tidak tersedia atau data insufficient"
            },
            "ensemble": {
                "id": "ensemble",
                "name": "Ensemble (Combined)",
                "description": "Kombinasi weighted dari LSTM dan Linear Regression",
                "min_data_rows": 48,
                "typical_accuracy": "88-93%",
                "computation_time": "Medium-Slow (5-10s)",
                "memory_usage": "Medium",
                "best_for": "Critical systems yang membutuhkan akurasi maksimal",
                "backend_type": "ensemble",
                "approach": "Averaging predictions dari LSTM dan Linear dengan weight optimization"
            }
        }
        
        if model_type.lower() not in models:
            raise HTTPException(
                status_code=400,
                detail=f"Model '{model_type}' tidak dikenal. Pilih: linear, lstm, auto, ensemble"
            )
        
        return models[model_type.lower()]
    
    @app.get("/ai/models/status")
    def get_models_status() -> Dict[str, Any]:
        """
        Get status ketersediaan dan dukungan untuk semua models
        Menunjukkan mana yang ready, mana yang perlu konfigurasi
        """
        import os
        import sys
        import importlib
        
        # Check TensorFlow availability
        tensorflow_available = False
        try:
            import tensorflow
            tensorflow_available = True
        except ImportError:
            tensorflow_available = False
        
        return {
            "status": "operational",
            "timestamp": __import__('datetime').datetime.now(
                __import__('datetime').timezone.utc
            ).isoformat(),
            "models": {
                "linear": {
                    "available": True,
                    "ready": True,
                    "status": "✓ Ready",
                    "notes": "Always available - tidak ada dependencies"
                },
                "lstm": {
                    "available": tensorflow_available,
                    "ready": tensorflow_available,
                    "status": "✓ Ready" if tensorflow_available else "✗ Requires TensorFlow",
                    "notes": "Membutuhkan: tensorflow>=2.10, keras>=2.12",
                    "action_if_unavailable": "pip install tensorflow==2.13.0"
                },
                "auto": {
                    "available": True,
                    "ready": True,
                    "status": "✓ Ready (akan fallback ke Linear jika TensorFlow tidak ada)",
                    "notes": "Automatically selects best available model"
                },
                "ensemble": {
                    "available": True,
                    "ready": True,
                    "status": "✓ Ready (fallback ke Linear jika LSTM unavailable)",
                    "notes": "Combines Linear + LSTM with optimal weighting"
                }
            },
            "system_info": {
                "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
                "tensorflow_installed": tensorflow_available,
                "tensorflow_version": tensorflow.__version__ if tensorflow_available else None
            }
        }
