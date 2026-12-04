"""Documents page — filterable active versions with All sentinels."""

from __future__ import annotations

from datetime import date
from typing import Any, Optional

import pandas as pd
import streamlit as st

from classification_labels import (
    active_multi as _content_active_multi,
    category_options as _content_category_options,
    codes_from_display as _content_codes_from_display,
    display_labels as _content_display_labels,
    display_map as _content_display_map,
    tag_options as _content_tag_options,
)
from document_export import build_documents_zip, success_message
from jurisdiction_labels import CODES, code_for, label_for
from theme import bootstrap, format_display_date, page_header, render_db_error
from ui_cache import (
    cached_get_document_detail,
    cached_list_document_types,
    cached_list_documents,
    cached_list_jurisdictions,
    cached_list_source_codes,
)

bootstrap("V2G Intelligence — Documents", watermark_position="bottom right")
page_header(
    "Documents",
    "Search and filter the active corpus, then open a row for readable detail.",
)

_ALL = "All"
_DETAIL_PAGE = "pages/_Document_detail.py"


def _title_type(raw: str) -> str:
    return str(raw).replace("_", " ").title()


def _type_display_map(raw_types: list[str]) -> dict[str, str]:
    return {_title_type(t): t for t in raw_types}


def _sync_query_params(
    *,
    source: str,
    juris: str,
    doc_type: str,
    ts_only: bool,
    search: str,
    doc_id: Optional[int] = None,
) -> None:
    qp: dict[str, Any] = {}
    if source != _ALL:
        qp["source"] = source
    if juris != _ALL:
        qp["juris"] = juris
    if doc_type != _ALL:
        qp["type"] = doc_type
    if ts_only:
        qp["ts"] = "1"
    if search.strip():
        qp["q"] = search.strip()
    if doc_id is not None:
        qp["doc"] = str(int(doc_id))
    st.query_params.clear()
    for k, v in qp.items():
        st.query_params[k] = v


def _jurisdiction_display(row: dict[str, Any]) -> str:
    jid = row.get("jurisdiction_id")
    named = label_for(jid, short=True)
    # Prefer mapped short names over raw Azure id-as-text.
    if named and named not in {"Unknown"} and not str(named).isdigit():
        return named
    raw = row.get("jurisdiction_name")
    if raw not in (None, "") and not str(raw).strip().isdigit():
        return str(raw).strip().title()
    return named or "—"


@st.dialog("Document details")
def _details_dialog(document_id: int, title: str) -> None:
    """Supervisor-facing detail opened from the Documents table."""
    st.markdown(f"### {title}")
    detail = cached_get_document_detail(document_id)
    if not detail:
        st.info("No active version is available for this document.")
        return

    juris = _jurisdiction_display(detail)
    doc_type = detail.get("document_type")
    type_label = _title_type(doc_type) if doc_type else "—"
    m1, m2, m3 = st.columns(3)
    m1.metric("Jurisdiction", juris)
    m2.metric("Type", type_label)
    m3.metric(
        "Time-sensitive",
        "Yes" if detail.get("is_time_sensitive") else "No",
    )

    st.markdown(
        f"**Publisher:** {detail.get('publisher') or '—'}  \n"
        f"**Organization:** {detail.get('source_organization') or detail.get('publisher') or '—'}  \n"
        f"**Published:** {format_display_date(detail.get('published_at'))}  \n"
        f"**Retrieved:** {format_display_date(detail.get('retrieved_at'))}  \n"
        f"**Valid from:** {format_display_date(detail.get('valid_from'))}  \n"
        f"**Valid to:** {format_display_date(detail.get('valid_to'), empty='Current')}"
    )

    # Content labels when ClassificationJson is present (no invented scores).
    try:
        import db as _db

        ver = detail.get("current_version")
        if ver is not None:
            content_cats = _db.get_document_content_categories(int(document_id), int(ver))
            content_tags = _db.get_document_tags(int(document_id), int(ver))
            if content_cats or content_tags:
                cat_txt = (
                    ", ".join(_title_type(c) for c in content_cats) if content_cats else "—"
                )
                tag_txt = (
                    ", ".join(_title_type(t) for t in content_tags) if content_tags else "—"
                )
                st.markdown(
                    f"**Content category:** {cat_txt}  \n"
                    f"**Content tags:** {tag_txt}"
                )
    except Exception:  # noqa: BLE001 — soft-fail detail enrichment
        pass

    url = detail.get("canonical_url") or ""
    if url:
        st.link_button("Open source URL", url, use_container_width=True)

    raw = (detail.get("raw_text") or "").strip()
    if raw:
        with st.expander("Text preview", expanded=True):
            st.text(raw[:800] + ("…" if len(raw) > 800 else ""))
    else:
        st.caption("Full text is not available in this view.")

    if st.button("Open full document", type="primary", use_container_width=True):
        st.session_state["selected_doc_id"] = int(document_id)
        st.switch_page(_DETAIL_PAGE)


try:
    with st.spinner("Loading filters…"):
        source_codes = [_ALL] + cached_list_source_codes()
        jurisdictions = cached_list_jurisdictions()
        raw_types = cached_list_document_types()
        type_map = _type_display_map(raw_types)
        doc_type_labels = [_ALL] + sorted(type_map.keys())
except Exception as exc:  # noqa: BLE001
    render_db_error(exc)

# Apply chart / sources handoff filters once
chart_filter = st.session_state.pop("docs_chart_filter", None) or {}
qp = st.query_params

def _qp(name: str, default: str = _ALL) -> str:
    val = qp.get(name)
    if isinstance(val, list):
        val = val[0] if val else default
    return str(val) if val else default


# Defaults from query params, then chart filter
default_source = _qp("source", _ALL)
default_type = _qp("type", _ALL)
default_search = _qp("q", "")
default_ts = _qp("ts", "") == "1"
default_juris = _qp("juris", _ALL)
qp_doc_raw = _qp("doc", "")
qp_doc_id: Optional[int] = None
if qp_doc_raw.strip().isdigit():
    qp_doc_id = int(qp_doc_raw.strip())

if chart_filter.get("source_code"):
    default_source = str(chart_filter["source_code"])
if chart_filter.get("document_type_label"):
    default_type = str(chart_filter["document_type_label"])
if chart_filter.get("search"):
    default_search = str(chart_filter["search"])

# Short display labels; Azure list_jurisdictions often only has numeric ids.
def _juris_label(j: dict[str, Any]) -> str:
    jid = j.get("jurisdiction_id")
    short = label_for(jid, short=True)
    code = code_for(jid) or str(j.get("jurisdiction_code") or "").upper()
    if code and code.isdigit():
        code = code_for(jid)
    return f"{short} ({code})" if code else short


juris_labels = [_ALL] + [_juris_label(j) for j in jurisdictions]
_code_to_id = {str(v).upper(): k for k, v in CODES.items()}
for j in jurisdictions:
    jid = j.get("jurisdiction_id")
    try:
        jid_i = int(jid)
    except (TypeError, ValueError):
        continue
    raw_code = str(j.get("jurisdiction_code") or "").upper()
    if raw_code and not raw_code.isdigit():
        _code_to_id[raw_code] = jid_i
    _code_to_id[str(jid_i)] = jid_i

# Dashboard on_select passes jurisdiction_id / code / short label — prefer id.
_chart_jid = chart_filter.get("jurisdiction_id")
_chart_code = chart_filter.get("jurisdiction_code")
_chart_label = chart_filter.get("jurisdiction_label")
if _chart_jid not in (None, ""):
    try:
        want_id = int(_chart_jid)
    except (TypeError, ValueError):
        want_id = None
    if want_id is not None:
        match = None
        for j in jurisdictions:
            try:
                if int(j.get("jurisdiction_id")) == want_id:
                    match = _juris_label(j)
                    break
            except (TypeError, ValueError):
                continue
        if match:
            default_juris = match
elif _chart_code:
    want_id = _code_to_id.get(str(_chart_code).upper())
    if want_id is not None:
        match = None
        for j in jurisdictions:
            try:
                if int(j.get("jurisdiction_id")) == int(want_id):
                    match = _juris_label(j)
                    break
            except (TypeError, ValueError):
                continue
        if match:
            default_juris = match
elif _chart_label:
    needle = str(_chart_label).strip().casefold()
    match = next(
        (lab for lab in juris_labels if lab.casefold().startswith(needle)),
        None,
    )
    if match:
        default_juris = match
elif default_juris != _ALL and default_juris not in juris_labels:
    match = next(
        (lab for lab in juris_labels if lab.casefold().startswith(default_juris.casefold())),
        None,
    )
    default_juris = match or _ALL

if default_source not in source_codes:
    default_source = _ALL
if default_type not in doc_type_labels:
    default_type = _ALL

r1, r2 = st.columns([5, 1])
with r2:
    if st.button("Reset filters", use_container_width=True):
        st.query_params.clear()
        st.session_state.pop("docs_chart_filter", None)
        st.rerun()

f1, f2, f3, f4 = st.columns([1.2, 1.4, 1.2, 1])
with f1:
    source_sel = st.selectbox(
        "Source",
        source_codes,
        index=source_codes.index(default_source),
        help="Filter by publisher source",
    )
with f2:
    juris_sel = st.selectbox(
        "Jurisdiction",
        juris_labels,
        index=juris_labels.index(default_juris) if default_juris in juris_labels else 0,
    )
with f3:
    type_sel = st.selectbox(
        "Document type",
        doc_type_labels,
        index=doc_type_labels.index(default_type),
    )
with f4:
    ts_only = st.checkbox(
        "Time-sensitive only",
        value=default_ts,
        help="Documents with policy windows that may expire.",
    )

search = st.text_input(
    "Search",
    value=default_search,
    placeholder="Title, publisher, or keywords…",
)

# Locked classification vocabulary (config on disk) — distinct from Document type.
_content_cats = _content_category_options()
_content_tags = _content_tag_options()
_cat_disp_map = _content_display_map(_content_cats)
_tag_disp_map = _content_display_map(_content_tags)
_cat_disp = _content_display_labels(_content_cats)
_tag_disp = _content_display_labels(_content_tags)

content_cat_codes: Optional[list[str]] = None
content_tag_codes: Optional[list[str]] = None

if _cat_disp or _tag_disp:
    st.caption(
        "Content category and Content tags come from the locked "
        "classification vocabulary. They are separate from Document type."
    )
    ic1, ic2 = st.columns(2)
    with ic1:
        if _cat_disp:
            if hasattr(st, "pills"):
                cat_pill_sel = st.pills(
                    "Content category",
                    options=[_ALL] + _cat_disp,
                    selection_mode="multi",
                    default=[_ALL],
                    key="docs_content_cat_pills",
                    help="Filter by document content categories when labels exist in the corpus.",
                )
            else:
                cat_pill_sel = st.multiselect(
                    "Content category",
                    options=_cat_disp,
                    default=[],
                    key="docs_content_cat_ms",
                )
            content_cat_codes = _content_codes_from_display(
                _content_active_multi(cat_pill_sel),
                _cat_disp_map,
            )
    with ic2:
        if _tag_disp:
            if hasattr(st, "pills"):
                tag_pill_sel = st.pills(
                    "Content tags",
                    options=[_ALL] + _tag_disp,
                    selection_mode="multi",
                    default=[_ALL],
                    key="docs_content_tag_pills",
                    help="Filter by topic tags when labels exist in the corpus.",
                )
            else:
                tag_pill_sel = st.multiselect(
                    "Content tags",
                    options=_tag_disp,
                    default=[],
                    key="docs_content_tag_ms",
                )
            content_tag_codes = _content_codes_from_display(
                _content_active_multi(tag_pill_sel),
                _tag_disp_map,
            )

_sync_query_params(
    source=source_sel,
    juris=juris_sel,
    doc_type=type_sel,
    ts_only=ts_only,
    search=search,
    doc_id=qp_doc_id,
)

source_code = None if source_sel == _ALL else source_sel
jurisdiction_id: Optional[int] = None
if juris_sel != _ALL:
    code = juris_sel.rsplit("(", 1)[-1].rstrip(")") if "(" in juris_sel else ""
    jurisdiction_id = _code_to_id.get(code.upper()) if code else None
    if jurisdiction_id is None:
        jurisdiction_id = next(
            (
                int(j["jurisdiction_id"])
                for j in jurisdictions
                if _juris_label(j) == juris_sel
            ),
            None,
        )
document_type = None if type_sel == _ALL else type_map.get(type_sel, type_sel)

try:
    with st.spinner("Loading documents…"):
        rows = cached_list_documents(
            source_code=source_code,
            jurisdiction_id=jurisdiction_id,
            document_type=document_type,
            search=search or None,
            time_sensitive_only=ts_only,
            content_categories=tuple(content_cat_codes) if content_cat_codes else None,
            content_tags=tuple(content_tag_codes) if content_tag_codes else None,
        )
except Exception as exc:  # noqa: BLE001
    render_db_error(exc)

if not rows:
    if content_cat_codes or content_tag_codes:
        st.info(
            "No documents match these content labels yet. "
            "Clear Content category / Content tags, or choose All."
        )
    else:
        st.info(
            "No documents match these filters. Try Source / Jurisdiction / Document type = All."
        )
    st.stop()

display = [
    {
        "Title": r.get("title") or "Untitled",
        "Publisher": r.get("publisher") or "—",
        "Jurisdiction": _jurisdiction_display(r),
        "Type": _title_type(r["document_type"]) if r.get("document_type") else "—",
        "Time-sensitive": bool(r.get("is_time_sensitive")),
        "Published": format_display_date(r.get("published_at")),
        "Retrieved": format_display_date(r.get("retrieved_at")),
        "Valid to": format_display_date(r.get("valid_to"), empty="Current"),
    }
    for r in rows
]
df = pd.DataFrame(display)
st.caption(f"{len(df)} document(s)")

# Height reserves room for the horizontal scrollbar under the last readable row.
_header_px = 38
_row_px = 35
_hscroll_px = 20
_pad_px = 10
_visible_rows = min(max(len(df), 1), 12)
_table_height = _header_px + (_visible_rows * _row_px) + _hscroll_px + _pad_px

event = st.dataframe(
    df,
    height=_table_height,
    use_container_width=True,
    hide_index=True,
    on_select="rerun",
    selection_mode="single-row",
    key="docs_table",
    column_config={
        "Title": st.column_config.TextColumn("Title", width="large"),
        "Published": st.column_config.TextColumn(
            "Published",
            help="Publication date",
        ),
        "Retrieved": st.column_config.TextColumn(
            "Retrieved",
            help="When the active version was retrieved",
        ),
        "Valid to": st.column_config.TextColumn(
            "Valid to",
            help="End of validity window (Current = still in force).",
        ),
        "Time-sensitive": st.column_config.CheckboxColumn(
            "Time-sensitive",
            help="Policy window may expire",
            disabled=True,
        ),
    },
)

doc_ids = [int(r["document_id"]) for r in rows]
selected_from_table = None
try:
    sel_rows = event.selection.rows  # type: ignore[attr-defined]
    if sel_rows:
        selected_from_table = doc_ids[sel_rows[0]]
except Exception:  # noqa: BLE001
    selected_from_table = None

# Prefer explicit table selection; fall back to ?doc= query param.
active_doc_id = selected_from_table if selected_from_table is not None else qp_doc_id
if active_doc_id is not None and active_doc_id not in doc_ids:
    active_doc_id = None

if active_doc_id is not None:
    title = next(
        (str(r.get("title") or "Untitled") for r in rows if int(r["document_id"]) == active_doc_id),
        "Untitled",
    )
    st.session_state["selected_doc_id"] = active_doc_id
    c_a, c_b = st.columns([1, 1])
    with c_a:
        if st.button("View details", type="primary", use_container_width=True):
            _sync_query_params(
                source=source_sel,
                juris=juris_sel,
                doc_type=type_sel,
                ts_only=ts_only,
                search=search,
                doc_id=active_doc_id,
            )
            _details_dialog(active_doc_id, title)
    with c_b:
        if st.button("Open full document", use_container_width=True):
            st.switch_page(_DETAIL_PAGE)
elif qp_doc_id is not None:
    st.caption("That document is not in the current filter set. Clear filters or pick another row.")
else:
    st.caption("Select a table row, then choose **View details**.")

# --- Admin: one-click ZIP of the current filtered document files ---
_zip_fp = (
    source_code,
    jurisdiction_id,
    document_type,
    (search or "").strip(),
    bool(ts_only),
    tuple(doc_ids),
)
_prev_fp = st.session_state.get("docs_zip_filter_fp")
if _prev_fp != _zip_fp:
    st.session_state.pop("docs_zip_bundle", None)
    st.session_state["docs_zip_filter_fp"] = _zip_fp

with st.expander("Admin", expanded=False):
    st.caption(
        "Download stored files for the documents matching the filters above. "
        "Uses Azure Blob when configured, otherwise direct file links when safe. "
        "Documents without a stored file are skipped quietly."
    )
    if st.button(
        "Download all documents",
        key="docs_download_all_build",
        use_container_width=True,
    ):
        try:
            with st.spinner("Building ZIP of document files…"):
                bundle = build_documents_zip(
                    rows,
                    file_name=f"v2g-documents-{date.today().isoformat()}.zip",
                )
            st.session_state["docs_zip_bundle"] = bundle
        except Exception:  # noqa: BLE001 — soft-fail; never leak secrets
            st.session_state.pop("docs_zip_bundle", None)
            st.error(
                "Could not build the documents ZIP. Confirm storage access "
                "and try again, or narrow the filters."
            )

    bundle = st.session_state.get("docs_zip_bundle")
    if bundle is not None:
        if bundle.ready:
            st.success(success_message(bundle))
            st.download_button(
                "Save ZIP to your computer",
                data=bundle.zip_bytes,
                file_name=bundle.file_name,
                mime="application/zip",
                key="docs_download_all_save",
                type="primary",
                use_container_width=True,
            )
        else:
            # Soft empty state — info only; never a yellow warning/trace banner.
            st.info(success_message(bundle))
            st.caption(
                "Rows above can still be opened for detail. Stored files may "
                "arrive later for this filter set."
            )
