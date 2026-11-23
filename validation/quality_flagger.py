import logging
from typing import Dict, Any, Optional
import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)


def apply_quality_flags(
    df_original: pd.DataFrame,
    df_processed: Optional[pd.DataFrame] = None,
    outlier_mask: Optional[pd.DataFrame] = None,
    suspect_mask: Optional[pd.DataFrame] = None
) -> pd.DataFrame:
    out = (df_processed.copy() if df_processed is not None else df_original.copy())
    n = len(out)
    imputed_row = pd.Series(False, index=out.index)
    if df_processed is not None:
        common = [c for c in df_original.columns if c in df_processed.columns]
        if common:
            orig_na = df_original[common].isna()
            proc_not_na = ~df_processed[common].isna()
            imputed_row = (orig_na & proc_not_na).any(axis=1)
    outlier_row = pd.Series(False, index=out.index)
    if outlier_mask is not None and not outlier_mask.empty:
        common = [c for c in outlier_mask.columns if c in out.columns]
        if common:
            outlier_row = outlier_mask[common].fillna(False).any(axis=1)
    suspect_row = pd.Series(False, index=out.index)
    if suspect_mask is not None and not suspect_mask.empty:
        common = [c for c in suspect_mask.columns if c in out.columns]
        if common:
            suspect_row = suspect_mask[common].fillna(False).any(axis=1)
    out["is_imputed"] = imputed_row.values
    out["is_outlier"] = outlier_row.values
    out["is_suspect"] = suspect_row.values
    labels = np.where(
        suspect_row.values, "suspect",
        np.where(outlier_row.values, "outlier", np.where(imputed_row.values, "imputed", "clean"))
    )
    out["quality_flag"] = labels
    return out


def summarize_quality_flags(df: pd.DataFrame, flag_col: str = "quality_flag") -> Dict[str, Any]:
    if flag_col not in df.columns:
        return {"clean": 0, "imputed": 0, "outlier": 0, "suspect": 0, "total": int(len(df))}
    vc = df[flag_col].value_counts(dropna=False).to_dict()
    return {
        "clean": int(vc.get("clean", 0)),
        "imputed": int(vc.get("imputed", 0)),
        "outlier": int(vc.get("outlier", 0)),
        "suspect": int(vc.get("suspect", 0)),
        "total": int(len(df))
    }
