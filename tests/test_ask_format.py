"""Unit tests for Ask answer post-processing."""

from __future__ import annotations

import sys
from pathlib import Path

_UI = Path(__file__).resolve().parents[1] / "src" / "ui"
if str(_UI) not in sys.path:
    sys.path.insert(0, str(_UI))

from ask_format import (  # noqa: E402
    dedupe_answer_text,
    looks_like_list_intent,
    renumber_citations_by_appearance,
)


def test_dedupe_consecutive_sentences():
    text = "V2G stores energy. V2G stores energy. It helps the grid."
    out = dedupe_answer_text(text)
    assert out.count("V2G stores energy") == 1
    assert "helps the grid" in out


def test_renumber_by_first_appearance():
    text = "Program A [3] then B [1] and again [3]."
    sources = [
        {"Number": 1, "Title": "One", "URL": "https://a.example"},
        {"Number": 3, "Title": "Three", "URL": "https://c.example"},
    ]
    new_text, remapped = renumber_citations_by_appearance(text, sources)
    assert "[1]" in new_text
    assert new_text.index("[1]") < new_text.index("[2]")
    assert remapped[0]["Number"] == 1
    assert remapped[0]["Title"] == "Three"
    assert remapped[1]["Title"] == "One"


def test_list_intent():
    assert looks_like_list_intent("What funding programs support V2G?")
    assert not looks_like_list_intent("What is vehicle-to-grid?")
