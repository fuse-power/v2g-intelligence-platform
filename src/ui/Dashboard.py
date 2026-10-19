"""
V2G Intelligence Platform — Dashboard (Task 5 Streamlit multipage entry).

Ask-first home over Schema v3 mock SQLite. Light corpus KPIs only — not BI soup.
RAG connect comes later (Task 4).

Run from the repository root:
    python -m streamlit run src/ui/Dashboard.py
"""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from db import (
    docs_by_document_type,
    docs_by_jurisdiction,
    docs_time_sensitive_split,
    get_kpis,
)
from theme import CHART_COLORS, TEAL, bootstrap, page_header, render_db_error


bootstrap("V2G · Dashboard")
page_header(
    "Dashboard",
    "Corpus snapshot behind Ask — sources and TimelyRAG-aware documents you can cite.",
)

try:
    with st.spinner("Loading dashboard…"):
        kpis = get_kpis()
        by_juris = docs_by_jurisdiction()
        by_type = docs_by_document_type()
        by_ts = docs_time_sensitive_split()
except Exception as exc:  # noqa: BLE001 — surface DB errors in UI
    render_db_error(exc)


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
        height=320,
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
        height=320,
    )
    return fig


# Light KPI strip — four primary counts (Ask-first; not a metric wall)
k1, k2, k3, k4 = st.columns(4)
k1.metric("Sources", kpis["sources"])
k2.metric("Documents", kpis["documents"])
k3.metric("Time-sensitive", kpis["time_sensitive"])
k4.metric("Jurisdictions", kpis["jurisdictions"])
st.caption(
    f"{kpis['endpoints']} endpoints · {kpis['versions']} versions · Schema v3 read-only"
)

cta1, cta2 = st.columns([1, 3])
with cta1:
    if st.button("Go to Ask", type="primary", use_container_width=True):
        st.switch_page("pages/0_Ask.py")
with cta2:
    st.markdown(
        '<p class="v2g-cta-hint">Ask a grounded question — answers cite dated '
        "sources from this corpus.</p>",
        unsafe_allow_html=True,
    )

if kpis["documents"] == 0:
    st.info("No documents yet. Ingest mock data, then open Ask or Sources.")
else:
    c1, c2 = st.columns(2)
    with c1:
        fig_j = _bar_chart(by_juris, "Documents by jurisdiction", "Jurisdiction")
        if fig_j:
            st.plotly_chart(fig_j, use_container_width=True)
        else:
            st.info("No jurisdiction data to chart.")
    with c2:
        fig_c = _bar_chart(by_type, "Documents by type", "Document type")
        if fig_c:
            st.plotly_chart(fig_c, use_container_width=True)
        else:
            st.info("No document-type data to chart.")

    fig_ts = _donut_chart(by_ts, "Time-sensitive vs not (active versions)")
    if fig_ts:
        st.plotly_chart(fig_ts, use_container_width=True)

st.divider()
st.markdown(
    "Use **Ask** for citation-backed Q&A. **Sources** and **Documents** inspect "
    "publishers and TimelyRAG fields behind each answer."
)
