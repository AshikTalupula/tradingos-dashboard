"""Small helpers for pulling scalar fields out of Supabase jsonb columns.

supabase-py already deserializes jsonb into dict/list, so these are plain
dict-walks — no json.loads needed.
"""
from __future__ import annotations

import pandas as pd


def extract_field(df: pd.DataFrame, col: str, key: str, default=None):
    """New Series pulling df[col][key] for a dict-valued jsonb column."""
    if df.empty or col not in df.columns:
        return pd.Series([default] * len(df), index=df.index)
    return df[col].apply(lambda v: v.get(key, default) if isinstance(v, dict) else default)


def with_extracted(df: pd.DataFrame, col: str, mapping: dict[str, str]) -> pd.DataFrame:
    """mapping: {new_column_name: jsonb_key}"""
    df = df.copy()
    for new_col, key in mapping.items():
        df[new_col] = extract_field(df, col, key)
    return df
