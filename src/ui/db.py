"""Read-only helpers for the V2G Streamlit UI (Schema v3 + Azure view).

Fetch/connect live in ``connection.py``. This module keeps the same public
API as the SQLite ask-kit ``db.py`` so Dashboard / pages need no other edits.

When ``use_azure()`` is true, queries hit ``view_sql_name()`` (default
``dbo.VDocumentCurrent``) with PascalCase → snake_case ``AS`` aliases so UI
dict keys stay snake_case. Tables that may be missing on Azure soft-fail to
0 / empty lists, or are derived from the view where possible.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

from connection import (
    backend_label,
    fetch_all,
    fetch_one,
    fetch_scalar,
    use_azure,
    view_sql_name,
)

# Re-export for Dashboard / pages that import from db.
__all__ = [
    "backend_label",
    "db_exists",
    "default_db_path",
    "docs_by_document_type",
    "docs_by_jurisdiction",
    "docs_time_sensitive_split",
    "get_document_detail",
    "get_document_tags",
    "get_kpis",
    "list_document_types",
    "list_documents",
    "list_jurisdictions",
    "list_source_codes",
    "list_sources",
    "list_stub_citations",
    "recent_document_activity",
    "retrieve_or_stub",
    "sources_by_category",
    "use_azure",
    "view_sql_name",
]

# Azure dbo.VDocumentCurrent is PascalCase; UI expects snake_case keys.
_AZURE_VIEW_SELECT = """
    DocumentId AS document_id,
    DocCode AS doc_code,
    SourceId AS source_id,
    SourceCode AS source_code,
    EndpointId AS endpoint_id,
    CanonicalUrl AS canonical_url,
    Title AS title,
    Publisher AS publisher,
    JurisdictionId AS jurisdiction_id,
    DocumentType AS document_type,
    BlobStoragePath AS blob_storage_path,
    IsTimeSensitive AS is_time_sensitive,
    CurrentVersion AS current_version,
    Status AS status,
    PublishedAt AS published_at,
    RetrievedAt AS retrieved_at,
    ValidFrom AS valid_from,
    ValidTo AS valid_to,
    ContentHash AS content_hash
"""


def default_db_path() -> Path:
    """Resolve DATABASE_PATH or the default mock path under src/database/data/."""
    env = os.environ.get("DATABASE_PATH", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    return (Path.cwd() / Path("src") / "database" / "data" / "v2g.sqlite3").resolve()


def db_exists(path: Optional[Path] = None) -> bool:
    """True when Azure is configured, or when the SQLite file exists."""
    if use_azure():
        return True
    p = path or default_db_path()
    return p.is_file()


def _doc_view() -> str:
    """Qualified (Azure) or unqualified (SQLite) current-document view name."""
    if use_azure():
        return view_sql_name()
    # Mock Schema v3 view; ignore Azure default dbo.VDocumentCurrent on SQLite.
    raw = os.environ.get("V2G_CURRENT_DOC_VIEW", "").strip()
    if raw:
        leaf = raw.split(".")[-1]
        if leaf.lower() not in {"vdocumentcurrent"}:
            return leaf
    return "v_document_current"


def _from_current(alias: str = "c") -> str:
    """FROM fragment with snake_case columns exposed as ``alias``."""
    v = _doc_view()
    if use_azure():
        return f"(SELECT {_AZURE_VIEW_SELECT} FROM {v}) {alias}"
    return f"{v} {alias}"


def _safe_scalar(sql: str, params: tuple[Any, ...] = (), default: Any = 0) -> Any:
    try:
        return fetch_scalar(sql, params)
    except Exception:  # noqa: BLE001 — Azure may lack SQLite-only tables
        return default


def _safe_all(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    try:
        return fetch_all(sql, params)
    except Exception:  # noqa: BLE001
        return []


def _safe_one(sql: str, params: tuple[Any, ...] = ()) -> Optional[dict[str, Any]]:
    try:
        return fetch_one(sql, params)
    except Exception:  # noqa: BLE001
        return None


def _id_as_text(expr: str) -> str:
    if use_azure():
        return f"CAST({expr} AS VARCHAR(32))"
    return f"CAST({expr} AS TEXT)"


def _date_le(col: str, param_placeholder: str = "?") -> str:
    if use_azure():
        return f"({col} IS NULL OR CAST({col} AS DATE) <= CAST({param_placeholder} AS DATE))"
    return f"({col} IS NULL OR date({col}) <= date({param_placeholder}))"


def _date_ge(col: str, param_placeholder: str = "?") -> str:
    if use_azure():
        return f"({col} IS NULL OR CAST({col} AS DATE) >= CAST({param_placeholder} AS DATE))"
    return f"({col} IS NULL OR date({col}) >= date({param_placeholder}))"


# ---------------------------------------------------------------------------
# KPI / overview
# ---------------------------------------------------------------------------


def get_kpis() -> dict[str, int]:
    """Counts for the Overview KPI strip."""
    v_from = _from_current("c")

    documents = int(
        _safe_scalar(f"SELECT COUNT(*) AS n FROM {v_from}", default=0)
    )
    time_sensitive = int(
        _safe_scalar(
            f"SELECT COUNT(*) AS n FROM {v_from} WHERE c.is_time_sensitive = 1",
            default=0,
        )
    )
    jurisdictions = int(
        _safe_scalar(
            f"SELECT COUNT(DISTINCT c.jurisdiction_id) AS n FROM {v_from}",
            default=0,
        )
    )

    if use_azure():
        sources = int(
            _safe_scalar(
                f"SELECT COUNT(DISTINCT c.source_code) AS n FROM {v_from}",
                default=0,
            )
        )
        endpoints = int(
            _safe_scalar(
                f"SELECT COUNT(DISTINCT c.endpoint_id) AS n FROM {v_from}",
                default=0,
            )
        )
        # No document_versions table assumed; distinct (doc, version) pairs.
        versions = int(
            _safe_scalar(
                f"""
                SELECT COUNT(*) AS n FROM (
                    SELECT DISTINCT c.document_id, c.current_version
                    FROM {v_from}
                ) x
                """,
                default=0,
            )
        )
        return {
            "sources": sources,
            "documents": documents,
            "versions": versions,
            "endpoints": endpoints,
            "time_sensitive": time_sensitive,
            "jurisdictions": jurisdictions,
        }

    return {
        "sources": int(_safe_scalar("SELECT COUNT(*) AS n FROM sources")),
        "documents": documents
        or int(_safe_scalar("SELECT COUNT(*) AS n FROM documents")),
        "versions": int(
            _safe_scalar("SELECT COUNT(*) AS n FROM document_versions")
        ),
        "endpoints": int(
            _safe_scalar("SELECT COUNT(*) AS n FROM source_endpoints")
        ),
        "time_sensitive": time_sensitive
        or int(
            _safe_scalar(
                "SELECT COUNT(*) AS n FROM documents WHERE is_time_sensitive = 1"
            )
        ),
        "jurisdictions": jurisdictions
        or int(
            _safe_scalar(
                """
                SELECT COUNT(DISTINCT jurisdiction_id) AS n
                FROM documents
                """
            )
        ),
    }


def docs_by_jurisdiction() -> list[dict[str, Any]]:
    """Active-document counts grouped by jurisdiction (for charts)."""
    v_from = _from_current("c")
    if use_azure():
        return _safe_all(
            f"""
            SELECT
                {_id_as_text("c.jurisdiction_id")} AS label,
                c.jurisdiction_id,
                {_id_as_text("c.jurisdiction_id")} AS jurisdiction_code,
                COUNT(*) AS count
            FROM {v_from}
            GROUP BY c.jurisdiction_id
            ORDER BY count DESC, c.jurisdiction_id ASC
            """
        )
    return fetch_all(
        f"""
        SELECT
            j.name AS label,
            j.jurisdiction_id,
            j.jurisdiction_code,
            COUNT(*) AS count
        FROM {v_from}
        JOIN jurisdictions j ON j.jurisdiction_id = c.jurisdiction_id
        GROUP BY j.jurisdiction_id, j.jurisdiction_code, j.name
        ORDER BY count DESC, j.name ASC
        """
    )


def docs_by_document_type() -> list[dict[str, Any]]:
    """Active-document counts by document_type."""
    v_from = _from_current("c")
    return _safe_all(
        f"""
        SELECT
            c.document_type AS label,
            c.document_type AS document_type,
            COUNT(*) AS count
        FROM {v_from}
        GROUP BY c.document_type
        ORDER BY count DESC, c.document_type ASC
        """
    )


def docs_time_sensitive_split() -> list[dict[str, Any]]:
    """Time-sensitive vs not among documents with an active version."""
    v_from = _from_current("c")
    return _safe_all(
        f"""
        SELECT
            CASE
                WHEN c.is_time_sensitive = 1 THEN 'Time-sensitive'
                ELSE 'Not time-sensitive'
            END AS label,
            COUNT(*) AS count
        FROM {v_from}
        GROUP BY c.is_time_sensitive
        ORDER BY c.is_time_sensitive DESC
        """
    )


def sources_by_category() -> list[dict[str, Any]]:
    """Source counts by site-type category (Dashboard bar chart).

    SQLite joins ``source_categories``. Azure has no that table on the view, so
    we soft-derive buckets from ``document_type`` (still ``category`` / ``count``
    / ``label`` keys for Plotly).
    """
    if use_azure():
        v_from = _from_current("c")
        return _safe_all(
            f"""
            SELECT
                COALESCE(c.document_type, 'Unknown') AS category,
                COALESCE(c.document_type, 'Unknown') AS label,
                COUNT(*) AS count,
                COUNT(*) AS n
            FROM {v_from}
            GROUP BY c.document_type
            ORDER BY count DESC, category ASC
            """
        )
    rows = _safe_all(
        """
        SELECT
            COALESCE(sc.name, 'Uncategorized') AS category,
            COALESCE(sc.name, 'Uncategorized') AS label,
            COUNT(*) AS count,
            COUNT(*) AS n
        FROM sources s
        LEFT JOIN source_categories sc
            ON sc.source_category_id = s.source_category_id
        GROUP BY sc.source_category_id, sc.name
        ORDER BY count DESC, category ASC
        """
    )
    return rows


def recent_document_activity(limit: int = 8) -> list[dict[str, Any]]:
    """Most recently retrieved active documents (Dashboard scatter).

    Dashboard ``_activity_chart`` requires keys: ``label``, ``activity_at``,
    ``jurisdiction_name``, ``document_type``, ``doc_code``.
    """
    lim = max(1, min(int(limit), 100))
    v_from = _from_current("c")
    if use_azure():
        return _safe_all(
            f"""
            SELECT TOP ({lim})
                COALESCE(c.title, c.doc_code, '(untitled)') AS label,
                COALESCE(c.retrieved_at, c.published_at) AS activity_at,
                COALESCE(
                    {_id_as_text("c.jurisdiction_id")},
                    'Unknown'
                ) AS jurisdiction_name,
                c.document_type,
                c.doc_code
            FROM {v_from}
            ORDER BY COALESCE(c.retrieved_at, c.published_at) DESC, c.title ASC
            """
        )
    return _safe_all(
        f"""
        SELECT
            COALESCE(c.title, c.doc_code, '(untitled)') AS label,
            COALESCE(c.retrieved_at, c.published_at) AS activity_at,
            COALESCE(j.name, j.jurisdiction_code, 'Unknown') AS jurisdiction_name,
            c.document_type,
            c.doc_code
        FROM {v_from}
        LEFT JOIN jurisdictions j ON j.jurisdiction_id = c.jurisdiction_id
        ORDER BY COALESCE(c.retrieved_at, c.published_at) DESC, c.title ASC
        LIMIT ?
        """,
        (lim,),
    )


# ---------------------------------------------------------------------------
# Sources / filters / documents
# ---------------------------------------------------------------------------


def list_sources() -> list[dict[str, Any]]:
    if use_azure():
        v_from = _from_current("c")
        return _safe_all(
            f"""
            SELECT
                c.source_id,
                c.source_code,
                MAX(c.publisher) AS organization,
                CAST(NULL AS NVARCHAR(500)) AS discovery_url,
                CAST(NULL AS INT) AS rank,
                CAST(NULL AS INT) AS selected_for_mvp,
                CAST(NULL AS NVARCHAR(200)) AS resource_area,
                CAST(NULL AS NVARCHAR(200)) AS owner,
                {_id_as_text("c.jurisdiction_id")} AS jurisdiction_name,
                c.jurisdiction_id,
                {_id_as_text("c.jurisdiction_id")} AS jurisdiction_code,
                CAST(NULL AS NVARCHAR(200)) AS source_category_name,
                COUNT(DISTINCT c.endpoint_id) AS active_endpoints
            FROM {v_from}
            GROUP BY c.source_id, c.source_code, c.jurisdiction_id
            ORDER BY c.source_code ASC
            """
        )
    return fetch_all(
        """
        SELECT
            s.source_id,
            s.source_code,
            s.organization,
            s.discovery_url,
            s.rank,
            s.selected_for_mvp,
            s.resource_area,
            s.owner,
            j.name AS jurisdiction_name,
            j.jurisdiction_id,
            j.jurisdiction_code,
            sc.name AS source_category_name,
            (
                SELECT COUNT(*) FROM source_endpoints e
                WHERE e.source_id = s.source_id AND e.is_active = 1
            ) AS active_endpoints
        FROM sources s
        JOIN jurisdictions j ON j.jurisdiction_id = s.jurisdiction_id
        LEFT JOIN source_categories sc
            ON sc.source_category_id = s.source_category_id
        ORDER BY s.rank ASC, s.source_code ASC
        """
    )


def list_jurisdictions() -> list[dict[str, Any]]:
    if use_azure():
        v_from = _from_current("c")
        return _safe_all(
            f"""
            SELECT DISTINCT
                c.jurisdiction_id,
                {_id_as_text("c.jurisdiction_id")} AS jurisdiction_code,
                {_id_as_text("c.jurisdiction_id")} AS name
            FROM {v_from}
            WHERE c.jurisdiction_id IS NOT NULL
            ORDER BY c.jurisdiction_id
            """
        )
    return fetch_all(
        """
        SELECT jurisdiction_id, jurisdiction_code, name
        FROM jurisdictions
        ORDER BY name
        """
    )


def list_document_types() -> list[str]:
    v_from = _from_current("c")
    if use_azure():
        rows = _safe_all(
            f"""
            SELECT DISTINCT c.document_type AS document_type
            FROM {v_from}
            WHERE c.document_type IS NOT NULL
            ORDER BY c.document_type
            """
        )
        return [r["document_type"] for r in rows if r.get("document_type")]
    rows = fetch_all(
        """
        SELECT DISTINCT document_type
        FROM documents
        ORDER BY document_type
        """
    )
    return [r["document_type"] for r in rows]


def list_source_codes() -> list[str]:
    if use_azure():
        v_from = _from_current("c")
        rows = _safe_all(
            f"""
            SELECT DISTINCT c.source_code AS source_code
            FROM {v_from}
            WHERE c.source_code IS NOT NULL
            ORDER BY c.source_code
            """
        )
        return [r["source_code"] for r in rows if r.get("source_code")]
    rows = fetch_all("SELECT source_code FROM sources ORDER BY source_code")
    return [r["source_code"] for r in rows]


def list_documents(
    source_code: Optional[str] = None,
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    search: Optional[str] = None,
    time_sensitive_only: bool = False,
) -> list[dict[str, Any]]:
    """Documents with active version metadata from the current-doc view."""
    clauses: list[str] = []
    params: list[Any] = []

    if source_code:
        clauses.append("c.source_code = ?")
        params.append(source_code)
    if jurisdiction_id is not None:
        clauses.append("c.jurisdiction_id = ?")
        params.append(int(jurisdiction_id))
    if document_type:
        clauses.append("c.document_type = ?")
        params.append(document_type)
    if time_sensitive_only:
        clauses.append("c.is_time_sensitive = 1")
    if search:
        q = f"%{search.strip()}%"
        id_cast = _id_as_text("c.document_id")
        clauses.append(
            "(c.title LIKE ? OR c.doc_code LIKE ? OR c.publisher LIKE ? "
            f"OR c.source_code LIKE ? OR {id_cast} LIKE ?)"
        )
        params.extend([q, q, q, q, q])

    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    v_from = _from_current("c")

    if use_azure():
        return _safe_all(
            f"""
            SELECT
                c.document_id,
                c.doc_code,
                c.source_id,
                c.source_code,
                c.endpoint_id,
                c.title,
                c.publisher,
                c.canonical_url,
                c.jurisdiction_id,
                {_id_as_text("c.jurisdiction_id")} AS jurisdiction_name,
                {_id_as_text("c.jurisdiction_id")} AS jurisdiction_code,
                c.document_type,
                c.blob_storage_path,
                c.current_version,
                c.status,
                c.published_at,
                c.retrieved_at,
                c.valid_from,
                c.valid_to,
                c.is_time_sensitive
            FROM {v_from}
            {where}
            ORDER BY c.title ASC
            """,
            tuple(params),
        )

    return fetch_all(
        f"""
        SELECT
            c.document_id,
            c.doc_code,
            c.source_id,
            c.source_code,
            c.endpoint_id,
            c.title,
            c.publisher,
            c.canonical_url,
            c.jurisdiction_id,
            j.name AS jurisdiction_name,
            j.jurisdiction_code,
            c.document_type,
            c.blob_storage_path,
            c.current_version,
            c.status,
            c.published_at,
            c.retrieved_at,
            c.valid_from,
            c.valid_to,
            c.is_time_sensitive
        FROM {v_from}
        JOIN jurisdictions j ON j.jurisdiction_id = c.jurisdiction_id
        {where}
        ORDER BY c.title ASC
        """,
        tuple(params),
    )


def get_document_detail(document_id: int) -> Optional[dict[str, Any]]:
    """Active version detail; Azure returns view columns only (no raw_text)."""
    v_from = _from_current("c")
    if use_azure():
        return _safe_one(
            f"""
            SELECT
                c.document_id,
                c.doc_code,
                c.source_id,
                c.source_code,
                c.publisher AS source_organization,
                c.endpoint_id,
                CAST(NULL AS NVARCHAR(200)) AS endpoint_name,
                c.canonical_url AS endpoint_url,
                CAST(NULL AS NVARCHAR(100)) AS ingestion_method,
                CAST(NULL AS NVARCHAR(100)) AS endpoint_content_type,
                c.title,
                c.publisher,
                c.canonical_url,
                c.jurisdiction_id,
                {_id_as_text("c.jurisdiction_id")} AS jurisdiction_name,
                {_id_as_text("c.jurisdiction_id")} AS jurisdiction_code,
                c.document_type,
                c.blob_storage_path,
                c.current_version,
                c.status,
                c.published_at,
                c.retrieved_at,
                c.valid_from,
                c.valid_to,
                c.content_hash,
                c.is_time_sensitive,
                CAST(NULL AS NVARCHAR(32)) AS language,
                CAST(NULL AS NVARCHAR(MAX)) AS raw_text,
                CAST(NULL AS NVARCHAR(MAX)) AS version_notes
            FROM {v_from}
            WHERE c.document_id = ?
            """,
            (int(document_id),),
        )

    return fetch_one(
        f"""
        SELECT
            c.document_id,
            c.doc_code,
            c.source_id,
            c.source_code,
            s.organization AS source_organization,
            c.endpoint_id,
            e.endpoint_name,
            e.url AS endpoint_url,
            e.ingestion_method,
            e.content_type AS endpoint_content_type,
            c.title,
            c.publisher,
            c.canonical_url,
            c.jurisdiction_id,
            j.name AS jurisdiction_name,
            j.jurisdiction_code,
            c.document_type,
            c.blob_storage_path,
            c.current_version,
            c.status,
            c.published_at,
            c.retrieved_at,
            c.valid_from,
            c.valid_to,
            c.content_hash,
            c.is_time_sensitive,
            d.language,
            v.raw_text,
            v.notes AS version_notes
        FROM {v_from}
        JOIN documents d ON d.document_id = c.document_id
        JOIN document_versions v
          ON v.document_id = c.document_id AND v.version = c.current_version
        JOIN sources s ON s.source_id = c.source_id
        JOIN source_endpoints e ON e.endpoint_id = c.endpoint_id
        JOIN jurisdictions j ON j.jurisdiction_id = c.jurisdiction_id
        WHERE c.document_id = ?
        """,
        (int(document_id),),
    )


def get_document_tags(document_id: int, version: int) -> list[str]:
    if use_azure():
        return []
    rows = _safe_all(
        """
        SELECT t.tag
        FROM document_version_tags dvt
        JOIN tags t ON t.tag_id = dvt.tag_id
        WHERE dvt.document_id = ? AND dvt.version = ?
        ORDER BY t.tag
        """,
        (int(document_id), int(version)),
    )
    return [r["tag"] for r in rows]


# ---------------------------------------------------------------------------
# Ask / citations (Task 5 stub; Task 4 swaps retrieve_or_stub)
# ---------------------------------------------------------------------------


def list_stub_citations(
    query: Optional[str] = None,
    jurisdiction_id: Optional[int] = None,
    as_of: Optional[str] = None,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """
    Schema v3 citation rows for the Ask page.

    Filters by optional jurisdiction and as-of date (valid_from / valid_to).
    Soft-matches query tokens against title / publisher / doc_code / tags.
    Sorted by published_at desc for the stub (relevance later).
    """
    clauses: list[str] = []
    params: list[Any] = []

    if jurisdiction_id is not None:
        clauses.append("c.jurisdiction_id = ?")
        params.append(int(jurisdiction_id))

    if as_of:
        clauses.append(_date_le("c.valid_from"))
        params.append(as_of)
        clauses.append(_date_ge("c.valid_to"))
        params.append(as_of)

    tokens: list[str] = []
    if query:
        tokens = [t for t in query.strip().split() if len(t) >= 3][:6]
        if tokens:
            token_parts: list[str] = []
            for tok in tokens:
                like = f"%{tok}%"
                if use_azure():
                    token_parts.append(
                        "("
                        "c.title LIKE ? OR c.publisher LIKE ? OR c.doc_code LIKE ? "
                        "OR c.source_code LIKE ? OR c.document_type LIKE ?"
                        ")"
                    )
                    params.extend([like, like, like, like, like])
                else:
                    token_parts.append(
                        "("
                        "c.title LIKE ? OR c.publisher LIKE ? OR c.doc_code LIKE ? "
                        "OR c.source_code LIKE ? OR c.document_type LIKE ? OR EXISTS ("
                        "  SELECT 1 FROM document_version_tags dvt "
                        "  JOIN tags t ON t.tag_id = dvt.tag_id "
                        "  WHERE dvt.document_id = c.document_id "
                        "    AND dvt.version = c.current_version "
                        "    AND t.tag LIKE ?"
                        ")"
                        ")"
                    )
                    params.extend([like, like, like, like, like, like])
            clauses.append("(" + " OR ".join(token_parts) + ")")

    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    lim = max(1, min(int(limit), 20))
    v_from = _from_current("c")

    if use_azure():
        # TOP must be a literal; lim is clamped to 1..20 above.
        rows = _safe_all(
            f"""
            SELECT TOP ({lim})
                c.document_id,
                c.doc_code,
                c.source_id,
                c.source_code,
                c.endpoint_id,
                c.title,
                c.publisher,
                c.canonical_url,
                c.jurisdiction_id,
                {_id_as_text("c.jurisdiction_id")} AS jurisdiction_name,
                {_id_as_text("c.jurisdiction_id")} AS jurisdiction_code,
                c.document_type,
                c.blob_storage_path,
                c.current_version AS version,
                c.status,
                c.published_at,
                c.retrieved_at,
                c.valid_from,
                c.valid_to,
                c.is_time_sensitive
            FROM {v_from}
            {where}
            ORDER BY c.published_at DESC, c.title ASC
            """,
            tuple(params),
        )
    else:
        rows = fetch_all(
            f"""
            SELECT
                c.document_id,
                c.doc_code,
                c.source_id,
                c.source_code,
                c.endpoint_id,
                c.title,
                c.publisher,
                c.canonical_url,
                c.jurisdiction_id,
                j.name AS jurisdiction_name,
                j.jurisdiction_code,
                c.document_type,
                c.blob_storage_path,
                c.current_version AS version,
                c.status,
                c.published_at,
                c.retrieved_at,
                c.valid_from,
                c.valid_to,
                c.is_time_sensitive
            FROM {v_from}
            JOIN jurisdictions j ON j.jurisdiction_id = c.jurisdiction_id
            {where}
            ORDER BY c.published_at DESC, c.title ASC
            LIMIT ?
            """,
            tuple(params + [lim]),
        )

    if not rows and tokens:
        return list_stub_citations(
            query=None,
            jurisdiction_id=jurisdiction_id,
            as_of=as_of,
            limit=limit,
        )

    for i, row in enumerate(rows, start=1):
        row["cite_n"] = i
        tags = get_document_tags(int(row["document_id"]), int(row["version"]))
        row["tags"] = tags
        cats: list[str] = []
        if row.get("document_type"):
            cats.append(str(row["document_type"]))
        row["categories"] = cats
        row["excerpt"] = _excerpt_for_doc(int(row["document_id"]), int(row["version"]))

    return rows


def _excerpt_for_doc(document_id: int, version: int, max_chars: int = 220) -> str:
    """Short skimmable snippet from active raw_text (Ask source rows)."""
    if use_azure():
        return ""
    row = _safe_one(
        """
        SELECT raw_text
        FROM document_versions
        WHERE document_id = ? AND version = ?
        """,
        (int(document_id), int(version)),
    )
    if not row:
        return ""
    text = (row.get("raw_text") or "").strip()
    if not text:
        return ""
    flat = " ".join(text.split())
    if len(flat) <= max_chars:
        return flat
    cut = flat[: max_chars - 1].rsplit(" ", 1)[0]
    return cut.rstrip(".,;:") + "…"


def _stub_answer_with_inline_cites(
    query: str, sources: list[dict[str, Any]]
) -> str:
    """
    Plant inline [n] markers in stub prose so Ask can render .v2g-cite spans.

    Task 4 RAG should keep the same marker convention in answer text.
    """
    n = len(sources)
    corpus = "Azure VDocumentCurrent" if use_azure() else "mock Schema v3"
    if n == 0:
        return (
            f"RAG is not connected yet (Task 4). No documents in the {corpus} "
            "corpus matched your question and filters. Broaden jurisdiction "
            "or clear the as-of filter, then try again."
        )

    lines: list[str] = [
        "RAG is not connected yet (Task 4). Until retrieval lands, here is a "
        f"provisional reading of the {corpus} corpus for your question "
        f"({n} source{'s' if n != 1 else ''}):"
    ]
    for src in sources:
        cite = int(src.get("cite_n") or 0)
        title = str(src.get("title") or "Untitled").strip()
        juris = str(
            src.get("jurisdiction_name") or src.get("jurisdiction_code") or "—"
        ).strip()
        publisher = str(src.get("publisher") or "—").strip()
        lines.append(
            f"{title} ({publisher}, {juris}) is a dated match from the "
            f"corpus [{cite}]."
        )
    lines.append(
        "Inspect the Sources list below for published / retrieved / validity "
        "windows, then open any row in Documents for full TimelyRAG metadata."
    )
    q = (query or "").strip()
    if q:
        lines.append(f'Question received: “{q}”.')
    return " ".join(lines)


def retrieve_or_stub(
    query: str,
    *,
    jurisdiction_id: Optional[int] = None,
    as_of: Optional[str] = None,
    limit: int = 5,
) -> dict[str, Any]:
    """
    Seam for Task 4 RAG.

    Today: stub answer with inline [n] markers + citation rows from the
    active backend (SQLite mock or Azure VDocumentCurrent).
    Later: swap body to call the retriever; keep the same return shape.
    """
    sources = list_stub_citations(
        query=query,
        jurisdiction_id=jurisdiction_id,
        as_of=as_of,
        limit=limit,
    )
    answer = _stub_answer_with_inline_cites(query, sources)
    return {
        "mode": "stub",
        "answer": answer,
        "sources": sources,
        "query": query,
    }
