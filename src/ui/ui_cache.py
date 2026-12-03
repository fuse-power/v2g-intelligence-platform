"""UI-layer @st.cache_data wrappers. Does not change db.py query logic."""

from __future__ import annotations

from typing import Any, Optional

import streamlit as st

import db as _db


@st.cache_data(ttl=120, show_spinner=False)
def cached_kpis() -> dict[str, Any]:
    return _db.get_kpis()


@st.cache_data(ttl=120, show_spinner=False)
def cached_docs_by_jurisdiction() -> list[dict[str, Any]]:
    return _db.docs_by_jurisdiction()


@st.cache_data(ttl=120, show_spinner=False)
def cached_docs_by_document_type() -> list[dict[str, Any]]:
    return _db.docs_by_document_type()


@st.cache_data(ttl=120, show_spinner=False)
def cached_docs_time_sensitive_split() -> list[dict[str, Any]]:
    return _db.docs_time_sensitive_split()


@st.cache_data(ttl=120, show_spinner=False)
def cached_sources_by_category() -> list[dict[str, Any]]:
    return _db.sources_by_category()


@st.cache_data(ttl=60, show_spinner=False)
def cached_recent_activity(limit: int = 8) -> list[dict[str, Any]]:
    return _db.recent_document_activity(limit=limit)


@st.cache_data(ttl=120, show_spinner=False)
def cached_list_sources() -> list[dict[str, Any]]:
    return _db.list_sources()


@st.cache_data(ttl=120, show_spinner=False)
def cached_list_jurisdictions() -> list[dict[str, Any]]:
    return _db.list_jurisdictions()


@st.cache_data(ttl=120, show_spinner=False)
def cached_list_source_codes() -> list[str]:
    return _db.list_source_codes()


@st.cache_data(ttl=120, show_spinner=False)
def cached_list_document_types() -> list[str]:
    return _db.list_document_types()


@st.cache_data(ttl=60, show_spinner=False)
def cached_list_documents(
    source_code: Optional[str] = None,
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    search: Optional[str] = None,
    time_sensitive_only: bool = False,
    content_categories: Optional[tuple[str, ...]] = None,
    content_tags: Optional[tuple[str, ...]] = None,
) -> list[dict[str, Any]]:
    return _db.list_documents(
        source_code=source_code,
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        search=search,
        time_sensitive_only=time_sensitive_only,
        content_categories=list(content_categories) if content_categories else None,
        content_tags=list(content_tags) if content_tags else None,
    )


@st.cache_data(ttl=120, show_spinner=False)
def cached_source_codes_for_content_labels(
    content_categories: Optional[tuple[str, ...]] = None,
    content_tags: Optional[tuple[str, ...]] = None,
) -> Optional[frozenset[str]]:
    codes = _db.source_codes_for_content_labels(
        content_categories=list(content_categories) if content_categories else None,
        content_tags=list(content_tags) if content_tags else None,
    )
    if codes is None:
        return None
    return frozenset(codes)


@st.cache_data(ttl=60, show_spinner=False)
def cached_get_document_detail(document_id: int) -> Optional[dict[str, Any]]:
    return _db.get_document_detail(document_id)


@st.cache_data(ttl=60, show_spinner=False)
def cached_get_document_tags(document_id: int, version: int) -> list[Any]:
    return _db.get_document_tags(document_id, version)


# --- Dashboard redesign (additive) ---


@st.cache_data(ttl=120, show_spinner=False)
def cached_list_source_categories() -> list[str]:
    return _db.list_source_categories()


@st.cache_data(ttl=120, show_spinner=False)
def cached_kpis_filtered(
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
    expiring_within_days: int = 90,
) -> dict[str, Any]:
    return _db.get_kpis_filtered(
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
        expiring_within_days=expiring_within_days,
    )


@st.cache_data(ttl=120, show_spinner=False)
def cached_docs_by_jurisdiction_filtered(
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
) -> list[dict[str, Any]]:
    return _db.docs_by_jurisdiction_filtered(
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
    )


@st.cache_data(ttl=120, show_spinner=False)
def cached_docs_by_document_type_filtered(
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
) -> list[dict[str, Any]]:
    return _db.docs_by_document_type_filtered(
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
    )


@st.cache_data(ttl=120, show_spinner=False)
def cached_docs_freshness_buckets(
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
) -> list[dict[str, Any]]:
    return _db.docs_freshness_buckets(
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
    )


@st.cache_data(ttl=60, show_spinner=False)
def cached_docs_expiring_soon(
    within_days: int = 90,
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    return _db.docs_expiring_soon(
        within_days=within_days,
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
        limit=limit,
    )


@st.cache_data(ttl=120, show_spinner=False)
def cached_docs_missing_published_at_by_source(
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
) -> list[dict[str, Any]]:
    return _db.docs_missing_published_at_by_source(
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
    )


@st.cache_data(ttl=120, show_spinner=False)
def cached_docs_validity_windows(
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
    limit: int = 80,
) -> list[dict[str, Any]]:
    return _db.docs_validity_windows(
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
        limit=limit,
    )


@st.cache_data(ttl=120, show_spinner=False)
def cached_coverage_matrix_jurisdiction_type(
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
) -> list[dict[str, Any]]:
    return _db.coverage_matrix_jurisdiction_type(
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
    )


@st.cache_data(ttl=120, show_spinner=False)
def cached_coverage_gap_cells(
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
) -> list[dict[str, Any]]:
    return _db.coverage_gap_cells(
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
    )


@st.cache_data(ttl=120, show_spinner=False)
def cached_sources_without_documents(
    jurisdiction_id: Optional[int] = None,
) -> list[dict[str, Any]]:
    return _db.sources_without_documents(jurisdiction_id=jurisdiction_id)


@st.cache_data(ttl=60, show_spinner=False)
def cached_docs_activity_by_day(
    days: int = 30,
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
) -> list[dict[str, Any]]:
    return _db.docs_activity_by_day(
        days=days,
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
    )


@st.cache_data(ttl=60, show_spinner=False)
def cached_recent_activity_filtered(
    limit: int = 24,
    period_days: Optional[int] = None,
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
) -> list[dict[str, Any]]:
    return _db.recent_document_activity_filtered(
        limit=limit,
        period_days=period_days,
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
    )
