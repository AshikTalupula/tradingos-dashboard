"""Read-only data access layer for the TradingOS dashboard.

Hard rule: every function in this module ends in a `.select(...)` call.
Nothing here ever calls `.insert(`, `.update(`, `.upsert(`, `.delete(`, or an
RPC that mutates state. The dashboard's entire job is to observe TradingOS,
never to steer it — see README.md "Security model".
"""
from __future__ import annotations

import pandas as pd
import streamlit as st
from supabase import create_client, Client

from config.settings import (
    SUPABASE_URL,
    SUPABASE_KEY,
    CACHE_TTL_FAST,
    CACHE_TTL_MEDIUM,
    CACHE_TTL_SLOW,
)


class SupabaseConfigError(RuntimeError):
    pass


@st.cache_resource(show_spinner=False)
def get_client() -> Client:
    if not SUPABASE_URL or not SUPABASE_KEY:
        raise SupabaseConfigError(
            "Missing SUPABASE_URL / SUPABASE_SERVICE_KEY. Set them in "
            ".streamlit/secrets.toml (Streamlit Cloud) or a local .env file."
        )
    return create_client(SUPABASE_URL, SUPABASE_KEY)


def _to_df(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows) if rows else pd.DataFrame()


_PAGE_SIZE = 1000  # PostgREST's own db-max-rows cap (Supabase default) -- a bare
                    # .limit(N>1000) silently truncates at this regardless, so any
                    # table that can grow past it is fetched in pages instead.


def _select(table: str, columns: str = "*", order: tuple[str, bool] | None = None,
            limit: int | None = None, filters: list[tuple] | None = None) -> pd.DataFrame:
    """Generic read helper. filters: list of (column, op, value), op in eq/neq/gt/gte/lt/lte/in/like.

    Pages through results in _PAGE_SIZE chunks via .range() whenever the
    requested `limit` exceeds one page, so callers asking for e.g. 5000 rows
    actually get up to 5000 rows instead of being silently capped at 1000.
    """
    def build_query():
        q = get_client().table(table).select(columns)
        for col, op, val in (filters or []):
            q = getattr(q, op)(col, val)
        if order:
            col, desc = order
            q = q.order(col, desc=desc)
        return q

    if not limit or limit <= _PAGE_SIZE:
        query = build_query()
        if limit:
            query = query.limit(limit)
        resp = query.execute()
        return _to_df(resp.data)

    rows: list[dict] = []
    start = 0
    while len(rows) < limit:
        end = min(start + _PAGE_SIZE, limit) - 1
        resp = build_query().range(start, end).execute()
        page = resp.data or []
        rows.extend(page)
        if len(page) < (end - start + 1):
            break
        start += _PAGE_SIZE
    return _to_df(rows)


# ---------------------------------------------------------------------------
# Scanner
# ---------------------------------------------------------------------------

@st.cache_data(ttl=CACHE_TTL_MEDIUM, show_spinner=False)
def get_latest_scan_runs() -> pd.DataFrame:
    return _select("latest_scan_runs", order=("scan_time_utc", True))


@st.cache_data(ttl=CACHE_TTL_MEDIUM, show_spinner=False)
def get_scan_runs(limit: int = 500) -> pd.DataFrame:
    return _select("scan_runs", order=("scan_time_utc", True), limit=limit)


@st.cache_data(ttl=CACHE_TTL_MEDIUM, show_spinner=False)
def get_latest_candidates(qualifies_only: bool = True) -> pd.DataFrame:
    filters = [("qualifies", "eq", True)] if qualifies_only else None
    return _select("latest_candidates", filters=filters, order=("scan_time_utc", True), limit=2000)


@st.cache_data(ttl=CACHE_TTL_SLOW, show_spinner=False)
def get_candidates_history(limit: int = 5000) -> pd.DataFrame:
    return _select("candidates", order=("scan_time_utc", True), limit=limit)


@st.cache_data(ttl=CACHE_TTL_SLOW, show_spinner=False)
def get_candidate_by_id(candidate_id: str) -> pd.DataFrame:
    return _select("candidates", filters=[("id", "eq", candidate_id)])


# ---------------------------------------------------------------------------
# Trade Advisor
# ---------------------------------------------------------------------------

@st.cache_data(ttl=CACHE_TTL_MEDIUM, show_spinner=False)
def get_advisor_recommendations(limit: int = 2000) -> pd.DataFrame:
    return _select("advisor_recommendations", order=("reviewed_at", True), limit=limit)


@st.cache_data(ttl=CACHE_TTL_MEDIUM, show_spinner=False)
def get_advisor_runs(limit: int = 200) -> pd.DataFrame:
    return _select("advisor_runs", order=("run_at", True), limit=limit)


@st.cache_data(ttl=CACHE_TTL_FAST, show_spinner=False)
def get_latest_advisor_run() -> pd.DataFrame:
    return _select("advisor_runs", order=("run_at", True), limit=1)


# ---------------------------------------------------------------------------
# Execution / Positions
# ---------------------------------------------------------------------------

@st.cache_data(ttl=CACHE_TTL_FAST, show_spinner=False)
def get_executed_trades(limit: int = 5000) -> pd.DataFrame:
    return _select("executed_trades", order=("approved_at", True), limit=limit)


@st.cache_data(ttl=CACHE_TTL_FAST, show_spinner=False)
def get_open_positions() -> pd.DataFrame:
    return _select("executed_trades", filters=[("status", "eq", "open")], order=("approved_at", True))


@st.cache_data(ttl=CACHE_TTL_SLOW, show_spinner=False)
def get_closed_trades() -> pd.DataFrame:
    return _select("executed_trades", filters=[("status", "eq", "closed")], order=("closed_at", True))


@st.cache_data(ttl=CACHE_TTL_MEDIUM, show_spinner=False)
def get_monitor_alerts(limit: int = 1000) -> pd.DataFrame:
    return _select("monitor_alerts", order=("created_at", True), limit=limit)


@st.cache_data(ttl=CACHE_TTL_SLOW, show_spinner=False)
def get_risk_settings() -> pd.DataFrame:
    return _select("risk_settings")


@st.cache_data(ttl=CACHE_TTL_SLOW, show_spinner=False)
def get_outcome_checks(limit: int = 2000) -> pd.DataFrame:
    return _select("outcome_checks", order=("checked_at", True), limit=limit)


@st.cache_data(ttl=CACHE_TTL_SLOW, show_spinner=False)
def get_outcome_tracking(limit: int = 2000) -> pd.DataFrame:
    return _select("outcome_tracking", order=("evaluated_at", True), limit=limit)


# ---------------------------------------------------------------------------
# System health
# ---------------------------------------------------------------------------

@st.cache_data(ttl=CACHE_TTL_FAST, show_spinner=False)
def get_symbol_health() -> pd.DataFrame:
    return _select("symbol_health", order=("updated_at", True))


@st.cache_data(ttl=CACHE_TTL_SLOW, show_spinner=False)
def get_edgar_usage() -> pd.DataFrame:
    return _select("edgar_usage", order=("month", True))


def clear_all_caches() -> None:
    """Manual refresh hook — used by the sidebar 'Refresh data' button."""
    st.cache_data.clear()
