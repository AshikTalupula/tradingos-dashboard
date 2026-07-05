"""AI Insights — the morning report: what the AI is seeing and why."""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import APP_ICON
from components.style import inject_global_css, badge
from components.tables import empty_state, section
from services.supabase_client import (
    get_latest_scan_runs, get_latest_candidates, get_advisor_runs, get_advisor_recommendations,
    get_monitor_alerts, SupabaseConfigError,
)
from utils.calculations import with_datetimes
from utils.formatting import fmt_relative_time, truncate

st.set_page_config(page_title=f"AI Insights · {APP_ICON}", page_icon="🗞️", layout="wide")
inject_global_css()
st.title("🗞️ AI Insights")
st.caption("The institutional-desk morning report: what the scanner, advisor, and monitor are seeing.")

try:
    scan_runs = get_latest_scan_runs()
    candidates = get_latest_candidates(qualifies_only=True)
    advisor_runs = get_advisor_runs()
    recs = get_advisor_recommendations()
    alerts = get_monitor_alerts()
except SupabaseConfigError as e:
    st.error(str(e))
    st.stop()

scan_runs = with_datetimes(scan_runs, ["scan_time_utc"])
candidates = with_datetimes(candidates, ["scan_time_utc"])
advisor_runs = with_datetimes(advisor_runs, ["run_at"])
recs = with_datetimes(recs, ["reviewed_at"])
alerts = with_datetimes(alerts, ["created_at"])

latest_run = advisor_runs.sort_values("run_at", ascending=False).iloc[0] if not advisor_runs.empty else None

col1, col2 = st.columns(2)

with col1:
    section("Latest Scanner Summary")
    if scan_runs.empty:
        empty_state("No scanner runs yet.")
    else:
        for _, run in scan_runs.sort_values("scan_time_utc", ascending=False).iterrows():
            fs = run.get("funnel_summary") or {}
            st.markdown(f"**{run['market'].title()}** · {fmt_relative_time(run['scan_time_utc'])}")
            st.caption(
                f"Universe {fs.get('universe', '—')} → attention {fs.get('attention_flagged', '—')} "
                f"→ catalyst-checked {fs.get('catalyst_checked', '—')} → technical {fs.get('technical_passed', '—')} "
                f"→ qualified **{fs.get('qualified', '—')}**"
            )
        dq_issues = [r.get("data_quality", {}).get("degraded") for _, r in scan_runs.iterrows() if r.get("data_quality")]
        dq_issues = [d for d in dq_issues if d]
        if dq_issues:
            st.warning(f"Degraded this run: {', '.join(sorted(set(sum(dq_issues, []))))}")

with col2:
    section("Latest Advisor Summary")
    if latest_run is None:
        empty_state("No advisor runs yet.")
    else:
        st.markdown(latest_run.get("market_summary") or "_No commentary recorded._")
        st.caption(f"Reviewed {latest_run.get('candidates_reviewed', '—')} candidates, "
                   f"recommended {latest_run.get('recommended_count', '—')} · {fmt_relative_time(latest_run['run_at'])}")
        if latest_run.get("tier_a_explanation"):
            st.markdown(f"**Why no Tier A (if none):** {latest_run['tier_a_explanation']}")
        if latest_run.get("best_trade_asset"):
            st.markdown(f"**If this were one trade:** {latest_run['best_trade_asset']} — {latest_run.get('best_trade_reasoning') or ''}")

st.markdown("<br/>", unsafe_allow_html=True)
section("Latest Monitor Summary")
if alerts.empty:
    empty_state("No monitor alerts recorded yet — silence can mean everything's healthy.")
else:
    recent_alerts = alerts.sort_values("created_at", ascending=False).head(8)
    for _, a in recent_alerts.iterrows():
        sev_key = {"info": "info", "warning": "warn", "critical": "error"}.get(a.get("severity"), "info")
        st.markdown(
            f"{badge(a.get('severity', 'info'), sev_key)} **{a.get('action_suggested') or '—'}** — "
            f"{a.get('rationale') or ''} · {fmt_relative_time(a['created_at'])}",
            unsafe_allow_html=True,
        )

st.markdown("<br/>", unsafe_allow_html=True)
col3, col4 = st.columns(2)
with col3:
    section("Top Opportunities (latest qualified candidates)")
    if candidates.empty:
        empty_state("No qualified candidates in the latest scans.")
    else:
        from utils.jsonb import with_extracted
        c = with_extracted(candidates, "supporting_metrics", {"rank_score": "rank_score"})
        top = c.sort_values("rank_score", ascending=False).head(8)
        for _, row in top.iterrows():
            st.markdown(f"**{row['asset']}** ({row['market']}) — {row.get('suggested_strategy_type') or '—'} · "
                        f"rank {row.get('rank_score', 0):.1f}")
            st.caption(truncate(row.get("evidence_summary"), 160))

with col4:
    section("Recently Rejected Opportunities")
    if recs.empty:
        empty_state("No advisor reviews yet.")
    else:
        rejected = recs[recs["decision"] == "reject"].sort_values("reviewed_at", ascending=False).head(8)
        for _, row in rejected.iterrows():
            st.markdown(f"**{row.get('recommendation_summary') or 'Rejected candidate'}**")
            st.caption(truncate(row.get("rejection_reason"), 160))

st.markdown("<br/>", unsafe_allow_html=True)
col5, col6 = st.columns(2)
with col5:
    section("Current Market Bias")
    if latest_run is not None:
        st.markdown(f"**Regime:** {latest_run.get('market_regime') or '—'}")
        st.markdown(f"**Strongest sector:** {latest_run.get('best_sector') or '—'}")
        st.markdown(f"**Weakest sector:** {latest_run.get('weakest_sector') or '—'}")
        st.markdown(f"**Best asset class:** {latest_run.get('best_asset_class') or '—'}")
        st.markdown(f"**Average candidate quality:** {latest_run.get('avg_candidate_quality') or '—'}")
        st.markdown(f"**Opportunity level:** {latest_run.get('opportunity_level') or '—'}")
    else:
        empty_state("No advisor runs yet.")

with col6:
    section("Recent Recommendations")
    if recs.empty:
        empty_state("No recommendations yet.")
    else:
        recent = recs[recs["decision"] == "recommend"].sort_values("reviewed_at", ascending=False).head(8)
        if recent.empty:
            empty_state("No recommendations yet this cycle.")
        for _, row in recent.iterrows():
            st.markdown(
                f"{badge(row.get('conviction') or '—', row.get('conviction'))} {row.get('recommendation_summary') or '—'} "
                f"· {fmt_relative_time(row['reviewed_at'])}",
                unsafe_allow_html=True,
            )

st.markdown("<br/>", unsafe_allow_html=True)
section("Daily AI Commentary (recent advisor runs)")
if advisor_runs.empty:
    empty_state("No advisor runs recorded yet.")
else:
    for _, run in advisor_runs.sort_values("run_at", ascending=False).head(5).iterrows():
        with st.expander(f"{run['run_at'].strftime('%Y-%m-%d %H:%M UTC')} — {run.get('market_regime') or 'regime unknown'}"):
            st.markdown(run.get("market_summary") or "_No commentary recorded._")
            if run.get("data_issues"):
                st.warning(run["data_issues"])
