"""Trade Advisor — every recommendation (and rejection) the Advisor has produced."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import APP_ICON
from components.style import inject_global_css, badge
from components.tables import empty_state, section
from services.supabase_client import get_advisor_recommendations, get_candidates_history, SupabaseConfigError
from utils.calculations import with_datetimes
from utils.formatting import fmt_usd, fmt_relative_time
from utils.jsonb import with_extracted

st.set_page_config(page_title=f"Trade Advisor · {APP_ICON}", page_icon="🧠", layout="wide")
inject_global_css()
st.title("🧠 Trade Advisor")
st.caption("Every candidate the Advisor reviewed: recommended, rejected, or expired.")

try:
    recs = get_advisor_recommendations()
    candidates = get_candidates_history(limit=5000)
except SupabaseConfigError as e:
    st.error(str(e))
    st.stop()

if recs.empty:
    empty_state("No advisor recommendations recorded yet.")
    st.stop()

recs = with_datetimes(recs, ["reviewed_at", "user_decision_at", "outcome_closed_at"])
recs = with_extracted(recs, "trade_plan", {
    "suggested_entry": "entry_zone", "suggested_stop": "stop_loss", "suggested_leverage": "suggested_leverage",
    "est_position_usd": "est_position_usd", "est_risk_usd": "est_risk_usd",
    "risk_reward_estimate": "risk_reward_estimate", "suggested_allocation_pct": "suggested_allocation_pct",
})
recs["suggested_target"] = recs["trade_plan"].apply(
    lambda tp: ", ".join(str(x) for x in tp.get("take_profit", [])) if isinstance(tp, dict) and tp.get("take_profit") else None
)

if not candidates.empty:
    cand_slim = candidates[["id", "asset", "market", "current_price"]].rename(columns={"id": "candidate_id"})
    recs = recs.merge(cand_slim, on="candidate_id", how="left")
else:
    recs["asset"] = None
    recs["market"] = None

# --- Filters -----------------------------------------------------------------
c1, c2, c3, c4, c5 = st.columns(5)
statuses = sorted(recs["status"].dropna().unique().tolist())
status_sel = c1.multiselect("Status", statuses, default=statuses)

decisions = sorted(recs["decision"].dropna().unique().tolist())
decision_sel = c2.multiselect("Decision", decisions, default=decisions)

convictions = sorted(recs["conviction"].dropna().unique().tolist())
conviction_sel = c3.multiselect("Tier", convictions, default=convictions)

freshness_opts = sorted(recs["freshness"].dropna().unique().tolist())
freshness_sel = c4.multiselect("Freshness", freshness_opts, default=freshness_opts)

search = c5.text_input("Search asset", "")

filtered = recs.copy()
if status_sel:
    filtered = filtered[filtered["status"].isin(status_sel)]
if decision_sel:
    filtered = filtered[filtered["decision"].isin(decision_sel)]
if conviction_sel:
    filtered = filtered[filtered["conviction"].isin(conviction_sel) | filtered["conviction"].isna()]
if freshness_sel:
    filtered = filtered[filtered["freshness"].isin(freshness_sel) | filtered["freshness"].isna()]
if search:
    filtered = filtered[filtered["asset"].str.contains(search, case=False, na=False)]

filtered = filtered.sort_values("reviewed_at", ascending=False)
st.caption(f"{len(filtered):,} of {len(recs):,} recommendations match the current filters.")

display_cols = ["reviewed_at", "asset", "market", "decision", "conviction", "status", "freshness",
                 "rank_among_run", "expected_holding_period"]
display_df = filtered[display_cols].copy()
display_df["reviewed_at"] = display_df["reviewed_at"].dt.strftime("%Y-%m-%d %H:%M UTC")

section("Recommendations")
event = st.dataframe(
    display_df, width="stretch", hide_index=True, height=420,
    on_select="rerun", selection_mode="single-row", key="advisor_table",
)
selected_rows = event.selection.rows if hasattr(event, "selection") else []

st.markdown("<br/>", unsafe_allow_html=True)
section("Recommendation Detail")

if selected_rows:
    row = filtered.iloc[selected_rows[0]]
    left, right = st.columns([2, 1])
    with left:
        st.markdown(f"### {row.get('asset') or '—'} · {row.get('market') or '—'}")
        badges = [badge(row["decision"] or "—", row["decision"])]
        if row.get("conviction"):
            badges.append(badge(row["conviction"], row["conviction"]))
        badges.append(badge(row["status"], row["status"]))
        st.markdown(" ".join(badges), unsafe_allow_html=True)
        st.markdown(f"**Recommendation:** {row.get('recommendation_summary') or '—'}")
        st.markdown(f"**Persistence:** {row.get('persistence_summary') or '—'}")
        if row.get("rejection_reason"):
            st.markdown(f"**Rejection reason:** {row['rejection_reason']}")
        thesis = row.get("thesis") or []
        if len(thesis):
            st.markdown("**Thesis**")
            for t in thesis:
                st.markdown(f"- {t}")
        counters = row.get("counter_arguments") or []
        if len(counters):
            st.markdown("**Counter-arguments**")
            for t in counters:
                st.markdown(f"- {t}")
        risk_flags = row.get("risk_flags") or []
        if len(risk_flags):
            st.markdown("**Risk flags**")
            for t in risk_flags:
                st.markdown(f"- ⚠️ {t}")
        invalidation = row.get("invalidation_conditions") or []
        if len(invalidation):
            st.markdown("**Invalidation conditions**")
            for t in invalidation:
                st.markdown(f"- {t}")
    with right:
        st.metric("Suggested entry", row.get("suggested_entry") or "—")
        st.metric("Suggested stop", str(row.get("suggested_stop")) if row.get("suggested_stop") is not None else "—")
        st.metric("Suggested target(s)", row.get("suggested_target") or "—")
        st.metric("Position size", fmt_usd(row.get("est_position_usd")) if row.get("est_position_usd") is not None else "—")
        st.metric("Leverage", str(row.get("suggested_leverage")) if row.get("suggested_leverage") is not None else "—")
        st.metric("Risk : Reward", row.get("risk_reward_estimate") or "—")
        st.metric("Expected risk", fmt_usd(row.get("est_risk_usd")) if row.get("est_risk_usd") is not None else "—")
        st.metric("Holding period", row.get("expected_holding_period") or "—")
        st.caption(f"Reviewed {fmt_relative_time(row['reviewed_at'])}")

    with st.expander("Full trade plan (raw)"):
        st.json(row.get("trade_plan") or {})
    with st.expander("Reasoning (raw)"):
        st.json(row.get("reasoning") or {})
    with st.expander("Live verification (raw)"):
        st.json(row.get("live_verification") or {})
else:
    empty_state("Select a row above to see the full recommendation.", icon="👆")
