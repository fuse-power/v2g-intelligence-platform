"""Read-only SQLite helpers for the V2G Streamlit UI (Schema v2)."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any, Optional

# Repo-root relative default (run Streamlit from repository root).
_DEFAULT_REL = Path("src") / "database" / "data" / "v2g.sqlite3"


def default_db_path() -> Path:
    """Resolve DATABASE_PATH or the default mock path under src/database/data/."""
    env = os.environ.get("DATABASE_PATH", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    return (Path.cwd() / _DEFAULT_REL).resolve()


def db_exists(path: Optional[Path] = None) -> bool:
    p = path or default_db_path()
    return p.is_file()


def connect(path: Optional[Path] = None) -> sqlite3.Connection:
    """Open a read-only connection. Raises FileNotFoundError if missing."""
    p = path or default_db_path()
    if not p.is_file():
        raise FileNotFoundError(
            f"SQLite database not found at {p}. "
            "Place Schema v2 mock data at src/database/data/v2g.sqlite3 "
            "or set DATABASE_PATH."
        )
    # URI mode=ro avoids accidental writes from the UI.
    uri = p.as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def fetch_all(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def fetch_one(sql: str, params: tuple[Any, ...] = ()) -> Optional[dict[str, Any]]:
    with connect() as conn:
        row = conn.execute(sql, params).fetchone()
    return dict(row) if row else None


def fetch_scalar(sql: str, params: tuple[Any, ...] = ()) -> Any:
    row = fetch_one(sql, params)
    if not row:
        return 0
    return next(iter(row.values()))


# ---------------------------------------------------------------------------
# KPI / overview
# ---------------------------------------------------------------------------


def get_kpis() -> dict[str, int]:
    """Counts for the Overview KPI strip."""
    return {
        "sources": int(fetch_scalar("SELECT COUNT(*) AS n FROM sources")),
        "documents": int(fetch_scalar("SELECT COUNT(*) AS n FROM documents")),
        "versions": int(fetch_scalar("SELECT COUNT(*) AS n FROM document_versions")),
        "time_sensitive": int(
            fetch_scalar(
                "SELECT COUNT(*) AS n FROM documents WHERE is_time_sensitive = 1"
            )
        ),
        "jurisdictions": int(
            fetch_scalar(
                """
                SELECT COUNT(DISTINCT jurisdiction_id) AS n
                FROM documents
                """
            )
        ),
    }


def docs_by_jurisdiction() -> list[dict[str, Any]]:
    """Active-document counts grouped by jurisdiction (for charts)."""
    return fetch_all(
        """
        SELECT
            j.name AS label,
            j.jurisdiction_id,
            COUNT(*) AS count
        FROM v_document_current c
        JOIN jurisdictions j ON j.jurisdiction_id = c.jurisdiction_id
        GROUP BY j.jurisdiction_id, j.name
        ORDER BY count DESC, j.name ASC
        """
    )


def docs_by_content_category() -> list[dict[str, Any]]:
    """Active-version counts by content category (NULL → Uncategorized)."""
    return fetch_all(
        """
        SELECT
            COALESCE(cc.name, 'Uncategorized') AS label,
            c.content_category_id AS category_id,
            COUNT(*) AS count
        FROM v_document_current c
        LEFT JOIN content_categories cc
            ON cc.category_id = c.content_category_id
        GROUP BY c.content_category_id, cc.name
        ORDER BY count DESC, label ASC
        """
    )


def docs_time_sensitive_split() -> list[dict[str, Any]]:
    """Time-sensitive vs not among documents with an active version."""
    return fetch_all(
        """
        SELECT
            CASE
                WHEN c.is_time_sensitive = 1 THEN 'Time-sensitive'
                ELSE 'Not time-sensitive'
            END AS label,
            COUNT(*) AS count
        FROM v_document_current c
        GROUP BY c.is_time_sensitive
        ORDER BY c.is_time_sensitive DESC
        """
    )


# ---------------------------------------------------------------------------
# Sources / filters / documents
# ---------------------------------------------------------------------------


def list_sources() -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT
            s.source_id,
            s.organization,
            s.discovery_url,
            s.rank,
            s.selected_for_mvp,
            s.fetch_method,
            s.resource_area,
            s.owner,
            j.name AS jurisdiction_name,
            j.jurisdiction_id,
            sc.name AS source_category_name
        FROM sources s
        JOIN jurisdictions j ON j.jurisdiction_id = s.jurisdiction_id
        LEFT JOIN source_categories sc
            ON sc.source_category_id = s.source_category_id
        ORDER BY s.rank ASC, s.source_id ASC
        """
    )


def list_jurisdictions() -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT jurisdiction_id, name
        FROM jurisdictions
        ORDER BY name
        """
    )


def list_content_categories() -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT category_id, name
        FROM content_categories
        ORDER BY name
        """
    )


def list_source_ids() -> list[str]:
    rows = fetch_all("SELECT source_id FROM sources ORDER BY source_id")
    return [r["source_id"] for r in rows]


def list_documents(
    source_id: Optional[str] = None,
    jurisdiction_id: Optional[str] = None,
    content_category_id: Optional[str] = None,
    search: Optional[str] = None,
    time_sensitive_only: bool = False,
) -> list[dict[str, Any]]:
    """Documents with active version metadata from v_document_current."""
    clauses: list[str] = []
    params: list[Any] = []

    if source_id:
        clauses.append("c.source_id = ?")
        params.append(source_id)
    if jurisdiction_id:
        clauses.append("c.jurisdiction_id = ?")
        params.append(jurisdiction_id)
    if content_category_id:
        clauses.append("c.content_category_id = ?")
        params.append(content_category_id)
    if time_sensitive_only:
        clauses.append("c.is_time_sensitive = 1")
    if search:
        q = f"%{search.strip()}%"
        clauses.append(
            "(c.title LIKE ? OR c.doc_id LIKE ? OR c.publisher LIKE ? "
            "OR c.source_id LIKE ?)"
        )
        params.extend([q, q, q, q])

    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""

    return fetch_all(
        f"""
        SELECT
            c.doc_id,
            c.source_id,
            c.title,
            c.publisher,
            c.canonical_url,
            c.jurisdiction_id,
            j.name AS jurisdiction_name,
            c.current_version,
            c.status,
            c.published_at,
            c.retrieved_at,
            c.valid_from,
            c.valid_to,
            c.content_category_id,
            cc.name AS content_category_name,
            c.student_category,
            c.is_time_sensitive
        FROM v_document_current c
        JOIN jurisdictions j ON j.jurisdiction_id = c.jurisdiction_id
        LEFT JOIN content_categories cc
            ON cc.category_id = c.content_category_id
        {where}
        ORDER BY c.title ASC
        """,
        tuple(params),
    )


def get_document_detail(doc_id: str) -> Optional[dict[str, Any]]:
    """Active version detail including raw_text and tags."""
    row = fetch_one(
        """
        SELECT
            c.doc_id,
            c.source_id,
            s.organization AS source_organization,
            c.title,
            c.publisher,
            c.canonical_url,
            c.jurisdiction_id,
            j.name AS jurisdiction_name,
            c.current_version,
            c.status,
            c.published_at,
            c.retrieved_at,
            c.valid_from,
            c.valid_to,
            c.content_hash,
            c.content_category_id,
            cc.name AS content_category_name,
            c.student_category,
            c.is_time_sensitive,
            d.content_type,
            d.language,
            v.raw_text,
            v.notes AS version_notes
        FROM v_document_current c
        JOIN documents d ON d.doc_id = c.doc_id
        JOIN document_versions v
          ON v.doc_id = c.doc_id AND v.version = c.current_version
        JOIN sources s ON s.source_id = c.source_id
        JOIN jurisdictions j ON j.jurisdiction_id = c.jurisdiction_id
        LEFT JOIN content_categories cc
            ON cc.category_id = c.content_category_id
        WHERE c.doc_id = ?
        """,
        (doc_id,),
    )
    return row


def get_document_tags(doc_id: str, version: int) -> list[str]:
    rows = fetch_all(
        """
        SELECT t.tag
        FROM document_version_tags dvt
        JOIN tags t ON t.tag_id = dvt.tag_id
        WHERE dvt.doc_id = ? AND dvt.version = ?
        ORDER BY t.tag
        """,
        (doc_id, version),
    )
    return [r["tag"] for r in rows]
