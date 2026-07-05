"""Dark 'trading terminal' theme: global CSS injection + small style helpers."""
from __future__ import annotations

import streamlit as st

from config.settings import STATUS_COLORS

_CSS = """
<style>
:root {
    --bg-0: #0a0e14;
    --bg-1: #111722;
    --bg-2: #171f2e;
    --border: #232c3d;
    --text-0: #e6edf3;
    --text-1: #9aa7b8;
    --accent: #3b82f6;
    --green: #22c55e;
    --red: #ef4444;
    --amber: #f59e0b;
}

.stApp { background-color: var(--bg-0); }

section[data-testid="stSidebar"] {
    background-color: var(--bg-1);
    border-right: 1px solid var(--border);
}

h1, h2, h3, h4 { color: var(--text-0) !important; letter-spacing: -0.01em; }

/* KPI cards */
.kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; margin-bottom: 8px; }
.kpi-card {
    background: linear-gradient(180deg, var(--bg-2) 0%, var(--bg-1) 100%);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
}
.kpi-label { font-size: 0.72rem; color: var(--text-1); text-transform: uppercase; letter-spacing: 0.06em; margin-bottom: 6px; }
.kpi-value { font-size: 1.5rem; font-weight: 700; color: var(--text-0); line-height: 1.15; }
.kpi-sub { font-size: 0.78rem; margin-top: 4px; color: var(--text-1); }

/* Badges */
.badge {
    display: inline-block; padding: 2px 9px; border-radius: 999px;
    font-size: 0.72rem; font-weight: 600; letter-spacing: 0.02em;
    color: #05070a;
}

/* Section panel */
.panel {
    background: var(--bg-1);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 16px 18px;
    margin-bottom: 14px;
}
.panel-title { font-size: 0.85rem; color: var(--text-1); text-transform: uppercase; letter-spacing: 0.06em; margin-bottom: 10px; }

/* Health dot */
.health-dot { display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 6px; }

hr { border-color: var(--border); }

div[data-testid="stMetricValue"] { color: var(--text-0); }
</style>
"""


def inject_global_css() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)


def badge(text: str, key: str | None = None) -> str:
    color = STATUS_COLORS.get(key or text, "#6b7280")
    return f'<span class="badge" style="background:{color};">{text}</span>'


def health_dot(status: str) -> str:
    color = {"ok": "#22c55e", "warn": "#f59e0b", "error": "#ef4444"}.get(status, "#6b7280")
    return f'<span class="health-dot" style="background:{color};"></span>'
