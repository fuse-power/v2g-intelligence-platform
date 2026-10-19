"""Document detail — metadata, TimelyRAG dates, tags, endpoint, scrollable raw_text."""

from __future__ import annotations

import streamlit as st

from db import get_document_detail, get_document_tags, list_documents
from theme import bootstrap, page_header, render_db_error

bootstrap("V2G Intelligence · Document Detail")
page_header(
    "Document Detail",
    "Active version text, endpoint provenance, tags, and TimelyRAG validity dates.",
)

try:
    with st.spinner("Loading document list…"):
        all_docs = list_documents()
except Exception as exc:  # noqa: BLE001
    render_db_error(exc)

if not all_docs:
    st.info("No documents in the database yet.")
    st.stop()

doc_ids = [int(d["document_id"]) for d in all_docs]
labels = {
    int(d["document_id"]): f"{d['document_id']} — {d['doc_code']} — {d['title']}"
    for d in all_docs
}
label_list = [labels[i] for i in doc_ids]

raw_default = st.session_state.get("selected_doc_id", doc_ids[0])
try:
    default = int(raw_default)
except (TypeError, ValueError):
    default = doc_ids[0]
if default not in doc_ids:
    default = doc_ids[0]

chosen_label = st.selectbox(
    "Document",
    label_list,
    index=doc_ids.index(default),
)
document_id = int(chosen_label.split(" — ", 1)[0])
st.session_state["selected_doc_id"] = document_id

try:
    with st.spinner("Loading document…"):
        detail = get_document_detail(document_id)
except Exception as exc:  # noqa: BLE001
    render_db_error(exc)

if not detail:
    st.warning("No active version for this document.")
    st.stop()

tags = get_document_tags(document_id, int(detail["current_version"]))

st.subheader(detail["title"])
m1, m2, m3, m4 = st.columns(4)
m1.metric("Version", detail["current_version"])
m2.metric("Status", detail["status"])
m3.metric("Document type", detail["document_type"] or "—")
m4.metric("Time-sensitive", "Yes" if detail["is_time_sensitive"] else "No")

meta_l, meta_r = st.columns(2)
with meta_l:
    blob = detail.get("blob_storage_path") or "—"
    st.markdown(
        f"""
| Field | Value |
| --- | --- |
| **Document ID** | `{detail['document_id']}` |
| **Doc code** | `{detail['doc_code']}` |
| **Source** | `{detail['source_code']}` — {detail['source_organization']} |
| **Publisher** | {detail['publisher']} |
| **Jurisdiction** | {detail['jurisdiction_name']} |
| **Endpoint** | `{detail['endpoint_id']}` — {detail.get('endpoint_name') or '—'} |
| **Ingestion** | {detail.get('ingestion_method') or '—'} · {detail.get('endpoint_content_type') or '—'} |
| **Blob path** | `{blob}` |
| **Language** | {detail.get('language') or '—'} |
        """
    )
with meta_r:
    st.markdown(
        f"""
| TimelyRAG | Value |
| --- | --- |
| **Published** | `{detail['published_at']}` |
| **Retrieved** | `{detail['retrieved_at']}` |
| **Valid from** | `{detail['valid_from'] or '—'}` |
| **Valid to** | `{detail['valid_to'] or 'current (NULL)'}` |
| **Content hash** | `{detail['content_hash'][:20]}…` |
| **External URL** | [{detail['canonical_url']}]({detail['canonical_url']}) |
        """
    )

st.markdown("**Tags**")
if tags:
    st.markdown(
        "".join(f'<span class="v2g-tag">{t}</span>' for t in tags),
        unsafe_allow_html=True,
    )
else:
    st.caption("No tags on this version.")

if detail.get("version_notes"):
    st.caption(f"Version notes: {detail['version_notes']}")

raw = detail.get("raw_text") or ""
st.subheader("Active version text")
if not raw.strip():
    st.info("Active version has no text.")
else:
    st.text_area(
        "raw_text",
        raw,
        height=360,
        disabled=True,
        label_visibility="collapsed",
    )
    st.caption(f"{len(raw):,} characters · scroll inside the box")
