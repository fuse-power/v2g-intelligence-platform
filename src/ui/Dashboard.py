"""
V2G Intelligence — Dashboard (redesign).

Read-only UI over Azure SQL or local SQLite.
Steps B–C: layout + Plotly charts/tables. Step D adds selection handoffs.

Run from the repository root:
    python -m streamlit run src/ui/Dashboard.py
"""

from __future__ import annotations

import os
from datetime import date, datetime, timezone
from typing import Any, Optional

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from jurisdiction_labels import (
    GEO,
    SHORT_NAMES,
    code_for,
    label_for,
    rename_activity_rows,
    rename_jurisdiction_rows,
)
from theme import (
    BORDER,
    CHART_COLORS,
    TEXT,
    apply_plotly_theme,
    bootstrap,
    plotly_chart as v2g_plotly_chart,
    render_dashboard_hero,
    render_db_error,
)
from ui_cache import (
    cached_coverage_gap_cells,
    cached_coverage_matrix_jurisdiction_type,
    cached_docs_activity_by_day,
    cached_docs_by_document_type_filtered,
    cached_docs_by_jurisdiction_filtered,
    cached_docs_expiring_soon,
    cached_docs_freshness_buckets,
    cached_docs_missing_published_at_by_source,
    cached_docs_time_sensitive_split,
    cached_docs_validity_windows,
    cached_kpis_filtered,
    cached_list_document_types,
    cached_list_jurisdictions,
    cached_list_source_categories,
    cached_recent_activity_filtered,
    cached_sources_without_documents,
)

bootstrap("V2G Intelligence", watermark_position="center", watermark_opacity=0.22)

_ALL = "All"
_ASK_EXAMPLES = [
    "What funding programs support V2G in British Columbia?",
    "Which California rules affect bidirectional charging?",
    "What international standards apply to V2G interconnection?",
]

DEMO_MODE = os.environ.get("DEMO_MODE", "").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}


def _empty(msg: str) -> None:
    st.info(msg)


def _title_type(raw: str) -> str:
    return str(raw).replace("_", " ").title()


def _chart_layout(fig: Any, *, height: Optional[int] = None) -> None:
    apply_plotly_theme(fig, height=height)


def _filter_kwargs(filters: dict[str, Any]) -> dict[str, Any]:
    return {
        "jurisdiction_id": filters.get("jurisdiction_id"),
        "document_type": filters.get("document_type"),
        "time_sensitive": filters.get("time_sensitive"),
        "source_category": filters.get("source_category"),
        "published_from": filters.get("published_from"),
        "published_to": filters.get("published_to"),
    }


def _hbar(
    rows: list[dict[str, Any]],
    title: str,
    *,
    y: str = "label",
    custom_cols: Optional[list[str]] = None,
):
    if not rows:
        return None
    custom_cols = custom_cols or []
    fig = px.bar(
        rows,
        x="count",
        y=y,
        orientation="h",
        title=title,
        color=y,
        color_discrete_sequence=CHART_COLORS,
        labels={y: "", "count": "Count"},
        custom_data=custom_cols if custom_cols else None,
    )
    fig.update_traces(marker_line_width=0, showlegend=False)
    _chart_layout(fig, height=max(280, 64 + 36 * len(rows)))
    fig.update_layout(
        showlegend=False,
        yaxis=dict(title=None, autorange="reversed", automargin=True),
        xaxis=dict(title=None, gridcolor=BORDER),
        margin=dict(l=12, r=12, t=48, b=24),
    )
    return fig


def _selection_point(state: Any) -> Optional[dict[str, Any]]:
    try:
        points = state.selection.points  # type: ignore[attr-defined]
    except Exception:
        return None
    if not points:
        return None
    pt = points[0]
    return pt if isinstance(pt, dict) else None


def _go_documents(nav_token: str, **filt: Any) -> None:
    if st.session_state.get("_dash_last_nav") == nav_token:
        return
    st.session_state["_dash_last_nav"] = nav_token
    st.session_state["docs_chart_filter"] = {
        k: v for k, v in filt.items() if v not in (None, "")
    }
    st.switch_page("pages/2_Documents.py")


@st.dialog("Expiring document")
def _expiring_dialog(row: dict[str, Any]) -> None:
    st.markdown(f"**{row.get('title') or row.get('doc_code') or 'Document'}**")
    st.caption(
        f"{row.get('source_code') or '—'} · "
        f"{label_for(row.get('jurisdiction_id'), short=True)} · "
        f"valid_to {str(row.get('valid_to') or '—')[:10]}"
    )
    if st.button("Open in Documents", type="primary", use_container_width=True):
        _go_documents(
            f"expire::{row.get('document_id')}",
            jurisdiction_id=row.get("jurisdiction_id"),
            jurisdiction_code=code_for(row.get("jurisdiction_id")),
            document_type_label=_title_type(row.get("document_type") or ""),
            search=str(row.get("doc_code") or row.get("title") or ""),
        )


def _donut(rows: list[dict[str, Any]], title: str):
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
    fig.update_traces(textposition="inside", textinfo="percent+label")
    _chart_layout(fig)
    fig.update_layout(legend=dict(orientation="h", y=-0.08))
    return fig


def _jurisdiction_map(rows: list[dict[str, Any]]):
    if not rows:
        return None, 0
    plotted = []
    intl_n = 0
    for r in rows:
        try:
            jid_i = int(r.get("jurisdiction_id"))
        except (TypeError, ValueError):
            continue
        count = int(r.get("count") or 0)
        if jid_i == 3:
            intl_n = count
            continue
        geo = GEO.get(jid_i)
        if not geo:
            continue
        plotted.append(
            {
                "label": r.get("label") or SHORT_NAMES.get(jid_i, str(jid_i)),
                "code": r.get("jurisdiction_code") or code_for(jid_i),
                "jurisdiction_id": jid_i,
                "count": count,
                "lat": geo["lat"],
                "lon": geo["lon"],
            }
        )
    if not plotted and not intl_n:
        return None, 0
    fig = go.Figure()
    if plotted:
        sizes = [max(12, min(48, 10 + (c["count"] ** 0.5) * 2.2)) for c in plotted]
        fig.add_trace(
            go.Scattergeo(
                lat=[c["lat"] for c in plotted],
                lon=[c["lon"] for c in plotted],
                text=[c["label"] for c in plotted],
                customdata=[[c["jurisdiction_id"], c["code"], c["count"]] for c in plotted],
                marker=dict(
                    size=sizes,
                    color=CHART_COLORS[: len(plotted)],
                    line=dict(width=1, color=TEXT),
                    opacity=0.88,
                ),
                mode="markers+text",
                textposition="top center",
                hovertemplate=(
                    "<b>%{text}</b><br>%{customdata[2]} documents"
                    "<br>Code %{customdata[1]}<extra></extra>"
                ),
            )
        )
    fig.update_geos(
        projection_type="natural earth",
        showcountries=True,
        countrycolor=BORDER,
        showland=True,
        landcolor="#F1F5F9",
        showocean=True,
        oceancolor="#E8EEF4",
        showlakes=False,
        lataxis_range=[25, 75],
        lonaxis_range=[-140, -50],
        bgcolor="rgba(0,0,0,0)",
    )
    _chart_layout(fig, height=360)
    fig.update_layout(
        title=dict(text="Documents on the map", font=dict(color=TEXT)),
        margin=dict(l=0, r=0, t=48, b=0),
        geo=dict(bgcolor="rgba(0,0,0,0)"),
    )
    return fig, intl_n


def _parse_dt(val: Any) -> Optional[datetime]:
    if val is None or val == "":
        return None
    if isinstance(val, datetime):
        return val if val.tzinfo else val.replace(tzinfo=timezone.utc)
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


def _validity_gantt(rows: list[dict[str, Any]]):
    if not rows:
        return None
    now = datetime.now(timezone.utc)
    plot_rows = []
    for r in rows:
        start = _parse_dt(r.get("valid_from")) or now
        end = _parse_dt(r.get("valid_to")) or (now.replace(year=now.year + 1))
        if end < start:
            start, end = end, start
        plot_rows.append(
            {
                "label": str(r.get("label") or r.get("doc_code") or "doc")[:48],
                "Start": start,
                "Finish": end,
                "document_type": _title_type(r.get("document_type") or "Unknown"),
            }
        )
    if not plot_rows:
        return None
    fig = px.timeline(
        plot_rows,
        x_start="Start",
        x_end="Finish",
        y="label",
        color="document_type",
        title="Validity windows",
        color_discrete_sequence=CHART_COLORS,
    )
    fig.update_yaxes(autorange="reversed", title=None, automargin=True)
    _chart_layout(fig, height=max(320, 28 * len(plot_rows) + 80))
    fig.update_layout(legend=dict(orientation="h", y=-0.15), xaxis_title=None)
    return fig


def _heatmap(matrix: list[dict[str, Any]]):
    if not matrix:
        return None
    df = pd.DataFrame(matrix)
    if df.empty:
        return None
    # Short jurisdiction labels
    df["jurisdiction_label"] = df.apply(
        lambda r: label_for(r.get("jurisdiction_id"), short=True)
        if r.get("jurisdiction_id") is not None
        else str(r.get("jurisdiction_label") or ""),
        axis=1,
    )
    df["document_type"] = df["document_type"].map(_title_type)
    pivot = df.pivot_table(
        index="jurisdiction_label",
        columns="document_type",
        values="count",
        aggfunc="sum",
        fill_value=0,
    )
    fig = px.imshow(
        pivot,
        aspect="auto",
        color_continuous_scale=["#F1F5F9", "#0F766E"],
        title="Coverage: jurisdiction × document type",
        labels=dict(color="Docs"),
    )
    _chart_layout(fig, height=max(300, 80 + 40 * len(pivot.index)))
    fig.update_layout(xaxis_title=None, yaxis_title=None)
    return fig


def _activity_scatter(rows: list[dict[str, Any]]):
    if not rows:
        return None
    fig = px.scatter(
        rows,
        x="activity_at",
        y="label",
        color="jurisdiction_name",
        symbol="document_type",
        hover_data=["doc_code", "document_type", "jurisdiction_name"],
        title="Recent updates",
        color_discrete_sequence=CHART_COLORS,
        labels={
            "activity_at": "Retrieved / published",
            "label": "Document",
            "jurisdiction_name": "Jurisdiction",
        },
    )
    fig.update_traces(marker=dict(size=11, line=dict(width=1, color=TEXT)))
    _chart_layout(fig, height=380)
    fig.update_layout(
        legend=dict(orientation="h", y=-0.2),
        xaxis=dict(title=None, gridcolor=BORDER),
        yaxis=dict(title=None, automargin=True),
    )
    return fig


def _activity_line(rows: list[dict[str, Any]]):
    if not rows:
        return None
    fig = px.bar(
        rows,
        x="activity_day",
        y="count",
        title="Activity by day",
        color_discrete_sequence=CHART_COLORS,
        labels={"activity_day": "Day", "count": "Documents"},
    )
    _chart_layout(fig, height=280)
    fig.update_layout(xaxis_title=None, yaxis_title=None, showlegend=False)
    return fig


# ---------------------------------------------------------------------------
# Sidebar filters
# ---------------------------------------------------------------------------
try:
    with st.spinner("Loading filters…"):
        _jurisdictions = cached_list_jurisdictions()
        _raw_types = cached_list_document_types()
        _categories = cached_list_source_categories()
except Exception as exc:  # noqa: BLE001
    render_db_error(exc)

_type_labels = [_title_type(t) for t in _raw_types]
_type_map = {_title_type(t): t for t in _raw_types}

with st.sidebar:
    with st.expander("Filters", expanded=True):
        if DEMO_MODE:
            st.caption("Demo mode on.")

        juris_opts = [_ALL] + [
            f"{label_for(j.get('jurisdiction_id'), short=True)}" for j in _jurisdictions
        ]
        # Migrate stale "Canada" session value after BC vs Canada (excluding BC) split.
        _prev_dash_juris = st.session_state.get("dash_filter_juris")
        if _prev_dash_juris == "Canada" and "Canada (excluding BC)" in juris_opts:
            st.session_state.dash_filter_juris = "Canada (excluding BC)"
        juris_sel = st.selectbox(
            "Jurisdiction",
            juris_opts,
            key="dash_filter_juris",
            help="British Columbia and Canada (excluding BC) are separate so BC docs are not double-counted.",
        )

        type_opts = [_ALL] + _type_labels
        type_sel = st.selectbox("Document type", type_opts, key="dash_filter_type")

        ts_sel = st.selectbox(
            "Time-sensitive",
            [_ALL, "Yes", "No"],
            key="dash_filter_ts",
            help="TimelyRAG time-sensitive flag.",
        )

        cat_opts = [_ALL] + list(_categories)
        cat_sel = st.selectbox(
            "Source category",
            cat_opts,
            key="dash_filter_cat",
            help="SQLite: source_categories. Azure: document_type stand-in.",
        )

        use_pub_range = st.checkbox(
            "Filter by published date",
            value=False,
            key="dash_filter_use_pub",
        )
        pub_from: Optional[date] = None
        pub_to: Optional[date] = None
        if use_pub_range:
            pub_from = st.date_input(
                "Published from",
                value=date(2020, 1, 1),
                key="dash_filter_pub_from",
                format="YYYY-MM-DD",
            )
            pub_to = st.date_input(
                "Published to",
                value=date.today(),
                key="dash_filter_pub_to",
                format="YYYY-MM-DD",
            )

        activity_window = st.segmented_control(
            "Activity window",
            options=["Day", "Week", "All"],
            default="Week",
            key="dash_activity_period",
            help="Used by Freshness & Activity tabs.",
        )
        if activity_window is None:
            activity_window = "Week"

        if st.button("Reset filters", use_container_width=True, key="dash_filter_reset"):
            for k in (
                "dash_filter_juris",
                "dash_filter_type",
                "dash_filter_ts",
                "dash_filter_cat",
                "dash_filter_use_pub",
                "dash_filter_pub_from",
                "dash_filter_pub_to",
                "dash_activity_period",
            ):
                st.session_state.pop(k, None)
            st.rerun()


def _resolve_filters() -> dict[str, Any]:
    jid: Optional[int] = None
    if juris_sel != _ALL:
        for j in _jurisdictions:
            if label_for(j.get("jurisdiction_id"), short=True) == juris_sel:
                try:
                    jid = int(j["jurisdiction_id"])
                except (TypeError, ValueError):
                    jid = None
                break

    doc_type = _type_map.get(type_sel) if type_sel != _ALL else None
    ts: Optional[bool] = None
    if ts_sel == "Yes":
        ts = True
    elif ts_sel == "No":
        ts = False
    cat = None if cat_sel == _ALL else str(cat_sel)
    pf = pub_from.isoformat() if isinstance(pub_from, date) else None
    pt = pub_to.isoformat() if isinstance(pub_to, date) else None
    if activity_window == "Day":
        period_days: Optional[int] = 1
    elif activity_window == "Week":
        period_days = 7
    else:
        period_days = None
    return {
        "jurisdiction_id": jid,
        "document_type": doc_type,
        "time_sensitive": ts,
        "source_category": cat,
        "published_from": pf,
        "published_to": pt,
        "period_days": period_days,
        "activity_window": str(activity_window),
    }


filters = _resolve_filters()
st.session_state["dash_filters"] = filters
fk = _filter_kwargs(filters)

# Persist a light filter fingerprint in query params (shareable / refresh-friendly).
_qp: dict[str, str] = {}
if filters.get("jurisdiction_id") is not None:
    _qp["juris"] = str(filters["jurisdiction_id"])
if filters.get("document_type"):
    _qp["type"] = str(filters["document_type"])
if filters.get("time_sensitive") is True:
    _qp["ts"] = "1"
elif filters.get("time_sensitive") is False:
    _qp["ts"] = "0"
if filters.get("source_category"):
    _qp["cat"] = str(filters["source_category"])
if filters.get("published_from"):
    _qp["pfrom"] = str(filters["published_from"])
if filters.get("published_to"):
    _qp["pto"] = str(filters["published_to"])
if filters.get("activity_window") and filters["activity_window"] != "Week":
    _qp["win"] = str(filters["activity_window"])
try:
    st.query_params.clear()
    for _k, _v in _qp.items():
        st.query_params[_k] = _v
except Exception:  # noqa: BLE001
    pass

_chips: list[str] = []
if juris_sel != _ALL:
    _chips.append(f"Jurisdiction: {juris_sel}")
if type_sel != _ALL:
    _chips.append(f"Type: {type_sel}")
if ts_sel != _ALL:
    _chips.append(f"Time-sensitive: {ts_sel}")
if cat_sel != _ALL:
    _chips.append(f"Category: {cat_sel}")
if filters.get("published_from"):
    _chips.append(f"From: {filters['published_from']}")
if filters.get("published_to"):
    _chips.append(f"To: {filters['published_to']}")
_chips.append(f"Window: {filters['activity_window']}")

try:
    with st.spinner("Loading KPIs…"):
        kpis = cached_kpis_filtered(**fk, expiring_within_days=90)
except Exception as exc:  # noqa: BLE001
    render_db_error(exc)

render_dashboard_hero(
    subtitle=(
        "Policy, standards, and funding for vehicle-to-grid — "
        "mapped across jurisdictions and ready to explore."
    ),
    kpis=kpis,
)

# Hero CTAs: in-app page switch only (no link_button / markdown <a> / target=_blank)
_hero_ask, _hero_docs, _ = st.columns([1.15, 1.15, 2])
with _hero_ask:
    if st.button(
        "Ask the corpus",
        type="primary",
        use_container_width=True,
        key="dash_hero_ask",
    ):
        st.switch_page("pages/0_Ask.py")
with _hero_docs:
    if st.button(
        "Browse documents",
        use_container_width=True,
        key="dash_hero_docs",
    ):
        st.switch_page("pages/2_Documents.py")

if _chips:
    st.caption(" · ".join(_chips))

# Compact secondary strip (Versions kept here; glass KPIs live in the hero)
k1, k2, k3 = st.columns(3)
k1.metric("Versions", kpis.get("versions", 0))
k2.metric(
    "Time-sensitive",
    kpis.get("time_sensitive", 0),
    help="Documents flagged time-sensitive in the corpus.",
)
k3.metric(
    "Expiring 90d",
    kpis.get("expiring_90d", 0),
    help="Active documents with valid_to within the next 90 days.",
)

if not kpis.get("documents"):
    _empty(
        "No documents match these filters. Reset filters or confirm the data connection."
    )

# ---------------------------------------------------------------------------
# Tabs — interactive charts (Step D)
# ---------------------------------------------------------------------------
tab_ov, tab_fr, tab_cov, tab_act = st.tabs(
    ["Overview", "Freshness & validity", "Coverage", "Activity"]
)


@st.fragment
def _overview_tab() -> None:
    st.markdown("##### Overview")
    st.caption("Click a map marker or bar to open Documents with that filter.")
    try:
        by_juris = rename_jurisdiction_rows(cached_docs_by_jurisdiction_filtered(**fk))
        by_type = [
            {**r, "label": _title_type(r.get("label") or r.get("document_type") or "")}
            for r in cached_docs_by_document_type_filtered(**fk)
        ]
        by_ts = cached_docs_time_sensitive_split()
    except Exception as exc:  # noqa: BLE001
        render_db_error(exc)

    map_col, bar_col = st.columns([1.15, 1], gap="large")
    with map_col:
        fig_map, intl_n = _jurisdiction_map(by_juris)
        if fig_map:
            state_m = v2g_plotly_chart(
                fig_map,
                use_container_width=True,
                key="dash_ov_map",
                on_select="rerun",
                selection_mode="points",
            )
            if intl_n:
                st.caption(
                    f"International: **{intl_n}** documents "
                    "(global / multi-region — not pinned on the map)."
                )
            pt = _selection_point(state_m)
            if pt:
                cd = pt.get("customdata") or []
                jid = cd[0] if isinstance(cd, (list, tuple)) and cd else None
                code = cd[1] if isinstance(cd, (list, tuple)) and len(cd) > 1 else None
                _go_documents(
                    f"map::{jid}",
                    jurisdiction_id=int(jid) if jid is not None else None,
                    jurisdiction_code=str(code) if code else None,
                    jurisdiction_label=str(pt.get("text") or label_for(jid, short=True)),
                )
        else:
            _empty("No mappable jurisdiction data.")
    with bar_col:
        fig_j = _hbar(
            by_juris,
            "Documents by jurisdiction",
            custom_cols=["jurisdiction_id", "jurisdiction_code"],
        )
        if fig_j:
            fig_j.update_traces(
                hovertemplate=(
                    "<b>%{y}</b><br>%{x} documents<br>Code %{customdata[1]}<extra></extra>"
                )
            )
            state_j = v2g_plotly_chart(
                fig_j,
                use_container_width=True,
                key="dash_ov_juris",
                on_select="rerun",
                selection_mode="points",
            )
            pt = _selection_point(state_j)
            if pt:
                cd = pt.get("customdata") or []
                jid = cd[0] if isinstance(cd, (list, tuple)) and cd else None
                code = cd[1] if isinstance(cd, (list, tuple)) and len(cd) > 1 else None
                _go_documents(
                    f"juris::{pt.get('y')}",
                    jurisdiction_id=int(jid) if jid is not None else None,
                    jurisdiction_code=str(code) if code else None,
                    jurisdiction_label=str(pt.get("y") or ""),
                )
        else:
            _empty("No jurisdiction data to chart.")

    c2a, c2b = st.columns(2)
    with c2a:
        fig_t = _hbar(by_type, "Documents by type")
        if fig_t:
            state_t = v2g_plotly_chart(
                fig_t,
                use_container_width=True,
                key="dash_ov_type",
                on_select="rerun",
                selection_mode="points",
            )
            pt = _selection_point(state_t)
            if pt and pt.get("y"):
                _go_documents(
                    f"type::{pt['y']}",
                    document_type_label=str(pt["y"]),
                )
        else:
            _empty("No document-type data.")
    with c2b:
        fig_ts = _donut(by_ts, "Time-sensitive vs not")
        if fig_ts:
            v2g_plotly_chart(fig_ts, use_container_width=True, key="dash_ov_ts")
        else:
            _empty("No time-sensitivity split.")


@st.fragment
def _freshness_tab() -> None:
    st.markdown("##### Freshness & validity")
    try:
        buckets = cached_docs_freshness_buckets(**fk)
        gantt_rows = cached_docs_validity_windows(**fk, limit=60)
        expiring = cached_docs_expiring_soon(**fk, within_days=90, limit=100)
        missing_pub = cached_docs_missing_published_at_by_source(**fk)
    except Exception as exc:  # noqa: BLE001
        render_db_error(exc)

    f1, f2 = st.columns(2)
    with f1:
        fig_b = _hbar(buckets, "Retrieval / publish age")
        if fig_b:
            v2g_plotly_chart(fig_b, use_container_width=True, key="dash_fr_buckets")
        else:
            _empty("No freshness bucket data.")
    with f2:
        fig_m = _hbar(
            missing_pub,
            "Missing published_at by source",
            custom_cols=["source_code"],
        )
        if fig_m:
            state_m = v2g_plotly_chart(
                fig_m,
                use_container_width=True,
                key="dash_fr_missing",
                on_select="rerun",
                selection_mode="points",
            )
            pt = _selection_point(state_m)
            if pt and pt.get("y"):
                _go_documents(
                    f"missing_pub::{pt['y']}",
                    search=str(pt["y"]),
                )
        else:
            _empty("No missing-published_at rows (good).")

    fig_g = _validity_gantt(gantt_rows)
    if fig_g:
        v2g_plotly_chart(fig_g, use_container_width=True, key="dash_fr_gantt")
    else:
        _empty("No validity windows to chart.")

    st.markdown("###### Expiring within 90 days")
    if expiring:
        edf = pd.DataFrame(expiring)
        show_cols = [
            c
            for c in (
                "title",
                "doc_code",
                "source_code",
                "jurisdiction_name",
                "document_type",
                "valid_to",
                "published_at",
            )
            if c in edf.columns
        ]
        event = st.dataframe(
            edf[show_cols],
            use_container_width=True,
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="dash_fr_expire_table",
        )
        try:
            rows_sel = event.selection.rows  # type: ignore[attr-defined]
        except Exception:
            rows_sel = []
        if rows_sel:
            idx = int(rows_sel[0])
            if 0 <= idx < len(expiring):
                _expiring_dialog(expiring[idx])
        st.download_button(
            "Download expiring CSV",
            data=edf.to_csv(index=False).encode("utf-8"),
            file_name="v2g-expiring-90d.csv",
            mime="text/csv",
            key="dash_fr_csv",
        )
    else:
        _empty("No documents expiring in the next 90 days for these filters.")


@st.fragment
def _coverage_tab() -> None:
    st.markdown("##### Coverage")
    try:
        matrix = cached_coverage_matrix_jurisdiction_type(**fk)
        gaps = cached_coverage_gap_cells(**fk)
        orphan_sources = cached_sources_without_documents(
            jurisdiction_id=filters.get("jurisdiction_id")
        )
    except Exception as exc:  # noqa: BLE001
        render_db_error(exc)

    fig_h = _heatmap(matrix)
    if fig_h:
        v2g_plotly_chart(fig_h, use_container_width=True, key="dash_cov_heat")
    else:
        _empty("No coverage matrix to chart.")

    st.markdown("###### Coverage gaps (jurisdiction × type with zero docs)")
    if gaps:
        gdf = pd.DataFrame(gaps)
        gdf["jurisdiction_label"] = gdf.apply(
            lambda r: label_for(r.get("jurisdiction_id"), short=True),
            axis=1,
        )
        gdf["document_type"] = gdf["document_type"].map(_title_type)
        event = st.dataframe(
            gdf[["jurisdiction_label", "document_type", "count", "jurisdiction_id"]],
            use_container_width=True,
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="dash_cov_gaps_table",
            column_config={"jurisdiction_id": None},
        )
        try:
            rows_sel = event.selection.rows  # type: ignore[attr-defined]
        except Exception:
            rows_sel = []
        if rows_sel:
            idx = int(rows_sel[0])
            if 0 <= idx < len(gaps):
                g = gaps[idx]
                _go_documents(
                    f"gap::{g.get('jurisdiction_id')}::{g.get('document_type')}",
                    jurisdiction_id=g.get("jurisdiction_id"),
                    jurisdiction_code=code_for(g.get("jurisdiction_id")),
                    jurisdiction_label=label_for(g.get("jurisdiction_id"), short=True),
                    document_type_label=_title_type(g.get("document_type") or ""),
                )
        st.download_button(
            "Download gaps CSV",
            data=gdf.to_csv(index=False).encode("utf-8"),
            file_name="v2g-coverage-gaps.csv",
            mime="text/csv",
            key="dash_cov_csv",
        )
    else:
        st.caption("No gap cells under the current filter grid.")

    st.markdown("###### Sources without documents")
    if orphan_sources:
        st.dataframe(pd.DataFrame(orphan_sources), use_container_width=True, hide_index=True)
    else:
        st.caption(
            "None listed (Azure current-doc view only shows sources that already have docs)."
        )


@st.fragment
def _activity_tab() -> None:
    st.markdown("##### Activity")
    st.caption(f"Window: **{filters['activity_window']}**. Click a point to open Documents.")
    try:
        act_days = filters.get("period_days") or 30
        by_day = cached_docs_activity_by_day(days=int(act_days), **fk)
        activity = rename_activity_rows(
            cached_recent_activity_filtered(
                limit=40,
                period_days=filters.get("period_days"),
                **fk,
            )
        )
        for r in activity:
            r["label"] = str(r.get("label") or "")[:56]
            r["jurisdiction_name"] = label_for(
                r.get("jurisdiction_id"), short=True
            ) or r.get("jurisdiction_name")
            r["document_type"] = _title_type(r.get("document_type") or "")
    except Exception as exc:  # noqa: BLE001
        render_db_error(exc)

    fig_line = _activity_line(by_day)
    if fig_line:
        v2g_plotly_chart(fig_line, use_container_width=True, key="dash_act_day")
    else:
        _empty("No daily activity in this window.")

    fig_act = _activity_scatter(activity)
    if fig_act:
        # Attach customdata via update for handoff
        fig_act.update_traces(
            customdata=[
                [
                    r.get("doc_code"),
                    r.get("document_type"),
                    r.get("jurisdiction_name"),
                    r.get("jurisdiction_id"),
                ]
                for r in activity
            ]
        )
        state_a = v2g_plotly_chart(
            fig_act,
            use_container_width=True,
            key="dash_act_scatter",
            on_select="rerun",
            selection_mode="points",
        )
        pt = _selection_point(state_a)
        if pt:
            cd = pt.get("customdata") or []
            doc_type = cd[1] if isinstance(cd, (list, tuple)) and len(cd) > 1 else None
            juris = cd[2] if isinstance(cd, (list, tuple)) and len(cd) > 2 else None
            jid = cd[3] if isinstance(cd, (list, tuple)) and len(cd) > 3 else None
            y_lab = str(pt.get("y") or "")
            _go_documents(
                f"act::{y_lab}::{juris}::{doc_type}",
                jurisdiction_id=int(jid) if jid not in (None, "") else None,
                jurisdiction_label=str(juris) if juris else None,
                document_type_label=str(doc_type) if doc_type else None,
                search=y_lab or None,
            )
        adf = pd.DataFrame(activity)
        if not adf.empty:
            st.download_button(
                "Download activity CSV",
                data=adf.to_csv(index=False).encode("utf-8"),
                file_name="v2g-activity.csv",
                mime="text/csv",
                key="dash_act_csv",
            )
    else:
        _empty("No updates to show for this activity window.")


with tab_ov:
    _overview_tab()
with tab_fr:
    _freshness_tab()
with tab_cov:
    _coverage_tab()
with tab_act:
    _activity_tab()

# ---------------------------------------------------------------------------
# Ask CTA
# ---------------------------------------------------------------------------
st.divider()
cta1, cta2 = st.columns([1, 3])
with cta1:
    if st.button("Go to Ask", type="primary", use_container_width=True):
        st.switch_page("pages/0_Ask.py")
with cta2:
    st.caption("Ask for citation-backed answers; Sources and Documents to inspect evidence.")

st.markdown("##### Try an example")
if hasattr(st, "pills"):
    pick = st.pills(
        "Examples",
        options=_ASK_EXAMPLES,
        selection_mode="single",
        key="dash_ask_examples",
        label_visibility="collapsed",
    )
    if pick:
        st.session_state["ask_pending_q"] = pick
        st.switch_page("pages/0_Ask.py")
else:
    for i, q in enumerate(_ASK_EXAMPLES):
        if st.button(q, key=f"dash_ask_ex_{i}", use_container_width=True):
            st.session_state["ask_pending_q"] = q
            st.switch_page("pages/0_Ask.py")

st.caption(
    "Use **Sources** and **Documents** for evidence, then **Document detail** "
    "for TimelyRAG fields and full text."
)

