"""Document detail — metadata, TimelyRAG dates, tags, scrollable raw_text."""

from __future__ import annotations

from html import escape

import streamlit as st

from db import get_document_detail, get_document_tags, list_documents
from theme import bootstrap, page_header, render_db_error

bootstrap("V2G Intelligence — Document detail")
page_header(
    "Document detail",
    "Active version text, endpoint provenance, tags, and TimelyRAG validity dates.",
)

try:
    with st.spinner("Loading document list…"):
        all_docs = list_documents()
except Exception as exc:  # noqa: BLE001
    render_db_error(exc)

if not all_docs:
    st.info("No documents in the connected corpus yet.")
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

try:
    tags = get_document_tags(document_id, int(detail["current_version"]))
except Exception:  # noqa: BLE001
    tags = []

st.subheader(detail.get("title") or "Untitled")
m1, m2, m3, m4 = st.columns(4)
m1.metric("Version", detail.get("current_version") or "—")
m2.metric("Status", str(detail.get("status") or "—").title())
doc_type = detail.get("document_type")
m3.metric(
    "Document type",
    str(doc_type).replace("_", " ").title() if doc_type else "—",
)
m4.metric("Time-sensitive", "Yes" if detail.get("is_time_sensitive") else "No")

juris = detail.get("jurisdiction_name")
juris_disp = str(juris).title() if juris else "—"
url = detail.get("canonical_url") or ""
url_safe = escape(url, quote=True) if url else ""
hash_val = str(detail.get("content_hash") or "")
hash_short = f"{hash_val[:20]}…" if len(hash_val) > 20 else (hash_val or "—")
blob = detail.get("blob_storage_path") or "—"

meta_l, meta_r = st.columns(2)
with meta_l:
    st.markdown("**Identity and provenance**")
    st.markdown(
        f"""
| Field | Value |
| --- | --- |
| **Document ID** | `{detail.get('document_id')}` |
| **Doc code** | `{detail.get('doc_code')}` |
| **Source** | `{detail.get('source_code')}` — {detail.get('source_organization') or '—'} |
| **Publisher** | {detail.get('publisher') or '—'} |
| **Jurisdiction** | {juris_disp} |
| **Endpoint** | `{detail.get('endpoint_id')}` — {detail.get('endpoint_name') or '—'} |
| **Ingestion** | {detail.get('ingestion_method') or '—'} — {detail.get('endpoint_content_type') or '—'} |
| **Blob path** | `{blob}` |
| **Language** | {detail.get('language') or '—'} |
        """
    )
with meta_r:
    st.markdown("**TimelyRAG dates**")
    link_cell = (
        f"[{escape(url)}]({url_safe})" if url else "—"
    )
    st.markdown(
        f"""
| Field | Value |
| --- | --- |
| **Published** | `{detail.get('published_at') or '—'}` |
| **Retrieved** | `{detail.get('retrieved_at') or '—'}` |
| **Valid from** | `{detail.get('valid_from') or '—'}` |
| **Valid to** | `{detail.get('valid_to') or 'current'}` |
| **Content hash** | `{hash_short}` |
| **External URL** | {link_cell} |
        """
    )

st.markdown("**Tags**")
if tags:
    st.markdown(
        "".join(f'<span class="v2g-tag">{escape(str(t))}</span>' for t in tags),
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
    st.caption(f"{len(raw):,} characters — scroll inside the box")
