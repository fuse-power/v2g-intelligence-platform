"""
V2G Intelligence â€” Dashboard (multipage Streamlit entry).

Read-only UI over the connected corpus (Azure SQL or local SQLite).
Keep db.py / connection.py on the machine; this file only imports helpers.

Run from the repository root:
    python -m streamlit run src/ui/Dashboard.py
"""

from __future__ import annotations

from typing import Any, Optional

import plotly.express as px
import streamlit as st

from db import (
    docs_by_document_type,
    docs_by_jurisdiction,
    docs_time_sensitive_split,
    get_kpis,
    recent_document_activity,
    sources_by_category,
)
from jurisdiction_labels import rename_activity_rows, rename_jurisdiction_rows
from theme import (
    BG,
    BORDER,
    CHART_COLORS,
    FONT_BODY,
    FONT_DISPLAY,
    SLATE_700,
    TEXT,
    bootstrap,
    render_dashboard_hero,
    render_db_error,
)

bootstrap("V2G Intelligence")


def _empty(msg: str) -> None:
    st.info(msg)


def _chart_layout(fig, *, height: Optional[int] = None) -> None:
    fig.update_layout(
        showlegend=getattr(fig.layout, "showlegend", None),
        margin=dict(l=12, r=12, t=52, b=16),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT_BODY, color=SLATE_700, size=12),
        title_font=dict(family=FONT_DISPLAY, size=16, color=TEXT),
        hoverlabel=dict(
            bgcolor=TEXT,
            font_size=12,
            font_family=FONT_BODY,
            font_color=BG,
        ),
        height=height,
    )


def _bar_chart(rows: list[dict[str, Any]], title: str, x_title: str):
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
        hover_data={k: True for k in rows[0].keys() if k not in {"label", "count"}},
    )
    fig.update_traces(
        hovertemplate="<b>%{x}</b><br>Documents: %{y}<extra></extra>",
        marker_line_width=0,
    )
    _chart_layout(fig)
    fig.update_layout(
        showlegend=False,
        xaxis=dict(title=None, tickangle=-18),
        yaxis=dict(gridcolor=BORDER, title="Documents"),
    )
    return fig


def _donut_chart(rows: list[dict[str, Any]], title: str):
    if not rows:
        return None
    fig = px.pie(
        rows,
        names="label",
        values="count",
        title=title,
        hole=0.55,
        color_discrete_sequence=CHART_COLORS,
    )
    fig.update_traces(
        textposition="inside",
        textinfo="percent+label",
        hovertemplate="<b>%{label}</b><br>%{value} docs (%{percent})<extra></extra>",
    )
    _chart_layout(fig)
    fig.update_layout(legend=dict(orientation="h", y=-0.08))
    return fig


def _category_chart(rows: list[dict[str, Any]]):
    if not rows:
        return None
    # Accept category / label keys from Azure or SQLite helpers.
    normalized = []
    for r in rows:
        label = r.get("label") or r.get("category") or "Unknown"
        count = r.get("count", r.get("n", 0))
        normalized.append({"label": label, "count": count})
    return _bar_chart(normalized, "Sources by category", "Category")


def _activity_chart(rows: list[dict[str, Any]]):
    """Scatter of recent activity. Keys: label, activity_at, jurisdiction_name, document_type, doc_code."""
    if not rows:
        return None
    fig = px.scatter(
        rows,
        x="activity_at",
        y="label",
        color="jurisdiction_name",
        symbol="document_type",
        hover_data=["doc_code", "document_type", "jurisdiction_name"],
        title="Updates",
        color_discrete_sequence=CHART_COLORS,
        labels={
            "activity_at": "Retrieved / published",
            "label": "Document",
            "jurisdiction_name": "Jurisdiction",
        },
    )
    fig.update_traces(
        marker=dict(size=11, line=dict(width=1, color=TEXT)),
    )
    _chart_layout(fig, height=380)
    fig.update_layout(
        legend=dict(orientation="h", y=-0.2),
        xaxis=dict(title=None, gridcolor=BORDER),
        yaxis=dict(title=None, automargin=True),
    )
    return fig


def _title_labels(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Title Case type labels when raw DB values are lowercase / underscored."""
    out = []
    for r in rows:
        rr = dict(r)
        if rr.get("label"):
            rr["label"] = str(rr["label"]).replace("_", " ").title()
        out.append(rr)
    return out


try:
    with st.spinner("Loading dashboardâ€¦"):
        kpis = get_kpis()
        by_juris = rename_jurisdiction_rows(docs_by_jurisdiction())
        by_type = docs_by_document_type()
        by_ts = docs_time_sensitive_split()
        try:
            by_cat = sources_by_category()
        except Exception:  # noqa: BLE001
            by_cat = []
        try:
            activity = rename_activity_rows(recent_document_activity(limit=8))
        except Exception:  # noqa: BLE001
            activity = []
except Exception as exc:  # noqa: BLE001 â€” surface DB errors in UI
    render_db_error(exc)

render_dashboard_hero()
by_type_display = _title_labels(by_type)

k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("Sources", kpis.get("sources", 0))
k2.metric("Endpoints", kpis.get("endpoints", 0))
k3.metric("Documents", kpis.get("documents", 0))
k4.metric("Versions", kpis.get("versions", 0))
k5.metric("Time-sensitive", kpis.get("time_sensitive", 0))
k6.metric("Jurisdictions", kpis.get("jurisdictions", 0))
st.caption("Counts from the connected corpus. Hover charts for detail.")

cta1, cta2 = st.columns([1, 4])
with cta1:
    if st.button("Go to Ask", type="primary", use_container_width=True):
        st.switch_page("pages/0_Ask.py")
with cta2:
    st.caption("Ask for citation-backed answers; Sources and Documents to inspect evidence.")

if not kpis.get("documents"):
    _empty(
        "No documents in the connected corpus yet. Confirm the data connection and ingest, "
        "then refresh this page."
    )
else:
    c1, c2 = st.columns(2)
    with c1:
        fig_j = _bar_chart(by_juris, "Documents by jurisdiction", "Jurisdiction")
        if fig_j:
            st.plotly_chart(fig_j, use_container_width=True)
        else:
            _empty("No jurisdiction data to chart.")
    with c2:
        fig_t = _bar_chart(by_type_display, "Documents by type", "Document type")
        if fig_t:
            st.plotly_chart(fig_t, use_container_width=True)
        else:
            _empty("No document-type data to chart.")

    c3, c4 = st.columns(2)
    with c3:
        fig_ts = _donut_chart(by_ts, "Time-sensitive vs not")
        if fig_ts:
            st.plotly_chart(fig_ts, use_container_width=True)
        else:
            _empty("No time-sensitivity split to chart.")
    with c4:
        fig_cat = _category_chart(by_cat)
        if fig_cat:
            st.plotly_chart(fig_cat, use_container_width=True)
        else:
            _empty("No source-category data to chart.")

    fig_act = _activity_chart(activity)
    if fig_act:
        st.plotly_chart(fig_act, use_container_width=True)
    else:
        _empty("No updates to show.")

st.divider()
st.markdown(
    "Use **Ask** for grounded Q&A with dated sources. Open **Sources** and "
    "**Documents** to browse publishers and active versions, then **Document detail** "
    "for TimelyRAG fields and full text."
)


