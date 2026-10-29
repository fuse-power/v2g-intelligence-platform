"""Documents page — filterable active versions with All sentinels."""

from __future__ import annotations

from typing import Any, Optional

import pandas as pd
import streamlit as st

from jurisdiction_labels import CODES, code_for, label_for
from theme import bootstrap, page_header, render_db_error
from ui_cache import (
    cached_get_document_detail,
    cached_list_document_types,
    cached_list_documents,
    cached_list_jurisdictions,
    cached_list_source_codes,
)

bootstrap("V2G Intelligence — Documents", watermark_position="bottom right")
page_header(
    "Documents",
    "Search and filter active versions, then open detail for TimelyRAG provenance.",
)

_ALL = "All"


def _title_type(raw: str) -> str:
    return str(raw).replace("_", " ").title()


def _type_display_map(raw_types: list[str]) -> dict[str, str]:
    return {_title_type(t): t for t in raw_types}


def _sync_query_params(
    *,
    source: str,
    juris: str,
    doc_type: str,
    ts_only: bool,
    search: str,
) -> None:
    qp: dict[str, Any] = {}
    if source != _ALL:
        qp["source"] = source
    if juris != _ALL:
        qp["juris"] = juris
    if doc_type != _ALL:
        qp["type"] = doc_type
    if ts_only:
        qp["ts"] = "1"
    if search.strip():
        qp["q"] = search.strip()
    st.query_params.clear()
    for k, v in qp.items():
        st.query_params[k] = v


@st.dialog("Document preview")
def _preview_dialog(document_id: int, title: str) -> None:
    st.markdown(f"**{title}**")
    detail = cached_get_document_detail(document_id)
    raw = (detail or {}).get("raw_text") or ""
    if not raw.strip():
        st.info("No text available for preview (Azure view may omit raw_text).")
    else:
        preview = raw.strip()[:500]
        st.text(preview + ("…" if len(raw.strip()) > 500 else ""))
    if st.button("Open full detail", type="primary", use_container_width=True):
        st.session_state["selected_doc_id"] = int(document_id)
        st.switch_page("pages/3_Document_detail.py")


try:
    with st.spinner("Loading filters…"):
        source_codes = [_ALL] + cached_list_source_codes()
        jurisdictions = cached_list_jurisdictions()
        raw_types = cached_list_document_types()
        type_map = _type_display_map(raw_types)
        doc_type_labels = [_ALL] + sorted(type_map.keys())
except Exception as exc:  # noqa: BLE001
    render_db_error(exc)

# Apply chart / sources handoff filters once
chart_filter = st.session_state.pop("docs_chart_filter", None) or {}
qp = st.query_params

def _qp(name: str, default: str = _ALL) -> str:
    val = qp.get(name)
    if isinstance(val, list):
        val = val[0] if val else default
    return str(val) if val else default


# Defaults from query params, then chart filter
default_source = _qp("source", _ALL)
default_type = _qp("type", _ALL)
default_search = _qp("q", "")
default_ts = _qp("ts", "") == "1"
default_juris = _qp("juris", _ALL)

if chart_filter.get("source_code"):
    default_source = str(chart_filter["source_code"])
if chart_filter.get("document_type_label"):
    default_type = str(chart_filter["document_type_label"])
if chart_filter.get("search"):
    default_search = str(chart_filter["search"])

# Short demo-ready labels; Azure list_jurisdictions often only has numeric ids.
def _juris_label(j: dict[str, Any]) -> str:
    jid = j.get("jurisdiction_id")
    short = label_for(jid, short=True)
    code = code_for(jid) or str(j.get("jurisdiction_code") or "").upper()
    return f"{short} ({code})" if code else short


juris_labels = [_ALL] + [_juris_label(j) for j in jurisdictions]
_code_to_id = {str(v).upper(): k for k, v in CODES.items()}
for j in jurisdictions:
    jid = j.get("jurisdiction_id")
    try:
        jid_i = int(jid)
    except (TypeError, ValueError):
        continue
    raw_code = str(j.get("jurisdiction_code") or "").upper()
    if raw_code:
        _code_to_id[raw_code] = jid_i
    _code_to_id[str(jid_i)] = jid_i

# Dashboard on_select passes jurisdiction_id / code / short label — prefer id.
_chart_jid = chart_filter.get("jurisdiction_id")
_chart_code = chart_filter.get("jurisdiction_code")
_chart_label = chart_filter.get("jurisdiction_label")
if _chart_jid not in (None, ""):
    try:
        want_id = int(_chart_jid)
    except (TypeError, ValueError):
        want_id = None
    if want_id is not None:
        match = None
        for j in jurisdictions:
            try:
                if int(j.get("jurisdiction_id")) == want_id:
                    match = _juris_label(j)
                    break
            except (TypeError, ValueError):
                continue
        if match:
            default_juris = match
elif _chart_code:
    want_id = _code_to_id.get(str(_chart_code).upper())
    if want_id is not None:
        match = None
        for j in jurisdictions:
            try:
                if int(j.get("jurisdiction_id")) == int(want_id):
                    match = _juris_label(j)
                    break
            except (TypeError, ValueError):
                continue
        if match:
            default_juris = match
elif _chart_label:
    needle = str(_chart_label).strip().casefold()
    match = next(
        (lab for lab in juris_labels if lab.casefold().startswith(needle)),
        None,
    )
    if match:
        default_juris = match
elif default_juris != _ALL and default_juris not in juris_labels:
    match = next(
        (lab for lab in juris_labels if lab.casefold().startswith(default_juris.casefold())),
        None,
    )
    default_juris = match or _ALL

if default_source not in source_codes:
    default_source = _ALL
if default_type not in doc_type_labels:
    default_type = _ALL

r1, r2 = st.columns([5, 1])
with r2:
    if st.button("Reset filters", use_container_width=True):
        st.query_params.clear()
        st.session_state.pop("docs_chart_filter", None)
        st.rerun()

f1, f2, f3, f4 = st.columns([1.2, 1.4, 1.2, 1])
with f1:
    source_sel = st.selectbox(
        "Source",
        source_codes,
        index=source_codes.index(default_source),
        help="Publisher source code",
    )
with f2:
    juris_sel = st.selectbox(
        "Jurisdiction",
        juris_labels,
        index=juris_labels.index(default_juris) if default_juris in juris_labels else 0,
    )
with f3:
    type_sel = st.selectbox(
        "Document type",
        doc_type_labels,
        index=doc_type_labels.index(default_type),
    )
with f4:
    ts_only = st.checkbox(
        "Time-sensitive only",
        value=default_ts,
        help="TimelyRAG time-sensitive — documents with policy windows that may expire.",
    )

search = st.text_input(
    "Search",
    value=default_search,
    placeholder="Title, doc code, publisher, or source…",
)

_sync_query_params(
    source=source_sel,
    juris=juris_sel,
    doc_type=type_sel,
    ts_only=ts_only,
    search=search,
)

source_code = None if source_sel == _ALL else source_sel
jurisdiction_id: Optional[int] = None
if juris_sel != _ALL:
    code = juris_sel.rsplit("(", 1)[-1].rstrip(")") if "(" in juris_sel else ""
    jurisdiction_id = _code_to_id.get(code.upper()) if code else None
    if jurisdiction_id is None:
        jurisdiction_id = next(
            (
                int(j["jurisdiction_id"])
                for j in jurisdictions
                if _juris_label(j) == juris_sel
            ),
            None,
        )
document_type = None if type_sel == _ALL else type_map.get(type_sel, type_sel)

try:
    with st.spinner("Loading documents…"):
        rows = cached_list_documents(
            source_code=source_code,
            jurisdiction_id=jurisdiction_id,
            document_type=document_type,
            search=search or None,
            time_sensitive_only=ts_only,
        )
except Exception as exc:  # noqa: BLE001
    render_db_error(exc)

if not rows:
    st.info(
        "No documents match these filters. Try Source / Jurisdiction / Document type = All."
    )
    st.stop()

display = [
    {
        "ID": r.get("document_id"),
        "Doc code": r.get("doc_code"),
        "Title": r.get("title"),
        "Source": r.get("source_code"),
        "Publisher": r.get("publisher"),
        "Jurisdiction": (
            str(r["jurisdiction_name"]).title()
            if r.get("jurisdiction_name")
            else "—"
        ),
        "Type": _title_type(r["document_type"]) if r.get("document_type") else "—",
        "Endpoint": r.get("endpoint_id"),
        "Version": r.get("current_version"),
        "Time-sensitive": bool(r.get("is_time_sensitive")),
        "Published": r.get("published_at"),
        "Retrieved": r.get("retrieved_at"),
        "Valid to": r.get("valid_to"),
    }
    for r in rows
]
df = pd.DataFrame(display)
st.caption(f"{len(df)} document(s)")

event = st.dataframe(
    df,
    use_container_width=True,
    hide_index=True,
    on_select="rerun",
    selection_mode="single-row",
    key="docs_table",
    column_config={
        "Published": st.column_config.TextColumn(
            "Published",
            help="Document published_at",
        ),
        "Retrieved": st.column_config.TextColumn(
            "Retrieved",
            help="When the active version was retrieved",
        ),
        "Valid to": st.column_config.TextColumn(
            "Valid to",
            help="TimelyRAG valid_to — end of validity window (empty = current).",
        ),
        "Time-sensitive": st.column_config.CheckboxColumn(
            "Time-sensitive",
            help="TimelyRAG time-sensitive flag",
            disabled=True,
        ),
        "ID": st.column_config.NumberColumn("ID", format="%d"),
        "Version": st.column_config.NumberColumn("Version", format="%d"),
    },
)

doc_ids = [int(r["document_id"]) for r in rows]
selected_from_table = None
try:
    sel_rows = event.selection.rows  # type: ignore[attr-defined]
    if sel_rows:
        selected_from_table = doc_ids[sel_rows[0]]
except Exception:  # noqa: BLE001
    selected_from_table = None

if selected_from_table is not None:
    title = next(
        (str(r.get("title") or "Untitled") for r in rows if int(r["document_id"]) == selected_from_table),
        "Untitled",
    )
    st.session_state["selected_doc_id"] = selected_from_table
    c_a, c_b = st.columns([1, 1])
    with c_a:
        if st.button("Preview", use_container_width=True):
            _preview_dialog(selected_from_table, title)
    with c_b:
        if st.button("Open full detail", type="primary", use_container_width=True):
            st.switch_page("pages/3_Document_detail.py")
else:
    raw_default = st.session_state.get("selected_doc_id")
    st.caption(
        "Select a table row for preview or full detail"
        + (f" (last opened id {raw_default})." if raw_default else ".")
    )
