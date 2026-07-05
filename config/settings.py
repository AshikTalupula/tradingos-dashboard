"""Dashboard configuration: env vars, constants, and display settings.

Reads its own env vars independently of the scanner/advisor/monitor code —
this app is a standalone reader with no import dependency on the TradingOS engine repo.
"""
from __future__ import annotations

import os

try:
    import streamlit as st
    _HAS_STREAMLIT_SECRETS = True
except ImportError:  # pragma: no cover
    st = None
    _HAS_STREAMLIT_SECRETS = False


def _get_secret(name: str, default: str | None = None) -> str | None:
    """Look up a config value from Streamlit secrets first, then the environment.

    Streamlit Community Cloud injects `st.secrets`; local dev uses a `.env` file
    (loaded by python-dotenv in app.py) or plain environment variables.
    """
    if _HAS_STREAMLIT_SECRETS:
        try:
            if name in st.secrets:
                return st.secrets[name]
        except Exception:
            pass
    return os.environ.get(name, default)


# --- Supabase connection -----------------------------------------------
# Server-side only: Streamlit apps execute entirely on the server, so this
# key is never shipped to the browser. Even so, the dashboard's own service
# layer (services/supabase_client.py) never calls insert/update/delete/upsert
# on any table — every query is a `.select(...)`. See README "Security model".
#
# The scanner's root .env stores SUPABASE_URL with a `/rest/v1/` suffix
# (its raw-requests client builds paths off that); the supabase-py SDK used
# here wants the bare project URL and appends `/rest/v1` itself. Strip the
# suffix if present so either form works without the user having to think
# about it.
def _normalize_supabase_url(url: str) -> str:
    return url.removesuffix("/rest/v1/").removesuffix("/rest/v1").removesuffix("/")


SUPABASE_URL = _normalize_supabase_url(_get_secret("SUPABASE_URL", "") or "")
SUPABASE_KEY = _get_secret("SUPABASE_SERVICE_KEY", "") or _get_secret("SUPABASE_KEY", "")

# --- App metadata --------------------------------------------------------
APP_TITLE = "TradingOS — Operations Center"
APP_ICON = "📊"

# --- Caching ---------------------------------------------------------------
# Short TTLs keep the dashboard near-live without hammering Supabase on every
# widget interaction (Streamlit reruns the whole script on each interaction).
CACHE_TTL_FAST = 30      # open positions, system health
CACHE_TTL_MEDIUM = 120   # scanner/advisor feeds, portfolio
CACHE_TTL_SLOW = 300     # trade history, analytics, AI insights

# --- Markets known to the scanner (from goal.md) ---------------------------
MARKETS = ["stocks", "crypto"]

# --- Risk-free defaults if risk_settings row is ever missing ---------------
DEFAULT_TRADING_BASE_USD = 1000.0

# --- Sector map for known sector-ETF tickers (dashboard-local copy of the
# scanner's config/sector_etfs.py so this app has zero import dependency on
# scanner/ code — individual stock tickers outside this map show as "Other").
SECTOR_ETFS = {
    "XLK": "Technology", "XLF": "Financials", "XLE": "Energy", "XLV": "Health Care",
    "XLY": "Consumer Discretionary", "XLP": "Consumer Staples", "XLI": "Industrials",
    "XLB": "Materials", "XLU": "Utilities", "XLRE": "Real Estate", "XLC": "Communication Services",
}

# --- Status color map (used across badges/tables) --------------------------
STATUS_COLORS = {
    # candidates.status
    "new": "#3b82f6",
    "reviewed": "#a78bfa",
    "expired": "#6b7280",
    # advisor_recommendations.status
    "pending_user_review": "#f59e0b",
    "approved_by_user": "#22c55e",
    "rejected_by_user": "#ef4444",
    "advisor_rejected": "#6b7280",
    "expired_unactioned": "#6b7280",
    # executed_trades.status
    "open": "#22c55e",
    "pending": "#f59e0b",
    "closed": "#6b7280",
    "cancelled": "#ef4444",
    # conviction
    "Tier A": "#22c55e",
    "Tier B": "#a78bfa",
    "Tier C": "#f59e0b",
    "Reject": "#ef4444",
    # generic
    "ok": "#22c55e",
    "warn": "#f59e0b",
    "error": "#ef4444",
    "info": "#3b82f6",
}
