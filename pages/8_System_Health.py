"""System Health — is TradingOS actually healthy right now?

Everything on this page is derived from Supabase-recorded facts only (no
GitHub API / broker API calls from the dashboard, per the read-only design
principle). Where a metric genuinely isn't tracked yet by the upstream
routines, this page says so instead of estimating it.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import APP_ICON
from components.style import inject_global_css, badge, health_dot
from components.kpi import kpi_grid
from components.tables import empty_state, section
from services.supabase_client import (
    get_scan_runs, get_advisor_runs, get_executed_trades, get_monitor_alerts,
    get_symbol_health, get_edgar_usage, SupabaseConfigError, get_client,
)
from utils.calculations import with_datetimes
from utils.formatting import fmt_relative_time, fmt_num

st.set_page_config(page_title=f"System Health · {APP_ICON}", page_icon="🩺", layout="wide")
inject_global_css()
st.title("🩺 System Health")
st.caption("Operational status of every TradingOS component, derived from Supabase alone.")

try:
    scan_runs = get_scan_runs(limit=500)
    advisor_runs = get_advisor_runs()
    trades = get_executed_trades()
    alerts = get_monitor_alerts()
    symbol_health = get_symbol_health()
    edgar = get_edgar_usage()
except SupabaseConfigError as e:
    st.error(str(e))
    st.stop()

scan_runs = with_datetimes(scan_runs, ["scan_time_utc"])
advisor_runs = with_datetimes(advisor_runs, ["run_at"])
trades = with_datetimes(trades, ["approved_at", "executed_at", "closed_at"])
alerts = with_datetimes(alerts, ["created_at"])

now = pd.Timestamp.utcnow()


def freshness(ts, ok_h, warn_h):
    if ts is None or pd.isna(ts):
        return "error", "no data"
    age_h = (now - ts).total_seconds() / 3600
    status = "ok" if age_h <= ok_h else ("warn" if age_h <= warn_h else "error")
    return status, fmt_relative_time(ts)


last_scan = scan_runs["scan_time_utc"].max() if not scan_runs.empty else None
last_advisor = advisor_runs["run_at"].max() if not advisor_runs.empty else None
last_monitor = alerts["created_at"].max() if not alerts.empty else None
last_exec = trades["executed_at"].max() if not trades.empty and trades["executed_at"].notna().any() else None

scanner_status, scanner_age = freshness(last_scan, 12, 30)
advisor_status, advisor_age = freshness(last_advisor, 6, 12)
monitor_status, monitor_age = freshness(last_monitor, 8, 24)
exec_status = "ok" if last_exec is not None else "warn"

# --- Component status row ---------------------------------------------------
section("Component Status")
cols = st.columns(6)
components = [
    ("Scanner", scanner_status, scanner_age),
    ("Advisor", advisor_status, advisor_age),
    ("Execution", exec_status, fmt_relative_time(last_exec) if last_exec is not None else "no trades yet"),
    ("Monitor", monitor_status, monitor_age),
    ("Supabase", "ok", "reachable (this page loaded)"),
    ("GitHub Actions", scanner_status, "inferred from last scan write — dashboard doesn't call the GitHub API"),
]
for col, (name, status, sub) in zip(cols, components):
    with col:
        st.markdown(
            f"""<div class="kpi-card">
                <div class="kpi-label">{health_dot(status)}{name}</div>
                <div class="kpi-value" style="font-size:1rem;">{status.upper()}</div>
                <div class="kpi-sub">{sub}</div>
            </div>""",
            unsafe_allow_html=True,
        )

st.markdown("<br/>", unsafe_allow_html=True)

# --- API / data-source health from the scanner's own health_report ---------
section("API Status (from the scanner's last data-quality report)")
if scan_runs.empty:
    empty_state("No scan runs yet.")
else:
    latest_by_market = scan_runs.sort_values("scan_time_utc").groupby("market").tail(1)
    api_cols = st.columns(len(latest_by_market) or 1)
    for col, (_, run) in zip(api_cols, latest_by_market.iterrows()):
        dq = run.get("data_quality") or {}
        hr = dq.get("health_report", {})
        news = dq.get("news_apis_available", {})
        fallback = hr.get("fallback_usage", {})
        with col:
            st.markdown(f"**{run['market'].title()}** · {fmt_relative_time(run['scan_time_utc'])}")
            st.markdown(f"- API failures: **{hr.get('api_failures', 0)}**")
            st.markdown(f"- Price failures: **{hr.get('price_failures', 0)}**")
            st.markdown(f"- News failures: **{hr.get('news_failures', 0)}**")
            st.markdown(f"- NewsAPI available: {'✅' if news.get('newsapi') else '❌'}")
            st.markdown(f"- GNews available: {'✅' if news.get('gnews') else '❌'}")
            if fallback:
                st.markdown(f"- Fallback usage: {fallback}")
            degraded = dq.get("degraded") or []
            if degraded:
                st.warning(f"Degraded pillars: {', '.join(degraded)}")

st.markdown("<br/>", unsafe_allow_html=True)
col1, col2 = st.columns(2)

with col1:
    section("Run Durations")
    if scan_runs.empty:
        empty_state("No scan runs yet.")
    else:
        durations = scan_runs["data_quality"].apply(
            lambda dq: (dq or {}).get("health_report", {}).get("avg_scan_duration_seconds")
        ).dropna()
        kpi_grid([
            {"label": "Average Scan Duration", "value": f"{durations.mean():.1f}s" if len(durations) else "—"},
            {"label": "Average Advisor Duration", "value": "not tracked yet"},
            {"label": "Average Monitor Duration", "value": "not tracked yet"},
        ])

with col2:
    section("SEC EDGAR Quota (paid-adjacent, budget-tracked)")
    if edgar.empty:
        empty_state("No edgar_usage rows yet.")
    else:
        st.dataframe(edgar, hide_index=True, width="stretch")

st.markdown("<br/>", unsafe_allow_html=True)
col3, col4 = st.columns(2)

with col3:
    section("Symbol Health (self-healing data quality)")
    if symbol_health.empty:
        empty_state("No symbol_health rows yet.")
    else:
        blacklisted = symbol_health[symbol_health["blacklisted"] == True]  # noqa: E712
        kpi_grid([
            {"label": "Symbols Tracked", "value": str(len(symbol_health))},
            {"label": "Blacklisted", "value": str(len(blacklisted))},
            {"label": "Frozen (any)", "value": str((symbol_health["consecutive_frozen"] > 0).sum())},
            {"label": "Conflicted (any)", "value": str((symbol_health["consecutive_conflicts"] > 0).sum())},
        ])
        if not blacklisted.empty:
            with st.expander(f"{len(blacklisted)} blacklisted symbols"):
                st.dataframe(blacklisted[["symbol", "market", "blacklist_reason", "last_seen_at"]],
                             hide_index=True, width="stretch")

with col4:
    section("Database Size (row counts — proxy, not disk bytes)")
    try:
        counts = {}
        for table in ["scan_runs", "candidates", "advisor_recommendations", "advisor_runs",
                      "executed_trades", "monitor_alerts", "outcome_checks", "symbol_health"]:
            resp = get_client().table(table).select("*", count="exact", head=True).execute()
            counts[table] = resp.count
        st.dataframe(pd.DataFrame({"table": list(counts.keys()), "rows": list(counts.values())}),
                     hide_index=True, width="stretch")
    except Exception as e:
        st.caption(f"Row counts unavailable: {e}")

st.markdown("<br/>", unsafe_allow_html=True)
section("Recent Scan Runs")
if scan_runs.empty:
    empty_state("No scan runs yet.")
else:
    recent = scan_runs.sort_values("scan_time_utc", ascending=False).head(20).copy()
    recent["degraded"] = recent["data_quality"].apply(lambda dq: ", ".join((dq or {}).get("degraded", [])) or "—")
    recent["qualified"] = recent["funnel_summary"].apply(lambda fs: (fs or {}).get("qualified", "—"))
    recent["scan_time_utc"] = recent["scan_time_utc"].dt.strftime("%Y-%m-%d %H:%M UTC")
    st.dataframe(recent[["scan_time_utc", "market", "qualified", "degraded"]], hide_index=True, width="stretch")
