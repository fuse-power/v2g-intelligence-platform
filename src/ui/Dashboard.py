"""
V2G Intelligence — Dashboard (multipage Streamlit entry).

Read-only UI over the connected corpus (Azure SQL or local SQLite).
Keep db.py / connection.py on the machine; this file only imports helpers.

Run from the repository root:
    python -m streamlit run src/ui/Dashboard.py
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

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
    PRIMARY,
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
    cached_list_sources,
    cached_recent_activity,
)

bootstrap("V2G Intelligence", watermark_position="center")


def _empty(msg: str) -> None:
    st.info(msg)


def _chart_layout(fig, *, height: Optional[int] = None) -> None:
    apply_plotly_theme(fig, height=height)


def _hbar_chart(
    rows: list[dict[str, Any]],
    title: str,
    *,
    custom_cols: Optional[list[str]] = None,
):
    if not rows:
        return None
    custom_cols = custom_cols or []
    fig = px.bar(
        rows,
        x="count",
        y="label",
        orientation="h",
        title=title,
        color="label",
        color_discrete_sequence=CHART_COLORS,
        labels={"label": "", "count": "Count"},
        custom_data=custom_cols if custom_cols else None,
        hover_data={k: True for k in rows[0].keys() if k not in {"label", "count"}},
    )
    fig.update_traces(marker_line_width=0)
    _chart_layout(fig, height=max(280, 64 + 36 * len(rows)))
    fig.update_layout(
        showlegend=False,
        yaxis=dict(title=None, autorange="reversed", automargin=True),
        xaxis=dict(title=None, gridcolor=BORDER),
        margin=dict(l=12, r=12, t=48, b=24),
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


def _jurisdiction_map(rows: list[dict[str, Any]]):
    """Scattergeo for CA / BC / California; International is caption-only (not a fake country)."""
    if not rows:
        return None, 0
    plotted = []
    intl_count = 0
    for r in rows:
        jid = r.get("jurisdiction_id")
        try:
            jid_i = int(jid)
        except (TypeError, ValueError):
            continue
        count = int(r.get("count") or 0)
        if jid_i == 3:
            intl_count = count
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
    if not plotted and not intl_count:
        return None, 0

    fig = go.Figure()
    if plotted:
        sizes = [max(12, min(48, 10 + (c["count"] ** 0.5) * 2.2)) for c in plotted]
        fig.add_trace(
            go.Scattergeo(
                lat=[c["lat"] for c in plotted],
                lon=[c["lon"] for c in plotted],
                text=[c["label"] for c in plotted],
                customdata=[
                    [c["jurisdiction_id"], c["code"], c["count"]] for c in plotted
                ],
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
    return fig, intl_count


def _sources_by_jurisdiction_rows(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """UI-layer rollup — Azure source_category_name is empty, so don't fake 'category'."""
    counts: Counter[int] = Counter()
    for s in sources:
        jid = s.get("jurisdiction_id")
        try:
            key = int(jid)
        except (TypeError, ValueError):
            continue
        counts[key] += 1
    rows = []
    for jid, n in counts.most_common():
        rows.append(
            {
                "label": label_for(jid, short=True),
                "jurisdiction_id": jid,
                "jurisdiction_code": code_for(jid),
                "count": n,
            }
        )
    return rows


def _activity_chart(rows: list[dict[str, Any]]):
    if not rows:
        return None
    fig = px.scatter(
        rows,
        x="activity_at",
        y="label",
        color="jurisdiction_name",
        symbol="document_type",
        custom_data=["doc_code", "document_type", "jurisdiction_name", "jurisdiction_id"],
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


def _selection_point(state: Any) -> Optional[dict[str, Any]]:
    try:
        points = state.selection.points  # type: ignore[attr-defined]
    except Exception:
        return None
    if not points:
        return None
    pt = points[0]
    return pt if isinstance(pt, dict) else None


def _go_documents(nav_token: str, **filters: Any) -> None:
    """Store chart filters then open Documents once per selection token."""
    if st.session_state.get("_dash_last_nav") == nav_token:
        return
    st.session_state["_dash_last_nav"] = nav_token
    st.session_state["docs_chart_filter"] = {k: v for k, v in filters.items() if v not in (None, "")}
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
            sources = cached_list_sources()
        except Exception:  # noqa: BLE001
            sources = []
        by_src_juris = _sources_by_jurisdiction_rows(sources)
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
st.caption("Counts from the connected corpus. Click a chart or map marker to open Documents.")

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

        # —— Jurisdiction map + horizontal bars ——
        map_col, bar_col = st.columns([1.15, 1], gap="large")
        with map_col:
            fig_map, intl_n = _jurisdiction_map(by_juris)
            if fig_map:
                state_m = st.plotly_chart(
                    fig_map,
                    use_container_width=True,
                    on_select="rerun",
                    selection_mode="points",
                    key="dash_juris_map",
                )
                if intl_n:
                    st.caption(
                        f"International: **{intl_n}** documents (global / multi-region — "
                        "not pinned to a country on the map)."
                    )
                pt = _selection_point(state_m)
                if pt:
                    cd = pt.get("customdata") or []
                    jid = cd[0] if isinstance(cd, (list, tuple)) and cd else None
                    code = cd[1] if isinstance(cd, (list, tuple)) and len(cd) > 1 else None
                    name = pt.get("text") or label_for(jid, short=True)
                    _go_documents(
                        f"map::{jid}",
                        jurisdiction_id=int(jid) if jid is not None else None,
                        jurisdiction_code=str(code) if code else None,
                        jurisdiction_label=str(name) if name else None,
                    )
            else:
                _empty("No mappable jurisdiction data.")
        with bar_col:
            fig_j = _hbar_chart(
                by_juris,
                "Documents by jurisdiction",
                custom_cols=["jurisdiction_id", "jurisdiction_code"],
            )
            if fig_j:
                # Readable hover with code
                fig_j.update_traces(
                    hovertemplate=(
                        "<b>%{y}</b><br>%{x} documents"
                        "<br>Code %{customdata[1]}<extra></extra>"
                    )
                )
                state_j = st.plotly_chart(
                    fig_j,
                    use_container_width=True,
                    on_select="rerun",
                    selection_mode="points",
                    key="dash_juris_chart",
                )
                pt = _selection_point(state_j)
                if pt:
                    cd = pt.get("customdata") or []
                    jid = cd[0] if isinstance(cd, (list, tuple)) and cd else None
                    code = cd[1] if isinstance(cd, (list, tuple)) and len(cd) > 1 else None
                    label = pt.get("y")
                    _go_documents(
                        f"juris::{label}",
                        jurisdiction_id=int(jid) if jid is not None else None,
                        jurisdiction_code=str(code) if code else None,
                        jurisdiction_label=str(label) if label else None,
                    )
            else:
                _empty("No jurisdiction data to chart.")

        c2a, c2b = st.columns(2)
        with c2a:
            fig_t = _hbar_chart(by_type_display, "Documents by type")
            if fig_t:
                state_t = st.plotly_chart(
                    fig_t,
                    use_container_width=True,
                    on_select="rerun",
                    selection_mode="points",
                    key="dash_type_chart",
                )
                pt = _selection_point(state_t)
                if pt and pt.get("y"):
                    _go_documents(
                        f"type::{pt['y']}",
                        document_type_label=str(pt["y"]),
                    )
            else:
                _empty("No document-type data to chart.")
        with c2b:
            fig_ts = _donut_chart(by_ts, "Time-sensitive vs not")
            if fig_ts:
                st.plotly_chart(fig_ts, use_container_width=True, key="dash_ts_chart")
            else:
                _empty("No time-sensitivity split to chart.")

        c3a, c3b = st.columns(2)
        with c3a:
            fig_sj = _hbar_chart(
                by_src_juris,
                "Sources by jurisdiction",
                custom_cols=["jurisdiction_id", "jurisdiction_code"],
            )
            if fig_sj:
                fig_sj.update_traces(
                    hovertemplate=(
                        "<b>%{y}</b><br>%{x} sources"
                        "<br>Code %{customdata[1]}<extra></extra>"
                    )
                )
                st.plotly_chart(fig_sj, use_container_width=True, key="dash_src_juris_chart")
                st.caption(
                    "Publisher count by jurisdiction (Azure has no source-category "
                    "labels, so this replaces the old type-duplicating category chart)."
                )
            else:
                _empty("No source jurisdiction rollup to chart.")
        with c3b:
            st.markdown("##### Coverage note")
            st.markdown(
                f"""
- **Canada / British Columbia / California** appear on the map (marker size ∝ documents).
- **International** is a corpus bucket for global standards and multi-region material
  — shown in the bar chart{f" (**{next((r['count'] for r in by_juris if int(r.get('jurisdiction_id') or 0)==3), 0)}** docs)" if by_juris else ""}, not as a fake country pin.
- Accent colour: teal `{PRIMARY}`.
                """
            )

        fig_act = _activity_chart(activity)
        if fig_act:
            state_a = st.plotly_chart(
                fig_act,
                use_container_width=True,
                on_select="rerun",
                selection_mode="points",
                key="dash_activity_chart",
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
