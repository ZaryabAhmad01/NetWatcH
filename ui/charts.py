"""Plotly charts with one consistent dark style."""
from datetime import datetime

import plotly.graph_objects as go
import streamlit as st

from config import COLORS


def _rgba(hex_color, alpha):
    h = hex_color.lstrip("#")
    return f"rgba({int(h[:2], 16)},{int(h[2:4], 16)},{int(h[4:], 16)},{alpha})"


def line_chart(title, rows, series, y_title, key, fill=True, step=False):
    """rows: dicts with 'ts'. series: list of (column, legend name, color name)."""
    with st.container(border=True):
        st.markdown(f"**{title}**")
        if not any(r.get(column) is not None for r in rows for column, _, _ in series):
            st.caption("No data yet. It appears here as measurements are collected.")
            return
        x = [datetime.fromtimestamp(r["ts"]) for r in rows]
        figure = go.Figure()
        for column, name, color in series:
            figure.add_trace(go.Scatter(
                x=x, y=[r[column] for r in rows], name=name,
                mode="lines+markers" if len(rows) < 30 else "lines",
                line=dict(color=COLORS[color], width=2.4, shape="hv" if step else "linear"),
                fill="tozeroy" if fill else None, fillcolor=_rgba(COLORS[color], 0.14)))
        figure.update_layout(
            height=260, margin=dict(l=56, r=12, t=8, b=36),
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color="#C7CEE0"), hovermode="x unified", uirevision=key,
            showlegend=len(series) > 1, legend=dict(orientation="h", y=1.15),
            xaxis=dict(showgrid=False),
            yaxis=dict(title=y_title, rangemode="tozero", gridcolor="#222C46"))
        st.plotly_chart(figure, width="stretch", key=key, theme=None,
                        config={"displayModeBar": False})
