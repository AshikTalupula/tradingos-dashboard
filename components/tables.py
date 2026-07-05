"""Shared table/empty-state helpers so every page renders data consistently."""
from __future__ import annotations

import pandas as pd
import streamlit as st


def empty_state(message: str, icon: str = "🛰️") -> None:
    st.markdown(
        f"""<div class="panel" style="text-align:center; padding:36px 18px; color:#9aa7b8;">
            <div style="font-size:1.8rem;">{icon}</div>
            <div style="margin-top:8px;">{message}</div>
        </div>""",
        unsafe_allow_html=True,
    )


def data_table(df: pd.DataFrame, column_config: dict | None = None, height: int | None = None,
               hide_index: bool = True, width: str = "stretch") -> None:
    if df.empty:
        empty_state("No rows match the current filters.")
        return
    st.dataframe(
        df,
        column_config=column_config,
        hide_index=hide_index,
        width=width,
        height=height,
    )


def section(title: str):
    st.markdown(f'<div class="panel-title">{title}</div>', unsafe_allow_html=True)
