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

bootstrap("V2G · Documents")
page_header(
    "Documents",
    "Search and filter active Schema v3 versions, then open detail for TimelyRAG provenance.",
)

try:
    with st.spinner("Loading filters…"):
        source_codes = ["(all)"] + list_source_codes()
        jurisdictions = list_jurisdictions()
        doc_types = ["(all)"] + list_document_types()
except Exception as exc:  # noqa: BLE001
    render_db_error(exc)

f1, f2, f3, f4 = st.columns([1.2, 1.4, 1.2, 1])
with f1:
    source_sel = st.selectbox("Source", source_codes)
with f2:
    juris_labels = ["(all)"] + [
        f"{j['name']} ({j['jurisdiction_code']})" for j in jurisdictions
    ]
    juris_sel = st.selectbox("Jurisdiction", juris_labels)
with f3:
    type_sel = st.selectbox("Document type", doc_types)
with f4:
    ts_only = st.checkbox("Time-sensitive only", value=False)

search = st.text_input(
    "Search",
    placeholder="Title, doc code, publisher, or source…",
)

source_code = None if source_sel == "(all)" else source_sel
jurisdiction_id = None
if juris_sel != "(all)":
    code = juris_sel.rsplit("(", 1)[-1].rstrip(")")
    jurisdiction_id = next(
        (j["jurisdiction_id"] for j in jurisdictions if j["jurisdiction_code"] == code),
        None,
    )
document_type = None if type_sel == "(all)" else type_sel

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
        "Doc code": r["doc_code"],
        "Title": r["title"],
        "Source": r["source_code"],
        "Publisher": r["publisher"],
        "Jurisdiction": r["jurisdiction_name"],
        "Type": r["document_type"],
        "Endpoint": r["endpoint_id"],
        "Version": r["current_version"],
        "Time-sensitive": "Yes" if r["is_time_sensitive"] else "No",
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
