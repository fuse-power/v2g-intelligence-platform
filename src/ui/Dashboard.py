"""
V2G Intelligence — Dashboard (multipage Streamlit entry).

Read-only UI over the connected corpus (Azure SQL or local SQLite).
Keep db.py / connection.py on the machine; this file only imports helpers.

Run from the repository root:
    python -m streamlit run src/ui/Dashboard.py
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import plotly.express as px
import streamlit as st

from jurisdiction_labels import rename_activity_rows, rename_jurisdiction_rows
from theme import (
    BORDER,
    CHART_COLORS,
    TEXT,
    apply_plotly_theme,
    bootstrap,
    render_dashboard_hero,
    render_db_error,
)
from ui_cache import (
    cached_docs_by_document_type,
    cached_docs_by_jurisdiction,
    cached_docs_time_sensitive_split,
    cached_kpis,
    cached_recent_activity,
    cached_sources_by_category,
)

bootstrap("V2G Intelligence")


def _empty(msg: str) -> None:
    st.info(msg)


def _chart_layout(fig, *, height: Optional[int] = None) -> None:
    apply_plotly_theme(fig, height=height)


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
    normalized = []
    for r in rows:
        label = r.get("label") or r.get("category") or "Unknown"
        count = r.get("count", r.get("n", 0))
        normalized.append({"label": label, "count": count})
    return _bar_chart(normalized, "Sources by category", "Category")


def _activity_chart(rows: list[dict[str, Any]]):
    if not rows:
        return None
    fig = px.scatter(
        rows,
        x="activity_at",
        y="label",
        color="jurisdiction_name",
        symbol="document_type",
        custom_data=["doc_code", "document_type", "jurisdiction_name"],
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
    out = []
    for r in rows:
        rr = dict(r)
        if rr.get("label"):
            rr["label"] = str(rr["label"]).replace("_", " ").title()
        out.append(rr)
    return out


def _selection_label(state: Any, *, axis: str = "x") -> Optional[str]:
    """Extract first selected point label from a Plotly chart state."""
    try:
        points = state.selection.points  # type: ignore[attr-defined]
    except Exception:
        return None
    if not points:
        return None
    pt = points[0]
    if isinstance(pt, dict):
        if axis == "y":
            return pt.get("y") or pt.get("label")
        return pt.get("x") or pt.get("label") or pt.get("point_label")
    return None


def _go_documents(nav_token: str, **filters: Any) -> None:
    """Store chart filters then open Documents once per selection token."""
    if st.session_state.get("_dash_last_nav") == nav_token:
        return
    st.session_state["_dash_last_nav"] = nav_token
    st.session_state["docs_chart_filter"] = {k: v for k, v in filters.items() if v}
    st.switch_page("pages/2_Documents.py")


def _filter_activity_period(
    rows: list[dict[str, Any]], period: str
) -> list[dict[str, Any]]:
    if period == "All" or not rows:
        return rows
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=1 if period == "Day" else 7)

    def _parse(val: Any) -> Optional[datetime]:
        if val is None or val == "":
            return None
        text = str(val).replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(text[:32])
        except ValueError:
            try:
                dt = datetime.strptime(str(val)[:10], "%Y-%m-%d")
            except ValueError:
                return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt

    out = []
    for r in rows:
        dt = _parse(r.get("activity_at") or r.get("retrieved_at") or r.get("published_at"))
        if dt is not None and dt >= cutoff:
            out.append(r)
    return out


try:
    with st.spinner("Loading dashboard…"):
        kpis = cached_kpis()
        by_juris = rename_jurisdiction_rows(cached_docs_by_jurisdiction())
        by_type = cached_docs_by_document_type()
        by_ts = cached_docs_time_sensitive_split()
        try:
            by_cat = cached_sources_by_category()
        except Exception:  # noqa: BLE001
            by_cat = []
        try:
            activity_all = rename_activity_rows(cached_recent_activity(limit=24))
        except Exception:  # noqa: BLE001
            activity_all = []
except Exception as exc:  # noqa: BLE001
    render_db_error(exc)

render_dashboard_hero()
by_type_display = _title_labels(by_type)

k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("Sources", kpis.get("sources", 0))
k2.metric("Endpoints", kpis.get("endpoints", 0))
k3.metric("Documents", kpis.get("documents", 0))
k4.metric("Versions", kpis.get("versions", 0))
k5.metric(
    "Time-sensitive",
    kpis.get("time_sensitive", 0),
    help="Documents flagged as time-sensitive in the corpus (policy windows may expire).",
)
k6.metric("Jurisdictions", kpis.get("jurisdictions", 0))
st.caption("Counts from the connected corpus. Click a chart bar or point to open Documents.")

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

    @st.fragment
    def _charts_fragment() -> None:
        period = st.segmented_control(
            "Activity window",
            options=["Day", "Week", "All"],
            default="Week",
            key="dash_activity_period",
            help="Filters the Updates scatter client-side (Day = last 24h, Week = last 7 days).",
        )
        if period is None:
            period = "Week"

        activity = _filter_activity_period(activity_all, str(period))

        c1, c2 = st.columns(2)
        with c1:
            fig_j = _bar_chart(by_juris, "Documents by jurisdiction", "Jurisdiction")
            if fig_j:
                state_j = st.plotly_chart(
                    fig_j,
                    use_container_width=True,
                    on_select="rerun",
                    selection_mode="points",
                    key="dash_juris_chart",
                )
                label = _selection_label(state_j, axis="x")
                if label:
                    _go_documents(
                        f"juris::{label}",
                        jurisdiction_label=str(label),
                    )
            else:
                _empty("No jurisdiction data to chart.")
        with c2:
            fig_t = _bar_chart(by_type_display, "Documents by type", "Document type")
            if fig_t:
                state_t = st.plotly_chart(
                    fig_t,
                    use_container_width=True,
                    on_select="rerun",
                    selection_mode="points",
                    key="dash_type_chart",
                )
                label = _selection_label(state_t, axis="x")
                if label:
                    _go_documents(
                        f"type::{label}",
                        document_type_label=str(label),
                    )
            else:
                _empty("No document-type data to chart.")

        c3, c4 = st.columns(2)
        with c3:
            fig_ts = _donut_chart(by_ts, "Time-sensitive vs not")
            if fig_ts:
                st.plotly_chart(fig_ts, use_container_width=True, key="dash_ts_chart")
            else:
                _empty("No time-sensitivity split to chart.")
        with c4:
            fig_cat = _category_chart(by_cat)
            if fig_cat:
                st.plotly_chart(fig_cat, use_container_width=True, key="dash_cat_chart")
            else:
                _empty("No source-category data to chart.")

        fig_act = _activity_chart(activity)
        if fig_act:
            state_a = st.plotly_chart(
                fig_act,
                use_container_width=True,
                on_select="rerun",
                selection_mode="points",
                key="dash_activity_chart",
            )
            try:
                pts = state_a.selection.points  # type: ignore[attr-defined]
            except Exception:
                pts = []
            if pts:
                pt = pts[0]
                juris = None
                doc_type = None
                if isinstance(pt, dict):
                    cd = pt.get("customdata") or []
                    if isinstance(cd, (list, tuple)) and len(cd) >= 3:
                        doc_type = cd[1]
                        juris = cd[2]
                    juris = juris or pt.get("legendgroup")
                y_lab = str(pt.get("y")) if isinstance(pt, dict) and pt.get("y") else ""
                _go_documents(
                    f"act::{y_lab}::{juris}::{doc_type}",
                    jurisdiction_label=str(juris) if juris else None,
                    document_type_label=(
                        str(doc_type).replace("_", " ").title() if doc_type else None
                    ),
                    search=y_lab or None,
                )
        else:
            _empty("No updates to show for this activity window.")

    _charts_fragment()

st.divider()
st.markdown(
    "Use **Ask** for grounded Q&A with dated sources. Open **Sources** and "
    "**Documents** to browse publishers and active versions, then **Document detail** "
    "for TimelyRAG fields and full text."
)
