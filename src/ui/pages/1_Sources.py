"""Sources page — publishers with jurisdiction and endpoints."""

from __future__ import annotations

from typing import Any, Optional
from urllib.parse import urlparse

import pandas as pd
import streamlit as st

from classification_labels import (
    active_multi as _isaac_active_multi,
    category_options as _isaac_category_options,
    codes_from_display as _isaac_codes_from_display,
    display_labels as _isaac_display_labels,
    display_map as _isaac_display_map,
    tag_options as _isaac_tag_options,
)
from jurisdiction_labels import SHORT_NAMES, code_for, label_for
from theme import bootstrap, page_header, render_db_error
from ui_cache import (
    cached_list_jurisdictions,
    cached_list_sources,
    cached_source_codes_for_content_labels,
)

bootstrap("V2G Intelligence — Sources", watermark_position="bottom right")
page_header(
    "Sources",
    "Approved publishers with jurisdiction coverage and active ingest endpoints.",
)

_EMPTY_MARKERS = {"", "—", "None", "none", "null", "Null", "nan", "NaN", "NaT"}
_FETCH_TYPES = ("RSS", "HTML", "PDF", "Manual")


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


def _looks_like_url(value: str) -> bool:
    text = (value or "").strip()
    if not (text.startswith("http://") or text.startswith("https://")):
        return False
    try:
        parsed = urlparse(text)
    except Exception:  # noqa: BLE001
        return False
    return bool(parsed.netloc)


def _jurisdiction_options() -> list[tuple[str, int]]:
    """Label → id pairs for the Add Source form (stable demo jurisdictions first)."""
    by_id: dict[int, str] = {}
    for jid, name in SHORT_NAMES.items():
        code = code_for(jid)
        by_id[int(jid)] = f"{name} ({code})" if code else name
    try:
        for row in cached_list_jurisdictions():
            raw = row.get("jurisdiction_id")
            try:
                jid = int(raw)
            except (TypeError, ValueError):
                continue
            if jid in by_id:
                continue
            label = label_for(jid, short=True)
            if not label or label == "Unknown" or str(label).isdigit():
                raw_name = row.get("name") or row.get("jurisdiction_code") or jid
                label = str(raw_name).strip().title()
            by_id[jid] = label
    except Exception:  # noqa: BLE001 — form still works with built-in labels
        pass
    return sorted(((label, jid) for jid, label in by_id.items()), key=lambda t: t[0])


_MAX_ENDPOINTS = 8


def _endpoint_row_count() -> int:
    raw = st.session_state.get("sources_add_ep_count", 1)
    try:
        n = int(raw)
    except (TypeError, ValueError):
        n = 1
    return max(1, min(_MAX_ENDPOINTS, n))


def _open_add_source_dialog() -> None:
    """Reset row state and keep the Add source dialog open across reruns."""
    st.session_state["sources_add_ep_count"] = 1
    st.session_state["sources_add_dialog_open"] = True


@st.dialog("Add source")
def _add_source_dialog() -> None:
    """Modal form: one Source, one or more nested Endpoints."""
    import db as _db

    writable = _db.db_writable()
    st.caption(
        "Register a publisher (Source), then one or more ingest Endpoints "
        "under that source. Required Source fields are Organization, "
        "Jurisdiction, and Discovery URL."
    )
    if not writable:
        st.info(
            "This corpus connection is read-only. You can still fill the form "
            "to validate inputs; saving requires the writable Azure database."
        )

    n_endpoints = _endpoint_row_count()
    ctrl_a, ctrl_b, ctrl_c = st.columns([1.1, 1.1, 2])
    with ctrl_a:
        if st.button(
            "Add endpoint",
            key="sources_add_ep_plus",
            disabled=n_endpoints >= _MAX_ENDPOINTS,
            use_container_width=True,
        ):
            st.session_state["sources_add_ep_count"] = n_endpoints + 1
            st.rerun()
    with ctrl_b:
        if st.button(
            "Remove endpoint",
            key="sources_add_ep_minus",
            disabled=n_endpoints <= 1,
            use_container_width=True,
        ):
            st.session_state["sources_add_ep_count"] = n_endpoints - 1
            st.rerun()
    with ctrl_c:
        st.caption(f"{n_endpoints} endpoint row(s) under this Source.")

    juris_opts = _jurisdiction_options()
    label_to_id = {label: jid for label, jid in juris_opts}
    labels = [label for label, _ in juris_opts] or ["—"]

    with st.form("add_source_form", clear_on_submit=False):
        # Parent: Source
        st.markdown("##### Source")
        st.caption("Publisher record saved to Sources.")
        organization = st.text_input(
            "Organization",
            placeholder="Publisher or agency name",
        )
        jurisdiction_label = st.selectbox(
            "Jurisdiction",
            options=labels,
            index=0,
        )
        discovery_url = st.text_input(
            "Discovery URL",
            placeholder="https://…",
            help="Landing or discovery page for this publisher (required).",
        )

        # Children: Endpoint rows nested under Source
        _gutter, ep_col = st.columns([0.06, 0.94])
        with ep_col:
            st.markdown("###### Endpoints (under this Source)")
            st.caption(
                "Each row is a child ingest endpoint saved with the publisher. "
                "Add as many as you need before submitting."
            )
            endpoint_rows: list[dict[str, str]] = []
            for i in range(n_endpoints):
                try:
                    ep_box = st.container(border=True)
                except TypeError:
                    ep_box = st.container()
                with ep_box:
                    st.markdown(f"**Endpoint {i + 1}**")
                    ep_name = st.text_input(
                        "Endpoint name (optional)",
                        key=f"sources_add_ep_name_{i}",
                        placeholder=(
                            "Defaults to Organization — discovery"
                            if i == 0
                            else f"Defaults to Organization — endpoint {i + 1}"
                        ),
                        help="Label for this endpoint under the source.",
                    )
                    fetch_type = st.selectbox(
                        "Fetch type",
                        options=list(_FETCH_TYPES),
                        index=1,
                        key=f"sources_add_ep_fetch_{i}",
                        help="How this endpoint should be ingested.",
                    )
                    endpoint_rows.append(
                        {
                            "name": (ep_name or "").strip(),
                            "fetch_type": str(fetch_type or "").strip(),
                        }
                    )

        submitted = st.form_submit_button(
            "Save source",
            type="primary",
            use_container_width=True,
        )

    if not submitted:
        return

    jid: Optional[int] = label_to_id.get(jurisdiction_label)
    if jid is None and juris_opts:
        jid = juris_opts[0][1]

    errors: list[str] = []
    if not (organization or "").strip():
        errors.append("Organization is required.")
    if jid is None:
        errors.append("Jurisdiction is required.")
    if not (discovery_url or "").strip():
        errors.append("Discovery URL is required.")
    elif not _looks_like_url(discovery_url):
        errors.append("Discovery URL must be a valid http:// or https:// link.")
    if not endpoint_rows:
        errors.append("Add at least one endpoint.")
    for i, row in enumerate(endpoint_rows):
        if row["fetch_type"] not in _FETCH_TYPES:
            errors.append(
                f"Endpoint {i + 1}: choose a fetch type — RSS, HTML, PDF, or Manual."
            )

    if errors:
        for msg in errors:
            st.error(msg)
        return

    result = _db.insert_source_with_endpoints(
        organization=organization.strip(),
        jurisdiction_id=int(jid),
        discovery_url=discovery_url.strip(),
        endpoints=[
            {
                "name": row["name"] or None,
                "fetch_type": row["fetch_type"],
            }
            for row in endpoint_rows
        ],
    )

    if result.get("ok"):
        code = result.get("source_code") or "—"
        ep_count = int(result.get("endpoint_count") or len(endpoint_rows))
        ep_label = "endpoint" if ep_count == 1 else "endpoints"
        st.session_state["sources_add_success"] = {
            "message": (
                f"Saved **{organization.strip()}** "
                f"(code {code}) with {ep_count} active {ep_label}."
            ),
            "discovery_url": result.get("discovery_url") or discovery_url.strip(),
        }
        st.session_state.pop("sources_add_dialog_open", None)
        try:
            cached_list_sources.clear()
        except Exception:  # noqa: BLE001
            pass
        st.rerun()
        return

    err = result.get("error") or "Could not save this source."
    if not result.get("writable"):
        st.warning(err)
    else:
        st.error(err)


def _render_add_source_controls() -> None:
    """Page-level Add source button, success banner, and dialog opener."""
    success = st.session_state.get("sources_add_success")
    if success:
        st.success(
            success.get("message")
            or "Source saved. Open the discovery URL to confirm the publisher site."
        )
        open_url = success.get("discovery_url")
        b1, b2 = st.columns([1, 1])
        with b1:
            if open_url:
                if hasattr(st, "link_button"):
                    st.link_button(
                        "Open source",
                        open_url,
                        type="primary",
                        use_container_width=True,
                    )
                else:
                    st.markdown(f"[Open source]({open_url})")
        with b2:
            if st.button(
                "Add another source",
                key="sources_add_another",
                use_container_width=True,
            ):
                st.session_state.pop("sources_add_success", None)
                _open_add_source_dialog()

    top = st.columns([1, 3])
    with top[0]:
        if st.button(
            "Add source",
            key="sources_open_add_dialog",
            type="primary",
            use_container_width=True,
        ):
            st.session_state.pop("sources_add_success", None)
            _open_add_source_dialog()

    if st.session_state.get("sources_add_dialog_open"):
        _add_source_dialog()


_render_add_source_controls()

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
                "Publisher category (site type)",
                options=["All"] + cat_opts,
                selection_mode="multi",
                default=["All"],
                key="sources_cat_pills",
                help="Fuse starter site-type for the publisher — not Isaac content categories.",
            )
        else:
            cat_sel = st.multiselect(
                "Publisher category (site type)",
                options=cat_opts,
                default=[],
                key="sources_cat_ms",
                help="Fuse starter site-type for the publisher — not Isaac content categories.",
            )
    else:
        cat_sel = None

# Isaac content labels (config on disk) — distinct from publisher site-type.
_isaac_cats = _isaac_category_options()
_isaac_tags = _isaac_tag_options()
_cat_disp_map = _isaac_display_map(_isaac_cats)
_tag_disp_map = _isaac_display_map(_isaac_tags)
_cat_disp = _isaac_display_labels(_isaac_cats)
_tag_disp = _isaac_display_labels(_isaac_tags)
content_cat_codes: Optional[list[str]] = None
content_tag_codes: Optional[list[str]] = None

if _cat_disp or _tag_disp:
    st.caption(
        "Content category (Isaac) filters publishers that have at least one "
        "labeled document. Separate from Publisher category (site type)."
    )
    ic1, ic2 = st.columns(2)
    with ic1:
        if _cat_disp:
            if hasattr(st, "pills"):
                isaac_cat_sel = st.pills(
                    "Content category (Isaac)",
                    options=["All"] + _cat_disp,
                    selection_mode="multi",
                    default=["All"],
                    key="sources_isaac_cat_pills",
                )
            else:
                isaac_cat_sel = st.multiselect(
                    "Content category (Isaac)",
                    options=_cat_disp,
                    default=[],
                    key="sources_isaac_cat_ms",
                )
            content_cat_codes = _isaac_codes_from_display(
                _isaac_active_multi(isaac_cat_sel),
                _cat_disp_map,
            )
    with ic2:
        if _tag_disp:
            if hasattr(st, "pills"):
                isaac_tag_sel = st.pills(
                    "Content tags",
                    options=["All"] + _tag_disp,
                    selection_mode="multi",
                    default=["All"],
                    key="sources_isaac_tag_pills",
                )
            else:
                isaac_tag_sel = st.multiselect(
                    "Content tags",
                    options=_tag_disp,
                    default=[],
                    key="sources_isaac_tag_ms",
                )
            content_tag_codes = _isaac_codes_from_display(
                _isaac_active_multi(isaac_tag_sel),
                _tag_disp_map,
            )

isaac_source_codes: Optional[frozenset[str]] = None
if content_cat_codes or content_tag_codes:
    try:
        isaac_source_codes = cached_source_codes_for_content_labels(
            content_categories=tuple(content_cat_codes) if content_cat_codes else None,
            content_tags=tuple(content_tag_codes) if content_tag_codes else None,
        )
    except Exception:  # noqa: BLE001 — soft-fail Isaac filter
        isaac_source_codes = frozenset()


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
    code = r.get("source_code")
    if isaac_source_codes is not None and str(code or "") not in isaac_source_codes:
        continue
    org = r.get("organization") or r.get("publisher") or "—"
    discovery = r.get("discovery_url")
    if discovery in (None, "") or str(discovery).strip() in _EMPTY_MARKERS:
        discovery = None
    else:
        discovery = str(discovery).strip()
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
    row_out["Publisher category"] = cat
    row_out["Rank"] = rank_disp
    # Always keep Discovery URL when present so LinkColumn can show Open.
    row_out["Discovery URL"] = discovery
    row_out["_source_code"] = r.get("source_code")
    display.append(row_out)

df = pd.DataFrame(display)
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
    if isaac_source_codes is not None:
        st.info(
            "No publishers match these content labels yet. "
            "Clear Content category (Isaac) / Content tags, or choose All."
        )
    else:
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
            "Open",
            display_text="Open",
            help="Publisher discovery page",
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
        discovery = None
        if "Discovery URL" in visible.columns:
            discovery = visible.iloc[sel_rows[0]].get("Discovery URL")
        st.info(f"Selected **{org}** — open Documents filtered to this publisher.")
        actions = st.columns(2 if discovery else 1)
        with actions[0]:
            if st.button("View documents for this source", type="primary"):
                st.session_state["docs_chart_filter"] = {"source_code": code}
                st.switch_page("pages/2_Documents.py")
        if discovery and len(actions) > 1:
            with actions[1]:
                if hasattr(st, "link_button"):
                    st.link_button("Open source", str(discovery))
                else:
                    st.markdown(f"[Open source]({discovery})")
