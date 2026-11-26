"""Conversational helpers for Ask: history trim, rewrite, follow-up suggestions.

Pure helpers are unit-testable without Azure/OpenAI. LLM-backed rewrite/summarize
live here but fall back safely when the client is unavailable.
"""

from __future__ import annotations

import os
import re
from typing import Any, Callable, Optional

# Default last-N messages (user+assistant) passed into the answer prompt.
HISTORY_TURN_LIMIT = int(os.environ.get("V2G_ASK_HISTORY_TURNS", "10") or "10")
HISTORY_TURN_LIMIT = max(2, min(HISTORY_TURN_LIMIT, 40))

FOLLOWUP_MARKERS = (
    re.compile(r"(?im)^\s*(?:suggested\s+)?follow[- ]?ups?\s*:?\s*$"),
    re.compile(r"(?im)^\s*you\s+might\s+(?:also\s+)?ask\s*:?\s*$"),
    re.compile(r"(?im)^\s*next\s+questions?\s*:?\s*$"),
)
FOLLOWUP_BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+(.*\S)\s*$")
PRONOUNISH = re.compile(
    r"\b(it|that|those|this|these|them|there|their|the program|the incentive|"
    r"the grant|due date|deadline|eligib|blocker|condition)\b|"
    r"^\s*(what|when|where|who|which|how|is|are|can|does|do|will|why)\b",
    re.I,
)


def clean_turns(history: Optional[list[dict[str, Any]]]) -> list[dict[str, str]]:
    """Keep ordered user/assistant turns with non-empty content."""
    out: list[dict[str, str]] = []
    for turn in history or []:
        role = str(turn.get("role") or "").strip()
        content = str(turn.get("content") or "").strip()
        if role not in {"user", "assistant"} or not content:
            continue
        out.append({"role": role, "content": content})
    return out


def trim_history(
    history: Optional[list[dict[str, Any]]],
    max_turns: int = HISTORY_TURN_LIMIT,
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Split history into (older, recent) with recent capped at max_turns.

    Recent window starts on a user turn when possible. Returns
    (overflow_older, recent_for_prompt).
    """
    cleaned = clean_turns(history)
    limit = max(2, int(max_turns))
    if len(cleaned) <= limit:
        return [], cleaned
    older = cleaned[:-limit]
    recent = list(cleaned[-limit:])
    # Prefer a user-start window: move boundary left into older if needed.
    while recent and recent[0]["role"] != "user" and older:
        recent.insert(0, older.pop())
    while len(recent) > limit:
        older.append(recent.pop(0))
    while recent and recent[0]["role"] != "user":
        recent.pop(0)
    return older, recent


def extractive_summary(older: list[dict[str, str]], max_chars: int = 600) -> str:
    """Cheap offline summary of overflow turns (no LLM)."""
    if not older:
        return ""
    bits: list[str] = []
    for turn in older:
        label = "User" if turn["role"] == "user" else "Assistant"
        snippet = " ".join(turn["content"].split())
        if turn["role"] == "assistant" and len(snippet) > 180:
            snippet = snippet[:177].rstrip() + "…"
        bits.append(f"{label}: {snippet}")
    text = " | ".join(bits)
    if len(text) > max_chars:
        text = text[: max_chars - 1].rstrip() + "…"
    return text


def prepare_prompt_history(
    history: Optional[list[dict[str, Any]]],
    max_turns: int = HISTORY_TURN_LIMIT,
    *,
    summarize_fn: Optional[Callable[[list[dict[str, str]]], str]] = None,
) -> tuple[list[dict[str, str]], Optional[str]]:
    """Build recent messages for the model plus optional summary of older turns."""
    older, recent = trim_history(history, max_turns=max_turns)
    summary = None
    if older:
        fn = summarize_fn or extractive_summary
        summary = (fn(older) or "").strip() or None
    # Soft-truncate long assistant turns in the prompt window.
    clipped: list[dict[str, str]] = []
    for turn in recent:
        content = turn["content"]
        if turn["role"] == "assistant" and len(content) > 1200:
            content = content[:1197].rstrip() + "…"
        clipped.append({"role": turn["role"], "content": content})
    return clipped, summary


def looks_like_followup(question: str, history: Optional[list[dict[str, Any]]]) -> bool:
    q = (question or "").strip()
    if not q or not clean_turns(history):
        return False
    if len(q.split()) <= 18:
        return True
    return bool(PRONOUNISH.search(q))


def heuristic_rewrite(question: str, history: Optional[list[dict[str, Any]]]) -> str:
    """Deterministic standalone rewrite when LLM is unavailable (tests / offline)."""
    q = (question or "").strip()
    hist = clean_turns(history)
    if not hist or not looks_like_followup(q, hist):
        return q
    # Prefer last user question as topic anchor; fold last assistant keywords lightly.
    last_user = next((t["content"] for t in reversed(hist) if t["role"] == "user"), "")
    last_asst = next((t["content"] for t in reversed(hist) if t["role"] == "assistant"), "")
    topic = last_user
    # Pull a bolded program name from the last answer if present.
    m = re.search(r"\*\*([^*]+)\*\*", last_asst or "")
    if m:
        topic = f"{m.group(1).strip()} ({last_user})" if last_user else m.group(1).strip()
    if not topic:
        return q
    # Common follow-up shapes
    ql = q.lower()
    if "due" in ql or "deadline" in ql:
        return f"What is the due date or deadline for {topic}?"
    if "eligib" in ql:
        return f"What are the eligibility requirements for {topic}?"
    if "blocker" in ql or "policy" in ql:
        return f"What policy blockers apply to {topic}?"
    if "population" in ql and "there" in ql:
        return f"What is the population of {topic}?"
    return f"{q.rstrip('?')} (regarding: {topic})?"


def rewrite_standalone(
    question: str,
    history: Optional[list[dict[str, Any]]],
    *,
    client: Any = None,
    model: str = "gpt-4o-mini",
) -> str:
    """Rewrite a contextual follow-up into a standalone retrieval question.

    Uses the OpenAI client when provided; otherwise heuristic_rewrite.
    On any failure, returns the original question (fail soft).
    """
    q = (question or "").strip()
    hist = clean_turns(history)
    if not hist or not looks_like_followup(q, hist):
        return q
    if client is None:
        return heuristic_rewrite(q, hist)
    try:
        lines = []
        for turn in hist[-6:]:
            label = "User" if turn["role"] == "user" else "Assistant"
            snippet = turn["content"]
            if turn["role"] == "assistant" and len(snippet) > 500:
                snippet = snippet[:497].rstrip() + "…"
            lines.append(f"{label}: {snippet}")
        prompt = (
            "Rewrite the follow-up into one standalone search question that "
            "includes the entities referred to by pronouns (it, that, there, etc.). "
            "Return only the rewritten question, no quotes or preamble.\n\n"
            "Conversation:\n"
            + "\n".join(lines)
            + f"\n\nFollow-up: {q}\nStandalone question:"
        )
        response = client.chat.completions.create(
            model=model,
            temperature=0,
            messages=[
                {
                    "role": "system",
                    "content": "You rewrite contextual follow-up questions into standalone questions.",
                },
                {"role": "user", "content": prompt},
            ],
        )
        text = (response.choices[0].message.content or "").strip()
        text = text.strip().strip('"').strip("'")
        return text or q
    except Exception:  # noqa: BLE001
        return heuristic_rewrite(q, hist)


def llm_summarize(
    older: list[dict[str, str]],
    *,
    client: Any = None,
    model: str = "gpt-4o-mini",
) -> str:
    """Optional LLM summary of overflow history; falls back to extractive_summary."""
    if not older:
        return ""
    if client is None:
        return extractive_summary(older)
    try:
        blob = "\n".join(
            f"{'User' if t['role'] == 'user' else 'Assistant'}: {t['content'][:400]}"
            for t in older
        )
        response = client.chat.completions.create(
            model=model,
            temperature=0,
            messages=[
                {
                    "role": "system",
                    "content": "Summarize the prior chat in 2-4 short sentences. Keep entities and programs named.",
                },
                {"role": "user", "content": blob},
            ],
        )
        text = (response.choices[0].message.content or "").strip()
        return text or extractive_summary(older)
    except Exception:  # noqa: BLE001
        return extractive_summary(older)


def split_followups(answer_text: str) -> tuple[str, list[str]]:
    """Strip a trailing Suggested follow-ups section; return (body, suggestions)."""
    text = answer_text or ""
    lines = text.splitlines()
    cut_at: Optional[int] = None
    for i, line in enumerate(lines):
        if any(p.match(line) for p in FOLLOWUP_MARKERS):
            cut_at = i
            break
    if cut_at is None:
        return text.strip(), []
    body = "\n".join(lines[:cut_at]).rstrip()
    suggestions: list[str] = []
    for line in lines[cut_at + 1 :]:
        m = FOLLOWUP_BULLET.match(line)
        if m:
            item = m.group(1).strip().strip('"').strip("'")
            if item and len(suggestions) < 3:
                suggestions.append(item)
        elif line.strip() and not suggestions:
            # Allow a bare first line without bullet
            continue
    return body, suggestions


def clear_conversation_state() -> dict[str, Any]:
    """Return a fresh conversation payload (new id + empty messages) for tests/UI."""
    import uuid

    return {
        "chat_id": str(uuid.uuid4()),
        "ask_messages": [],
        "ask_pending_q": None,
    }
