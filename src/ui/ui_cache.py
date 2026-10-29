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
) -> list[dict[str, Any]]:
    return _db.list_documents(
        source_code=source_code,
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        search=search,
        time_sensitive_only=time_sensitive_only,
    )


@st.cache_data(ttl=60, show_spinner=False)
def cached_get_document_detail(document_id: int) -> Optional[dict[str, Any]]:
    return _db.get_document_detail(document_id)


@st.cache_data(ttl=60, show_spinner=False)
def cached_get_document_tags(document_id: int, version: int) -> list[Any]:
    return _db.get_document_tags(document_id, version)
