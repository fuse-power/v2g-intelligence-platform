"""Document detail — metadata, TimelyRAG dates, tags, scrollable raw_text."""

from __future__ import annotations

import re
from datetime import date
from html import escape
from typing import Any, Optional

import streamlit as st

from theme import WARNING, bootstrap, page_header, render_db_error
from ui_cache import (
    cached_get_document_detail,
    cached_get_document_tags,
    cached_list_documents,
)

bootstrap("V2G Intelligence — Document detail", watermark_enabled=False)
page_header(
    "Document detail",
    "Active version text, endpoint provenance, tags, and TimelyRAG validity dates.",
)

try:
    with st.spinner("Loading document list…"):
        all_docs = cached_list_documents()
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
    help="Choose a document to inspect TimelyRAG metadata and active text.",
)
document_id = int(chosen_label.split(" — ", 1)[0])
st.session_state["selected_doc_id"] = document_id

try:
    with st.spinner("Loading document…"):
        detail = cached_get_document_detail(document_id)
except Exception as exc:  # noqa: BLE001
    render_db_error(exc)

if not detail:
    st.warning("No active version for this document.")
    st.stop()

try:
    tags = cached_get_document_tags(document_id, int(detail["current_version"]))
except Exception:  # noqa: BLE001
    tags = []


def _parse_day(val: Any) -> Optional[date]:
    if val is None or val == "":
        return None
    text = str(val)[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


valid_from = _parse_day(detail.get("valid_from"))
valid_to = _parse_day(detail.get("valid_to"))
today = date.today()
expired = bool(valid_to and valid_to < today)

st.subheader(detail.get("title") or "Untitled")
if expired:
    st.markdown(
        f'<span class="v2g-tag" style="background:rgba(180,83,9,0.15);'
        f'color:{WARNING};border-color:{WARNING}">Expired validity window</span>',
        unsafe_allow_html=True,
    )

m1, m2, m3, m4 = st.columns(4)
m1.metric("Version", detail.get("current_version") or "—")
m2.metric("Status", str(detail.get("status") or "—").title())
doc_type = detail.get("document_type")
m3.metric(
    "Document type",
    str(doc_type).replace("_", " ").title() if doc_type else "—",
)
m4.metric(
    "Time-sensitive",
    "Yes" if detail.get("is_time_sensitive") else "No",
    help="TimelyRAG time-sensitive — policy windows may expire.",
)

# Validity window bar
st.markdown("**Validity window**")
st.caption(
    "TimelyRAG valid_from / valid_to — when this version applies.",
)
if valid_from or valid_to:
    start = valid_from or (valid_to and date(valid_to.year - 1, valid_to.month, valid_to.day)) or today
    end = valid_to or today
    if end < start:
        end = start
    span_days = max((end - start).days, 1)
    # Position today relative to window for a simple progress feel
    if today <= start:
        pct = 0.0
    elif today >= end:
        pct = 1.0
    else:
        pct = (today - start).days / span_days
    st.progress(min(max(pct, 0.0), 1.0))
    st.caption(
        f"Valid from `{detail.get('valid_from') or '—'}` · "
        f"Valid to `{detail.get('valid_to') or 'current'}`"
    )
else:
    st.caption("No validity dates on this version.")

juris = detail.get("jurisdiction_name")
juris_disp = str(juris).title() if juris else "—"
url = detail.get("canonical_url") or ""
url_safe = escape(url, quote=True) if url else ""
hash_val = str(detail.get("content_hash") or "")
hash_short = f"{hash_val[:20]}…" if len(hash_val) > 20 else (hash_val or "—")
blob = detail.get("blob_storage_path") or "—"

left, right = st.columns(2)
with left:
    with st.container(border=True):
        st.markdown("**Identity and provenance**")
        st.write(f"**Document ID:** `{detail.get('document_id')}`")
        st.write(f"**Doc code:** `{detail.get('doc_code')}`")
        st.write(
            f"**Source:** `{detail.get('source_code')}` — "
            f"{detail.get('source_organization') or '—'}"
        )
        st.write(f"**Publisher:** {detail.get('publisher') or '—'}")
        st.write(f"**Jurisdiction:** {juris_disp}")
        st.write(
            f"**Endpoint:** `{detail.get('endpoint_id')}` — "
            f"{detail.get('endpoint_name') or '—'}"
        )
        st.write(
            f"**Ingestion:** {detail.get('ingestion_method') or '—'} — "
            f"{detail.get('endpoint_content_type') or '—'}"
        )
        st.write(f"**Blob path:** `{blob}`")
        st.write(f"**Language:** {detail.get('language') or '—'}")
with right:
    with st.container(border=True):
        st.markdown("**TimelyRAG dates**")
        st.write(f"**Published:** `{detail.get('published_at') or '—'}`")
        st.write(f"**Retrieved:** `{detail.get('retrieved_at') or '—'}`")
        st.markdown(
            f"**Valid from:** `{detail.get('valid_from') or '—'}`  \n"
            "<small>Start of the document’s validity window.</small>",
            unsafe_allow_html=True,
        )
        st.markdown(
            f"**Valid to:** `{detail.get('valid_to') or 'current'}`  \n"
            "<small>End of validity; empty means still current.</small>",
            unsafe_allow_html=True,
        )
        st.write(f"**Content hash:** `{hash_short}`")
        if url:
            st.markdown(f"**External URL:** [{escape(url)}]({url_safe})")
        else:
            st.write("**External URL:** —")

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
    find_q = st.text_input("Find in text", placeholder="Search within this document…")
    matches: list[int] = []
    if find_q.strip():
        matches = [m.start() for m in re.finditer(re.escape(find_q), raw, flags=re.I)]
        st.caption(f"{len(matches)} match(es)")
        if "detail_find_idx" not in st.session_state:
            st.session_state.detail_find_idx = 0
        nav1, nav2, nav3 = st.columns([1, 1, 4])
        with nav1:
            if st.button("Prev", disabled=not matches, use_container_width=True):
                st.session_state.detail_find_idx = (
                    st.session_state.detail_find_idx - 1
                ) % max(len(matches), 1)
        with nav2:
            if st.button("Next", disabled=not matches, use_container_width=True):
                st.session_state.detail_find_idx = (
                    st.session_state.detail_find_idx + 1
                ) % max(len(matches), 1)
        idx = st.session_state.detail_find_idx if matches else 0
        if matches:
            pos = matches[idx % len(matches)]
            start = max(0, pos - 120)
            end = min(len(raw), pos + len(find_q) + 120)
            snippet = escape(raw[start:end])
            # Highlight first occurrence of query in snippet (case-insensitive)
            snippet_hl = re.sub(
                f"({re.escape(find_q)})",
                r"<mark>\1</mark>",
                snippet,
                count=1,
                flags=re.I,
            )
            st.markdown(
                f'<div class="v2g-banner">Match {idx + 1}/{len(matches)}'
                f" (char {pos}): …{snippet_hl}…</div>",
                unsafe_allow_html=True,
            )

    st.text_area(
        "raw_text",
        raw,
        height=360,
        disabled=True,
        label_visibility="collapsed",
    )
    st.caption(f"{len(raw):,} characters — scroll inside the box")
    st.download_button(
        "Download raw text",
        data=raw,
        file_name=f"doc-{document_id}-raw.txt",
        mime="text/plain",
        use_container_width=True,
    )
