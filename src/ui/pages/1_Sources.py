"""Sources page — publishers with jurisdiction, category, and endpoints."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from theme import bootstrap, page_header, render_db_error
from ui_cache import cached_list_sources

bootstrap("V2G Intelligence — Sources", watermark_position="bottom right")
page_header(
    "Sources",
    "Approved publishers with jurisdiction, site category, and active ingest endpoints.",
)

try:
    with st.spinner("Loading sources…"):
        rows = cached_list_sources()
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

juris_opts = sorted(
    {
        str(r["jurisdiction_name"]).title()
        for r in rows
        if r.get("jurisdiction_name")
    }
)
cat_opts = sorted(
    {
        str(r["source_category_name"]).title()
        for r in rows
        if r.get("source_category_name")
    }
)

f1, f2 = st.columns(2)
with f1:
    if hasattr(st, "pills") and juris_opts:
        juris_sel = st.pills(
            "Jurisdiction",
            options=["All"] + juris_opts,
            selection_mode="multi",
            default=["All"],
            key="sources_juris_pills",
            help="Filter publishers by jurisdiction name.",
        )
    else:
        juris_sel = st.multiselect(
            "Jurisdiction",
            options=juris_opts,
            default=[],
            key="sources_juris_ms",
        )
with f2:
    if hasattr(st, "pills") and cat_opts:
        cat_sel = st.pills(
            "Category",
            options=["All"] + cat_opts,
            selection_mode="multi",
            default=["All"],
            key="sources_cat_pills",
        )
    else:
        cat_sel = st.multiselect(
            "Category",
            options=cat_opts,
            default=[],
            key="sources_cat_ms",
        )


def _active_multi(sel: Any, all_opts: list[str]) -> set[str] | None:
    """None means no filter; else set of selected labels."""
    if sel is None:
        return None
    if isinstance(sel, str):
        sel = [sel]
    vals = [str(s) for s in sel if s and s != "All"]
    if not vals or (isinstance(sel, (list, tuple)) and "All" in sel and len(sel) == 1):
        return None
    return set(vals)


juris_filter = _active_multi(juris_sel, juris_opts)
cat_filter = _active_multi(cat_sel, cat_opts)

display = []
for r in rows:
    juris = (
        str(r["jurisdiction_name"]).title() if r.get("jurisdiction_name") else "—"
    )
    cat = (
        str(r["source_category_name"]).title()
        if r.get("source_category_name")
        else "—"
    )
    if juris_filter and juris not in juris_filter:
        continue
    if cat_filter and cat not in cat_filter:
        continue
    display.append(
        {
            "Code": r.get("source_code"),
            "ID": r.get("source_id"),
            "Organization": r.get("organization"),
            "Jurisdiction": juris,
            "Category": cat,
            "Rank": r.get("rank"),
            "MVP": bool(r.get("selected_for_mvp")),
            "Active endpoints": r.get("active_endpoints"),
            "Discovery URL": r.get("discovery_url") or None,
        }
    )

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
    event = st.dataframe(
        df,
        use_container_width=True,
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key="sources_table",
        column_config={
            "Discovery URL": st.column_config.LinkColumn(
                "Discovery URL",
                display_text="Open",
                help="Publisher discovery / landing URL",
            ),
            "MVP": st.column_config.CheckboxColumn(
                "MVP",
                help="Selected for the MVP source set",
                disabled=True,
            ),
            "Rank": st.column_config.NumberColumn("Rank", format="%d"),
            "Active endpoints": st.column_config.NumberColumn(
                "Active endpoints",
                format="%d",
                help="Count of active ingest endpoints for this source",
            ),
            "ID": st.column_config.NumberColumn("ID", format="%d"),
        },
    )
    try:
        sel_rows = event.selection.rows  # type: ignore[attr-defined]
    except Exception:
        sel_rows = []
    if sel_rows:
        row = df.iloc[sel_rows[0]]
        code = row.get("Code")
        st.info(f"Selected source **{code}** — open Documents filtered to this publisher.")
        if st.button("View documents for this source", type="primary"):
            st.session_state["docs_chart_filter"] = {"source_code": code}
            st.switch_page("pages/2_Documents.py")
