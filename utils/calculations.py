"""Pure-Python/pandas analytics over the Supabase tables.

No I/O here — every function takes already-fetched DataFrames and returns
numbers or derived DataFrames. Keeping this side-effect-free makes it trivial
to unit test and keeps services/supabase_client.py the single I/O boundary.
"""
from __future__ import annotations

from datetime import datetime, timezone, timedelta

import numpy as np
import pandas as pd


def _num(series_or_df, col=None):
    if col is not None:
        if series_or_df.empty or col not in series_or_df.columns:
            return pd.Series(dtype="float64")
        return pd.to_numeric(series_or_df[col], errors="coerce")
    return pd.to_numeric(series_or_df, errors="coerce")


def with_datetimes(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    df = df.copy()
    for c in cols:
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], utc=True, errors="coerce")
    return df


def closed_trades_only(trades: pd.DataFrame) -> pd.DataFrame:
    if trades.empty:
        return trades
    df = with_datetimes(trades, ["closed_at", "approved_at", "executed_at"])
    return df[df["status"] == "closed"].copy()


def period_pnl(closed: pd.DataFrame, now: datetime | None = None) -> dict:
    """Today / week / month / all-time realized PnL, summed on closed_at."""
    now = now or datetime.now(timezone.utc)
    result = {"today": 0.0, "week": 0.0, "month": 0.0, "net": 0.0}
    if closed.empty or "closed_at" not in closed.columns:
        return result
    pnl = _num(closed, "realized_pnl_usd").fillna(0.0)
    closed_at = closed["closed_at"]
    result["net"] = float(pnl.sum())
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = today_start - timedelta(days=today_start.weekday())
    month_start = today_start.replace(day=1)
    result["today"] = float(pnl[closed_at >= today_start].sum())
    result["week"] = float(pnl[closed_at >= week_start].sum())
    result["month"] = float(pnl[closed_at >= month_start].sum())
    return result


def win_rate(closed: pd.DataFrame) -> float | None:
    if closed.empty:
        return None
    pnl = _num(closed, "realized_pnl_usd").dropna()
    if pnl.empty:
        return None
    wins = (pnl > 0).sum()
    return 100.0 * wins / len(pnl)


def profit_factor(closed: pd.DataFrame) -> float | None:
    if closed.empty:
        return None
    pnl = _num(closed, "realized_pnl_usd").dropna()
    gains = pnl[pnl > 0].sum()
    losses = -pnl[pnl < 0].sum()
    if losses == 0:
        return float("inf") if gains > 0 else None
    return gains / losses


def avg_winner_loser(closed: pd.DataFrame) -> tuple[float | None, float | None]:
    if closed.empty:
        return None, None
    pnl = _num(closed, "realized_pnl_usd").dropna()
    wins = pnl[pnl > 0]
    losses = pnl[pnl < 0]
    return (
        float(wins.mean()) if not wins.empty else None,
        float(losses.mean()) if not losses.empty else None,
    )


def total_commission_funding(trades: pd.DataFrame) -> tuple[float, float]:
    """(commission_paid, funding_paid). Funding is read from journal->funding_paid
    when the Position Monitor has recorded it; otherwise 0.0 (not yet tracked)."""
    if trades.empty:
        return 0.0, 0.0
    commission = float(_num(trades, "fees").fillna(0.0).sum())
    funding = 0.0
    if "journal" in trades.columns:
        for j in trades["journal"]:
            if isinstance(j, dict) and j.get("funding_paid") is not None:
                try:
                    funding += float(j["funding_paid"])
                except (TypeError, ValueError):
                    pass
    return commission, funding


def unrealized_pnl(open_positions: pd.DataFrame, symbol_health: pd.DataFrame) -> pd.DataFrame:
    """Attach a best-effort 'current_price' (last price the scanner observed
    for that symbol/market) and unrealized PnL to each open position."""
    if open_positions.empty:
        out = open_positions.copy()
        out["current_price"] = np.nan
        out["unrealized_pnl_usd"] = np.nan
        out["unrealized_pnl_pct"] = np.nan
        return out

    df = open_positions.copy()
    if not symbol_health.empty:
        sh = symbol_health.rename(columns={"symbol": "asset"})[["asset", "market", "last_price"]]
        df = df.merge(sh, on=["asset", "market"], how="left")
    else:
        df["last_price"] = np.nan

    df["current_price"] = pd.to_numeric(df.get("last_price"), errors="coerce")
    df["current_price"] = df["current_price"].fillna(pd.to_numeric(df.get("entry_price"), errors="coerce"))

    entry = pd.to_numeric(df.get("entry_price"), errors="coerce")
    qty = pd.to_numeric(df.get("quantity"), errors="coerce")
    size_usd = pd.to_numeric(df.get("size_usd"), errors="coerce")
    leverage = pd.to_numeric(df.get("leverage"), errors="coerce").fillna(1.0)
    direction = df.get("direction", pd.Series(["long"] * len(df))).fillna("long").str.lower()

    price_move_pct = np.where(
        entry.notna() & (entry != 0),
        (df["current_price"] - entry) / entry,
        np.nan,
    )
    sign = np.where(direction == "short", -1.0, 1.0)
    df["unrealized_pnl_pct"] = price_move_pct * sign * leverage * 100.0

    notional = size_usd.where(size_usd.notna(), entry * qty)
    df["unrealized_pnl_usd"] = notional * (price_move_pct * sign)
    return df


def equity_curve(closed: pd.DataFrame, starting_capital: float) -> pd.DataFrame:
    if closed.empty or "closed_at" not in closed.columns:
        return pd.DataFrame({"closed_at": [], "equity": []})
    df = closed.dropna(subset=["closed_at"]).sort_values("closed_at").copy()
    df["realized_pnl_usd"] = _num(df, "realized_pnl_usd").fillna(0.0)
    df["equity"] = starting_capital + df["realized_pnl_usd"].cumsum()
    return df[["closed_at", "equity", "asset", "realized_pnl_usd"]]


def drawdown(equity_df: pd.DataFrame) -> pd.DataFrame:
    if equity_df.empty:
        return equity_df
    df = equity_df.copy()
    running_max = df["equity"].cummax()
    df["drawdown_pct"] = (df["equity"] - running_max) / running_max * 100.0
    return df


def max_drawdown_pct(equity_df: pd.DataFrame) -> float | None:
    dd = drawdown(equity_df)
    if dd.empty:
        return None
    return float(dd["drawdown_pct"].min())


def group_pnl(closed: pd.DataFrame, group_col: str) -> pd.DataFrame:
    if closed.empty or group_col not in closed.columns:
        return pd.DataFrame(columns=[group_col, "trades", "net_pnl", "win_rate"])
    df = closed.copy()
    df["realized_pnl_usd"] = _num(df, "realized_pnl_usd").fillna(0.0)
    grouped = df.groupby(df[group_col].fillna("Unknown")).agg(
        trades=("realized_pnl_usd", "count"),
        net_pnl=("realized_pnl_usd", "sum"),
    ).reset_index().rename(columns={group_col: group_col})
    win_rates = df.groupby(df[group_col].fillna("Unknown")).apply(
        lambda g: 100.0 * (g["realized_pnl_usd"] > 0).sum() / len(g) if len(g) else np.nan
    ).reset_index(name="win_rate")
    grouped = grouped.merge(win_rates, on=group_col, how="left")
    return grouped.sort_values("net_pnl", ascending=False)


def capital_allocation(open_positions: pd.DataFrame, cash: float) -> pd.DataFrame:
    if open_positions.empty:
        return pd.DataFrame({"label": ["Cash"], "value": [cash]})
    df = open_positions.copy()
    df["size_usd"] = _num(df, "size_usd").fillna(0.0)
    rows = df[["asset", "size_usd"]].rename(columns={"asset": "label", "size_usd": "value"})
    rows = pd.concat([rows, pd.DataFrame({"label": ["Cash"], "value": [max(cash, 0.0)]})], ignore_index=True)
    return rows


def exposure_breakdown(open_positions: pd.DataFrame) -> dict:
    if open_positions.empty:
        return {"long": 0.0, "short": 0.0, "crypto": 0.0, "stocks": 0.0}
    df = open_positions.copy()
    df["size_usd"] = _num(df, "size_usd").fillna(0.0)
    direction = df.get("direction", pd.Series(["long"] * len(df))).fillna("long").str.lower()
    market = df.get("market", pd.Series(["stocks"] * len(df))).fillna("stocks").str.lower()
    return {
        "long": float(df.loc[direction == "long", "size_usd"].sum()),
        "short": float(df.loc[direction == "short", "size_usd"].sum()),
        "crypto": float(df.loc[market == "crypto", "size_usd"].sum()),
        "stocks": float(df.loc[market == "stocks", "size_usd"].sum()),
    }
