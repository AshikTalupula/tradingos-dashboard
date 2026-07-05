"""Performance Analytics — equity curve, PnL breakdowns, and risk/return."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import APP_ICON
from components.style import inject_global_css
from components.kpi import kpi_grid
from components.tables import empty_state, section
from services.supabase_client import get_executed_trades, get_advisor_recommendations, get_risk_settings, SupabaseConfigError
from utils.calculations import (
    with_datetimes, closed_trades_only, period_pnl, win_rate, profit_factor, avg_winner_loser,
    total_commission_funding, equity_curve, drawdown, max_drawdown_pct, group_pnl,
)
from utils.formatting import fmt_usd, fmt_pct
from charts.pnl import pnl_by_period, pnl_by_group, equity_curve_chart, drawdown_chart
from charts.theme import apply_layout

st.set_page_config(page_title=f"Performance Analytics · {APP_ICON}", page_icon="📊", layout="wide")
inject_global_css()
st.title("📊 Performance Analytics")
st.caption("How the strategy is performing, and where its edge (or its bleed) actually is.")

try:
    trades = get_executed_trades()
    recs = get_advisor_recommendations()
    risk = get_risk_settings()
except SupabaseConfigError as e:
    st.error(str(e))
    st.stop()

trades = with_datetimes(trades, ["approved_at", "executed_at", "closed_at"])
closed = closed_trades_only(trades)

if closed.empty:
    empty_state("No closed trades yet — analytics will populate as trades close.", icon="📉")
    st.stop()

if not recs.empty:
    rec_slim = recs[["id", "suggested_strategy"]].rename(columns={"id": "recommendation_id"})
    closed = closed.merge(rec_slim, on="recommendation_id", how="left")

trading_base = float(risk.iloc[0]["trading_base_usd"]) if not risk.empty else 1000.0

pnl = period_pnl(closed)
wr = win_rate(closed)
pf = profit_factor(closed)
avg_win, avg_loss = avg_winner_loser(closed)
commission, funding = total_commission_funding(trades)
eq = equity_curve(closed, trading_base)
dd = drawdown(eq)
mdd = max_drawdown_pct(eq)

kpi_grid([
    {"label": "Net Profit", "value": fmt_usd(pnl["net"])},
    {"label": "Win Rate", "value": fmt_pct(wr, 1) if wr is not None else "—"},
    {"label": "Profit Factor", "value": f"{pf:.2f}" if pf not in (None, float("inf")) else ("∞" if pf == float("inf") else "—")},
    {"label": "Max Drawdown", "value": fmt_pct(mdd, 1) if mdd is not None else "—"},
])
kpi_grid([
    {"label": "Average Winner", "value": fmt_usd(avg_win) if avg_win is not None else "—"},
    {"label": "Average Loser", "value": fmt_usd(avg_loss) if avg_loss is not None else "—"},
    {"label": "Commission Paid", "value": fmt_usd(commission)},
    {"label": "Funding Paid", "value": fmt_usd(funding)},
])

st.markdown("<br/>", unsafe_allow_html=True)
section("Equity Curve & Drawdown")
fig = equity_curve_chart(eq)
if fig:
    st.plotly_chart(fig, width="stretch")
fig = drawdown_chart(dd)
if fig:
    st.plotly_chart(fig, width="stretch")

st.markdown("<br/>", unsafe_allow_html=True)
col1, col2 = st.columns(2)
with col1:
    section("Daily PnL")
    fig = pnl_by_period(closed, "D", "Daily PnL")
    if fig:
        st.plotly_chart(fig, width="stretch")
with col2:
    section("Weekly PnL")
    fig = pnl_by_period(closed, "W", "Weekly PnL")
    if fig:
        st.plotly_chart(fig, width="stretch")

col3, col4, col5 = st.columns(3)
with col3:
    section("PnL by Strategy")
    g = group_pnl(closed, "suggested_strategy")
    fig = pnl_by_group(g, "suggested_strategy", "PnL by Strategy")
    if fig:
        st.plotly_chart(fig, width="stretch")
    else:
        empty_state("No strategy data yet.")
with col4:
    section("PnL by Market")
    g = group_pnl(closed, "market")
    fig = pnl_by_group(g, "market", "PnL by Market")
    if fig:
        st.plotly_chart(fig, width="stretch")
    else:
        empty_state("No market data yet.")
with col5:
    section("PnL by Direction")
    g = group_pnl(closed, "direction")
    fig = pnl_by_group(g, "direction", "PnL by Direction")
    if fig:
        st.plotly_chart(fig, width="stretch")
    else:
        empty_state("No direction data yet.")

st.markdown("<br/>", unsafe_allow_html=True)
col6, col7 = st.columns(2)
with col6:
    section("PnL by Holding Time")
    hc = closed.copy()
    hc["duration_hours"] = (hc["closed_at"] - hc["executed_at"].fillna(hc["approved_at"])).dt.total_seconds() / 3600.0
    bins = [0, 6, 24, 72, 168, float("inf")]
    labels = ["<6h", "6-24h", "1-3d", "3-7d", ">7d"]
    hc["holding_bucket"] = pd.cut(hc["duration_hours"], bins=bins, labels=labels)
    g = group_pnl(hc, "holding_bucket")
    fig = pnl_by_group(g, "holding_bucket", "PnL by Holding Time")
    if fig:
        st.plotly_chart(fig, width="stretch")
    else:
        empty_state("Not enough closed trades yet.")
with col7:
    section("Risk vs. Return")
    rr = closed.copy()
    rr["size_usd"] = pd.to_numeric(rr["size_usd"], errors="coerce")
    rr["realized_pnl_usd"] = pd.to_numeric(rr["realized_pnl_usd"], errors="coerce")
    if rr["size_usd"].notna().any():
        fig = go.Figure(go.Scatter(
            x=rr["size_usd"], y=rr["realized_pnl_usd"], mode="markers",
            marker=dict(size=10, color=["#22c55e" if v >= 0 else "#ef4444" for v in rr["realized_pnl_usd"]]),
            text=rr["asset"],
        ))
        fig.update_layout(title="Position Size vs. Realized PnL", xaxis_title="Position size ($)", yaxis_title="Realized PnL ($)")
        st.plotly_chart(apply_layout(fig), width="stretch")
    else:
        empty_state("No position-size data yet.")

st.markdown("<br/>", unsafe_allow_html=True)
col8, col9 = st.columns(2)
with col8:
    section("Best Trades")
    best = closed.nlargest(10, "realized_pnl_usd")[["asset", "market", "closed_at", "realized_pnl_usd"]].copy()
    best["realized_pnl_usd"] = best["realized_pnl_usd"].apply(fmt_usd)
    best["closed_at"] = best["closed_at"].dt.strftime("%Y-%m-%d")
    st.dataframe(best, hide_index=True, width="stretch")
with col9:
    section("Worst Trades")
    worst = closed.nsmallest(10, "realized_pnl_usd")[["asset", "market", "closed_at", "realized_pnl_usd"]].copy()
    worst["realized_pnl_usd"] = worst["realized_pnl_usd"].apply(fmt_usd)
    worst["closed_at"] = worst["closed_at"].dt.strftime("%Y-%m-%d")
    st.dataframe(worst, hide_index=True, width="stretch")

st.markdown("<br/>", unsafe_allow_html=True)
section("Capital Utilization")
util = float(pd.to_numeric(closed["size_usd"], errors="coerce").mean()) if not closed.empty else 0.0
kpi_grid([
    {"label": "Avg Position Size", "value": fmt_usd(util)},
    {"label": "Avg Utilization of Base Capital", "value": fmt_pct(100 * util / trading_base if trading_base else 0, 1)},
    {"label": "Trades Closed", "value": str(len(closed))},
])
