"""Shared Plotly layout defaults so every chart matches the dark terminal theme."""
from __future__ import annotations

PLOTLY_TEMPLATE = "plotly_dark"

COLORWAY = ["#3b82f6", "#22c55e", "#f59e0b", "#a78bfa", "#ef4444", "#14b8a6", "#f472b6"]


def apply_layout(fig, height: int = 320, **kwargs):
    fig.update_layout(
        template=PLOTLY_TEMPLATE,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        colorway=COLORWAY,
        font=dict(color="#e6edf3", size=12),
        margin=dict(l=10, r=10, t=30, b=10),
        height=height,
        legend=dict(bgcolor="rgba(0,0,0,0)"),
        **kwargs,
    )
    fig.update_xaxes(gridcolor="#232c3d", zerolinecolor="#232c3d")
    fig.update_yaxes(gridcolor="#232c3d", zerolinecolor="#232c3d")
    return fig
