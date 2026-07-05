"""Open Positions — every live trade, with monitor context and thesis."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st
import plotly.graph_objects as go

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import APP_ICON
from components.style import inject_global_css, badge
from components.tables import empty_state, section
from services.supabase_client import (
    get_executed_trades, get_symbol_health, get_monitor_alerts, get_advisor_recommendations,
    get_candidates_history, SupabaseConfigError,
)
from utils.calculations import with_datetimes, unrealized_pnl
from utils.formatting import fmt_usd, fmt_pct, fmt_relative_time, pnl_color
from charts.theme import apply_layout

st.set_page_config(page_title=f"Open Positions · {APP_ICON}", page_icon="📈", layout="wide")
inject_global_css()
st.title("📈 Open Positions")
st.caption("Every live trade, marked against the scanner's most recent observed price.")

try:
    trades = get_executed_trades()
    symbol_health = get_symbol_health()
    alerts = get_monitor_alerts()
    recs = get_advisor_recommendations()
    candidates = get_candidates_history(limit=5000)
except SupabaseConfigError as e:
    st.error(str(e))
    st.stop()

trades = with_datetimes(trades, ["approved_at", "executed_at", "closed_at"])
alerts = with_datetimes(alerts, ["created_at"])
recs = with_datetimes(recs, ["reviewed_at"])
candidates = with_datetimes(candidates, ["scan_time_utc"])

open_positions = trades[trades["status"].isin(["open", "pending"])] if not trades.empty else trades

if open_positions.empty:
    empty_state("No open or pending positions right now.", icon="🛌")
    st.stop()

positions = unrealized_pnl(open_positions, symbol_health)
positions["holding_time"] = (pd.Timestamp.utcnow() - positions["executed_at"].fillna(positions["approved_at"])).dt.total_seconds() / 3600.0

# Attach latest monitor alert + advisor recommendation context per trade.
if not alerts.empty:
    latest_alerts = alerts.sort_values("created_at").groupby("trade_id").tail(1)
    positions = positions.merge(
        latest_alerts[["trade_id", "action_suggested", "rationale", "severity"]],
        left_on="id", right_on="trade_id", how="left", suffixes=("", "_alert"),
    )
else:
    positions["action_suggested"] = None
    positions["rationale"] = None
    positions["severity"] = None

if not recs.empty:
    rec_slim = recs[["id", "recommendation_summary", "thesis", "status"]].rename(
        columns={"id": "recommendation_id", "status": "rec_status"})
    positions = positions.merge(rec_slim, on="recommendation_id", how="left")

display_cols = ["asset", "market", "direction", "entry_price", "current_price", "unrealized_pnl_usd",
                 "unrealized_pnl_pct", "stop_loss", "take_profit", "fees", "holding_time", "status", "action_suggested"]
display_df = positions[display_cols].copy()
display_df["holding_time"] = display_df["holding_time"].apply(lambda h: f"{h:.1f}h" if pd.notna(h) else "—")
for c in ["entry_price", "current_price", "unrealized_pnl_usd", "stop_loss", "take_profit", "fees"]:
    display_df[c] = display_df[c].apply(fmt_usd)
display_df["unrealized_pnl_pct"] = positions["unrealized_pnl_pct"].apply(lambda v: fmt_pct(v, 1))

section("Positions")
event = st.dataframe(
    display_df, width="stretch", hide_index=True, height=300,
    on_select="rerun", selection_mode="single-row", key="positions_table",
)
selected_rows = event.selection.rows if hasattr(event, "selection") else []

st.markdown("<br/>", unsafe_allow_html=True)
section("Position Detail")

if selected_rows:
    row = positions.iloc[selected_rows[0]]
    left, right = st.columns([2, 1])
    with left:
        st.markdown(f"### {row['asset']} · {row['market']} · {(row.get('direction') or 'long').upper()}")
        st.markdown(" ".join([
            badge(row["status"], row["status"]),
            badge("Paper" if row.get("paper") else "Live", "info" if row.get("paper") else "ok"),
        ]), unsafe_allow_html=True)
        st.markdown(f"**Trade thesis:** {row.get('recommendation_summary') or '—'}")
        thesis = row.get("thesis") or []
        if isinstance(thesis, list) and thesis:
            for t in thesis:
                st.markdown(f"- {t}")
        st.markdown(f"**Monitor recommendation:** {row.get('action_suggested') or 'hold (no alert yet)'}")
        if row.get("rationale"):
            st.caption(row["rationale"])

        asset_history = candidates[candidates["asset"] == row["asset"]].sort_values("scan_time_utc")
        if not asset_history.empty and asset_history["current_price"].notna().any():
            fig = go.Figure(go.Scatter(
                x=asset_history["scan_time_utc"], y=asset_history["current_price"].astype(float),
                mode="lines+markers", line=dict(color="#3b82f6", width=2),
            ))
            if pd.notna(row.get("entry_price")):
                fig.add_hline(y=float(row["entry_price"]), line_dash="dot", line_color="#9aa7b8",
                              annotation_text="entry")
            if pd.notna(row.get("stop_loss")):
                fig.add_hline(y=float(row["stop_loss"]), line_dash="dot", line_color="#ef4444",
                              annotation_text="stop")
            if pd.notna(row.get("take_profit")):
                fig.add_hline(y=float(row["take_profit"]), line_dash="dot", line_color="#22c55e",
                              annotation_text="target")
            fig.update_layout(title=f"{row['asset']} — scanner-observed price")
            st.plotly_chart(apply_layout(fig), width="stretch")
        else:
            st.caption("No scanner price history available yet for this asset.")

    with right:
        st.metric("Entry", fmt_usd(row.get("entry_price")))
        st.metric("Current (last scan)", fmt_usd(row.get("current_price")))
        st.metric("Unrealized PnL", fmt_usd(row.get("unrealized_pnl_usd")))
        st.metric("Stop Loss", fmt_usd(row.get("stop_loss")))
        st.metric("Target", fmt_usd(row.get("take_profit")))
        st.metric("Commission paid", fmt_usd(row.get("fees")))
        st.metric("Leverage", f"{row.get('leverage')}x" if pd.notna(row.get("leverage")) else "—")
        st.caption(f"Opened {fmt_relative_time(row.get('executed_at') or row.get('approved_at'))}")

    with st.expander("Trailing stop rule (raw)"):
        st.json(row.get("trailing_stop") or {})
else:
    empty_state("Select a row above to see full position detail and its price chart.", icon="👆")
