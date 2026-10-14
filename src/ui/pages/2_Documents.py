"""Documents page — filterable active versions from v_document_current."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from db import (
    list_content_categories,
    list_documents,
    list_jurisdictions,
    list_source_ids,
)
from theme import bootstrap, page_header, render_db_error

bootstrap("V2G · Documents")
page_header(
    "Documents",
    "Active versions from <code>v_document_current</code>. "
    "Search, filter, then open detail.",
)

try:
    with st.spinner("Loading filters…"):
        source_ids = ["(all)"] + list_source_ids()
        jurisdictions = list_jurisdictions()
        categories = list_content_categories()
except Exception as exc:  # noqa: BLE001
    render_db_error(exc)

f1, f2, f3, f4 = st.columns([1.2, 1.4, 1.4, 1])
with f1:
    source_sel = st.selectbox("Source", source_ids)
with f2:
    juris_labels = ["(all)"] + [
        f"{j['name']} ({j['jurisdiction_id']})" for j in jurisdictions
    ]
    juris_sel = st.selectbox("Jurisdiction", juris_labels)
with f3:
    cat_labels = ["(all)"] + [c["name"] for c in categories]
    cat_sel = st.selectbox("Content category", cat_labels)
with f4:
    ts_only = st.checkbox("Time-sensitive only", value=False)

search = st.text_input(
    "Search",
    placeholder="Title, doc id, publisher, or source…",
)

source_id = None if source_sel == "(all)" else source_sel
jurisdiction_id = None
if juris_sel != "(all)":
    jurisdiction_id = juris_sel.rsplit("(", 1)[-1].rstrip(")")
content_category_id = None
if cat_sel != "(all)":
    content_category_id = next(
        (c["category_id"] for c in categories if c["name"] == cat_sel),
        None,
    )

try:
    with st.spinner("Loading documents…"):
        rows = list_documents(
            source_id=source_id,
            jurisdiction_id=jurisdiction_id,
            content_category_id=content_category_id,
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
        "Doc ID": r["doc_id"],
        "Title": r["title"],
        "Source": r["source_id"],
        "Publisher": r["publisher"],
        "Jurisdiction": r["jurisdiction_name"],
        "Category": r["content_category_name"] or "—",
        "Version": r["current_version"],
        "Time-sensitive": "Yes" if r["is_time_sensitive"] else "No",
        "Published": r["published_at"],
        "Retrieved": r["retrieved_at"],
    }
    for r in rows
]
df = pd.DataFrame(display)
st.caption(f"{len(df)} document(s)")

# Interactive selection: highlight a row, then open detail.
event = st.dataframe(
    df,
    use_container_width=True,
    hide_index=True,
    on_select="rerun",
    selection_mode="single-row",
    key="docs_table",
)

doc_ids = [r["doc_id"] for r in rows]
selected_from_table = None
try:
    sel_rows = event.selection.rows  # type: ignore[attr-defined]
    if sel_rows:
        selected_from_table = doc_ids[sel_rows[0]]
except Exception:  # noqa: BLE001 — older Streamlit without selection API
    selected_from_table = None

default_pick = (
    selected_from_table
    or st.session_state.get("selected_doc_id")
    or doc_ids[0]
)
if default_pick not in doc_ids:
    default_pick = doc_ids[0]

pick = st.selectbox(
    "Open detail for",
    doc_ids,
    index=doc_ids.index(default_pick),
    key="doc_pick",
)

col_a, col_b = st.columns([1, 4])
with col_a:
    if st.button("View document detail", type="primary", use_container_width=True):
        st.session_state["selected_doc_id"] = pick
        st.switch_page("pages/3_Document_detail.py")
with col_b:
    st.caption("Select a table row or choose a Doc ID, then open detail.")
