"""
V2G Intelligence Platform — Dashboard (Streamlit multipage entry).

Ask-first home over the Schema corpus. Corpus KPIs and interactive charts;
RAG connect comes later.

Run from the repository root:
    python -m streamlit run src/ui/Dashboard.py
"""

from __future__ import annotations

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from db import (
    docs_by_document_type,
    docs_by_jurisdiction,
    docs_time_sensitive_split,
    get_kpis,
    recent_document_activity,
    sources_by_category,
)
from theme import CHART_COLORS, TEAL, bootstrap, render_db_error


def _title_case_type(value: str) -> str:
    return (value or "").replace("_", " ").strip().title()


bootstrap("V2G Intelligence · Dashboard")

try:
    with st.spinner("Loading dashboard…"):
        kpis = get_kpis()
        by_juris = docs_by_jurisdiction()
        by_type = [
            {**r, "label": _title_case_type(str(r["label"]))}
            for r in docs_by_document_type()
        ]
        by_ts = docs_time_sensitive_split()
        by_cat = sources_by_category()
        recent = recent_document_activity(8)
except Exception as exc:  # noqa: BLE001 — surface DB errors in UI
    render_db_error(exc)

# First viewport: one composition — brand, supporting line, primary CTA, KPIs
st.markdown(
    '<div class="v2g-dash-hero">'
    '<div class="v2g-dash-hero-title">V2G <span>Intelligence</span></div>'
    '<p class="v2g-dash-hero-sub">Knowledge dashboard for vehicle-to-grid '
    "standards and source documents.</p>"
    "</div>",
    unsafe_allow_html=True,
)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Sources", kpis["sources"])
k2.metric("Documents", kpis["documents"])
k3.metric("Time-Sensitive", kpis["time_sensitive"])
k4.metric("Jurisdictions", kpis["jurisdictions"])
st.caption(
    f"{kpis['endpoints']} endpoints, {kpis['versions']} active document versions"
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


def _style_fig(fig: go.Figure, height: int = 340) -> go.Figure:
    fig.update_layout(
        margin=dict(l=16, r=16, t=52, b=24),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#334155", size=12),
        title_font=dict(size=15, color="#0F172A"),
        height=height,
        hoverlabel=dict(bgcolor="#0F172A", font_size=12, font_color="#F8FAFC"),
    )
    return fig


def _bar_chart(rows: list[dict], title: str, x_title: str, orientation: str = "v"):
    if not rows:
        return None
    if orientation == "h":
        fig = px.bar(
            rows,
            x="count",
            y="label",
            orientation="h",
            title=title,
            color="label",
            color_discrete_sequence=CHART_COLORS,
            labels={"label": x_title, "count": "Count"},
        )
        fig.update_traces(
            hovertemplate="<b>%{y}</b><br>%{x}<extra></extra>",
        )
        fig.update_layout(yaxis=dict(title=None, autorange="reversed"))
        fig.update_layout(xaxis=dict(title=None, gridcolor="rgba(148,163,184,0.35)"))
    else:
        fig = px.bar(
            rows,
            x="label",
            y="count",
            title=title,
            color="label",
            color_discrete_sequence=CHART_COLORS,
            labels={"label": x_title, "count": "Documents"},
        )
        fig.update_traces(
            hovertemplate="<b>%{x}</b><br>Documents: %{y}<extra></extra>",
        )
        fig.update_layout(
            xaxis=dict(title=None, tickangle=-18),
            yaxis=dict(gridcolor="rgba(148,163,184,0.35)", title="Documents"),
        )
    fig.update_layout(showlegend=False)
    return _style_fig(fig)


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
    fig.update_traces(
        textposition="inside",
        textinfo="percent+label",
        hovertemplate="<b>%{label}</b><br>%{value} docs (%{percent})<extra></extra>",
    )
    fig.update_layout(legend=dict(orientation="h", y=-0.08))
    return _style_fig(fig)


def _activity_chart(rows: list[dict]):
    if not rows:
        return None
    plot_rows = [
        {
            "Title": (r["label"][:48] + "…") if len(r["label"]) > 48 else r["label"],
            "When": r["activity_at"],
            "Jurisdiction": r["jurisdiction_name"],
            "Type": _title_case_type(str(r["document_type"])),
            "Doc code": r["doc_code"],
        }
        for r in rows
    ]
    fig = px.scatter(
        plot_rows,
        x="When",
        y="Title",
        color="Jurisdiction",
        symbol="Type",
        title="Recent document activity",
        color_discrete_sequence=CHART_COLORS,
        hover_data=["Doc code", "Type"],
    )
    fig.update_traces(
        marker=dict(size=12, line=dict(width=1, color="rgba(15,23,42,0.35)")),
        hovertemplate=(
            "<b>%{y}</b><br>%{x}<br>%{fullData.name}"
            "<br>%{customdata[1]} · %{customdata[0]}<extra></extra>"
        ),
    )
    fig.update_layout(
        xaxis=dict(title=None, gridcolor="rgba(148,163,184,0.35)"),
        yaxis=dict(title=None, autorange="reversed"),
        legend=dict(orientation="h", y=-0.18, title=None),
    )
    return _style_fig(fig, height=380)


if kpis["documents"] == 0:
    st.info("No documents yet. Load the Schema corpus, then open Ask or Sources.")
else:
    c1, c2 = st.columns(2)
    with c1:
        fig_j = _bar_chart(by_juris, "Documents by Jurisdiction", "Jurisdiction")
        if fig_j:
            st.plotly_chart(fig_j, use_container_width=True)
        else:
            st.info("No jurisdiction data to chart.")
    with c2:
        fig_c = _bar_chart(by_type, "Documents by Type", "Document type")
        if fig_c:
            st.plotly_chart(fig_c, use_container_width=True)
        else:
            st.info("No document-type data to chart.")

    c3, c4 = st.columns(2)
    with c3:
        fig_ts = _donut_chart(by_ts, "Time-Sensitive Share")
        if fig_ts:
            st.plotly_chart(fig_ts, use_container_width=True)
    with c4:
        fig_cat = _bar_chart(
            by_cat,
            "Sources by Category",
            "Category",
            orientation="h",
        )
        if fig_cat:
            st.plotly_chart(fig_cat, use_container_width=True)
        else:
            st.info("No source-category data to chart.")

    fig_act = _activity_chart(recent)
    if fig_act:
        st.plotly_chart(fig_act, use_container_width=True)

st.divider()
st.markdown(
    "Use **Ask** for citation-backed Q&A. **Sources** and **Documents** inspect "
    "publishers and TimelyRAG fields behind each answer."
)
