"""Map jurisdiction ids to display names for Dashboard charts."""
from __future__ import annotations
from typing import Any

NAMES = {
    1: "British Columbia (BC)",
    2: "Canada (CA)",
    3: "International (INTL)",
    4: "United States / California (US-CA)",
}

def label_for(jid):
    if jid is None:
        return "Unknown"
    text = str(jid).strip()
    try:
        key = int(float(text))
    except (TypeError, ValueError):
        return text
    return NAMES.get(key, text)

def rename_jurisdiction_rows(rows):
    out = []
    for r in rows:
        rr = dict(r)
        rr["label"] = label_for(rr.get("jurisdiction_id", rr.get("label")))
        out.append(rr)
    return out

def rename_activity_rows(rows):
    out = []
    for r in rows:
        rr = dict(r)
        rr["jurisdiction_name"] = label_for(rr.get("jurisdiction_id", rr.get("jurisdiction_name")))
        out.append(rr)
    return out
