"""Document detail — supervisor-facing metadata and active text (hidden from nav)."""

from __future__ import annotations

import re
from datetime import date
from html import escape
from typing import Any, Optional

import streamlit as st

from jurisdiction_labels import label_for
from theme import WARNING, bootstrap, format_display_date, page_header, render_db_error
from ui_cache import (
    cached_get_document_detail,
    cached_get_document_tags,
    cached_list_documents,
)

bootstrap("V2G Intelligence — Document detail", watermark_enabled=False)
page_header(
    "Document detail",
    "Active version text, publisher context, and validity dates.",
)

if st.button("← Back to Documents"):
    st.switch_page("pages/2_Documents.py")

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
    int(d["document_id"]): str(d.get("title") or "Untitled")
    for d in all_docs
}
label_list = [labels[i] for i in doc_ids]
# Keep stable order matching doc_ids for selectbox index.
title_to_ids: dict[str, list[int]] = {}
for did in doc_ids:
    title_to_ids.setdefault(labels[did], []).append(did)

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
    help="Choose a document to inspect metadata and active text.",
)
# Disambiguate duplicate titles by list order / session selection.
candidates = title_to_ids.get(chosen_label, [default])
if default in candidates:
    document_id = default
else:
    document_id = candidates[0]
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

m1, m2, m3 = st.columns(3)
doc_type = detail.get("document_type")
m1.metric(
    "Document type",
    str(doc_type).replace("_", " ").title() if doc_type else "—",
)
m2.metric(
    "Status",
    str(detail.get("status") or "—").title(),
)
m3.metric(
    "Time-sensitive",
    "Yes" if detail.get("is_time_sensitive") else "No",
    help="Policy windows on this document may expire.",
)

# Validity window bar
st.markdown("**Validity window**")
if valid_from or valid_to:
    start = valid_from or (valid_to and date(valid_to.year - 1, valid_to.month, valid_to.day)) or today
    end = valid_to or today
    if end < start:
        end = start
    span_days = max((end - start).days, 1)
    if today <= start:
        pct = 0.0
    elif today >= end:
        pct = 1.0
    else:
        pct = (today - start).days / span_days
    st.progress(min(max(pct, 0.0), 1.0))
    st.caption(
        f"Valid from {format_display_date(detail.get('valid_from'))} · "
        f"Valid to {format_display_date(detail.get('valid_to'), empty='current')}"
    )
else:
    st.caption("No validity dates on this version.")

jid = detail.get("jurisdiction_id")
juris_disp = label_for(jid, short=True)
if juris_disp.isdigit() or juris_disp == "Unknown":
    raw_j = detail.get("jurisdiction_name")
    if raw_j and not str(raw_j).strip().isdigit():
        juris_disp = str(raw_j).title()
url = detail.get("canonical_url") or ""
url_safe = escape(url, quote=True) if url else ""

left, right = st.columns(2)
with left:
    with st.container(border=True):
        st.markdown("**Publisher and coverage**")
        st.write(
            f"**Organization:** {detail.get('source_organization') or detail.get('publisher') or '—'}"
        )
        st.write(f"**Publisher:** {detail.get('publisher') or '—'}")
        st.write(f"**Jurisdiction:** {juris_disp}")
        ingest = detail.get("ingestion_method")
        content_type = detail.get("endpoint_content_type")
        if ingest or content_type:
            st.write(
                f"**Ingestion:** {ingest or '—'} — {content_type or '—'}"
            )
        st.write(f"**Language:** {detail.get('language') or '—'}")
with right:
    with st.container(border=True):
        st.markdown("**Dates**")
        st.write(f"**Published:** {format_display_date(detail.get('published_at'))}")
        st.write(f"**Retrieved:** {format_display_date(detail.get('retrieved_at'))}")
        st.write(f"**Valid from:** {format_display_date(detail.get('valid_from'))}")
        st.write(
            f"**Valid to:** {format_display_date(detail.get('valid_to'), empty='Current')}"
        )
        if url:
            st.markdown(f"**External URL:** [{escape(url)}]({url_safe})")
        else:
            st.write("**External URL:** —")

with st.expander("Technical identifiers", expanded=False):
    st.caption("Internal fields for operators — not needed for partner review.")
    st.write(f"**Document ID:** `{detail.get('document_id')}`")
    st.write(f"**Doc code:** `{detail.get('doc_code') or '—'}`")
    st.write(f"**Source code:** `{detail.get('source_code') or '—'}`")
    st.write(f"**Endpoint ID:** `{detail.get('endpoint_id') or '—'}`")
    st.write(f"**Endpoint:** {detail.get('endpoint_name') or '—'}")
    st.write(f"**Version:** `{detail.get('current_version') or '—'}`")
    hash_val = str(detail.get("content_hash") or "")
    hash_short = f"{hash_val[:20]}…" if len(hash_val) > 20 else (hash_val or "—")
    st.write(f"**Content hash:** `{hash_short}`")
    blob = detail.get("blob_storage_path")
    if blob:
        st.write(f"**Storage path:** `{blob}`")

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
        "Document text",
        raw,
        height=360,
        disabled=True,
        label_visibility="collapsed",
    )
    st.caption(f"{len(raw):,} characters — scroll inside the box")
    st.download_button(
        "Download text",
        data=raw,
        file_name=f"document-{document_id}.txt",
        mime="text/plain",
        use_container_width=True,
    )
