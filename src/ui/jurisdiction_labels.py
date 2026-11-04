"""Map jurisdiction ids to display names for Dashboard charts."""

from __future__ import annotations

from typing import Any, Optional

# Short demo-ready labels (axis / map / legend).
# Canada is labeled excluding BC so Dashboard filters do not double-count BC docs.
SHORT_NAMES = {
    1: "British Columbia",
    2: "Canada (excluding BC)",
    3: "International",
    4: "California",
}

# Stable codes for hover + Documents filters
CODES = {
    1: "BC",
    2: "CA",
    3: "INTL",
    4: "US-CA",
}

# Longer labels kept for compatibility with older UI copy
NAMES = {
    1: "British Columbia (BC)",
    2: "Canada excluding BC (CA)",
    3: "International (INTL)",
    4: "United States / California (US-CA)",
}

# Approximate centroids for scattergeo (International is not plotted as a country)
GEO = {
    1: {"lat": 53.7, "lon": -125.0},  # British Columbia
    2: {"lat": 56.1, "lon": -106.3},  # Canada
    4: {"lat": 36.8, "lon": -119.4},  # California
}


def _as_id(jid: Any) -> Optional[int]:
    if jid is None:
        return None
    text = str(jid).strip()
    try:
        return int(float(text))
    except (TypeError, ValueError):
        return None


def label_for(jid: Any, *, short: bool = True) -> str:
    key = _as_id(jid)
    if key is None:
        text = str(jid).strip() if jid is not None else ""
        return text or "Unknown"
    table = SHORT_NAMES if short else NAMES
    return table.get(key, str(jid).strip() or "Unknown")


def code_for(jid: Any) -> str:
    key = _as_id(jid)
    if key is None:
        return str(jid).strip() if jid is not None else ""
    return CODES.get(key, str(key))


def rename_jurisdiction_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in rows:
        rr = dict(r)
        jid = rr.get("jurisdiction_id", rr.get("label"))
        rr["jurisdiction_id"] = _as_id(jid) if _as_id(jid) is not None else jid
        rr["label"] = label_for(jid, short=True)
        rr["jurisdiction_code"] = code_for(jid) or rr.get("jurisdiction_code")
        rr["short_label"] = rr["label"]
        out.append(rr)
    return out


def rename_activity_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in rows:
        rr = dict(r)
        jid = rr.get("jurisdiction_id", rr.get("jurisdiction_name"))
        rr["jurisdiction_name"] = label_for(jid, short=True)
        rr["jurisdiction_code"] = code_for(jid)
        if _as_id(jid) is not None:
            rr["jurisdiction_id"] = _as_id(jid)
        out.append(rr)
    return out
