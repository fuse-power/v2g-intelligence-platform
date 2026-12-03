"""Isaac classification vocabulary for Streamlit filters (config on disk).

Loads the locked 10 categories + 14 tags from ``config/classification_v1/labels.json``.
Soft-fails to empty lists when the file is missing or unreadable — never invents scores.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[2]
_LABELS_PATH = _ROOT / "config" / "classification_v1" / "labels.json"

_ALL = "All"


def _title_code(code: str) -> str:
    """POLICY_LEGISLATION / v2g_bidirectional → readable supervisor-facing label."""
    return str(code).replace("_", " ").strip().title()


def load_labels() -> dict[str, list[str]]:
    """Return ``{"categories": [...], "tags": [...]}`` or empty lists on soft-fail."""
    try:
        raw = json.loads(_LABELS_PATH.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 — config optional for UI boot
        return {"categories": [], "tags": []}
    cats = raw.get("categories") if isinstance(raw, dict) else None
    tags = raw.get("tags") if isinstance(raw, dict) else None
    return {
        "categories": [str(c) for c in cats] if isinstance(cats, list) else [],
        "tags": [str(t) for t in tags] if isinstance(tags, list) else [],
    }


def category_options() -> list[str]:
    return list(load_labels()["categories"])


def tag_options() -> list[str]:
    return list(load_labels()["tags"])


def display_map(codes: list[str]) -> dict[str, str]:
    """Display label → canonical code."""
    return {_title_code(c): c for c in codes}


def display_labels(codes: list[str]) -> list[str]:
    return [_title_code(c) for c in codes]


def active_multi(sel: Any, *, all_sentinel: str = _ALL) -> list[str] | None:
    """None = no filter; else selected values excluding the All sentinel."""
    if sel is None:
        return None
    if isinstance(sel, str):
        sel = [sel]
    vals = [str(s) for s in sel if s and s != all_sentinel]
    if not vals:
        return None
    if isinstance(sel, (list, tuple)) and all_sentinel in sel and len(sel) == 1:
        return None
    return vals


def codes_from_display(
    selected_display: list[str] | None,
    disp_to_code: dict[str, str],
) -> list[str] | None:
    if not selected_display:
        return None
    out = [disp_to_code[d] for d in selected_display if d in disp_to_code]
    return out or None
