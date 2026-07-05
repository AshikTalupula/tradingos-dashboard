"""PnL bar/line charts: daily/weekly/monthly PnL and PnL-by-group."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from charts.theme import apply_layout


def pnl_by_period(closed: pd.DataFrame, freq: str = "D", title: str = "Daily PnL"):
    if closed.empty or "closed_at" not in closed.columns:
        return None
    df = closed.dropna(subset=["closed_at"]).copy()
    df["realized_pnl_usd"] = pd.to_numeric(df["realized_pnl_usd"], errors="coerce").fillna(0.0)
    grouped = df.set_index("closed_at").resample(freq)["realized_pnl_usd"].sum().reset_index()
    colors = ["#22c55e" if v >= 0 else "#ef4444" for v in grouped["realized_pnl_usd"]]
    fig = go.Figure(go.Bar(x=grouped["closed_at"], y=grouped["realized_pnl_usd"], marker_color=colors))
    fig.update_layout(title=title)
    return apply_layout(fig)


def pnl_by_group(grouped_df: pd.DataFrame, group_col: str, title: str):
    if grouped_df.empty:
        return None
    colors = ["#22c55e" if v >= 0 else "#ef4444" for v in grouped_df["net_pnl"]]
    fig = go.Figure(go.Bar(x=grouped_df[group_col], y=grouped_df["net_pnl"], marker_color=colors))
    fig.update_layout(title=title, xaxis_title=None, yaxis_title="Net PnL ($)")
    return apply_layout(fig)


def equity_curve_chart(equity_df: pd.DataFrame, title: str = "Equity Curve"):
    if equity_df.empty:
        return None
    fig = go.Figure(go.Scatter(
        x=equity_df["closed_at"], y=equity_df["equity"],
        mode="lines", line=dict(color="#3b82f6", width=2),
        fill="tozeroy", fillcolor="rgba(59,130,246,0.12)",
    ))
    fig.update_layout(title=title, yaxis_title="Equity ($)")
    return apply_layout(fig)


def drawdown_chart(dd_df: pd.DataFrame, title: str = "Drawdown"):
    if dd_df.empty:
        return None
    fig = go.Figure(go.Scatter(
        x=dd_df["closed_at"], y=dd_df["drawdown_pct"],
        mode="lines", line=dict(color="#ef4444", width=2),
        fill="tozeroy", fillcolor="rgba(239,68,68,0.15)",
    ))
    fig.update_layout(title=title, yaxis_title="Drawdown (%)")
    return apply_layout(fig, height=220)
