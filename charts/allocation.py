"""Allocation / exposure donut and bar charts for the Portfolio page."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from charts.theme import apply_layout, COLORWAY


def allocation_donut(alloc_df: pd.DataFrame, title: str = "Capital Allocation"):
    if alloc_df.empty:
        return None
    fig = go.Figure(go.Pie(
        labels=alloc_df["label"], values=alloc_df["value"], hole=0.6,
        marker=dict(colors=COLORWAY), textinfo="label+percent",
    ))
    fig.update_layout(title=title, showlegend=True)
    return apply_layout(fig, height=340)


def exposure_bars(exposure: dict, title: str = "Exposure"):
    labels = list(exposure.keys())
    values = list(exposure.values())
    fig = go.Figure(go.Bar(x=labels, y=values, marker_color=COLORWAY[: len(labels)]))
    fig.update_layout(title=title, yaxis_title="USD")
    return apply_layout(fig, height=280)
