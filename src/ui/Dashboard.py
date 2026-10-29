"""
V2G Intelligence — Dashboard (redesign).

Read-only UI over Azure SQL or local SQLite. Layout shell (Step B):
header, sidebar filters, KPI strip, tab shells, Ask CTA.
Charts land in Step C; chart interactivity in Step D.

Run from the repository root:
    python -m streamlit run src/ui/Dashboard.py
"""

from __future__ import annotations

import os
from datetime import date
from typing import Any, Optional

import streamlit as st

from jurisdiction_labels import label_for
from theme import (
    bootstrap,
    render_dashboard_hero,
    render_db_error,
)
from ui_cache import (
    cached_kpis_filtered,
    cached_list_document_types,
    cached_list_jurisdictions,
    cached_list_source_categories,
)

bootstrap("V2G Intelligence", watermark_position="center")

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
    st.markdown("##### Corpus filters")
    if DEMO_MODE:
        st.caption("Demo mode — filters still query the connected corpus.")

    juris_opts = [_ALL] + [
        f"{label_for(j.get('jurisdiction_id'), short=True)}"
        for j in _jurisdictions
    ]
    juris_sel = st.selectbox("Jurisdiction", juris_opts, key="dash_filter_juris")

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

    st.caption("Filters apply to KPIs and the active tab.")


def _resolve_filters() -> dict[str, Any]:
    jid: Optional[int] = None
    if juris_sel != _ALL:
        # Match short label back to id
        for j in _jurisdictions:
            if label_for(j.get("jurisdiction_id"), short=True) == juris_sel:
                try:
                    jid = int(j["jurisdiction_id"])
                except (TypeError, ValueError):
                    jid = None
                break

    doc_type: Optional[str] = None
    if type_sel != _ALL:
        doc_type = _type_map.get(type_sel, type_sel)

    ts: Optional[bool] = None
    if ts_sel == "Yes":
        ts = True
    elif ts_sel == "No":
        ts = False

    cat: Optional[str] = None if cat_sel == _ALL else str(cat_sel)

    pf: Optional[str] = None
    pt: Optional[str] = None
    if isinstance(pub_from, date):
        pf = pub_from.isoformat()
    if isinstance(pub_to, date):
        pt = pub_to.isoformat()

    period_days: Optional[int]
    if activity_window == "Day":
        period_days = 1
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

# Active filter chips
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

# ---------------------------------------------------------------------------
# Header + KPIs
# ---------------------------------------------------------------------------
render_dashboard_hero(
    subtitle="Corpus overview for V2G standards and source documents.",
)

try:
    with st.spinner("Loading KPIs…"):
        kpis = cached_kpis_filtered(
            jurisdiction_id=filters["jurisdiction_id"],
            document_type=filters["document_type"],
            time_sensitive=filters["time_sensitive"],
            source_category=filters["source_category"],
            published_from=filters["published_from"],
            published_to=filters["published_to"],
            expiring_within_days=90,
        )
except Exception as exc:  # noqa: BLE001
    render_db_error(exc)

if _chips:
    st.caption(" · ".join(_chips))

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Sources", kpis.get("sources", 0))
k2.metric("Documents", kpis.get("documents", 0))
k3.metric("Versions", kpis.get("versions", 0))
k4.metric(
    "Time-sensitive",
    kpis.get("time_sensitive", 0),
    help="Documents flagged time-sensitive in the corpus.",
)
k5.metric(
    "Expiring 90d",
    kpis.get("expiring_90d", 0),
    help="Active documents with valid_to within the next 90 days.",
)

if not kpis.get("documents"):
    _empty(
        "No documents match these filters. Reset filters or confirm the data connection."
    )

# ---------------------------------------------------------------------------
# Tabs (shells — charts in Step C)
# ---------------------------------------------------------------------------
tab_ov, tab_fr, tab_cov, tab_act = st.tabs(
    ["Overview", "Freshness & validity", "Coverage", "Activity"]
)

with tab_ov:
    st.markdown("##### Overview")
    st.caption("Map, jurisdiction bars, document types, and time-sensitive split.")
    st.info("Overview charts arrive in Step C.")

with tab_fr:
    st.markdown("##### Freshness & validity")
    st.caption("Age buckets, validity Gantt, expiring-soon table, missing published_at.")
    st.info("Freshness charts and tables arrive in Step C.")

with tab_cov:
    st.markdown("##### Coverage")
    st.caption("Jurisdiction × type heatmap, gap callouts, sources without documents.")
    st.info("Coverage views arrive in Step C.")

with tab_act:
    st.markdown("##### Activity")
    st.caption(f"Window: **{filters['activity_window']}**. Timeline and recent updates.")
    st.info("Activity charts arrive in Step C.")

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
