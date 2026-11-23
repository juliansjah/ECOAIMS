import os
os.environ.setdefault("ECOAIMS_OPS_WATCH_ENABLE", "0")  # matikan thread ops_watch saat tes
# torch harus dimuat SEBELUM numpy/pandas/scikit-learn: di Windows, memuat torch setelah
# library lain bisa gagal (access violation / WinError 1114 c10.dll, konflik runtime OpenMP).
# Ditemukan 13 Okt 2026 saat test Model #3 (2.14). Diabaikan bila torch tidak ada.
try:  # noqa: SIM105
    import torch  # noqa: F401
except Exception:  # pragma: no cover
    pass

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
