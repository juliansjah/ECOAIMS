"""
Precooling Engine (LAEOPF)

Paket ini menyediakan mesin precooling modular untuk:
- Baseline (tanpa precooling)
- Rule-Based Precooling (RBC)
- LAEOPF Optimized (grid-search/weighted scoring)
"""

from precooling.service import run_precooling_engine

__all__ = ["run_precooling_engine"]

