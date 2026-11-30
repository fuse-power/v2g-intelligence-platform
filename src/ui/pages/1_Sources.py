"""Sources page — publishers with jurisdiction and endpoints."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from jurisdiction_labels import label_for
from theme import bootstrap, page_header, render_db_error
from ui_cache import cached_list_sources

bootstrap("V2G Intelligence — Sources", watermark_position="bottom right")
page_header(
    "Sources",
    "Approved publishers with jurisdiction coverage and active ingest endpoints.",
)

_EMPTY_MARKERS = {"", "—", "None", "none", "null", "Null", "nan", "NaN", "NaT"}


def _jurisdiction_display(row: dict[str, Any]) -> str:
    jid = row.get("jurisdiction_id")
    named = label_for(jid, short=True)
    if named and named not in {"Unknown"} and not str(named).isdigit():
        return named
    raw = row.get("jurisdiction_name")
    if raw not in (None, "") and not str(raw).strip().isdigit():
        return str(raw).strip().title()
    return named or "—"


def _drop_useless_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Hide columns that are empty for every row (partner noise)."""
    keep: list[str] = []
    for col in df.columns:
        series = df[col]
        if series.isna().all():
            continue
        as_text = series.map(
            lambda v: "—"
            if v is None or (isinstance(v, float) and pd.isna(v))
            else str(v).strip()
        )
        if as_text.isin(_EMPTY_MARKERS).all():
            continue
        keep.append(col)
    return df[keep] if keep else df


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
    len(
        {
            _jurisdiction_display(r)
            for r in rows
            if _jurisdiction_display(r) not in {"—", "Unknown"}
        }
    ),
)

search = st.text_input(
    "Search sources",
    placeholder="Filter by organization or jurisdiction…",
)

juris_opts = sorted(
    {
        _jurisdiction_display(r)
        for r in rows
        if _jurisdiction_display(r) not in {"—", "Unknown"}
    }
)
cat_vals = []
for r in rows:
    raw = r.get("source_category_name")
    if raw not in (None, "") and str(raw).strip() not in _EMPTY_MARKERS:
        cat_vals.append(str(raw).strip().title())
cat_opts = sorted(set(cat_vals))

f1, f2 = st.columns(2)
with f1:
    if hasattr(st, "pills") and juris_opts:
        juris_sel = st.pills(
            "Jurisdiction",
            options=["All"] + juris_opts,
            selection_mode="multi",
            default=["All"],
            key="sources_juris_pills",
            help="Filter publishers by jurisdiction.",
        )
    else:
        juris_sel = st.multiselect(
            "Jurisdiction",
            options=juris_opts,
            default=[],
            key="sources_juris_ms",
        )
with f2:
    if cat_opts:
        if hasattr(st, "pills"):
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
    else:
        cat_sel = None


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
    juris = _jurisdiction_display(r)
    cat_raw = r.get("source_category_name")
    cat = (
        str(cat_raw).strip().title()
        if cat_raw not in (None, "") and str(cat_raw).strip() not in _EMPTY_MARKERS
        else "—"
    )
    if juris_filter and juris not in juris_filter:
        continue
    if cat_filter and cat not in cat_filter:
        continue
    org = r.get("organization") or r.get("publisher") or "—"
    discovery = r.get("discovery_url")
    if discovery in (None, "") or str(discovery).strip() in _EMPTY_MARKERS:
        discovery = None
    rank = r.get("rank")
    if rank is None or (isinstance(rank, float) and pd.isna(rank)):
        rank_disp: Any = None
    else:
        rank_disp = rank
    row_out: dict[str, Any] = {
        "Organization": org,
        "Jurisdiction": juris,
        "Endpoints": r.get("active_endpoints"),
        "MVP": bool(r.get("selected_for_mvp")),
    }
    # Only include optional fields when they carry real values for this row;
    # empty-all columns are dropped after the frame is built.
    row_out["Category"] = cat
    row_out["Rank"] = rank_disp
    row_out["Discovery URL"] = discovery
    # Keep source_code for handoff only (not shown if we drop — we never add it).
    row_out["_source_code"] = r.get("source_code")
    display.append(row_out)

df = pd.DataFrame(display)
# Preserve handoff code, then drop empty partner-facing columns.
handoff_codes = df["_source_code"] if "_source_code" in df.columns else None
visible = df.drop(columns=["_source_code"], errors="ignore")
visible = _drop_useless_columns(visible)

if search.strip():
    q = search.strip().lower()
    mask = visible.apply(
        lambda row: q in " ".join(str(v).lower() for v in row.values),
        axis=1,
    )
    visible = visible[mask]
    if handoff_codes is not None:
        handoff_codes = handoff_codes[mask]

if visible.empty:
    st.info("No sources match this search. Clear the filter to see all publishers.")
else:
    st.caption(f"{len(visible)} source(s)")
    col_config: dict[str, Any] = {
        "Organization": st.column_config.TextColumn("Organization", width="large"),
        "MVP": st.column_config.CheckboxColumn(
            "MVP",
            help="Selected for the MVP source set",
            disabled=True,
        ),
        "Endpoints": st.column_config.NumberColumn(
            "Endpoints",
            format="%d",
            help="Count of active ingest endpoints for this publisher",
        ),
    }
    if "Discovery URL" in visible.columns:
        col_config["Discovery URL"] = st.column_config.LinkColumn(
            "Discovery URL",
            display_text="Open",
            help="Publisher discovery / landing URL",
        )
    if "Rank" in visible.columns:
        col_config["Rank"] = st.column_config.NumberColumn("Rank", format="%d")

    event = st.dataframe(
        visible,
        use_container_width=True,
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key="sources_table",
        column_config=col_config,
    )
    try:
        sel_rows = event.selection.rows  # type: ignore[attr-defined]
    except Exception:
        sel_rows = []
    if sel_rows and handoff_codes is not None:
        code = handoff_codes.iloc[sel_rows[0]]
        org = visible.iloc[sel_rows[0]].get("Organization")
        st.info(f"Selected **{org}** — open Documents filtered to this publisher.")
        if st.button("View documents for this source", type="primary"):
            st.session_state["docs_chart_filter"] = {"source_code": code}
            st.switch_page("pages/2_Documents.py")
