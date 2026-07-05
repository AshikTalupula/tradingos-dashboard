"""TradingOS Dashboard — Home / Mission Control.

Entry point for the multi-page Streamlit app. This entire repo is READ-ONLY:
it only ever issues `.select()` queries against Supabase (see
services/supabase_client.py) and has no dependency on the scanner/advisor/
execution/monitor codebase (a separate, private repo). Run with:
`streamlit run app.py`.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
except ImportError:
    pass

from config.settings import APP_TITLE, APP_ICON
from components.style import inject_global_css, badge, health_dot
from components.kpi import kpi_grid
from components.tables import empty_state, section
from services.supabase_client import (
    SupabaseConfigError,
    get_latest_scan_runs,
    get_latest_candidates,
    get_advisor_recommendations,
    get_latest_advisor_run,
    get_executed_trades,
    get_risk_settings,
    get_monitor_alerts,
    get_symbol_health,
    clear_all_caches,
)
from utils.calculations import (
    with_datetimes,
    closed_trades_only,
    period_pnl,
    win_rate,
    profit_factor,
    avg_winner_loser,
    total_commission_funding,
    unrealized_pnl,
)
from utils.formatting import fmt_usd, fmt_pct, fmt_relative_time, pnl_color

st.set_page_config(page_title=APP_TITLE, page_icon=APP_ICON, layout="wide")
inject_global_css()

with st.sidebar:
    st.markdown(f"### {APP_ICON} TradingOS")
    st.caption("Read-only operations center")
    if st.button("🔄 Refresh data", use_container_width=True):
        clear_all_caches()
        st.rerun()
    st.divider()
    st.caption("This dashboard cannot place trades, modify records, or trigger routines.")

st.title("Mission Control")

try:
    scan_runs = get_latest_scan_runs()
    candidates = get_latest_candidates(qualifies_only=True)
    recs = get_advisor_recommendations()
    latest_run = get_latest_advisor_run()
    trades = get_executed_trades()
    risk = get_risk_settings()
    alerts = get_monitor_alerts()
except SupabaseConfigError as e:
    st.error(str(e))
    st.stop()
except Exception as e:
    st.error(f"Could not reach Supabase: {e}")
    st.stop()

trades = with_datetimes(trades, ["approved_at", "executed_at", "closed_at"])
recs = with_datetimes(recs, ["reviewed_at", "user_decision_at"])
scan_runs = with_datetimes(scan_runs, ["scan_time_utc"])
alerts = with_datetimes(alerts, ["created_at"])
latest_run = with_datetimes(latest_run, ["run_at"])

closed = closed_trades_only(trades)
open_positions = trades[trades["status"] == "open"] if not trades.empty else trades
pending_positions = trades[trades["status"] == "pending"] if not trades.empty else trades

pnl = period_pnl(closed)
wr = win_rate(closed)
pf = profit_factor(closed)
avg_win, avg_loss = avg_winner_loser(closed)
commission, funding = total_commission_funding(trades)

trading_base = float(risk.iloc[0]["trading_base_usd"]) if not risk.empty else 1000.0
open_with_upnl = unrealized_pnl(open_positions, get_symbol_health())
unrealized_total = float(open_with_upnl["unrealized_pnl_usd"].fillna(0).sum()) if not open_with_upnl.empty else 0.0

deployed_capital = float(open_positions["size_usd"].astype(float).sum()) if not open_positions.empty else 0.0
portfolio_value = trading_base + pnl["net"] + unrealized_total
available_cash = max(portfolio_value - deployed_capital, 0.0)

pending_approvals = int((recs["status"] == "pending_user_review").sum()) if not recs.empty else 0
adv_recommend_count = int((recs["decision"] == "recommend").sum()) if not recs.empty else 0

market_regime = latest_run.iloc[0]["market_regime"] if not latest_run.empty else None
last_scanner_run = scan_runs["scan_time_utc"].max() if not scan_runs.empty else None
last_advisor_run = latest_run.iloc[0]["run_at"] if not latest_run.empty else None
last_monitor_run = alerts["created_at"].max() if not alerts.empty else None

# --- freshness -> system health -------------------------------------------
now = pd.Timestamp.utcnow()

def _freshness(ts, ok_hours, warn_hours):
    if ts is None or pd.isna(ts):
        return "error"
    age_h = (now - ts).total_seconds() / 3600
    if age_h <= ok_hours:
        return "ok"
    if age_h <= warn_hours:
        return "warn"
    return "error"

scanner_health = _freshness(last_scanner_run, 12, 30)
advisor_health = _freshness(last_advisor_run, 6, 12)
overall = "ok" if "error" not in (scanner_health, advisor_health) and "warn" not in (scanner_health, advisor_health) else (
    "error" if "error" in (scanner_health, advisor_health) else "warn"
)

# --- KPI grid ---------------------------------------------------------------
kpi_grid([
    {"label": "Today's Profit", "value": fmt_usd(pnl["today"]), "sub": None, "sub_color": pnl_color(pnl["today"])},
    {"label": "Weekly Profit", "value": fmt_usd(pnl["week"]), "sub_color": pnl_color(pnl["week"])},
    {"label": "Monthly Profit", "value": fmt_usd(pnl["month"]), "sub_color": pnl_color(pnl["month"])},
    {"label": "Net Profit (All-Time)", "value": fmt_usd(pnl["net"]), "sub_color": pnl_color(pnl["net"])},
    {"label": "Portfolio Value", "value": fmt_usd(portfolio_value), "sub": f"base {fmt_usd(trading_base)}"},
    {"label": "Available Cash", "value": fmt_usd(available_cash)},
    {"label": "Open Positions", "value": str(len(open_positions)), "sub": f"{len(pending_positions)} pending"},
    {"label": "Closed Trades", "value": str(len(closed))},
])
kpi_grid([
    {"label": "Pending Approvals", "value": str(pending_approvals)},
    {"label": "Active Scanner Candidates", "value": str(len(candidates))},
    {"label": "Advisor Recommendations", "value": str(adv_recommend_count)},
    {"label": "Current Market Regime", "value": market_regime or "—"},
    {"label": "Portfolio Risk", "value": fmt_pct(100 * deployed_capital / portfolio_value if portfolio_value else 0, 1),
     "sub": f"cap {risk.iloc[0]['max_portfolio_risk_pct']}%" if not risk.empty else None},
    {"label": "Win Rate", "value": fmt_pct(wr, 1) if wr is not None else "—"},
    {"label": "Profit Factor", "value": f"{pf:.2f}" if pf not in (None, float("inf")) else ("∞" if pf == float("inf") else "—")},
    {"label": "Average Winner", "value": fmt_usd(avg_win) if avg_win is not None else "—",
     "sub": f"loser {fmt_usd(avg_loss)}" if avg_loss is not None else None},
])
kpi_grid([
    {"label": "Commission Paid", "value": fmt_usd(commission)},
    {"label": "Funding Paid", "value": fmt_usd(funding)},
    {"label": "System Health", "value": overall.upper(), "sub_color": {"ok": "#22c55e", "warn": "#f59e0b", "error": "#ef4444"}[overall]},
    {"label": "Last Scanner Run", "value": fmt_relative_time(last_scanner_run)},
    {"label": "Last Advisor Run", "value": fmt_relative_time(last_advisor_run)},
    {"label": "Last Monitor Run", "value": fmt_relative_time(last_monitor_run)},
])

st.markdown("<br/>", unsafe_allow_html=True)

# --- AI summary --------------------------------------------------------------
section("Morning Briefing")
if not latest_run.empty:
    run = latest_run.iloc[0]
    bits = []
    if run.get("market_summary"):
        bits.append(run["market_summary"])
    if run.get("market_regime"):
        bits.append(f"Regime: **{run['market_regime']}**.")
    if run.get("best_trade_asset"):
        bits.append(f"Best opportunity this run: **{run['best_trade_asset']}** — {run.get('best_trade_reasoning') or ''}")
    if run.get("data_issues"):
        bits.append(f"⚠️ Data issues: {run['data_issues']}")
    st.markdown(
        f'<div class="panel">{" ".join(bits) if bits else "No commentary recorded for the latest advisor run."}</div>',
        unsafe_allow_html=True,
    )
else:
    empty_state("No advisor runs recorded yet.")

st.caption(f"Data as of {pd.Timestamp.utcnow().strftime('%Y-%m-%d %H:%M UTC')} · paper trading: "
           f"{'ON' if (not risk.empty and risk.iloc[0]['paper_trading']) else 'OFF'}")
