"""Presentation-only helpers: currency, percent, relative time, badges."""
from __future__ import annotations

import math
from datetime import datetime, timezone

import pandas as pd


def fmt_usd(value, decimals: int = 2) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    sign = "-" if value < 0 else ""
    return f"{sign}${abs(value):,.{decimals}f}"


def fmt_pct(value, decimals: int = 2) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    return f"{value:+.{decimals}f}%"


def fmt_num(value, decimals: int = 0) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    return f"{value:,.{decimals}f}"


def fmt_relative_time(ts) -> str:
    """'3h ago' style relative timestamp for a UTC-ish input."""
    if ts is None or (isinstance(ts, float) and math.isnan(ts)):
        return "—"
    if isinstance(ts, str):
        try:
            ts = pd.to_datetime(ts, utc=True)
        except Exception:
            return str(ts)
    if isinstance(ts, pd.Timestamp):
        ts = ts.to_pydatetime()
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    delta = now - ts
    seconds = delta.total_seconds()
    if seconds < 0:
        return "just now"
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)}m ago"
    if seconds < 86400:
        return f"{int(seconds // 3600)}h ago"
    days = int(seconds // 86400)
    if days < 7:
        return f"{days}d ago"
    return ts.strftime("%Y-%m-%d")


def pnl_color(value) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "#9ca3af"
    return "#22c55e" if value >= 0 else "#ef4444"


def truncate(text, length: int = 140) -> str:
    if not text:
        return "—"
    text = str(text)
    return text if len(text) <= length else text[: length - 1].rstrip() + "…"
