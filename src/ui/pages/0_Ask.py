"""Ask page — question → stub answer → dated Schema sources.

Design: branded empty invite → session chat history → Answer with inline [n]
→ collapsible Sources per turn → sidebar Recent questions / New chat.
RAG retrieval is stubbed (Task 4). Citation rows come from mock SQLite.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from html import escape
from typing import Any, Optional

import streamlit as st

from db import list_jurisdictions, retrieve_or_stub
from theme import bootstrap, page_header, render_db_error

bootstrap("V2G Intelligence · Ask")

# Spec examples: BC incentive eligibility, CA Rule 29, ON GIF evaluation
EXAMPLE_QUESTIONS = [
    "Which BC CleanBC Go Electric incentives apply to fleet charging eligibility?",
    "How does California Rule 29 / VGI policy treat fleets and interconnection?",
    "What does Ontario’s GIF evaluation expect for EV charging projects?",
]

_CITE_RE = re.compile(r"\[(\d+)\]")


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


def _fmt_short(value: Any) -> str:
    if value is None or value == "":
        return "—"
    s = str(value)
    # Prefer YYYY-MM-DD for chips when ISO-ish
    if "T" in s:
        return s.split("T", 1)[0]
    return s


def _answer_html(text: str) -> str:
    """Escape answer prose and wrap inline [n] markers in .v2g-cite spans."""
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


def _date_chip(label: str, value: Any, *, warn: bool = False) -> str:
    cls = "v2g-date-chip v2g-date-warn" if warn else "v2g-date-chip"
    return (
        f'<span class="{cls}">{escape(label)} {_fmt_short(value)}</span>'
    )


def _source_row_html(src: dict[str, Any], as_of: Optional[str]) -> str:
    n = int(src.get("cite_n") or 0)
    title = escape(str(src.get("title") or "Untitled"))
    publisher = escape(str(src.get("publisher") or "—"))
    juris = escape(str(src.get("jurisdiction_name") or src.get("jurisdiction_id") or "—"))
    valid_to_raw = src.get("valid_to")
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
    doc_type = src.get("document_type") or src.get("doc_type")
    if doc_type:
        chips.append(f'<span class="v2g-tag">{escape(str(doc_type))}</span>')
    for c in src.get("categories") or []:
        chips.append(f'<span class="v2g-tag">{escape(str(c))}</span>')
    chips_html = "".join(chips)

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

    date_chips = "".join(
        [
            _date_chip("Published", src.get("published_at")),
            _date_chip("Retrieved", src.get("retrieved_at")),
            _date_chip("Valid from", src.get("valid_from")),
            _date_chip(
                "Valid to",
                valid_to_raw if valid_to_raw else "current",
                warn=expired,
            ),
        ]
    )

    return f"""
    <div class="{row_cls}" id="v2g-cite-{n}">
      <div><span class="v2g-cite">[{n}]</span><strong>{title}</strong>{expired_note}</div>
      <div class="v2g-source-meta">{publisher} · {juris}</div>
      <div>{chips_html}</div>
      <div style="margin:0.35rem 0 0.15rem 0;">{date_chips}</div>
      {excerpt_html}
      <div class="v2g-source-meta">{link_html} · doc <code>{escape(str(src.get("doc_code") or src.get("document_id") or ""))}</code> · v{version}</div>
    </div>
    """


def _recent_questions(limit: int = 8) -> list[str]:
    """Unique user questions from this session, newest first."""
    seen: set[str] = set()
    out: list[str] = []
    for msg in reversed(st.session_state.ask_messages):
        if msg.get("role") != "user":
            continue
        q = str(msg.get("content") or "").strip()
        if not q or q in seen:
            continue
        seen.add(q)
        out.append(q)
        if len(out) >= limit:
            break
    return out


def _render_sources(
    sources: list[dict[str, Any]],
    as_of: Optional[str],
    *,
    msg_idx: int,
) -> None:
    """Collapsible Sources expander under each assistant turn (DocsBot pattern)."""
    n = len(sources)
    label = f"Sources ({n})"
    with st.expander(label, expanded=False):
        if not sources:
            st.info("No matching documents in the corpus for these filters.")
            return
        for src in sources:
            st.markdown(_source_row_html(src, as_of), unsafe_allow_html=True)
            document_id = src.get("document_id")
            doc_code = src.get("doc_code") or document_id
            if document_id is not None:
                if st.button(
                    f"Open in Documents · {doc_code}",
                    key=f"ask_open_{msg_idx}_{document_id}_{src.get('cite_n')}",
                    use_container_width=False,
                ):
                    st.session_state["selected_doc_id"] = int(document_id)
                    st.switch_page("pages/3_Document_detail.py")


def _run_ask(
    question: str, jurisdiction_id: Optional[int], as_of: Optional[str]
) -> None:
    st.session_state.ask_messages.append({"role": "user", "content": question})
    try:
        with st.status("Retrieving from corpus…", expanded=True) as status:
            status.write("Matching Schema documents…")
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

# --- Sidebar: filters, New chat, Recent questions (no KPI strip) ---
try:
    jurisdictions = list_jurisdictions()
except Exception as exc:  # noqa: BLE001
    render_db_error(exc)

st.sidebar.markdown("**Ask Filters**")
st.sidebar.caption("Scope the corpus before you ask.")
juris_options = ["All"] + [
    f"{j['name']} ({str(j['jurisdiction_code']).upper()})" for j in jurisdictions
]
juris_sel = st.sidebar.selectbox("Jurisdiction", juris_options, key="ask_juris")
as_of_val = st.sidebar.date_input(
    "As-Of Date",
    value=date.today(),
    key="ask_as_of",
    help="Keep documents whose validity window covers this date.",
)
use_as_of = st.sidebar.checkbox("Apply As-Of Filter", value=False, key="ask_use_as_of")

jurisdiction_id: Optional[int] = None
if juris_sel != "All":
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

if st.sidebar.button("New Chat", use_container_width=True):
    st.session_state.ask_messages = []
    st.session_state.ask_pending_q = None
    st.rerun()

recent = _recent_questions()
if recent:
    st.sidebar.markdown("**Recent Questions**")
    st.sidebar.caption("Click to ask again with current filters.")
    for i, q in enumerate(recent):
        label = q if len(q) <= 72 else q[:69] + "…"
        if st.sidebar.button(label, key=f"ask_recent_{i}", use_container_width=True):
            st.session_state.ask_pending_q = q
            st.rerun()

# --- Empty state: hero brand + examples (no KPI / card soup) ---
if not st.session_state.ask_messages:
    st.markdown(
        '<div class="v2g-brand">ASK THE CORPUS</div>'
        '<div class="v2g-hero-brand">V2G <span>Intelligence</span></div>'
        '<p class="v2g-hero-sub">Grounded answers from the policy and funding '
        "corpus — every claim tied to dated sources.</p>",
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="v2g-ask-examples">'
        '<div class="v2g-ask-examples-label">Try an example, or type your own below.</div>'
        "</div>",
        unsafe_allow_html=True,
    )
    for i, q in enumerate(EXAMPLE_QUESTIONS):
        if st.button(q, key=f"ask_ex_{i}", use_container_width=True):
            st.session_state.ask_pending_q = q
            st.rerun()
    st.markdown('<hr class="v2g-hairline" />', unsafe_allow_html=True)
else:
    page_header(
        "Ask",
        "Grounded answers from the V2G corpus — every claim tied to dated sources.",
    )

# Process pending example before rendering history
pending = st.session_state.ask_pending_q
if pending:
    st.session_state.ask_pending_q = None
    _run_ask(pending, jurisdiction_id, as_of_str)
    st.rerun()

# --- Chat history: Answer then collapsible Sources per turn ---
for msg_idx, msg in enumerate(st.session_state.ask_messages):
    with st.chat_message(msg["role"]):
        if msg["role"] == "user":
            st.markdown(msg["content"])
        else:
            st.markdown("**Answer**")
            st.markdown(_answer_html(str(msg["content"])), unsafe_allow_html=True)
            if msg.get("mode") == "stub":
                st.caption("Stub response — Task 4 will replace this with RAG.")
            _render_sources(
                msg.get("sources") or [],
                msg.get("as_of"),
                msg_idx=msg_idx,
            )

# --- Chat input (native st.chat_input; Enter submits) ---
prompt = st.chat_input("Ask about V2G policy, funding, or standards…")
if prompt:
    _run_ask(prompt.strip(), jurisdiction_id, as_of_str)
    st.rerun()
