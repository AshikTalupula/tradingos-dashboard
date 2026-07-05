"""Trade History — every completed trade, closed and journaled."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import APP_ICON
from components.style import inject_global_css, badge
from components.tables import empty_state, section
from services.supabase_client import get_executed_trades, get_advisor_recommendations, get_advisor_runs, SupabaseConfigError
from utils.calculations import with_datetimes, closed_trades_only
from utils.formatting import fmt_usd, fmt_pct

st.set_page_config(page_title=f"Trade History · {APP_ICON}", page_icon="📜", layout="wide")
inject_global_css()
st.title("📜 Trade History")
st.caption("Every completed trade, with strategy, regime, and journal context.")

try:
    trades = get_executed_trades()
    recs = get_advisor_recommendations()
    advisor_runs = get_advisor_runs()
except SupabaseConfigError as e:
    st.error(str(e))
    st.stop()

trades = with_datetimes(trades, ["approved_at", "executed_at", "closed_at"])
closed = closed_trades_only(trades)

if closed.empty:
    empty_state("No closed trades yet — nothing to show until the first position closes.", icon="🕰️")
    st.stop()

# Strategy + market regime enrichment via advisor_recommendations / advisor_runs.
if not recs.empty:
    rec_slim = recs[["id", "suggested_strategy", "scan_run_id"]].rename(columns={"id": "recommendation_id"})
    closed = closed.merge(rec_slim, on="recommendation_id", how="left")
else:
    closed["suggested_strategy"] = None
    closed["scan_run_id"] = None

if not advisor_runs.empty and "scan_run_ids" in advisor_runs.columns:
    exploded = advisor_runs[["market_regime", "scan_run_ids"]].explode("scan_run_ids").rename(
        columns={"scan_run_ids": "scan_run_id"})
    closed = closed.merge(exploded, on="scan_run_id", how="left")
else:
    closed["market_regime"] = None

closed["duration_hours"] = (closed["closed_at"] - closed["executed_at"].fillna(closed["approved_at"])).dt.total_seconds() / 3600.0
closed["realized_pnl_usd"] = pd.to_numeric(closed["realized_pnl_usd"], errors="coerce")
closed["net_profit"] = closed["realized_pnl_usd"] - pd.to_numeric(closed["fees"], errors="coerce").fillna(0.0)
closed["outcome"] = closed["realized_pnl_usd"].apply(
    lambda v: "Win" if pd.notna(v) and v > 0 else ("Loss" if pd.notna(v) and v < 0 else "Breakeven"))

# --- Filters -----------------------------------------------------------------
c1, c2, c3, c4, c5 = st.columns(5)
min_date = closed["closed_at"].min().date()
max_date = closed["closed_at"].max().date()
date_range = c1.date_input("Closed between", value=(min_date, max_date), min_value=min_date, max_value=max_date)

strategies = sorted(closed["suggested_strategy"].dropna().unique().tolist())
strategy_sel = c2.multiselect("Strategy", strategies, default=strategies)

markets = sorted(closed["market"].dropna().unique().tolist())
market_sel = c3.multiselect("Market", markets, default=markets)

directions = sorted(closed["direction"].dropna().unique().tolist())
direction_sel = c4.multiselect("Direction", directions, default=directions)

outcome_sel = c5.multiselect("Outcome", ["Win", "Loss", "Breakeven"], default=["Win", "Loss", "Breakeven"])

filtered = closed.copy()
if isinstance(date_range, tuple) and len(date_range) == 2:
    start, end = date_range
    filtered = filtered[(filtered["closed_at"].dt.date >= start) & (filtered["closed_at"].dt.date <= end)]
if strategy_sel:
    filtered = filtered[filtered["suggested_strategy"].isin(strategy_sel) | filtered["suggested_strategy"].isna()]
if market_sel:
    filtered = filtered[filtered["market"].isin(market_sel)]
if direction_sel:
    filtered = filtered[filtered["direction"].isin(direction_sel)]
if outcome_sel:
    filtered = filtered[filtered["outcome"].isin(outcome_sel)]

filtered = filtered.sort_values("closed_at", ascending=False)
st.caption(f"{len(filtered):,} of {len(closed):,} closed trades match the current filters.")

display_df = filtered[[
    "closed_at", "asset", "market", "direction", "entry_price", "exit_price", "duration_hours",
    "realized_pnl_usd", "fees", "net_profit", "suggested_strategy", "market_regime", "exit_reason", "outcome",
]].copy()
display_df["closed_at"] = display_df["closed_at"].dt.strftime("%Y-%m-%d %H:%M UTC")
display_df["duration_hours"] = display_df["duration_hours"].apply(lambda h: f"{h:.1f}h" if pd.notna(h) else "—")
for c in ["entry_price", "exit_price", "realized_pnl_usd", "fees", "net_profit"]:
    display_df[c] = display_df[c].apply(fmt_usd)

section("Closed Trades")
st.dataframe(display_df, width="stretch", hide_index=True, height=460)

with st.expander("Journal entries (thesis review / lessons learned)"):
    for _, row in filtered.iterrows():
        journal = row.get("journal")
        if isinstance(journal, dict) and journal:
            st.markdown(f"**{row['asset']}** — {row['closed_at'].strftime('%Y-%m-%d')}")
            for k, v in journal.items():
                st.markdown(f"- *{k.replace('_', ' ')}:* {v}")
            st.markdown("---")
