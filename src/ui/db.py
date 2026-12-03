"""Read-only helpers for the V2G Streamlit UI (local mock + Azure view).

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
    "coverage_gap_cells",
    "coverage_matrix_jurisdiction_type",
    "db_exists",
    "db_writable",
    "default_db_path",
    "docs_activity_by_day",
    "docs_by_document_type",
    "docs_by_document_type_filtered",
    "docs_by_jurisdiction",
    "docs_by_jurisdiction_filtered",
    "docs_expiring_soon",
    "docs_freshness_buckets",
    "docs_missing_published_at_by_source",
    "docs_time_sensitive_split",
    "docs_validity_windows",
    "get_document_content_categories",
    "get_document_detail",
    "get_document_tags",
    "get_kpis",
    "get_kpis_filtered",
    "insert_source_with_endpoint",
    "insert_source_with_endpoints",
    "list_document_types",
    "list_documents",
    "list_jurisdictions",
    "list_source_categories",
    "list_source_codes",
    "list_sources",
    "list_stub_citations",
    "recent_document_activity",
    "recent_document_activity_filtered",
    "retrieve_or_stub",
    "source_codes_for_content_labels",
    "sources_by_category",
    "sources_without_documents",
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


def db_writable() -> bool:
    """True when the UI may attempt corpus writes (Azure). Local SQLite is read-only."""
    return bool(use_azure())


def _doc_view() -> str:
    """Qualified (Azure) or unqualified (SQLite) current-document view name."""
    if use_azure():
        return view_sql_name()
    # Local mock view; ignore Azure default dbo.VDocumentCurrent on SQLite.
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
        # Prefer live dbo.Sources so DiscoveryUrl / Rank / MVP are available.
        rows = _safe_all(
            """
            SELECT
                s.SourceId AS source_id,
                s.SourceCode AS source_code,
                s.Organization AS organization,
                s.DiscoveryUrl AS discovery_url,
                s.Rank AS rank,
                CAST(s.SelectedForMvp AS INT) AS selected_for_mvp,
                CAST(NULL AS NVARCHAR(200)) AS resource_area,
                CAST(NULL AS NVARCHAR(200)) AS owner,
                COALESCE(j.Name, CAST(s.JurisdictionId AS VARCHAR(32)))
                    AS jurisdiction_name,
                s.JurisdictionId AS jurisdiction_id,
                COALESCE(j.JurisdictionCode, CAST(s.JurisdictionId AS VARCHAR(32)))
                    AS jurisdiction_code,
                sc.Name AS source_category_name,
                (
                    SELECT COUNT(*)
                    FROM dbo.SourceEndpoints e
                    WHERE e.SourceId = s.SourceId AND e.IsActive = 1
                ) AS active_endpoints
            FROM dbo.Sources s
            LEFT JOIN dbo.Jurisdictions j
                ON j.JurisdictionId = s.JurisdictionId
            LEFT JOIN dbo.SourceCategories sc
                ON sc.SourceCategoryId = s.SourceCategoryId
            ORDER BY s.Rank ASC, s.SourceCode ASC
            """
        )
        if rows:
            return rows
        # Soft fallback when Sources is unavailable: derive from current-doc view.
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
        rows = _safe_all(
            """
            SELECT SourceCode AS source_code
            FROM dbo.Sources
            WHERE SourceCode IS NOT NULL
            ORDER BY SourceCode
            """
        )
        if not rows:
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


# UI fetch-type labels → (IngestionMethod, ContentType) for dbo.SourceEndpoints.
_FETCH_TYPE_MAP: dict[str, tuple[str, str]] = {
    "RSS": ("feed", "xml"),
    "HTML": ("crawl", "html"),
    "PDF": ("crawl", "pdf"),
    "Manual": ("manual_upload", "html"),
}

_JURISDICTION_CODE_PREFIX: dict[int, str] = {
    1: "BC",
    2: "CAN",
    3: "INT",
    4: "CA",
}


def _sanitize_user_error(exc: Exception) -> str:
    """Supervisor-facing message with no connection strings / credentials."""
    text = str(exc).strip() or type(exc).__name__
    lowered = text.lower()
    for needle in ("pwd=", "password=", "pwd:", "password:", "uid=", "user id="):
        if needle in lowered:
            return "The database rejected the write. Check connection settings with the team."
    # Trim long ODBC dumps; keep the useful head.
    if len(text) > 280:
        text = text[:277] + "…"
    return text


def _allocate_source_code(existing: list[str], jurisdiction_id: int) -> str:
    """Next SourceCode for a jurisdiction prefix (e.g. BC-21), else UI-########."""
    import re
    import uuid

    prefix = _JURISDICTION_CODE_PREFIX.get(int(jurisdiction_id), "UI")
    pattern = re.compile(rf"^{re.escape(prefix)}-(\d+)$", re.IGNORECASE)
    max_n = 0
    for code in existing:
        m = pattern.match(str(code or "").strip())
        if m:
            max_n = max(max_n, int(m.group(1)))
    if max_n > 0 or any(
        str(c or "").strip().upper().startswith(f"{prefix}-") for c in existing
    ):
        return f"{prefix}-{max_n + 1:02d}"
    # No prior codes for this prefix — still start at 01 when prefix is known.
    if prefix != "UI":
        return f"{prefix}-01"
    return f"UI-{uuid.uuid4().hex[:8].upper()}"


def insert_source_with_endpoints(
    *,
    organization: str,
    jurisdiction_id: int,
    discovery_url: str,
    endpoints: list[dict[str, Any]],
) -> dict[str, Any]:
    """Insert dbo.Sources then one or more dbo.SourceEndpoints (Azure).

    ``endpoints`` items use keys ``fetch_type`` (required) and optional ``name``.
    Soft-fails when read-only. Returns:
      ok, writable, source_id, endpoint_id, endpoint_ids, endpoint_count,
      source_code, discovery_url, error
    """
    org = (organization or "").strip()
    url = (discovery_url or "").strip()

    result: dict[str, Any] = {
        "ok": False,
        "writable": db_writable(),
        "source_id": None,
        "endpoint_id": None,
        "endpoint_ids": [],
        "endpoint_count": 0,
        "source_code": None,
        "discovery_url": url or None,
        "error": None,
    }

    if not org:
        result["error"] = "Organization is required."
        return result
    if jurisdiction_id is None:
        result["error"] = "Jurisdiction is required."
        return result
    try:
        jid = int(jurisdiction_id)
    except (TypeError, ValueError):
        result["error"] = "Jurisdiction is required."
        return result
    if not url:
        result["error"] = "Discovery URL is required."
        return result
    if not (url.startswith("http://") or url.startswith("https://")):
        result["error"] = "Discovery URL must start with http:// or https://."
        return result

    if not endpoints:
        result["error"] = "Add at least one endpoint (name + fetch type)."
        return result

    prepared: list[tuple[str, str, str]] = []
    for idx, raw in enumerate(endpoints):
        fetch_label = str((raw or {}).get("fetch_type") or "").strip()
        mapped = _FETCH_TYPE_MAP.get(fetch_label)
        if not mapped:
            result["error"] = (
                f"Endpoint {idx + 1}: choose a fetch type — RSS, HTML, PDF, or Manual."
            )
            return result
        ingestion_method, content_type = mapped
        ep_name = str((raw or {}).get("name") or "").strip()
        if not ep_name:
            ep_name = (
                f"{org} — discovery"
                if idx == 0
                else f"{org} — endpoint {idx + 1}"
            )
        prepared.append((ep_name, ingestion_method, content_type))

    if not db_writable():
        result["error"] = (
            "This corpus connection is read-only, so new sources cannot be saved. "
            "Connect to the writable Azure database to add publishers."
        )
        return result

    try:
        from connection import connect
    except Exception as exc:  # noqa: BLE001
        result["error"] = _sanitize_user_error(exc)
        return result

    try:
        existing_codes = list_source_codes()
        source_code = _allocate_source_code(existing_codes, jid)

        with connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO dbo.Sources (
                    SourceCode,
                    Organization,
                    DiscoveryUrl,
                    JurisdictionId,
                    Rank,
                    SelectedForMvp,
                    CreatedAt
                )
                OUTPUT INSERTED.SourceId
                VALUES (?, ?, ?, ?, ?, ?, SYSUTCDATETIME())
                """,
                (
                    source_code,
                    org[:512],
                    url[:2048],
                    jid,
                    99,  # low crawl priority for UI-added publishers
                    0,
                ),
            )
            row = cur.fetchone()
            source_id = int(row[0]) if row else None
            try:
                while cur.nextset():
                    pass
            except Exception:  # noqa: BLE001
                pass
            if source_id is None:
                # Fallback for drivers that ignore OUTPUT without proper setup.
                cur.execute("SELECT CAST(SCOPE_IDENTITY() AS INT)")
                row = cur.fetchone()
                source_id = int(row[0]) if row else None
            if source_id is None:
                try:
                    conn.rollback()
                except Exception:  # noqa: BLE001
                    pass
                result["error"] = "Source insert did not return an id."
                return result

            endpoint_ids: list[int] = []
            for ep_name, ingestion_method, content_type in prepared:
                cur.execute(
                    """
                    INSERT INTO dbo.SourceEndpoints (
                        SourceId,
                        EndpointName,
                        Url,
                        IngestionMethod,
                        ContentType,
                        IsActive
                    )
                    OUTPUT INSERTED.EndpointId
                    VALUES (?, ?, ?, ?, ?, 1)
                    """,
                    (
                        source_id,
                        ep_name[:512],
                        url[:2048],
                        ingestion_method,
                        content_type,
                    ),
                )
                row = cur.fetchone()
                endpoint_id = int(row[0]) if row else None
                try:
                    while cur.nextset():
                        pass
                except Exception:  # noqa: BLE001
                    pass
                if endpoint_id is None:
                    cur.execute("SELECT CAST(SCOPE_IDENTITY() AS INT)")
                    row = cur.fetchone()
                    endpoint_id = int(row[0]) if row else None
                if endpoint_id is None:
                    try:
                        conn.rollback()
                    except Exception:  # noqa: BLE001
                        pass
                    result["error"] = "Endpoint insert did not return an id."
                    return result
                endpoint_ids.append(endpoint_id)

            conn.commit()

        result["ok"] = True
        result["source_id"] = source_id
        result["endpoint_id"] = endpoint_ids[0] if endpoint_ids else None
        result["endpoint_ids"] = endpoint_ids
        result["endpoint_count"] = len(endpoint_ids)
        result["source_code"] = source_code
        result["discovery_url"] = url
        return result
    except Exception as exc:  # noqa: BLE001 — soft-fail for UI
        result["error"] = _sanitize_user_error(exc)
        return result


def insert_source_with_endpoint(
    *,
    organization: str,
    jurisdiction_id: int,
    discovery_url: str,
    fetch_type: str,
    endpoint_name: Optional[str] = None,
) -> dict[str, Any]:
    """Insert dbo.Sources + one dbo.SourceEndpoints row (Azure). Soft-fails when read-only.

    Thin wrapper over :func:`insert_source_with_endpoints` for single-endpoint callers.
    """
    return insert_source_with_endpoints(
        organization=organization,
        jurisdiction_id=jurisdiction_id,
        discovery_url=discovery_url,
        endpoints=[{"fetch_type": fetch_type, "name": endpoint_name}],
    )


def _azure_classification_exists_clause(
    *,
    json_path: str,
    values: list[str],
    params: list[Any],
) -> str:
    """EXISTS filter on ClassificationJson result arrays (categories or tags).

    Soft-safe: callers only pass canonical Isaac codes from labels.json.
    """
    placeholders = ", ".join("?" for _ in values)
    params.extend(values)
    return f"""
        EXISTS (
            SELECT 1
            FROM dbo.DocumentVersions v
            CROSS APPLY OPENJSON(
                JSON_QUERY(v.ClassificationJson, '{json_path}')
            ) WITH (label NVARCHAR(200) '$') j
            WHERE v.DocumentId = c.document_id
              AND v.Version = c.current_version
              AND v.ClassificationJson IS NOT NULL
              AND ISJSON(CAST(v.ClassificationJson AS NVARCHAR(MAX))) = 1
              AND j.label IN ({placeholders})
        )
    """


def list_documents(
    source_code: Optional[str] = None,
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    search: Optional[str] = None,
    time_sensitive_only: bool = False,
    content_categories: Optional[list[str]] = None,
    content_tags: Optional[list[str]] = None,
) -> list[dict[str, Any]]:
    """Documents with active version metadata from the current-doc view.

    ``content_categories`` / ``content_tags`` are Isaac locked labels (any-match
    within each list, AND across lists). Azure filters via ClassificationJson;
    local SQLite soft-ignores these filters (no ClassificationJson on mock).
    """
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

    cats = [c for c in (content_categories or []) if c]
    tags = [t for t in (content_tags or []) if t]

    v_from = _from_current("c")

    if use_azure():
        if cats:
            clauses.append(
                _azure_classification_exists_clause(
                    json_path="$.result.categories",
                    values=cats,
                    params=params,
                )
            )
        if tags:
            clauses.append(
                _azure_classification_exists_clause(
                    json_path="$.result.tags",
                    values=tags,
                    params=params,
                )
            )
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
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

    # Local mock has no ClassificationJson — soft-ignore Isaac filters.
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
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


def source_codes_for_content_labels(
    content_categories: Optional[list[str]] = None,
    content_tags: Optional[list[str]] = None,
) -> Optional[set[str]]:
    """Source codes that have at least one current doc matching Isaac labels.

    Returns None when no Isaac filters are active (caller should not filter).
    Returns empty set when filters are active but nothing matches (soft empty).
    """
    cats = [c for c in (content_categories or []) if c]
    tags = [t for t in (content_tags or []) if t]
    if not cats and not tags:
        return None
    if not use_azure():
        # Mock: no ClassificationJson — soft-fail to empty match set.
        return set()
    rows = list_documents(content_categories=cats or None, content_tags=tags or None)
    return {
        str(r["source_code"])
        for r in rows
        if r.get("source_code") not in (None, "")
    }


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
    """Return Isaac topic tags for a document version when available.

    Azure prefers ClassificationJson ``result.tags`` (canonical snake_case);
    falls back to ``DocumentVersionTags`` topic rows. Soft-fails to [].
    """
    if use_azure():
        row = _safe_one(
            """
            SELECT CAST(ClassificationJson AS NVARCHAR(MAX)) AS classification_json
            FROM dbo.DocumentVersions
            WHERE DocumentId = ? AND Version = ?
            """,
            (int(document_id), int(version)),
        )
        if row and row.get("classification_json"):
            try:
                import json as _json

                envelope = _json.loads(row["classification_json"])
                result = envelope.get("result") if isinstance(envelope, dict) else None
                tags = result.get("tags") if isinstance(result, dict) else None
                if isinstance(tags, list):
                    return [str(t) for t in tags if t]
            except Exception:  # noqa: BLE001
                pass
        rows = _safe_all(
            """
            SELECT t.Tag AS tag
            FROM dbo.DocumentVersionTags dvt
            JOIN dbo.Tags t ON t.TagId = dvt.TagId
            WHERE dvt.DocumentId = ? AND dvt.Version = ?
              AND t.LabelType = 'topic'
            ORDER BY t.Tag
            """,
            (int(document_id), int(version)),
        )
        return [str(r["tag"]) for r in rows if r.get("tag")]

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


def get_document_content_categories(document_id: int, version: int) -> list[str]:
    """Isaac content categories from ClassificationJson; soft-fail to []."""
    if not use_azure():
        return []
    row = _safe_one(
        """
        SELECT CAST(ClassificationJson AS NVARCHAR(MAX)) AS classification_json
        FROM dbo.DocumentVersions
        WHERE DocumentId = ? AND Version = ?
        """,
        (int(document_id), int(version)),
    )
    if not row or not row.get("classification_json"):
        return []
    try:
        import json as _json

        envelope = _json.loads(row["classification_json"])
        result = envelope.get("result") if isinstance(envelope, dict) else None
        cats = result.get("categories") if isinstance(result, dict) else None
        if isinstance(cats, list):
            return [str(c) for c in cats if c]
    except Exception:  # noqa: BLE001
        return []
    return []


# ---------------------------------------------------------------------------
# Ask / citations (stub seam for retrieval)
# ---------------------------------------------------------------------------


def list_stub_citations(
    query: Optional[str] = None,
    jurisdiction_id: Optional[int] = None,
    as_of: Optional[str] = None,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """
    Citation rows for the Ask page.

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

    Live retrieval should keep the same marker convention in answer text.
    """
    n = len(sources)
    corpus = "Azure VDocumentCurrent" if use_azure() else "local mock database"
    if n == 0:
        return (
            f"Retrieval is not connected yet. No documents in the {corpus} "
            "corpus matched your question and filters. Broaden jurisdiction "
            "or clear the as-of filter, then try again."
        )

    lines: list[str] = [
        "Retrieval is not connected yet. Until retrieval lands, here is a "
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
        "windows, then open any row in Documents for full document detail."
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
    Stub seam for retrieval.

    Today: stub answer with inline [n] markers + citation rows from the
    active backend (SQLite mock or Azure VDocumentCurrent).
    Live Ask uses the RAG `ask()` path when available; keep this return shape.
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


# ---------------------------------------------------------------------------
# Dashboard redesign — additive filtered helpers (existing functions unchanged)
# ---------------------------------------------------------------------------


def _dash_filter_clauses(
    *,
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
    alias: str = "c",
) -> tuple[list[str], list[Any]]:
    """Shared WHERE fragments for Dashboard redesign queries only."""
    clauses: list[str] = []
    params: list[Any] = []
    a = alias

    if jurisdiction_id is not None:
        clauses.append(f"{a}.jurisdiction_id = ?")
        params.append(int(jurisdiction_id))
    if document_type:
        clauses.append(f"{a}.document_type = ?")
        params.append(document_type)
    if time_sensitive is True:
        clauses.append(f"{a}.is_time_sensitive = 1")
    elif time_sensitive is False:
        clauses.append(f"({a}.is_time_sensitive = 0 OR {a}.is_time_sensitive IS NULL)")
    if source_category:
        # Azure view has no source_categories — soft-match document_type buckets
        # (same compromise as sources_by_category on Azure).
        if use_azure():
            clauses.append(f"COALESCE({a}.document_type, 'Uncategorized') = ?")
            params.append(source_category)
        else:
            clauses.append(
                "COALESCE(sc.name, 'Uncategorized') = ?"
            )
            params.append(source_category)
    if published_from:
        if use_azure():
            clauses.append(
                f"({a}.published_at IS NOT NULL AND "
                f"CAST({a}.published_at AS DATE) >= CAST(? AS DATE))"
            )
        else:
            clauses.append(
                f"({a}.published_at IS NOT NULL AND "
                f"date({a}.published_at) >= date(?))"
            )
        params.append(str(published_from)[:10])
    if published_to:
        if use_azure():
            clauses.append(
                f"({a}.published_at IS NOT NULL AND "
                f"CAST({a}.published_at AS DATE) <= CAST(? AS DATE))"
            )
        else:
            clauses.append(
                f"({a}.published_at IS NOT NULL AND "
                f"date({a}.published_at) <= date(?))"
            )
        params.append(str(published_to)[:10])
    return clauses, params


def _dash_where(clauses: list[str]) -> str:
    return ("WHERE " + " AND ".join(clauses)) if clauses else ""


def _dash_from_with_category(alias: str = "c") -> str:
    """FROM current docs; SQLite LEFT JOINs source_categories when needed."""
    v_from = _from_current(alias)
    if use_azure():
        return v_from
    return (
        f"{v_from} "
        f"LEFT JOIN sources s ON s.source_id = {alias}.source_id "
        f"LEFT JOIN source_categories sc ON sc.source_category_id = s.source_category_id"
    )


def list_source_categories() -> list[str]:
    """Category names for Dashboard filter (Azure: document_type stand-ins)."""
    if use_azure():
        v_from = _from_current("c")
        rows = _safe_all(
            f"""
            SELECT DISTINCT COALESCE(c.document_type, 'Uncategorized') AS category
            FROM {v_from}
            ORDER BY category ASC
            """
        )
        return [str(r["category"]) for r in rows if r.get("category")]
    rows = _safe_all(
        """
        SELECT DISTINCT COALESCE(sc.name, 'Uncategorized') AS category
        FROM sources s
        LEFT JOIN source_categories sc
            ON sc.source_category_id = s.source_category_id
        ORDER BY category ASC
        """
    )
    return [str(r["category"]) for r in rows if r.get("category")]


def get_kpis_filtered(
    *,
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
    expiring_within_days: int = 90,
) -> dict[str, int]:
    """Five Dashboard KPIs under filters, including Expiring 90d.

    Keys: sources, documents, versions, time_sensitive, expiring_90d.
    """
    clauses, params = _dash_filter_clauses(
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
    )
    where = _dash_where(clauses)
    frm = _dash_from_with_category("c")
    days = max(1, int(expiring_within_days))

    documents = int(
        _safe_scalar(
            f"SELECT COUNT(*) AS n FROM {frm} {where}",
            tuple(params),
            default=0,
        )
    )
    ts_clauses = list(clauses) + ["c.is_time_sensitive = 1"]
    time_sensitive_n = int(
        _safe_scalar(
            f"SELECT COUNT(*) AS n FROM {frm} {_dash_where(ts_clauses)}",
            tuple(params),
            default=0,
        )
    )

    if use_azure():
        sources = int(
            _safe_scalar(
                f"SELECT COUNT(DISTINCT c.source_code) AS n FROM {frm} {where}",
                tuple(params),
                default=0,
            )
        )
        versions = int(
            _safe_scalar(
                f"""
                SELECT COUNT(*) AS n FROM (
                    SELECT DISTINCT c.document_id, c.current_version
                    FROM {frm}
                    {where}
                ) x
                """,
                tuple(params),
                default=0,
            )
        )
        expiring = int(
            _safe_scalar(
                f"""
                SELECT COUNT(*) AS n FROM {frm}
                {_dash_where(
                    clauses
                    + [
                        "c.valid_to IS NOT NULL",
                        "CAST(c.valid_to AS DATE) >= CAST(GETUTCDATE() AS DATE)",
                        "CAST(c.valid_to AS DATE) <= DATEADD(day, ?, CAST(GETUTCDATE() AS DATE))",
                    ]
                )}
                """,
                tuple(list(params) + [days]),
                default=0,
            )
        )
    else:
        sources = int(
            _safe_scalar(
                f"SELECT COUNT(DISTINCT c.source_id) AS n FROM {frm} {where}",
                tuple(params),
                default=0,
            )
        )
        versions = int(
            _safe_scalar(
                f"""
                SELECT COUNT(*) AS n FROM (
                    SELECT DISTINCT c.document_id, c.current_version
                    FROM {frm}
                    {where}
                ) x
                """,
                tuple(params),
                default=0,
            )
        )
        expiring = int(
            _safe_scalar(
                f"""
                SELECT COUNT(*) AS n FROM {frm}
                {_dash_where(
                    clauses
                    + [
                        "c.valid_to IS NOT NULL",
                        "date(c.valid_to) >= date('now')",
                        "date(c.valid_to) <= date('now', ?)",
                    ]
                )}
                """,
                tuple(list(params) + [f"+{days} days"]),
                default=0,
            )
        )

    return {
        "sources": sources,
        "documents": documents,
        "versions": versions,
        "time_sensitive": time_sensitive_n,
        "expiring_90d": expiring,
    }


def docs_by_jurisdiction_filtered(
    *,
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Jurisdiction counts with Dashboard filters."""
    clauses, params = _dash_filter_clauses(
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
    )
    where = _dash_where(clauses)
    frm = _dash_from_with_category("c")
    if use_azure():
        return _safe_all(
            f"""
            SELECT
                {_id_as_text("c.jurisdiction_id")} AS label,
                c.jurisdiction_id,
                {_id_as_text("c.jurisdiction_id")} AS jurisdiction_code,
                COUNT(*) AS count
            FROM {frm}
            {where}
            GROUP BY c.jurisdiction_id
            ORDER BY count DESC, c.jurisdiction_id ASC
            """,
            tuple(params),
        )
    return _safe_all(
        f"""
        SELECT
            COALESCE(j.name, {_id_as_text("c.jurisdiction_id")}) AS label,
            c.jurisdiction_id,
            COALESCE(j.jurisdiction_code, {_id_as_text("c.jurisdiction_id")})
                AS jurisdiction_code,
            COUNT(*) AS count
        FROM {frm}
        LEFT JOIN jurisdictions j ON j.jurisdiction_id = c.jurisdiction_id
        {where}
        GROUP BY c.jurisdiction_id, j.name, j.jurisdiction_code
        ORDER BY count DESC, label ASC
        """,
        tuple(params),
    )


def docs_by_document_type_filtered(
    *,
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Document-type counts with Dashboard filters."""
    clauses, params = _dash_filter_clauses(
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
    )
    where = _dash_where(clauses)
    frm = _dash_from_with_category("c")
    return _safe_all(
        f"""
        SELECT
            COALESCE(c.document_type, 'Unknown') AS label,
            c.document_type,
            COUNT(*) AS count
        FROM {frm}
        {where}
        GROUP BY c.document_type
        ORDER BY count DESC, label ASC
        """,
        tuple(params),
    )


def docs_freshness_buckets(
    *,
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Age-band counts on COALESCE(retrieved_at, published_at)."""
    clauses, params = _dash_filter_clauses(
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
    )
    where = _dash_where(clauses)
    frm = _dash_from_with_category("c")
    if use_azure():
        bucket = """
            CASE
                WHEN COALESCE(c.retrieved_at, c.published_at) IS NULL THEN 'Unknown'
                WHEN DATEDIFF(day, CAST(COALESCE(c.retrieved_at, c.published_at) AS DATE),
                     CAST(GETUTCDATE() AS DATE)) <= 1 THEN 'Last 24h'
                WHEN DATEDIFF(day, CAST(COALESCE(c.retrieved_at, c.published_at) AS DATE),
                     CAST(GETUTCDATE() AS DATE)) <= 7 THEN 'Last 7d'
                WHEN DATEDIFF(day, CAST(COALESCE(c.retrieved_at, c.published_at) AS DATE),
                     CAST(GETUTCDATE() AS DATE)) <= 30 THEN 'Last 30d'
                ELSE 'Older'
            END
        """
    else:
        bucket = """
            CASE
                WHEN COALESCE(c.retrieved_at, c.published_at) IS NULL THEN 'Unknown'
                WHEN julianday('now') - julianday(COALESCE(c.retrieved_at, c.published_at))
                     <= 1 THEN 'Last 24h'
                WHEN julianday('now') - julianday(COALESCE(c.retrieved_at, c.published_at))
                     <= 7 THEN 'Last 7d'
                WHEN julianday('now') - julianday(COALESCE(c.retrieved_at, c.published_at))
                     <= 30 THEN 'Last 30d'
                ELSE 'Older'
            END
        """
    return _safe_all(
        f"""
        SELECT
            {bucket} AS label,
            {bucket} AS bucket,
            COUNT(*) AS count
        FROM {frm}
        {where}
        GROUP BY {bucket}
        ORDER BY
            CASE {bucket}
                WHEN 'Last 24h' THEN 1
                WHEN 'Last 7d' THEN 2
                WHEN 'Last 30d' THEN 3
                WHEN 'Older' THEN 4
                ELSE 5
            END
        """,
        tuple(params),
    )


def docs_expiring_soon(
    *,
    within_days: int = 90,
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    """Docs with valid_to in [today, today+N] for Freshness tables / KPI."""
    days = max(1, int(within_days))
    lim = max(1, min(int(limit), 500))
    clauses, params = _dash_filter_clauses(
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
    )
    frm = _dash_from_with_category("c")
    if use_azure():
        exp_clauses = clauses + [
            "c.valid_to IS NOT NULL",
            "CAST(c.valid_to AS DATE) >= CAST(GETUTCDATE() AS DATE)",
            "CAST(c.valid_to AS DATE) <= DATEADD(day, ?, CAST(GETUTCDATE() AS DATE))",
        ]
        params_x = list(params) + [days]
        return _safe_all(
            f"""
            SELECT TOP ({lim})
                c.document_id,
                c.doc_code,
                COALESCE(c.title, c.doc_code, '(untitled)') AS title,
                c.source_code,
                c.publisher,
                c.jurisdiction_id,
                {_id_as_text("c.jurisdiction_id")} AS jurisdiction_name,
                c.document_type,
                c.valid_from,
                c.valid_to,
                c.published_at,
                c.retrieved_at,
                c.is_time_sensitive
            FROM {frm}
            {_dash_where(exp_clauses)}
            ORDER BY c.valid_to ASC, c.title ASC
            """,
            tuple(params_x),
        )
    exp_clauses = clauses + [
        "c.valid_to IS NOT NULL",
        "date(c.valid_to) >= date('now')",
        "date(c.valid_to) <= date('now', ?)",
    ]
    params_x = list(params) + [f"+{days} days"]
    return _safe_all(
        f"""
        SELECT
            c.document_id,
            c.doc_code,
            COALESCE(c.title, c.doc_code, '(untitled)') AS title,
            c.source_code,
            c.publisher,
            c.jurisdiction_id,
            COALESCE(j.name, {_id_as_text("c.jurisdiction_id")}) AS jurisdiction_name,
            c.document_type,
            c.valid_from,
            c.valid_to,
            c.published_at,
            c.retrieved_at,
            c.is_time_sensitive
        FROM {frm}
        LEFT JOIN jurisdictions j ON j.jurisdiction_id = c.jurisdiction_id
        {_dash_where(exp_clauses)}
        ORDER BY c.valid_to ASC, c.title ASC
        LIMIT ?
        """,
        tuple(params_x + [lim]),
    )


def docs_missing_published_at_by_source(
    *,
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Publishers with docs missing published_at (quality / freshness signal)."""
    clauses, params = _dash_filter_clauses(
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
    )
    clauses = list(clauses) + ["c.published_at IS NULL"]
    where = _dash_where(clauses)
    frm = _dash_from_with_category("c")
    return _safe_all(
        f"""
        SELECT
            COALESCE(c.source_code, '(unknown)') AS label,
            COALESCE(c.source_code, '(unknown)') AS source_code,
            MAX(c.publisher) AS publisher,
            COUNT(*) AS count
        FROM {frm}
        {where}
        GROUP BY c.source_code
        ORDER BY count DESC, label ASC
        """,
        tuple(params),
    )


def docs_validity_windows(
    *,
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
    limit: int = 80,
) -> list[dict[str, Any]]:
    """Rows for Freshness validity Gantt (valid_from / valid_to)."""
    lim = max(1, min(int(limit), 200))
    clauses, params = _dash_filter_clauses(
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
    )
    # Prefer rows that have at least one validity bound.
    clauses = list(clauses) + [
        "(c.valid_from IS NOT NULL OR c.valid_to IS NOT NULL)"
    ]
    where = _dash_where(clauses)
    frm = _dash_from_with_category("c")
    if use_azure():
        return _safe_all(
            f"""
            SELECT TOP ({lim})
                c.document_id,
                c.doc_code,
                COALESCE(c.title, c.doc_code, '(untitled)') AS label,
                c.jurisdiction_id,
                {_id_as_text("c.jurisdiction_id")} AS jurisdiction_name,
                c.document_type,
                c.valid_from,
                c.valid_to,
                c.is_time_sensitive
            FROM {frm}
            {where}
            ORDER BY c.valid_to ASC, c.title ASC
            """,
            tuple(params),
        )
    return _safe_all(
        f"""
        SELECT
            c.document_id,
            c.doc_code,
            COALESCE(c.title, c.doc_code, '(untitled)') AS label,
            c.jurisdiction_id,
            COALESCE(j.name, {_id_as_text("c.jurisdiction_id")}) AS jurisdiction_name,
            c.document_type,
            c.valid_from,
            c.valid_to,
            c.is_time_sensitive
        FROM {frm}
        LEFT JOIN jurisdictions j ON j.jurisdiction_id = c.jurisdiction_id
        {where}
        ORDER BY c.valid_to ASC, c.title ASC
        LIMIT ?
        """,
        tuple(list(params) + [lim]),
    )


def coverage_matrix_jurisdiction_type(
    *,
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Jurisdiction x document_type counts for Coverage heatmap."""
    clauses, params = _dash_filter_clauses(
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
    )
    where = _dash_where(clauses)
    frm = _dash_from_with_category("c")
    if use_azure():
        return _safe_all(
            f"""
            SELECT
                c.jurisdiction_id,
                {_id_as_text("c.jurisdiction_id")} AS jurisdiction_label,
                COALESCE(c.document_type, 'Unknown') AS document_type,
                COUNT(*) AS count
            FROM {frm}
            {where}
            GROUP BY c.jurisdiction_id, c.document_type
            ORDER BY c.jurisdiction_id ASC, document_type ASC
            """,
            tuple(params),
        )
    return _safe_all(
        f"""
        SELECT
            c.jurisdiction_id,
            COALESCE(j.name, {_id_as_text("c.jurisdiction_id")}) AS jurisdiction_label,
            COALESCE(c.document_type, 'Unknown') AS document_type,
            COUNT(*) AS count
        FROM {frm}
        LEFT JOIN jurisdictions j ON j.jurisdiction_id = c.jurisdiction_id
        {where}
        GROUP BY c.jurisdiction_id, j.name, c.document_type
        ORDER BY jurisdiction_label ASC, document_type ASC
        """,
        tuple(params),
    )


def coverage_gap_cells(
    *,
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Zero cells in the full jurisdiction x type grid (Coverage callouts)."""
    matrix = coverage_matrix_jurisdiction_type(
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
    )
    # Build observed pairs; then compare to cartesian of seen labels under filters.
    juris = list_jurisdictions()
    types = list_document_types()
    if document_type:
        types = [t for t in types if t == document_type]
    if jurisdiction_id is not None:
        juris = [
            j
            for j in juris
            if int(j.get("jurisdiction_id") or -1) == int(jurisdiction_id)
        ]
    observed = {
        (int(r["jurisdiction_id"]), str(r.get("document_type") or "Unknown"))
        for r in matrix
        if r.get("jurisdiction_id") is not None
    }
    gaps: list[dict[str, Any]] = []
    for j in juris:
        try:
            jid = int(j["jurisdiction_id"])
        except (TypeError, ValueError, KeyError):
            continue
        jlabel = str(
            j.get("name") or j.get("jurisdiction_code") or jid
        )
        for dt in types or ["Unknown"]:
            key = (jid, str(dt))
            if key not in observed:
                gaps.append(
                    {
                        "jurisdiction_id": jid,
                        "jurisdiction_label": jlabel,
                        "document_type": dt,
                        "count": 0,
                    }
                )
    return gaps


def sources_without_documents(
    *,
    jurisdiction_id: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Sources with zero rows in the current-doc view (Coverage)."""
    if use_azure():
        # View only exposes sources that already have docs — soft empty.
        return []
    clauses = [
        """
        NOT EXISTS (
            SELECT 1 FROM v_document_current c
            WHERE c.source_id = s.source_id
        )
        """
    ]
    params: list[Any] = []
    if jurisdiction_id is not None:
        clauses.append("s.jurisdiction_id = ?")
        params.append(int(jurisdiction_id))
    return _safe_all(
        f"""
        SELECT
            s.source_id,
            s.source_code,
            s.organization AS label,
            s.jurisdiction_id,
            j.name AS jurisdiction_name
        FROM sources s
        JOIN jurisdictions j ON j.jurisdiction_id = s.jurisdiction_id
        WHERE {" AND ".join(clauses)}
        ORDER BY s.source_code ASC
        """,
        tuple(params),
    )


def docs_activity_by_day(
    *,
    days: int = 30,
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Daily activity counts for Activity sparkline (retrieved/published)."""
    n_days = max(1, min(int(days), 365))
    clauses, params = _dash_filter_clauses(
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
    )
    frm = _dash_from_with_category("c")
    if use_azure():
        day_clauses = clauses + [
            "COALESCE(c.retrieved_at, c.published_at) IS NOT NULL",
            "CAST(COALESCE(c.retrieved_at, c.published_at) AS DATE) >= "
            "DATEADD(day, ?, CAST(GETUTCDATE() AS DATE))",
        ]
        params_x = list(params) + [-n_days]
        return _safe_all(
            f"""
            SELECT
                CAST(CAST(COALESCE(c.retrieved_at, c.published_at) AS DATE) AS VARCHAR(10))
                    AS activity_day,
                COUNT(*) AS count
            FROM {frm}
            {_dash_where(day_clauses)}
            GROUP BY CAST(COALESCE(c.retrieved_at, c.published_at) AS DATE)
            ORDER BY activity_day ASC
            """,
            tuple(params_x),
        )
    day_clauses = clauses + [
        "COALESCE(c.retrieved_at, c.published_at) IS NOT NULL",
        "date(COALESCE(c.retrieved_at, c.published_at)) >= date('now', ?)",
    ]
    params_x = list(params) + [f"-{n_days} days"]
    return _safe_all(
        f"""
        SELECT
            date(COALESCE(c.retrieved_at, c.published_at)) AS activity_day,
            COUNT(*) AS count
        FROM {frm}
        {_dash_where(day_clauses)}
        GROUP BY date(COALESCE(c.retrieved_at, c.published_at))
        ORDER BY activity_day ASC
        """,
        tuple(params_x),
    )


def recent_document_activity_filtered(
    *,
    limit: int = 24,
    period_days: Optional[int] = None,
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    time_sensitive: Optional[bool] = None,
    source_category: Optional[str] = None,
    published_from: Optional[str] = None,
    published_to: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Activity scatter rows with Dashboard filters (original helper untouched)."""
    lim = max(1, min(int(limit), 200))
    clauses, params = _dash_filter_clauses(
        jurisdiction_id=jurisdiction_id,
        document_type=document_type,
        time_sensitive=time_sensitive,
        source_category=source_category,
        published_from=published_from,
        published_to=published_to,
    )
    if period_days is not None:
        d = max(1, int(period_days))
        if use_azure():
            clauses = list(clauses) + [
                "COALESCE(c.retrieved_at, c.published_at) IS NOT NULL",
                "CAST(COALESCE(c.retrieved_at, c.published_at) AS DATE) >= "
                "DATEADD(day, ?, CAST(GETUTCDATE() AS DATE))",
            ]
            params = list(params) + [-d]
        else:
            clauses = list(clauses) + [
                "COALESCE(c.retrieved_at, c.published_at) IS NOT NULL",
                "date(COALESCE(c.retrieved_at, c.published_at)) >= date('now', ?)",
            ]
            params = list(params) + [f"-{d} days"]
    where = _dash_where(clauses)
    frm = _dash_from_with_category("c")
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
                c.jurisdiction_id,
                c.document_type,
                c.doc_code,
                c.document_id,
                c.source_code
            FROM {frm}
            {where}
            ORDER BY COALESCE(c.retrieved_at, c.published_at) DESC, c.title ASC
            """,
            tuple(params),
        )
    return _safe_all(
        f"""
        SELECT
            COALESCE(c.title, c.doc_code, '(untitled)') AS label,
            COALESCE(c.retrieved_at, c.published_at) AS activity_at,
            COALESCE(j.name, j.jurisdiction_code, 'Unknown') AS jurisdiction_name,
            c.jurisdiction_id,
            c.document_type,
            c.doc_code,
            c.document_id,
            c.source_code
        FROM {frm}
        LEFT JOIN jurisdictions j ON j.jurisdiction_id = c.jurisdiction_id
        {where}
        ORDER BY COALESCE(c.retrieved_at, c.published_at) DESC, c.title ASC
        LIMIT ?
        """,
        tuple(list(params) + [lim]),
    )

