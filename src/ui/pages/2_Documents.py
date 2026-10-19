"""Documents page — filterable active versions from v_document_current."""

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


def _title_case_type(value: str) -> str:
    return (value or "").replace("_", " ").strip().title()


bootstrap("V2G Intelligence · Documents")
page_header(
    "Documents",
    "Search and filter active Schema versions, then open detail for TimelyRAG provenance.",
)

try:
    with st.spinner("Loading filters…"):
        source_codes = ["All"] + list_source_codes()
        jurisdictions = list_jurisdictions()
        raw_types = list_document_types()
except Exception as exc:  # noqa: BLE001
    render_db_error(exc)

type_label_to_raw = {_title_case_type(t): t for t in raw_types}
doc_type_labels = ["All"] + list(type_label_to_raw.keys())
juris_labels = ["All"] + [
    f"{j['name']} ({str(j['jurisdiction_code']).upper()})" for j in jurisdictions
]

f1, f2, f3, f4 = st.columns([1.2, 1.4, 1.2, 1])
with f1:
    source_sel = st.selectbox("Source", source_codes)
with f2:
    juris_sel = st.selectbox("Jurisdiction", juris_labels)
with f3:
    type_sel = st.selectbox("Document Type", doc_type_labels)
with f4:
    ts_only = st.checkbox("Time-Sensitive Only", value=False)

search = st.text_input(
    "Search",
    placeholder="Title, doc code, publisher, or source…",
)

source_code = None if source_sel == "All" else source_sel
jurisdiction_id = None
if juris_sel != "All":
    code = juris_sel.rsplit("(", 1)[-1].rstrip(")")
    jurisdiction_id = next(
        (
            j["jurisdiction_id"]
            for j in jurisdictions
            if str(j["jurisdiction_code"]).upper() == code.upper()
        ),
        None,
    )
document_type = None if type_sel == "All" else type_label_to_raw.get(type_sel)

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
    st.info("No documents match these filters.")
    st.stop()

display = [
    {
        "ID": r["document_id"],
        "Doc Code": r["doc_code"],
        "Title": r["title"],
        "Source": r["source_code"],
        "Publisher": r["publisher"],
        "Jurisdiction": r["jurisdiction_name"],
        "Type": _title_case_type(str(r["document_type"])),
        "Endpoint": r["endpoint_id"],
        "Version": r["current_version"],
        "Time-Sensitive": "Yes" if r["is_time_sensitive"] else "No",
        "Published": r["published_at"],
        "Retrieved": r["retrieved_at"],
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

labels = {int(r["document_id"]): f"{r['document_id']} — {r['doc_code']}" for r in rows}
label_list = [labels[i] for i in doc_ids]

pick_label = st.selectbox(
    "Open Detail For",
    label_list,
    index=doc_ids.index(default_pick),
    key="doc_pick",
)
pick = int(pick_label.split(" — ", 1)[0])

col_a, col_b = st.columns([1, 4])
with col_a:
    if st.button("View Document Detail", type="primary", use_container_width=True):
        st.session_state["selected_doc_id"] = pick
        st.switch_page("pages/3_Document_detail.py")
with col_b:
    st.caption("Select a table row or choose a document, then open detail.")
