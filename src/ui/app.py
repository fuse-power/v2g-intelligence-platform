"""
V2G Intelligence Platform — Overview (Task 5 Streamlit multipage entry).

Read-only UI over Schema v2 mock SQLite. RAG connect comes later (Task 4).

Run from the repository root:
    python -m streamlit run src/ui/app.py
"""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from db import (
    docs_by_content_category,
    docs_by_jurisdiction,
    docs_time_sensitive_split,
    get_kpis,
)
from theme import CHART_COLORS, TEAL, bootstrap, render_db_error


bootstrap("V2G · Overview")


def _bar_chart(rows: list[dict], title: str, x_title: str):
    if not rows:
        return None
    fig = px.bar(
        rows,
        x="label",
        y="count",
        title=title,
        color="label",
        color_discrete_sequence=CHART_COLORS,
        labels={"label": x_title, "count": "Documents"},
    )
    fig.update_layout(
        showlegend=False,
        margin=dict(l=16, r=16, t=48, b=16),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#334155"),
        title_font=dict(size=15, color="#0F172A"),
        xaxis=dict(title=None, tickangle=-20),
        yaxis=dict(gridcolor="rgba(148,163,184,0.35)", title="Documents"),
    )
    return fig


def _donut_chart(rows: list[dict], title: str):
    if not rows:
        return None
    fig = px.pie(
        rows,
        names="label",
        values="count",
        title=title,
        hole=0.55,
        color_discrete_sequence=[TEAL, "#64748B", "#F59E0B"],
    )
    fig.update_traces(textposition="inside", textinfo="percent+label")
    fig.update_layout(
        margin=dict(l=16, r=16, t=48, b=16),
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#334155"),
        title_font=dict(size=15, color="#0F172A"),
        legend=dict(orientation="h", y=-0.08),
    )
    return fig


try:
    with st.spinner("Loading overview…"):
        kpis = get_kpis()
        by_juris = docs_by_jurisdiction()
        by_cat = docs_by_content_category()
        by_ts = docs_time_sensitive_split()
except Exception as exc:  # noqa: BLE001 — surface DB errors in UI
    render_db_error(exc)

st.markdown(
    '<div class="v2g-brand">V2G Intelligence Platform</div>',
    unsafe_allow_html=True,
)
st.title("Overview")
st.markdown(
    '<p class="v2g-muted">Schema v2 mock corpus at a glance — '
    "sources, active documents, and TimelyRAG-aware versions.</p>",
    unsafe_allow_html=True,
)

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Sources", kpis["sources"])
k2.metric("Documents", kpis["documents"])
k3.metric("Versions", kpis["versions"])
k4.metric("Time-sensitive", kpis["time_sensitive"])
k5.metric("Jurisdictions", kpis["jurisdictions"])
st.caption(
    "Counts from read-only SQLite · active docs drive chart groupings"
)

if kpis["documents"] == 0:
    st.info("No documents in the database yet. Ingest mock data or open Sources.")
else:
    c1, c2 = st.columns(2)
    with c1:
        fig_j = _bar_chart(by_juris, "Documents by jurisdiction", "Jurisdiction")
        if fig_j:
            st.plotly_chart(fig_j, use_container_width=True)
        else:
            st.info("No jurisdiction data to chart.")
    with c2:
        fig_c = _bar_chart(by_cat, "Documents by content category", "Category")
        if fig_c:
            st.plotly_chart(fig_c, use_container_width=True)
        else:
            st.info("No content-category data to chart.")

    fig_ts = _donut_chart(by_ts, "Time-sensitive vs not (active versions)")
    if fig_ts:
        st.plotly_chart(fig_ts, use_container_width=True)

st.divider()
st.markdown(
    "Use the sidebar to open **Sources**, **Documents**, or **Document detail**. "
    "Select a document from the Documents table to jump into detail."
)
