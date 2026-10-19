"""Sources page — starter sources with jurisdiction, site category, endpoints."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from db import list_sources
from theme import bootstrap, page_header, render_db_error

bootstrap("V2G Intelligence · Sources")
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
    st.info("No sources in the database yet.")
    st.stop()

c1, c2, c3 = st.columns(3)
c1.metric("Sources", len(rows))
c2.metric("MVP Selected", sum(1 for r in rows if r.get("selected_for_mvp")))
c3.metric("Jurisdictions", len({r["jurisdiction_name"] for r in rows}))

search = st.text_input(
    "Search Sources",
    placeholder="Filter by source code, organization, jurisdiction…",
)

display = [
    {
        "Code": r["source_code"],
        "ID": r["source_id"],
        "Organization": r["organization"],
        "Jurisdiction": r["jurisdiction_name"],
        "Category": r["source_category_name"] or "—",
        "Rank": r["rank"],
        "MVP": "Yes" if r["selected_for_mvp"] else "No",
        "Active endpoints": r["active_endpoints"],
        "Discovery URL": r["discovery_url"],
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
    st.info("No sources match this search.")
else:
    st.caption(f"{len(df)} source(s); ingest methods live on endpoints")
    st.dataframe(df, use_container_width=True, hide_index=True)
