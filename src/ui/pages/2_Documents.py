"""Documents page — filterable active versions with All sentinels."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from db import (
    list_document_types,
    list_documents,
    list_jurisdictions,
    list_source_codes,
)
from theme import bootstrap, page_header, render_db_error

bootstrap("V2G Intelligence — Documents")
page_header(
    "Documents",
    "Search and filter active versions, then open detail for TimelyRAG provenance.",
)

_ALL = "All"


def _title_type(raw: str) -> str:
    return str(raw).replace("_", " ").title()


def _type_display_map(raw_types: list[str]) -> dict[str, str]:
    """Map Title Case label → raw DB value."""
    return {_title_type(t): t for t in raw_types}


try:
    with st.spinner("Loading filters…"):
        source_codes = [_ALL] + list_source_codes()
        jurisdictions = list_jurisdictions()
        raw_types = list_document_types()
        type_map = _type_display_map(raw_types)
        doc_type_labels = [_ALL] + sorted(type_map.keys())
except Exception as exc:  # noqa: BLE001
    render_db_error(exc)

f1, f2, f3, f4 = st.columns([1.2, 1.4, 1.2, 1])
with f1:
    source_sel = st.selectbox("Source", source_codes)
with f2:
    juris_labels = [_ALL] + [
        f"{str(j['name']).title()} ({str(j['jurisdiction_code']).upper()})"
        for j in jurisdictions
    ]
    juris_sel = st.selectbox("Jurisdiction", juris_labels)
with f3:
    type_sel = st.selectbox("Document type", doc_type_labels)
with f4:
    ts_only = st.checkbox("Time-sensitive only", value=False)

search = st.text_input(
    "Search",
    placeholder="Title, doc code, publisher, or source…",
)

source_code = None if source_sel == _ALL else source_sel
jurisdiction_id = None
if juris_sel != _ALL:
    code = juris_sel.rsplit("(", 1)[-1].rstrip(")")
    jurisdiction_id = next(
        (
            j["jurisdiction_id"]
            for j in jurisdictions
            if str(j["jurisdiction_code"]).upper() == code.upper()
        ),
        None,
    )
document_type = None if type_sel == _ALL else type_map.get(type_sel, type_sel)

try:
    with st.spinner("Loading documents…"):
        rows = list_documents(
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
        "Time-sensitive": "Yes" if r.get("is_time_sensitive") else "No",
        "Published": r.get("published_at"),
        "Retrieved": r.get("retrieved_at"),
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
)

doc_ids = [int(r["document_id"]) for r in rows]
selected_from_table = None
try:
    sel_rows = event.selection.rows  # type: ignore[attr-defined]
    if sel_rows:
        selected_from_table = doc_ids[sel_rows[0]]
except Exception:  # noqa: BLE001 — older Streamlit without selection API
    selected_from_table = None

raw_default = st.session_state.get("selected_doc_id")
try:
    default_pick = selected_from_table or (
        int(raw_default) if raw_default is not None else None
    )
except (TypeError, ValueError):
    default_pick = None
if default_pick not in doc_ids:
    default_pick = doc_ids[0]

labels = {
    int(r["document_id"]): f"{r['document_id']} — {r['doc_code']}" for r in rows
}
label_list = [labels[i] for i in doc_ids]

pick_label = st.selectbox(
    "Open detail for",
    label_list,
    index=doc_ids.index(default_pick),
    key="doc_pick",
)
pick = int(pick_label.split(" — ", 1)[0])

col_a, col_b = st.columns([1, 4])
with col_a:
    if st.button("View document detail", type="primary", use_container_width=True):
        st.session_state["selected_doc_id"] = pick
        st.switch_page("pages/3_Document_detail.py")
with col_b:
    st.caption("Select a table row or choose a document, then open detail.")
