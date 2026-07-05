"""KPI card grid — the Bloomberg-terminal-style number tiles used on Home."""
from __future__ import annotations

import streamlit as st


def kpi_grid(items: list[dict]) -> None:
    """items: [{'label': str, 'value': str, 'sub': str|None, 'sub_color': str|None}]"""
    cards = []
    for item in items:
        sub_html = ""
        if item.get("sub"):
            color = item.get("sub_color", "#9aa7b8")
            sub_html = f'<div class="kpi-sub" style="color:{color};">{item["sub"]}</div>'
        cards.append(
            f"""<div class="kpi-card">
                <div class="kpi-label">{item['label']}</div>
                <div class="kpi-value">{item['value']}</div>
                {sub_html}
            </div>"""
        )
    st.markdown(f'<div class="kpi-grid">{"".join(cards)}</div>', unsafe_allow_html=True)
