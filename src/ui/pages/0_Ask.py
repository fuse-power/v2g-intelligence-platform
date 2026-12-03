from __future__ import annotations

import json
import os
import re
import sys
import uuid
from datetime import date, datetime, timezone
from html import escape
from pathlib import Path
from typing import Any, Generator, Optional

import streamlit as st

_ROOT = Path(__file__).resolve().parents[3]
_SRC = _ROOT / "src"
_UI = _ROOT / "src" / "ui"
for _p in (str(_UI), str(_SRC), str(_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from ask_format import (  # noqa: E402
    dedupe_answer_text,
    enrich_list_links,
    looks_like_list_intent,
    renumber_citations_by_appearance,
    source_url,
)
from ask_logging import log_ask_interaction  # noqa: E402
from classification_labels import (  # noqa: E402
    active_multi as _isaac_active_multi,
    category_options as _isaac_category_options,
    codes_from_display as _isaac_codes_from_display,
    display_labels as _isaac_display_labels,
    display_map as _isaac_display_map,
    tag_options as _isaac_tag_options,
)
from jurisdiction_labels import label_for  # noqa: E402
from rag.conversation import HISTORY_TURN_LIMIT, clear_conversation_state  # noqa: E402
from rag.retrieval import ANSWER_MODEL, ask as rag_ask  # noqa: E402
from theme import (  # noqa: E402
    ask_page_header,
    bootstrap,
    inject_ask_css,
    render_db_error,
)
from ui_cache import cached_list_documents, cached_list_jurisdictions  # noqa: E402

CHAT_DIR = _ROOT / "src" / "ui" / "data" / "chats"
CHAT_DIR.mkdir(parents=True, exist_ok=True)
# Configurable last-N turns into the model (default 10; env V2G_ASK_HISTORY_TURNS).
HISTORY_TURNS = HISTORY_TURN_LIMIT


def _ask_debug_enabled() -> bool:
    """Admin/debug only — show classifier match line when env/query/session says so."""
    env = (os.getenv("V2G_ASK_DEBUG") or os.getenv("V2G_ASK_ADMIN") or "").strip().lower()
    if env in {"1", "true", "yes", "on"}:
        return True
    if st.session_state.get("ask_debug") or st.session_state.get("ask_admin"):
        return True
    try:
        qp = st.query_params
        raw = qp.get("debug") if hasattr(qp, "get") else None
        if isinstance(raw, (list, tuple)):
            raw = raw[0] if raw else None
        if str(raw or "").strip().lower() in {"1", "true", "yes", "on"}:
            return True
        admin = qp.get("admin") if hasattr(qp, "get") else None
        if isinstance(admin, (list, tuple)):
            admin = admin[0] if admin else None
        if str(admin or "").strip().lower() in {"1", "true", "yes", "on"}:
            return True
    except Exception:  # noqa: BLE001
        pass
    return False


# Session keys before bootstrap so watermark can differ empty vs chatting.
if "ask_messages" not in st.session_state:
    st.session_state.ask_messages = []
_ask_chatting = bool(st.session_state.ask_messages)
bootstrap(
    "V2G Intelligence — Ask",
    watermark_position="bottom right" if _ask_chatting else "center",
    watermark_opacity=0.22,
    watermark_badge=True,
)
inject_ask_css()
ask_page_header(
    "Ask questions about V2G policy, standards, and funding. Your conversation stays in this session.",
)


def _chat_path(chat_id: str) -> Path:
    return CHAT_DIR / f"{chat_id}.json"


def _list_saved_chats() -> list[dict[str, Any]]:
    chats: list[dict[str, Any]] = []
    for path in sorted(CHAT_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            chats.append(
                {
                    "id": data.get("id") or path.stem,
                    "title": data.get("title") or "Untitled chat",
                    "updated_at": data.get("updated_at") or "",
                }
            )
        except Exception:
            continue
    return chats


def _save_chat() -> None:
    chat_id = st.session_state.chat_id
    messages = st.session_state.ask_messages
    title = "New chat"
    for m in messages:
        if m.get("role") == "user" and str(m.get("content") or "").strip():
            title = str(m["content"]).strip()
            break
    if len(title) > 56:
        title = title[:53] + "…"
    payload = {
        "id": chat_id,
        "title": title,
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds") + "Z",
        "messages": messages,
    }
    _chat_path(chat_id).write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _load_chat(chat_id: str) -> None:
    path = _chat_path(chat_id)
    if not path.is_file():
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    cid = data.get("id") or chat_id
    st.session_state.chat_id = cid
    st.session_state.conversation_id = cid
    st.session_state.ask_messages = data.get("messages") or []
    st.session_state.ask_pending_q = None
    st.session_state.pop("ask_side_source", None)
    st.session_state.pop("ask_side_msg_idx", None)
    st.session_state.pop("_ask_follow_fired", None)


def _delete_chat(chat_id: str) -> None:
    """Remove one saved chat file. If it is the open chat, start a fresh session."""
    path = _chat_path(chat_id)
    try:
        if path.is_file():
            path.unlink()
    except OSError:
        pass
    if st.session_state.get("chat_id") == chat_id:
        _new_chat()
    st.session_state.pop("_ask_del_confirm", None)


def _new_chat() -> None:
    """Clear conversation memory and mint a new chat_id / conversation_id."""
    fresh = clear_conversation_state()
    st.session_state.chat_id = fresh["chat_id"]
    st.session_state.conversation_id = fresh["chat_id"]
    st.session_state.ask_messages = []
    st.session_state.ask_pending_q = None
    st.session_state.pop("ask_side_source", None)
    st.session_state.pop("ask_side_msg_idx", None)
    st.session_state.pop("_ask_follow_fired", None)


def _init_state() -> None:
    if "chat_id" not in st.session_state:
        st.session_state.chat_id = str(uuid.uuid4())
    st.session_state.conversation_id = st.session_state.chat_id
    if "ask_messages" not in st.session_state:
        st.session_state.ask_messages = []
    if "ask_pending_q" not in st.session_state:
        st.session_state.ask_pending_q = None
    if "ask_as_of" not in st.session_state:
        st.session_state.ask_as_of = None
    if "ask_use_as_of" not in st.session_state:
        st.session_state.ask_use_as_of = False
    if "ask_suggest_followups" not in st.session_state:
        st.session_state.ask_suggest_followups = True


def _fmt_date(value: Any) -> str:
    if value is None or value == "":
        return "—"
    text = str(value)
    return text[:10] if len(text) >= 10 else text


def _map_rag_sources(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    mapped: list[dict[str, Any]] = []
    for src in sources:
        mapped.append(
            {
                "cite_n": src.get("Number"),
                "title": src.get("Title") or "Untitled",
                "canonical_url": src.get("URL") or src.get("source_url") or src.get("document_url") or "",
                "published_at": src.get("PublishedDate"),
                "publisher": "",
                "jurisdiction_name": "",
                "excerpt": src.get("Excerpt") or src.get("excerpt") or "",
                "tags": [],
                "categories": [],
                "valid_from": src.get("ValidFrom") or src.get("valid_from"),
                "valid_to": src.get("ValidTo") or src.get("valid_to"),
                "version": None,
                "document_id": src.get("DocumentId") or src.get("document_id"),
                "doc_code": src.get("DocCode") or src.get("doc_code"),
            }
        )
    return mapped


def _isaac_selected_codes() -> tuple[Optional[list[str]], Optional[list[str]]]:
    """Canonical content category/tag codes from Ask scope session widgets."""
    cat_map = _isaac_display_map(_isaac_category_options())
    tag_map = _isaac_display_map(_isaac_tag_options())
    cats = _isaac_codes_from_display(
        _isaac_active_multi(st.session_state.get("ask_isaac_cats")),
        cat_map,
    )
    tags = _isaac_codes_from_display(
        _isaac_active_multi(st.session_state.get("ask_isaac_tags")),
        tag_map,
    )
    return cats, tags


def _soft_filter_sources_by_isaac(
    sources: list[dict[str, Any]],
    *,
    content_categories: Optional[list[str]],
    content_tags: Optional[list[str]],
) -> list[dict[str, Any]]:
    """Prefer citations whose documents carry matching ClassificationJson labels.

    Soft-fail: if filters are empty, labeling lookup fails, or filtering would
    drop every citation, return the original list unchanged.
    """
    if not content_categories and not content_tags:
        return sources
    if not sources:
        return sources
    try:
        labeled = cached_list_documents(
            content_categories=tuple(content_categories) if content_categories else None,
            content_tags=tuple(content_tags) if content_tags else None,
        )
    except Exception:  # noqa: BLE001
        return sources
    if not labeled:
        # Corpus has no matching labels for this selection — keep answer sources.
        return sources
    allowed = {int(r["document_id"]) for r in labeled if r.get("document_id") is not None}
    kept: list[dict[str, Any]] = []
    for src in sources:
        raw_id = src.get("document_id")
        try:
            doc_id = int(raw_id) if raw_id not in (None, "") else None
        except (TypeError, ValueError):
            doc_id = None
        if doc_id is None or doc_id in allowed:
            kept.append(src)
    return kept if kept else sources


def _prior_history() -> list[dict[str, str]]:
    """Prior chat as question/answer turns for rag.ask (excludes the just-appended user turn).

    rewrite_question expects [{"question","answer"}, ...]. Pair consecutive
    user/assistant messages so follow-ups can resolve pronouns against earlier context.
    """
    msgs = st.session_state.get("ask_messages") or []
    # Last message is the current user question — exclude it from history.
    prior = msgs[:-1] if msgs else []
    pairs: list[dict[str, str]] = []
    pending_q: Optional[str] = None
    for m in prior:
        role = m.get("role")
        content = str(m.get("content") or "").strip()
        if not content:
            continue
        if role == "user":
            pending_q = content
        elif role == "assistant" and pending_q is not None:
            pairs.append({"question": pending_q, "answer": content})
            pending_q = None
    if len(pairs) > HISTORY_TURNS:
        pairs = pairs[-HISTORY_TURNS:]
    return pairs


def _qa_turn_number() -> int:
    """1-based count of user questions in the current chat (after append)."""
    return sum(1 for m in (st.session_state.get("ask_messages") or []) if m.get("role") == "user")


def _answer_markdown(text: str) -> str:
    """Render answer as Markdown with styled [n] citation chips."""
    # Protect citation markers, then reinject as HTML spans Streamlit will keep.
    def _cite(m: re.Match[str]) -> str:
        return f'<span class="v2g-cite">[{m.group(1)}]</span>'

    return re.sub(r"\[(\d+)\]", _cite, text or "")


def _chunk_stream(text: str, size: int = 18) -> Generator[str, None, None]:
    """Typing-effect generator over already post-processed answer text."""
    words = (text or "").split(" ")
    buf: list[str] = []
    for w in words:
        buf.append(w)
        if sum(len(x) for x in buf) + len(buf) >= size:
            yield " ".join(buf) + " "
            buf = []
    if buf:
        yield " ".join(buf)


def _open_side_panel(src: dict[str, Any], *, msg_idx: int) -> None:
    st.session_state["ask_side_source"] = src
    st.session_state["ask_side_msg_idx"] = msg_idx


def _close_side_panel() -> None:
    st.session_state.pop("ask_side_source", None)
    st.session_state.pop("ask_side_msg_idx", None)


def _render_side_panel(src: dict[str, Any]) -> None:
    """Right-hand source drawer — chat stays visible; Document detail is optional only."""
    n = src.get("cite_n") or "?"
    title = str(src.get("title") or "Untitled")
    excerpt = str(src.get("excerpt") or "").strip()
    url = source_url(src)
    pub = _fmt_date(src.get("published_at"))

    head_cols = st.columns([5, 1])
    with head_cols[0]:
        st.markdown(
            f'<div class="v2g-ask-side-panel" style="border:none;padding:0;min-height:0">'
            f"<h3>Source [{escape(str(n))}]</h3>"
            f'<div class="v2g-ask-side-title">{escape(title)}</div>'
            f'<div class="v2g-date">Published {escape(pub)}</div>'
            f"</div>",
            unsafe_allow_html=True,
        )
    with head_cols[1]:
        if st.button("✕", key="ask_side_close", help="Close source panel", use_container_width=True):
            _close_side_panel()
            st.rerun()

    if src.get("valid_to"):
        st.caption(f"Valid to {_fmt_date(src.get('valid_to'))}")

    if excerpt:
        st.markdown(
            f'<div class="v2g-ask-side-snippet">{escape(excerpt)}</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div class="v2g-ask-side-snippet">No excerpt available for this citation.</div>',
            unsafe_allow_html=True,
        )

    if url:
        st.link_button("Open source", url, use_container_width=True, type="primary")
    else:
        st.caption("No source URL on this citation.")

    doc_id = src.get("document_id")
    if doc_id is not None:
        if st.button(
            "Open in Documents",
            key="ask_side_open_doc",
            use_container_width=True,
            type="secondary",
        ):
            st.session_state["selected_doc_id"] = int(doc_id)
            st.switch_page("pages/_Document_detail.py")


def _render_sources(sources: list[dict[str, Any]], *, msg_idx: int) -> None:
    n = len(sources)
    active = st.session_state.get("ask_side_source") or {}
    active_n = active.get("cite_n")
    active_msg = st.session_state.get("ask_side_msg_idx")
    # Default collapsed — answer stays primary; open when reviewing citations.
    with st.expander(f"Sources ({n})", expanded=False):
        if not sources:
            st.caption("No cited sources for this reply.")
            return
        for src in sources:
            cn = src.get("cite_n") or "?"
            title = str(src.get("title") or "Untitled")
            is_active = (
                active_msg == msg_idx
                and active_n is not None
                and str(active_n) == str(cn)
            )
            cols = st.columns([4, 1])
            with cols[0]:
                # Title + date only — open the source from the side panel CTA.
                row_cls = "v2g-source-row v2g-source-active" if is_active else "v2g-source-row"
                st.markdown(
                    f'<div class="{row_cls}">'
                    f'<span class="v2g-cite">[{escape(str(cn))}]</span> '
                    f"<strong>{escape(title)}</strong>"
                    f'<div class="v2g-date">{escape(_fmt_date(src.get("published_at")))}</div>'
                    f"</div>",
                    unsafe_allow_html=True,
                )
            with cols[1]:
                # View opens the in-page source drawer; outbound link is "Open source" there.
                view_label = "Viewing" if is_active else "View"
                if st.button(
                    view_label,
                    key=f"cite_btn_{msg_idx}_{cn}",
                    use_container_width=True,
                    type="primary" if is_active else "secondary",
                ):
                    _open_side_panel(src, msg_idx=msg_idx)
                    st.rerun()


def _postprocess_answer(
    question: str,
    answer_text: str,
    rag_sources: list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]]]:
    text = dedupe_answer_text(answer_text or "")
    text, remapped = renumber_citations_by_appearance(text, rag_sources, number_key="Number")
    mapped = _map_rag_sources(remapped)
    if looks_like_list_intent(question):
        text = enrich_list_links(text, mapped)
    return text, mapped


def _run_ask(question: str) -> None:
    # Append user first so history exclude-last works; roll back on any model/RAG failure
    # so we never poison ask_messages with a corrupt assistant turn.
    st.session_state.ask_messages.append({"role": "user", "content": question})
    history = _prior_history()
    suggest = bool(st.session_state.get("ask_suggest_followups", True))
    try:
        with st.status("Thinking…", expanded=False) as status:
            if history:
                status.write(
                    f"Using {len(history)} prior turn(s); rewriting follow-up if needed…"
                )
            else:
                status.write("Searching corpus and drafting answer…")
            result = rag_ask(
                question,
                history=history,
                session_id=str(st.session_state.get("chat_id") or "") or None,
                suggest_followups=suggest,
                history_max=HISTORY_TURNS,
            )
            if len(result) == 3:
                answer_text, rag_sources, meta = result
            else:
                answer_text, rag_sources = result
                meta = {}
            # Older ask() returned rewritten as a bare string; coerce to meta dict.
            if not isinstance(meta, dict):
                meta = {"rewritten": meta, "followups": []}
            answer_text, mapped = _postprocess_answer(question, answer_text, rag_sources)
            isaac_cats, isaac_tags = _isaac_selected_codes()
            mapped = _soft_filter_sources_by_isaac(
                mapped,
                content_categories=isaac_cats,
                content_tags=isaac_tags,
            )
            status.update(label="Answer ready", state="complete")
    except Exception as exc:  # noqa: BLE001
        render_db_error(exc)
        # Drop the user turn we just appended — do not keep a failed half-exchange.
        if st.session_state.ask_messages and st.session_state.ask_messages[-1].get("role") == "user":
            st.session_state.ask_messages.pop()
        return

    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds") + "Z"
    followups = list(meta.get("followups") or []) if suggest else []
    document_types = [
        str(label).strip()
        for label in (meta.get("document_types") or [])
        if str(label).strip()
    ]
    st.session_state.ask_messages.append(
        {
            "role": "assistant",
            "content": answer_text,
            "sources": mapped,
            "followups": followups,
            "rewritten": meta.get("rewritten"),
            "document_types": document_types,
            "mode": "rag",
            "model": ANSWER_MODEL,
            "at": created_at,
            "stream_once": True,
        }
    )
    as_of = st.session_state.get("ask_as_of")
    if as_of:
        st.session_state["_ask_toast_as_of"] = True
    _save_chat()
    # Dual-write: ask() already wrote dbo.QuestionLog (Sandeep, with RewrittenQuestion).
    # AskInteraction keeps Frank's local SQLite/JSONL fallbacks for demos offline Azure.
    log_ask_interaction(
        session_id=str(st.session_state.get("chat_id") or ""),
        turn=_qa_turn_number(),
        question=question,
        answer=answer_text,
        citations=mapped,
        model=ANSWER_MODEL,
        created_at=created_at,
    )


def _render_transcript() -> None:
    if not st.session_state.ask_messages:
        st.markdown(
            '<div class="v2g-ask-examples">'
            '<div class="v2g-ask-examples-label">Start a conversation — try an example or type below.</div>'
            "</div>",
            unsafe_allow_html=True,
        )
        if hasattr(st, "pills"):
            pick = st.pills(
                "Examples",
                options=EXAMPLE_Qs,
                selection_mode="single",
                key="ask_example_pills",
                label_visibility="collapsed",
            )
            if pick and st.session_state.get("_ask_pill_fired") != pick:
                st.session_state._ask_pill_fired = pick
                st.session_state.ask_pending_q = pick
                st.rerun()
        else:
            for i, q in enumerate(EXAMPLE_Qs):
                if st.button(q, key=f"ask_ex_{i}", use_container_width=True):
                    st.session_state.ask_pending_q = q
                    st.rerun()
        return

    for idx, msg in enumerate(st.session_state.ask_messages):
        with st.chat_message(msg["role"]):
            if msg.get("role") == "assistant":
                content = str(msg.get("content") or "")
                # Typing effect for the newest turn only; post-process already applied
                # in _run_ask. After stream, rerun once so cite chips + References
                # + side-panel View appear on the polished bubble (no double render).
                if msg.get("stream_once") and idx == len(st.session_state.ask_messages) - 1:
                    st.write_stream(_chunk_stream(content))
                    msg["stream_once"] = False
                    _save_chat()
                    st.rerun()
                st.markdown(
                    f'<div class="v2g-answer">{_answer_markdown(content)}</div>',
                    unsafe_allow_html=True,
                )
                # Classifier match line is admin/debug only (hide from end users).
                if _ask_debug_enabled():
                    doc_types = [
                        str(label).strip()
                        for label in (msg.get("document_types") or [])
                        if str(label).strip()
                    ]
                    if doc_types:
                        label = (
                            "Matched document type"
                            if len(doc_types) == 1
                            else "Matched document types"
                        )
                        st.markdown(
                            f'<p class="v2g-answer-match">{escape(label)}: '
                            f'{escape("; ".join(doc_types))}</p>',
                            unsafe_allow_html=True,
                        )
                sources = msg.get("sources") or []
                # Quiet icon toolbar — thumbs + copy (no full-width Helpful row;
                # no duplicate [1][2][3] boxes — open cites from Sources).
                fb_key = f"ask_fb_{idx}"
                fb_val = st.session_state.get(fb_key)
                t_up, t_down, t_copy, _t_sp = st.columns([1, 1, 1, 18], gap="small")
                with t_up:
                    if st.button(
                        "▲" if fb_val != "up" else "▲✓",
                        key=f"ask_fb_up_{idx}",
                        help="Helpful",
                        type="primary" if fb_val == "up" else "secondary",
                    ):
                        st.session_state[fb_key] = "up"
                        st.rerun()
                with t_down:
                    if st.button(
                        "▼" if fb_val != "down" else "▼✓",
                        key=f"ask_fb_down_{idx}",
                        help="Not helpful",
                        type="primary" if fb_val == "down" else "secondary",
                    ):
                        st.session_state[fb_key] = "down"
                        st.rerun()
                with t_copy:
                    st.download_button(
                        "⎘",
                        data=content,
                        file_name=f"v2g-answer-{idx + 1}.txt",
                        mime="text/plain",
                        key=f"ask_copy_{idx}",
                        help="Download answer text",
                    )
                _render_sources(sources, msg_idx=idx)
                # Suggested follow-ups → ask_pending_q (same path as example chips)
                tips = [t for t in (msg.get("followups") or []) if str(t).strip()]
                if tips and idx == len(st.session_state.ask_messages) - 1:
                    st.caption("Suggested follow-ups")
                    tip_cols = st.columns(min(len(tips), 3))
                    for i, tip in enumerate(tips[:3]):
                        with tip_cols[i]:
                            if st.button(
                                tip,
                                key=f"ask_follow_{idx}_{i}",
                                use_container_width=True,
                            ):
                                st.session_state.ask_pending_q = tip
                                st.rerun()
            else:
                st.markdown(msg["content"])


_init_state()

EXAMPLE_Qs = [
    "What is vehicle-to-grid?",
    "What incentives support V2G in British Columbia?",
    "How does California regulate bidirectional charging?",
]

st.sidebar.markdown(
    '<div class="v2g-ask-history">'
    "<h3>Your Ask history</h3>"
    "</div>",
    unsafe_allow_html=True,
)
if st.sidebar.button("＋ New chat", use_container_width=True, key="ask_new_chat"):
    st.session_state.pop("_ask_del_confirm", None)
    _new_chat()
    st.rerun()
st.sidebar.caption(
    "New chat clears the thread and starts a fresh conversation id."
)

saved = _list_saved_chats()
if saved:
    st.sidebar.caption("Open a past question or start a new chat.")
    pending_del = st.session_state.get("_ask_del_confirm")
    for chat in saved[:12]:
        label = chat["title"]
        cid = str(chat["id"])
        active = cid == st.session_state.chat_id
        prefix = "● " if active else ""
        confirming = pending_del == cid
        c_open, c_del = st.sidebar.columns([5, 1], gap="small")
        with c_open:
            if st.button(
                f"{prefix}{label}",
                key=f"chat_{cid}",
                use_container_width=True,
                disabled=active,
            ):
                st.session_state.pop("_ask_del_confirm", None)
                _load_chat(cid)
                st.rerun()
        with c_del:
            del_label = "✓" if confirming else "✕"
            help_txt = (
                "Tap again to confirm remove"
                if confirming
                else "Remove this question"
            )
            del_key = f"ask_del_confirm_{cid}" if confirming else f"ask_del_{cid}"
            if st.button(
                del_label,
                key=del_key,
                use_container_width=True,
                help=help_txt,
            ):
                if confirming:
                    _delete_chat(cid)
                    st.rerun()
                else:
                    st.session_state["_ask_del_confirm"] = cid
                    st.rerun()
        if confirming:
            st.sidebar.caption("Tap ✕ again to remove — or open another chat to cancel.")
else:
    st.sidebar.caption("No saved chats yet — ask a question to create one.")

try:
    jurisdictions = cached_list_jurisdictions()
except Exception:
    jurisdictions = []
# Short names (same map as Dashboard) — Azure often returns bare numeric ids.
_juris_seen: set[str] = set()
juris_options = ["All"]
for j in jurisdictions:
    lab = label_for(j.get("jurisdiction_id", j.get("id")), short=True)
    if lab and lab not in _juris_seen and lab != "Unknown":
        _juris_seen.add(lab)
        juris_options.append(lab)
# Migrate stale session values that were raw ids ("1"…"4") or old "Canada" label
_prev_juris = st.session_state.get("ask_juris")
if _prev_juris and _prev_juris not in juris_options:
    if _prev_juris == "Canada" and "Canada (excluding BC)" in juris_options:
        st.session_state.ask_juris = "Canada (excluding BC)"
    else:
        _mapped = label_for(_prev_juris, short=True)
        st.session_state.ask_juris = (
            _mapped if _mapped in juris_options else "All"
        )
_isaac_cat_disp = _isaac_display_labels(_isaac_category_options())
_isaac_tag_disp = _isaac_display_labels(_isaac_tag_options())

with st.sidebar.expander("Ask scope", expanded=False):
    st.selectbox(
        "Jurisdiction",
        juris_options,
        key="ask_juris",
        help="Limits Ask scope when the retriever supports jurisdiction filters.",
    )
    if _isaac_cat_disp:
        if hasattr(st, "pills"):
            st.pills(
                "Content category",
                options=["All"] + _isaac_cat_disp,
                selection_mode="multi",
                default=["All"],
                key="ask_isaac_cats",
                help="Prefer citations labeled with these content categories when present.",
            )
        else:
            st.multiselect(
                "Content category",
                options=_isaac_cat_disp,
                default=[],
                key="ask_isaac_cats",
            )
    if _isaac_tag_disp:
        if hasattr(st, "pills"):
            st.pills(
                "Content tags",
                options=["All"] + _isaac_tag_disp,
                selection_mode="multi",
                default=["All"],
                key="ask_isaac_tags",
                help="Prefer citations labeled with these topic tags when present.",
            )
        else:
            st.multiselect(
                "Content tags",
                options=_isaac_tag_disp,
                default=[],
                key="ask_isaac_tags",
            )
    if _isaac_cat_disp or _isaac_tag_disp:
        st.caption(
            "Content category is separate from publisher site-type categories."
        )
    st.checkbox(
        "Suggest follow-ups",
        key="ask_suggest_followups",
        help="After each answer, show 1–3 clickable follow-up questions.",
    )
    st.caption(f"Model context: last {HISTORY_TURNS} turns (older summarized).")
    st.checkbox(
        "Limit by as-of date",
        key="ask_use_as_of",
        help="Evaluate the corpus as it stood on a chosen date.",
    )
    if st.session_state.ask_use_as_of:
        st.date_input(
            "As-of date",
            value=st.session_state.ask_as_of or date.today(),
            key="ask_as_of_widget",
            help="Excludes sources outside that validity window when the corpus supports it.",
        )
        _as_widget = st.session_state.get("ask_as_of_widget")
        st.session_state.ask_as_of = (
            _as_widget if isinstance(_as_widget, date) else date.today()
        )
    else:
        st.session_state.ask_as_of = None

if st.session_state.pop("_ask_toast_as_of", None):
    st.toast(
        "As-of date is set — sources outside that validity window are excluded when the corpus supports it.",
        icon="📅",
    )

# Removable active-filter chips
_ask_isaac_cats, _ask_isaac_tags = _isaac_selected_codes()
chip_cols = st.columns([6, 1])
with chip_cols[0]:
    chips: list[str] = []
    juris_val = st.session_state.get("ask_juris") or "All"
    if juris_val and juris_val != "All":
        chips.append(f"Jurisdiction: {juris_val}")
    if st.session_state.get("ask_as_of"):
        chips.append(f"As-of: {st.session_state.ask_as_of.isoformat()}")
    if _ask_isaac_cats:
        chips.append(
            "Content category: "
            + ", ".join(c.replace("_", " ").title() for c in _ask_isaac_cats)
        )
    if _ask_isaac_tags:
        chips.append(
            "Content tags: "
            + ", ".join(t.replace("_", " ").title() for t in _ask_isaac_tags)
        )
    if chips:
        st.caption("Active filters")
        c_row = st.columns(len(chips))
        for i, chip in enumerate(chips):
            with c_row[i]:
                st.markdown(
                    f'<span class="v2g-tag">{escape(chip)}</span>',
                    unsafe_allow_html=True,
                )
with chip_cols[1]:
    if (
        (st.session_state.get("ask_juris") not in (None, "All"))
        or st.session_state.get("ask_as_of")
        or _ask_isaac_cats
        or _ask_isaac_tags
    ):
        if st.button("Clear filters", use_container_width=True):
            st.session_state.ask_juris = "All"
            st.session_state.ask_as_of = None
            st.session_state.ask_use_as_of = False
            st.session_state.ask_isaac_cats = ["All"]
            st.session_state.ask_isaac_tags = ["All"]
            st.rerun()

# Chat + optional source side panel (split layout — chat stays visible)
_side = st.session_state.get("ask_side_source")
if _side:
    _chat_col, _src_col = st.columns([5, 3], gap="medium")
    with _chat_col:
        _render_transcript()
    with _src_col:
        # Bordered container = right drawer; View never leaves this page.
        with st.container(border=True):
            _render_side_panel(_side)
else:
    _render_transcript()

pending = st.session_state.ask_pending_q
if pending:
    st.session_state.ask_pending_q = None
    _run_ask(pending)
    st.rerun()

prompt = st.chat_input("Message V2G Intelligence…")
if prompt and prompt.strip():
    _run_ask(prompt.strip())
    st.rerun()
