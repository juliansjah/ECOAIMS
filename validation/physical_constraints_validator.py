import logging
from typing import Dict, Any, List, Optional
import pandas as pd

logger = logging.getLogger(__name__)


def default_rules() -> List[Dict[str, Any]]:
    return [
        {"column": "GHI", "min": 0.0},
        {"column": "wind_speed", "min": 0.0},
        {"column": "PV_potential_kWh", "min": 0.0},
        {"column": "WT_potential_kWh", "min": 0.0},
        {"column": "total_energy_kWh", "min": 0.0},
        {"column": "PEMAKAIAN_KWH", "min": 0.0},
        {"column": "TAGIHAN_RP", "min": 0.0},
    ]


def validate_physical_constraints(df: pd.DataFrame, rules: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    checks = rules or default_rules()
    violations = {}
    for r in checks:
        col = r.get("column")
        if col not in df.columns:
            continue
        s = pd.to_numeric(df[col], errors="coerce")
        mask = pd.Series(False, index=df.index)
        if "min" in r and r["min"] is not None:
            mask = mask | (s < float(r["min"]))
        if "max" in r and r["max"] is not None:
            mask = mask | (s > float(r["max"]))
        cnt = int(mask.fillna(False).sum())
        if cnt > 0:
            violations[col] = {
                "count": cnt,
                "sample_indices": [int(i) for i in list(df.index[mask.fillna(False)][:10])]
            }
    return {
        "is_valid": len(violations) == 0,
        "violations": violations,
        "rule_count": len(checks)
    }
