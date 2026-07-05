"""Portfolio — current allocation, exposure, and diversification."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import APP_ICON, SECTOR_ETFS
from components.style import inject_global_css
from components.kpi import kpi_grid
from components.tables import empty_state, section
from services.supabase_client import get_executed_trades, get_risk_settings, SupabaseConfigError
from utils.calculations import (
    with_datetimes, closed_trades_only, period_pnl, capital_allocation, exposure_breakdown,
)
from utils.formatting import fmt_usd, fmt_pct
from charts.allocation import allocation_donut, exposure_bars

st.set_page_config(page_title=f"Portfolio · {APP_ICON}", page_icon="💼", layout="wide")
inject_global_css()
st.title("💼 Portfolio")
st.caption("Current allocation, exposure, and concentration across every open position.")

try:
    trades = get_executed_trades()
    risk = get_risk_settings()
except SupabaseConfigError as e:
    st.error(str(e))
    st.stop()

trades = with_datetimes(trades, ["approved_at", "executed_at", "closed_at"])
open_positions = trades[trades["status"].isin(["open", "pending"])] if not trades.empty else trades
closed = closed_trades_only(trades)
pnl = period_pnl(closed)

trading_base = float(risk.iloc[0]["trading_base_usd"]) if not risk.empty else 1000.0
deployed = float(open_positions["size_usd"].astype(float).sum()) if not open_positions.empty else 0.0
portfolio_value = trading_base + pnl["net"]
cash = max(portfolio_value - deployed, 0.0)

exposure = exposure_breakdown(open_positions)
alloc = capital_allocation(open_positions, cash)

kpi_grid([
    {"label": "Portfolio Value", "value": fmt_usd(portfolio_value)},
    {"label": "Available Cash", "value": fmt_usd(cash)},
    {"label": "Invested Capital", "value": fmt_usd(deployed)},
    {"label": "Current Exposure", "value": fmt_pct(100 * deployed / portfolio_value if portfolio_value else 0, 1)},
])
kpi_grid([
    {"label": "Long Exposure", "value": fmt_usd(exposure["long"])},
    {"label": "Short Exposure", "value": fmt_usd(exposure["short"])},
    {"label": "Crypto Exposure", "value": fmt_usd(exposure["crypto"])},
    {"label": "Stocks Exposure", "value": fmt_usd(exposure["stocks"])},
])

st.markdown("<br/>", unsafe_allow_html=True)
col1, col2 = st.columns(2)
with col1:
    section("Capital Allocation")
    fig = allocation_donut(alloc)
    if fig:
        st.plotly_chart(fig, width="stretch")
    else:
        empty_state("No allocation data yet.")
with col2:
    section("Exposure Breakdown")
    fig = exposure_bars({"Long": exposure["long"], "Short": exposure["short"],
                          "Crypto": exposure["crypto"], "Stocks": exposure["stocks"]})
    st.plotly_chart(fig, width="stretch")

st.markdown("<br/>", unsafe_allow_html=True)
col3, col4 = st.columns(2)

with col3:
    section("Sector Exposure (known sector ETFs)")
    if open_positions.empty:
        empty_state("No open positions.")
    else:
        op = open_positions.copy()
        op["sector"] = op["asset"].map(SECTOR_ETFS).fillna("Other / Individual Stocks")
        sector_alloc = op.groupby("sector")["size_usd"].apply(lambda s: s.astype(float).sum()).reset_index()
        sector_alloc.columns = ["label", "value"]
        fig = allocation_donut(sector_alloc, title="Sector Exposure")
        if fig:
            st.plotly_chart(fig, width="stretch")
        st.caption("Only recognized sector-ETF tickers are mapped; individual stocks bucket as 'Other' "
                   "until a stock→sector reference is added.")

with col4:
    section("Portfolio Diversification")
    if open_positions.empty:
        empty_state("No open positions.")
    else:
        weights = open_positions["size_usd"].astype(float)
        weights = weights / weights.sum() if weights.sum() else weights
        hhi = float((weights ** 2).sum()) if len(weights) else 0.0
        effective_n = 1 / hhi if hhi > 0 else 0
        kpi_grid([
            {"label": "Open Positions", "value": str(len(open_positions))},
            {"label": "Concentration (HHI)", "value": f"{hhi:.2f}", "sub": "lower = more diversified"},
            {"label": "Effective # of Bets", "value": f"{effective_n:.1f}"},
            {"label": "Largest Position", "value": fmt_pct(100 * weights.max(), 1) if len(weights) else "—"},
        ])

st.markdown("<br/>", unsafe_allow_html=True)
section("Risk Limits vs. Current Book")
if not risk.empty:
    r = risk.iloc[0]
    st.dataframe(
        {
            "Limit": ["Max portfolio risk", "Max concurrent trades", "Max sector exposure",
                      "Max crypto exposure", "Max leverage (crypto)", "Max leverage (stocks)",
                      "Min cash reserve", "Max daily loss", "Max weekly loss"],
            "Cap": [f"{r['max_portfolio_risk_pct']}%", str(r["max_concurrent_trades"]), f"{r['max_sector_exposure_pct']}%",
                    f"{r['max_crypto_exposure_pct']}%", f"{r['max_leverage_crypto']}x", f"{r['max_leverage_stocks']}x",
                    f"{r['min_cash_reserve_pct']}%", f"{r['max_daily_loss_pct']}%", f"{r['max_weekly_loss_pct']}%"],
            "Current": [
                fmt_pct(100 * deployed / portfolio_value if portfolio_value else 0, 1),
                str(len(open_positions)),
                fmt_pct(100 * max(exposure["long"], exposure["short"]) / portfolio_value if portfolio_value else 0, 1),
                fmt_pct(100 * exposure["crypto"] / portfolio_value if portfolio_value else 0, 1),
                "—", "—",
                fmt_pct(100 * cash / portfolio_value if portfolio_value else 0, 1),
                fmt_usd(pnl["today"]), fmt_usd(pnl["week"]),
            ],
        },
        width="stretch", hide_index=True,
    )
else:
    empty_state("No risk_settings row found.")
