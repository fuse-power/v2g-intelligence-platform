"""Conversational Ask helpers — multi-turn rewrite, trim, clear (no Azure/OpenAI)."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from rag.conversation import (  # noqa: E402
    clear_conversation_state,
    heuristic_rewrite,
    prepare_prompt_history,
    split_followups,
    trim_history,
)


def _hist(*pairs: tuple[str, str]) -> list[dict[str, str]]:
    return [{"role": r, "content": c} for r, c in pairs]


def test_multi_turn_followup_depends_on_prior_answer():
    history = _hist(
        ("user", "What funding programs support V2G in British Columbia?"),
        (
            "assistant",
            "**CleanBC Go Electric** — EV/V2G rebate for eligible fleets [1].",
        ),
    )
    rewritten = heuristic_rewrite("When is it due?", history)
    assert "due" in rewritten.lower() or "deadline" in rewritten.lower()
    assert "CleanBC" in rewritten or "British Columbia" in rewritten or "V2G" in rewritten
    # Eligibility follow-up should also anchor on the prior program/topic
    elig = heuristic_rewrite("Who is eligible?", history)
    assert "eligib" in elig.lower()
    assert "CleanBC" in elig or "British Columbia" in elig or "funding" in elig.lower()


def test_history_trim_limit_keeps_recent_user_start():
    # 8 messages (4 pairs); keep last 4
    history = []
    for i in range(4):
        history.append({"role": "user", "content": f"Q{i}"})
        history.append({"role": "assistant", "content": f"A{i}"})
    older, recent = trim_history(history, max_turns=4)
    assert len(recent) == 4
    assert recent[0]["role"] == "user"
    assert recent[0]["content"] == "Q2"
    assert older[0]["content"] == "Q0"
    # prepare_prompt_history surfaces a summary of overflow
    recent2, summary = prepare_prompt_history(history, max_turns=4)
    assert recent2[0]["content"] == "Q2"
    assert summary and "Q0" in summary


def test_clear_conversation_resets_history_and_id():
    state = {
        "chat_id": "old-id",
        "ask_messages": _hist(("user", "hi"), ("assistant", "hello")),
        "ask_pending_q": "leftover",
    }
    fresh = clear_conversation_state()
    assert fresh["ask_messages"] == []
    assert fresh["ask_pending_q"] is None
    assert fresh["chat_id"] != "old-id"
    assert len(fresh["chat_id"]) >= 8
    # Simulate UI new-chat apply
    state.update(fresh)
    assert state["ask_messages"] == []
    assert state["chat_id"] != "old-id"


def test_split_followups_strips_section():
    body, tips = split_followups(
        "CleanBC supports fleets [1].\n\n"
        "Suggested follow-ups:\n"
        "- When is the CleanBC deadline?\n"
        "- Who is eligible for CleanBC?\n"
        "- Are there policy blockers?\n"
    )
    assert "Suggested follow-ups" not in body
    assert "CleanBC supports" in body
    assert len(tips) == 3
    assert "deadline" in tips[0].lower()
