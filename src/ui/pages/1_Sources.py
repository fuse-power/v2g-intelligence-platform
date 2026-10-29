"""Sources page — publishers with jurisdiction, category, and endpoints."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from db import list_sources
from theme import bootstrap, page_header, render_db_error

bootstrap("V2G Intelligence — Sources")
page_header(
    "Sources",
    "Approved publishers with jurisdiction, site category, and active ingest endpoints.",
)

try:
    with st.spinner("Loading sources…"):
        rows = list_sources()
except Exception as exc:  # noqa: BLE001
    render_db_error(exc)

if not rows:
    st.info("No sources in the connected corpus yet.")
    st.stop()

c1, c2, c3 = st.columns(3)
c1.metric("Sources", len(rows))
c2.metric("MVP selected", sum(1 for r in rows if r.get("selected_for_mvp")))
c3.metric(
    "Jurisdictions",
    len({r.get("jurisdiction_name") for r in rows if r.get("jurisdiction_name")}),
)

search = st.text_input(
    "Search sources",
    placeholder="Filter by source code, organization, jurisdiction…",
)

display = [
    {
        "Code": r.get("source_code"),
        "ID": r.get("source_id"),
        "Organization": r.get("organization"),
        "Jurisdiction": (
            str(r["jurisdiction_name"]).title()
            if r.get("jurisdiction_name")
            else "—"
        ),
        "Category": (
            str(r["source_category_name"]).title()
            if r.get("source_category_name")
            else "—"
        ),
        "Rank": r.get("rank"),
        "MVP": "Yes" if r.get("selected_for_mvp") else "No",
        "Active endpoints": r.get("active_endpoints"),
        "Discovery URL": r.get("discovery_url"),
    }
    for r in rows
]
df = pd.DataFrame(display)
if search.strip():
    q = search.strip().lower()
    mask = df.apply(
        lambda row: q in " ".join(str(v).lower() for v in row.values),
        axis=1,
    )
    df = df[mask]

if df.empty:
    st.info("No sources match this search. Clear the filter to see all publishers.")
else:
    st.caption(f"{len(df)} source(s)")
    st.dataframe(df, use_container_width=True, hide_index=True)
