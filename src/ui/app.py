"""
V2G Intelligence Platform — document browser (Task 5 Streamlit skeleton).

Read-only UI over Schema v2 mock SQLite. RAG connect comes later (Task 4).

Run from the repository root:
    streamlit run src/ui/app.py
"""

from __future__ import annotations

import streamlit as st

from db import (
    db_exists,
    default_db_path,
    get_document_detail,
    get_document_tags,
    list_content_categories,
    list_documents,
    list_jurisdictions,
    list_source_ids,
    list_sources,
)

st.set_page_config(
    page_title="V2G Document Browser",
    page_icon=None,
    layout="wide",
    initial_sidebar_state="expanded",
)

# Clean, neutral product chrome — no purple gradient aesthetics.
st.markdown(
    """
    <style>
      .block-container { padding-top: 1.25rem; max-width: 1100px; }
      h1, h2, h3 { font-weight: 600; letter-spacing: -0.02em; }
      div[data-testid="stMetricValue"] { font-size: 1.35rem; }
      .v2g-muted { color: #5c6570; font-size: 0.95rem; }
      .v2g-mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
                   font-size: 0.85rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


def _render_db_missing() -> None:
    path = default_db_path()
    st.title("V2G Document Browser")
    st.error("Database not found")
    st.markdown(
        f"""
The Schema v2 mock SQLite file is missing at:

`{path}`

**Fix:** copy `src/database/data/v2g.sqlite3` from the Task 1 kit, or set
`DATABASE_PATH` to an absolute path. No secrets are required for local browse.
        """
    )
    st.stop()


def _render_error(exc: Exception) -> None:
    st.title("V2G Document Browser")
    st.error("Could not read the database")
    st.exception(exc)
    st.caption(f"Resolved path: `{default_db_path()}`")
    st.stop()


def page_sources() -> None:
    st.header("Sources")
    st.markdown(
        '<p class="v2g-muted">Starter sources with jurisdiction and site category '
        "(Schema v2 <code>sources</code>).</p>",
        unsafe_allow_html=True,
    )
    try:
        rows = list_sources()
    except Exception as exc:  # noqa: BLE001 — surface DB errors in UI
        _render_error(exc)

    if not rows:
        st.info("No sources in the database yet.")
        return

    c1, c2, c3 = st.columns(3)
    c1.metric("Sources", len(rows))
    c2.metric("MVP selected", sum(1 for r in rows if r.get("selected_for_mvp")))
    juris = {r["jurisdiction_name"] for r in rows}
    c3.metric("Jurisdictions", len(juris))

    display = [
        {
            "Source": r["source_id"],
            "Organization": r["organization"],
            "Jurisdiction": r["jurisdiction_name"],
            "Category": r["source_category_name"] or "—",
            "Rank": r["rank"],
            "MVP": "Yes" if r["selected_for_mvp"] else "No",
            "Fetch": r["fetch_method"] or "—",
            "Discovery URL": r["discovery_url"],
        }
        for r in rows
    ]
    st.dataframe(display, use_container_width=True, hide_index=True)


def page_documents() -> None:
    st.header("Documents")
    st.markdown(
        '<p class="v2g-muted">Active versions from <code>v_document_current</code>. '
        "Filter by source, jurisdiction, or content category.</p>",
        unsafe_allow_html=True,
    )

    try:
        source_ids = ["(all)"] + list_source_ids()
        jurisdictions = list_jurisdictions()
        categories = list_content_categories()
    except Exception as exc:  # noqa: BLE001
        _render_error(exc)

    f1, f2, f3 = st.columns(3)
    with f1:
        source_sel = st.selectbox("Source", source_ids)
    with f2:
        juris_labels = ["(all)"] + [
            f"{j['name']} ({j['jurisdiction_id']})" for j in jurisdictions
        ]
        juris_sel = st.selectbox("Jurisdiction", juris_labels)
    with f3:
        cat_labels = ["(all)"] + [c["name"] for c in categories]
        cat_sel = st.selectbox("Content category", cat_labels)

    source_id = None if source_sel == "(all)" else source_sel
    jurisdiction_id = None
    if juris_sel != "(all)":
        # label format: "Name (id)"
        jurisdiction_id = juris_sel.rsplit("(", 1)[-1].rstrip(")")
    content_category_id = None
    if cat_sel != "(all)":
        content_category_id = next(
            (c["category_id"] for c in categories if c["name"] == cat_sel),
            None,
        )

    try:
        rows = list_documents(
            source_id=source_id,
            jurisdiction_id=jurisdiction_id,
            content_category_id=content_category_id,
        )
    except Exception as exc:  # noqa: BLE001
        _render_error(exc)

    if not rows:
        st.info("No documents match these filters.")
        return

    st.caption(f"{len(rows)} document(s)")
    display = [
        {
            "Doc ID": r["doc_id"],
            "Title": r["title"],
            "Source": r["source_id"],
            "Publisher": r["publisher"],
            "Jurisdiction": r["jurisdiction_name"],
            "Category": r["content_category_name"] or "—",
            "Version": r["current_version"],
            "Published": r["published_at"],
            "Retrieved": r["retrieved_at"],
        }
        for r in rows
    ]
    st.dataframe(display, use_container_width=True, hide_index=True)

    doc_ids = [r["doc_id"] for r in rows]
    st.session_state.setdefault("selected_doc_id", doc_ids[0])
    pick = st.selectbox(
        "Open detail for",
        doc_ids,
        index=doc_ids.index(st.session_state["selected_doc_id"])
        if st.session_state["selected_doc_id"] in doc_ids
        else 0,
        key="doc_pick",
    )
    if st.button("View document detail", type="primary"):
        st.session_state["selected_doc_id"] = pick
        st.session_state["nav"] = "Document detail"
        st.rerun()


def page_document_detail() -> None:
    st.header("Document detail")
    st.markdown(
        '<p class="v2g-muted">Active version text and TimelyRAG validity dates.</p>',
        unsafe_allow_html=True,
    )

    try:
        all_docs = list_documents()
    except Exception as exc:  # noqa: BLE001
        _render_error(exc)

    if not all_docs:
        st.info("No documents in the database yet.")
        return

    doc_ids = [d["doc_id"] for d in all_docs]
    default = st.session_state.get("selected_doc_id", doc_ids[0])
    if default not in doc_ids:
        default = doc_ids[0]
    doc_id = st.selectbox(
        "Document",
        doc_ids,
        index=doc_ids.index(default),
    )
    st.session_state["selected_doc_id"] = doc_id

    try:
        detail = get_document_detail(doc_id)
    except Exception as exc:  # noqa: BLE001
        _render_error(exc)

    if not detail:
        st.warning("No active version for this document.")
        return

    tags = get_document_tags(doc_id, int(detail["current_version"]))

    st.subheader(detail["title"])
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Version", detail["current_version"])
    m2.metric("Status", detail["status"])
    m3.metric("Category", detail["content_category_name"] or "—")
    m4.metric(
        "Time-sensitive",
        "Yes" if detail["is_time_sensitive"] else "No",
    )

    st.markdown(
        f"""
| Field | Value |
| --- | --- |
| **Doc ID** | `{detail['doc_id']}` |
| **Source** | `{detail['source_id']}` — {detail['source_organization']} |
| **Publisher** | {detail['publisher']} |
| **Jurisdiction** | {detail['jurisdiction_name']} |
| **URL** | [{detail['canonical_url']}]({detail['canonical_url']}) |
| **Published** | `{detail['published_at']}` |
| **Retrieved** (TimelyRAG) | `{detail['retrieved_at']}` |
| **Valid from** | `{detail['valid_from'] or '—'}` |
| **Valid to** | `{detail['valid_to'] or 'current (NULL)'}` |
| **Content hash** | `{detail['content_hash'][:16]}…` |
        """
    )

    if tags:
        st.write("**Tags:** " + ", ".join(f"`{t}`" for t in tags))
    else:
        st.caption("No tags on this version.")

    if detail.get("student_category"):
        st.caption(f"Student category: {detail['student_category']}")
    if detail.get("version_notes"):
        st.caption(f"Version notes: {detail['version_notes']}")

    raw = detail.get("raw_text") or ""
    st.subheader("Active version text")
    if not raw.strip():
        st.info("Active version has no text.")
    else:
        preview_len = 4000
        if len(raw) > preview_len:
            st.text_area(
                "Preview",
                raw[:preview_len] + "\n\n… [truncated]",
                height=280,
                disabled=True,
            )
            with st.expander("Show full text"):
                st.text(raw)
        else:
            st.text_area("Text", raw, height=280, disabled=True)


def main() -> None:
    st.sidebar.title("V2G Intelligence")
    st.sidebar.caption("Task 5 · Schema v2 mock · read-only")
    st.sidebar.markdown(f"`{default_db_path().name}`")

    if not db_exists():
        _render_db_missing()

    nav_options = ["Sources", "Documents", "Document detail"]
    if "nav" not in st.session_state:
        st.session_state["nav"] = "Sources"
    nav = st.sidebar.radio(
        "Browse",
        nav_options,
        index=nav_options.index(st.session_state["nav"])
        if st.session_state["nav"] in nav_options
        else 0,
    )
    st.session_state["nav"] = nav

    st.sidebar.divider()
    st.sidebar.markdown(
        "RAG retrieval UI connects after Task 4. "
        "This skeleton only browses mock SQLite."
    )

    if nav == "Sources":
        page_sources()
    elif nav == "Documents":
        page_documents()
    else:
        page_document_detail()


if __name__ == "__main__":
    main()
