"""Ask page — chat-like Q&A with dated corpus sources.

RAG retrieval is stubbed until Task 4; citations still come from the connected
corpus (Azure SQL when configured).
"""

from __future__ import annotations

import re
from datetime import date, datetime
from html import escape
from typing import Any, Optional

import streamlit as st

from db import list_jurisdictions, retrieve_or_stub
from theme import backend_caption, bootstrap, page_header, render_db_error

bootstrap("V2G Intelligence — Ask")
page_header(
    "Ask",
    "Grounded answers from the V2G corpus — every claim tied to dated sources.",
)

EXAMPLE_QUESTIONS = [
    "Which BC CleanBC Go Electric incentives apply to fleet charging eligibility?",
    "How does California Rule 29 / VGI policy treat fleets and interconnection?",
    "What does Ontario’s GIF evaluation expect for EV charging projects?",
]

_CITE_RE = re.compile(r"\[(\d+)\]")
_ALL = "All"


def _init_state() -> None:
    if "ask_messages" not in st.session_state:
        st.session_state.ask_messages: list[dict[str, Any]] = []
    if "ask_pending_q" not in st.session_state:
        st.session_state.ask_pending_q = None


def _parse_as_of(value: Optional[date]) -> Optional[str]:
    if value is None:
        return None
    return value.isoformat()


def _is_expired(valid_to: Optional[str], as_of: Optional[str]) -> bool:
    if not valid_to or not as_of:
        return False
    try:
        vt = datetime.fromisoformat(str(valid_to).replace("Z", "+00:00")).date()
        ao = date.fromisoformat(as_of)
        return vt < ao
    except ValueError:
        return False


def _corpus_label() -> str:
    cap = backend_caption()
    if "Azure" in cap:
        return "Azure corpus"
    return "connected corpus"


def _answer_html(text: str) -> str:
    parts: list[str] = []
    last = 0
    for m in _CITE_RE.finditer(text):
        parts.append(escape(text[last : m.start()]))
        n = m.group(1)
        parts.append(f'<span class="v2g-cite">[{escape(n)}]</span>')
        last = m.end()
    parts.append(escape(text[last:]))
    body = "".join(parts)
    return f'<div class="v2g-answer"><p>{body}</p></div>'


def _source_row_html(src: dict[str, Any], as_of: Optional[str]) -> str:
    n = int(src.get("cite_n") or 0)
    title = escape(str(src.get("title") or "Untitled"))
    publisher = escape(str(src.get("publisher") or "—"))
    juris_raw = src.get("jurisdiction_name") or src.get("jurisdiction_id") or "—"
    juris = escape(str(juris_raw).title() if isinstance(juris_raw, str) else juris_raw)
    published = escape(str(src.get("published_at") or "—"))
    retrieved = escape(str(src.get("retrieved_at") or "—"))
    valid_from = escape(str(src.get("valid_from") or "—"))
    valid_to_raw = src.get("valid_to")
    valid_to = escape(str(valid_to_raw) if valid_to_raw else "current")
    version = escape(str(src.get("version") or "—"))
    url = src.get("canonical_url") or ""
    url_safe = escape(url, quote=True)
    excerpt = str(src.get("excerpt") or "").strip()
    excerpt_html = (
        f'<div class="v2g-excerpt">{escape(excerpt)}</div>' if excerpt else ""
    )

    chips: list[str] = []
    for t in src.get("tags") or []:
        chips.append(f'<span class="v2g-tag">{escape(str(t))}</span>')
    for c in src.get("categories") or []:
        chips.append(f'<span class="v2g-tag">{escape(str(c))}</span>')
    chips_html = "".join(chips) if chips else '<span class="v2g-date">No tags</span>'

    expired = _is_expired(str(valid_to_raw) if valid_to_raw else None, as_of)
    row_cls = "v2g-source-row v2g-expired" if expired else "v2g-source-row"
    expired_note = (
        ' <span class="v2g-date">(expired vs as-of)</span>' if expired else ""
    )
    link_html = (
        f'<a href="{url_safe}" target="_blank" rel="noopener noreferrer">Open source</a>'
        if url
        else '<span class="v2g-date">No URL</span>'
    )
    doc_code = escape(str(src.get("doc_code") or src.get("document_id") or ""))

    return f"""
    <div class="{row_cls}" id="v2g-cite-{n}">
      <div><span class="v2g-cite">[{n}]</span><strong>{title}</strong>{expired_note}</div>
      <div class="v2g-source-meta">{publisher} — {juris}</div>
      <div>{chips_html}</div>
      {excerpt_html}
      <div class="v2g-date">Published {published} · Retrieved {retrieved}</div>
      <div class="v2g-date">Valid {valid_from} → {valid_to} · version {version}</div>
      <div class="v2g-source-meta">{link_html} — doc <code>{doc_code}</code></div>
    </div>
    """


def _render_sources(sources: list[dict[str, Any]], as_of: Optional[str]) -> None:
    n = len(sources)
    with st.expander(f"Sources ({n} reference{'s' if n != 1 else ''})", expanded=True):
        if not sources:
            st.info(f"No matching documents in the {_corpus_label()} for these filters.")
            return
        for src in sources:
            st.markdown(_source_row_html(src, as_of), unsafe_allow_html=True)
            document_id = src.get("document_id")
            doc_code = src.get("doc_code") or document_id
            if document_id is not None:
                if st.button(
                    f"Open in Documents — {doc_code}",
                    key=f"ask_open_{document_id}_{src.get('cite_n')}",
                    use_container_width=False,
                ):
                    st.session_state["selected_doc_id"] = int(document_id)
                    st.switch_page("pages/3_Document_detail.py")


def _run_ask(
    question: str, jurisdiction_id: Optional[int], as_of: Optional[str]
) -> None:
    st.session_state.ask_messages.append({"role": "user", "content": question})
    try:
        with st.status(f"Retrieving from {_corpus_label()}…", expanded=True) as status:
            status.write("Matching documents…")
            result = retrieve_or_stub(
                question,
                jurisdiction_id=jurisdiction_id,
                as_of=as_of,
                limit=5,
            )
            n = len(result.get("sources") or [])
            status.update(
                label=f"Retrieved {n} corpus hit{'s' if n != 1 else ''}",
                state="complete",
            )
    except Exception as exc:  # noqa: BLE001
        render_db_error(exc)
        return

    st.session_state.ask_messages.append(
        {
            "role": "assistant",
            "content": result["answer"],
            "sources": result.get("sources") or [],
            "mode": result.get("mode", "stub"),
            "as_of": as_of,
        }
    )


_init_state()

st.markdown(
    f'<div class="v2g-banner">'
    f"<strong>RAG not connected yet.</strong> "
    f"Answers are stubbed until retrieval is wired; citations still come from the "
    f"{escape(_corpus_label())} ({escape(backend_caption())})."
    f"</div>",
    unsafe_allow_html=True,
)

try:
    jurisdictions = list_jurisdictions()
except Exception as exc:  # noqa: BLE001
    render_db_error(exc)

st.sidebar.markdown("**Ask filters**")
st.sidebar.caption("Scope the corpus before you ask.")
juris_options = [_ALL] + [
    f"{str(j['name']).title()} ({str(j['jurisdiction_code']).upper()})"
    for j in jurisdictions
]
juris_sel = st.sidebar.selectbox("Jurisdiction", juris_options, key="ask_juris")
as_of_val = st.sidebar.date_input(
    "As-of date",
    value=date.today(),
    key="ask_as_of",
    help="Keep documents whose validity window covers this date.",
)
use_as_of = st.sidebar.checkbox("Apply as-of filter", value=False, key="ask_use_as_of")

jurisdiction_id: Optional[int] = None
if juris_sel != _ALL:
    code = juris_sel.rsplit("(", 1)[-1].rstrip(")")
    jurisdiction_id = next(
        (
            int(j["jurisdiction_id"])
            for j in jurisdictions
            if str(j["jurisdiction_code"]).upper() == code.upper()
        ),
        None,
    )
as_of_str = _parse_as_of(as_of_val) if use_as_of else None

# Recent questions + New chat (DocsBot-style, kept)
recent = [
    m["content"]
    for m in st.session_state.ask_messages
    if m.get("role") == "user"
]
if recent:
    st.sidebar.markdown("**Recent questions**")
    for i, q in enumerate(reversed(recent[-6:])):
        short = q if len(q) <= 64 else q[:61] + "…"
        if st.sidebar.button(short, key=f"ask_recent_{i}", use_container_width=True):
            st.session_state.ask_pending_q = q
            st.rerun()

if st.sidebar.button("New chat", use_container_width=True):
    st.session_state.ask_messages = []
    st.session_state.ask_pending_q = None
    st.rerun()

if not st.session_state.ask_messages:
    st.markdown(
        '<div class="v2g-ask-examples">'
        '<div class="v2g-ask-examples-label">Try an example, or type your own question below.</div>'
        "</div>",
        unsafe_allow_html=True,
    )
    for i, q in enumerate(EXAMPLE_QUESTIONS):
        if st.button(q, key=f"ask_ex_{i}", use_container_width=True):
            st.session_state.ask_pending_q = q
            st.rerun()
    st.markdown('<hr class="v2g-hairline" />', unsafe_allow_html=True)

pending = st.session_state.ask_pending_q
if pending:
    st.session_state.ask_pending_q = None
    _run_ask(pending, jurisdiction_id, as_of_str)
    st.rerun()

for msg in st.session_state.ask_messages:
    with st.chat_message(msg["role"]):
        if msg["role"] == "user":
            st.markdown(msg["content"])
        else:
            st.markdown("**Answer**")
            st.markdown(_answer_html(str(msg["content"])), unsafe_allow_html=True)
            if msg.get("mode") == "stub":
                st.caption(
                    f"Stub response — RAG will replace this; sources are from the {_corpus_label()}."
                )
            _render_sources(msg.get("sources") or [], msg.get("as_of"))

prompt = st.chat_input("Ask about V2G policy, funding, or standards…")
if prompt:
    _run_ask(prompt.strip(), jurisdiction_id, as_of_str)
    st.rerun()
