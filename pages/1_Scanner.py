"""Scanner — every candidate the Market Intelligence Engine has ever flagged."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import APP_ICON
from components.style import inject_global_css, badge
from components.tables import empty_state, section
from services.supabase_client import get_candidates_history, SupabaseConfigError
from utils.calculations import with_datetimes
from utils.formatting import fmt_usd, fmt_relative_time, truncate
from utils.jsonb import with_extracted

st.set_page_config(page_title=f"Scanner · {APP_ICON}", page_icon="🔎", layout="wide")
inject_global_css()
st.title("🔎 Scanner")
st.caption("Every candidate the Market Intelligence Engine has flagged, qualified or not.")

try:
    df = get_candidates_history(limit=5000)
except SupabaseConfigError as e:
    st.error(str(e))
    st.stop()

if df.empty:
    empty_state("No scanner candidates recorded yet.")
    st.stop()

df = with_datetimes(df, ["scan_time_utc", "created_at"])
df = with_extracted(df, "supporting_metrics", {"rank_score": "rank_score", "relative_volume": "relative_volume"})

# --- Filters -----------------------------------------------------------------
with st.container():
    c1, c2, c3, c4, c5 = st.columns(5)
    markets = sorted(df["market"].dropna().unique().tolist())
    market_sel = c1.multiselect("Market", markets, default=markets)

    directions = sorted(df["direction"].dropna().unique().tolist())
    direction_sel = c2.multiselect("Direction", directions, default=directions)

    strategies = sorted(df["suggested_strategy_type"].dropna().unique().tolist())
    strategy_sel = c3.multiselect("Strategy", strategies, default=strategies)

    stages = sorted(df["trade_lifecycle_stage"].dropna().unique().tolist())
    stage_sel = c4.multiselect("Lifecycle Stage", stages, default=stages)

    remaining_opts = sorted(df["opportunity_remaining"].dropna().unique().tolist())
    remaining_sel = c5.multiselect("Opportunity Remaining", remaining_opts, default=remaining_opts)

    c6, c7, c8 = st.columns([2, 1, 1])
    search = c6.text_input("Search asset", "")
    qualifies_only = c7.checkbox("Qualified only", value=True)
    capped_only = c8.checkbox("Output-capped only", value=False)

filtered = df.copy()
if market_sel:
    filtered = filtered[filtered["market"].isin(market_sel)]
if direction_sel:
    filtered = filtered[filtered["direction"].isin(direction_sel) | filtered["direction"].isna()]
if strategy_sel:
    filtered = filtered[filtered["suggested_strategy_type"].isin(strategy_sel) | filtered["suggested_strategy_type"].isna()]
if stage_sel:
    filtered = filtered[filtered["trade_lifecycle_stage"].isin(stage_sel) | filtered["trade_lifecycle_stage"].isna()]
if remaining_sel:
    filtered = filtered[filtered["opportunity_remaining"].isin(remaining_sel) | filtered["opportunity_remaining"].isna()]
if search:
    filtered = filtered[filtered["asset"].str.contains(search, case=False, na=False)]
if qualifies_only:
    filtered = filtered[filtered["qualifies"] == True]  # noqa: E712
if capped_only:
    filtered = filtered[filtered["was_output_capped"] == True]  # noqa: E712

filtered = filtered.sort_values(["scan_time_utc", "rank_score"], ascending=[False, False])

st.caption(f"{len(filtered):,} of {len(df):,} candidates match the current filters.")

display_cols = [
    "scan_time_utc", "asset", "market", "direction", "current_price", "suggested_strategy_type",
    "trade_lifecycle_stage", "opportunity_remaining", "rank_score", "qualifies", "was_output_capped", "status",
]
display_df = filtered[display_cols].copy()
display_df["scan_time_utc"] = display_df["scan_time_utc"].dt.strftime("%Y-%m-%d %H:%M UTC")
display_df["current_price"] = display_df["current_price"].apply(fmt_usd)

section("Candidates")
event = st.dataframe(
    display_df,
    width="stretch",
    hide_index=True,
    height=420,
    on_select="rerun",
    selection_mode="single-row",
    key="scanner_table",
)

selected_rows = event.selection.rows if hasattr(event, "selection") else []

st.markdown("<br/>", unsafe_allow_html=True)
section("Evidence")

if selected_rows:
    row = filtered.iloc[selected_rows[0]]
    left, right = st.columns([2, 1])
    with left:
        st.markdown(f"### {row['asset']} · {row['market']} · {row.get('direction') or 'NONE'}")
        st.markdown(f"**Reason detected:** {row.get('reason_detected') or '—'}")
        st.markdown(f"**Primary catalyst:** {row.get('primary_catalyst') or '—'}")
        st.markdown(f"**Technical summary:** {row.get('technical_summary') or '—'}")
        st.markdown(f"**Market context:** {row.get('market_context') or '—'}")
        st.markdown(f"**Evidence summary:** {row.get('evidence_summary') or '—'}")
        st.markdown(f"**Potential risks:** {row.get('potential_risks') or '—'}")
    with right:
        st.metric("Rank score", f"{row.get('rank_score'):.2f}" if pd.notna(row.get("rank_score")) else "—")
        st.metric("Opportunity remaining", row.get("opportunity_remaining") or "—")
        st.metric("Lifecycle stage", row.get("trade_lifecycle_stage") or "—")
        st.markdown(badge("Qualified" if row.get("qualifies") else "Not qualified",
                           "ok" if row.get("qualifies") else "error"), unsafe_allow_html=True)
        if row.get("was_output_capped"):
            st.markdown(badge("Output-capped", "warn"), unsafe_allow_html=True)
        st.caption(f"Scanned {fmt_relative_time(row['scan_time_utc'])}")

    with st.expander("Raw evidence (pillars, vetoes, downgrades)"):
        st.json(row.get("evidence") or {})
    with st.expander("Opportunity quality (per-dimension read)"):
        st.json(row.get("opportunity_quality") or {})
    with st.expander("Supporting metrics"):
        st.json(row.get("supporting_metrics") or {})
else:
    empty_state("Select a row above to see its full evidence.", icon="👆")
