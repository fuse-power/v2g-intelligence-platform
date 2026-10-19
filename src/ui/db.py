"""Read-only SQLite helpers for the V2G Streamlit UI (Schema v3)."""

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
            "Place Schema corpus data at src/database/data/v2g.sqlite3 "
            "or set DATABASE_PATH."
        )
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
        "endpoints": int(fetch_scalar("SELECT COUNT(*) AS n FROM source_endpoints")),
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
            j.jurisdiction_code,
            COUNT(*) AS count
        FROM v_document_current c
        JOIN jurisdictions j ON j.jurisdiction_id = c.jurisdiction_id
        GROUP BY j.jurisdiction_id, j.jurisdiction_code, j.name
        ORDER BY count DESC, j.name ASC
        """
    )


def docs_by_document_type() -> list[dict[str, Any]]:
    """Active-document counts by document_type."""
    return fetch_all(
        """
        SELECT
            c.document_type AS label,
            c.document_type AS document_type,
            COUNT(*) AS count
        FROM v_document_current c
        GROUP BY c.document_type
        ORDER BY count DESC, c.document_type ASC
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


def sources_by_category() -> list[dict[str, Any]]:
    """Source counts by site category (Schema source_categories)."""
    return fetch_all(
        """
        SELECT
            COALESCE(sc.name, 'Uncategorized') AS label,
            COUNT(*) AS count
        FROM sources s
        LEFT JOIN source_categories sc
            ON sc.source_category_id = s.source_category_id
        GROUP BY COALESCE(sc.name, 'Uncategorized')
        ORDER BY count DESC, label ASC
        """
    )


def recent_document_activity(limit: int = 8) -> list[dict[str, Any]]:
    """Recent active documents by published/retrieved date for activity chart."""
    return fetch_all(
        """
        SELECT
            c.title AS label,
            c.doc_code,
            j.name AS jurisdiction_name,
            c.document_type,
            c.published_at,
            c.retrieved_at,
            COALESCE(c.published_at, c.retrieved_at) AS activity_at
        FROM v_document_current c
        JOIN jurisdictions j ON j.jurisdiction_id = c.jurisdiction_id
        WHERE COALESCE(c.published_at, c.retrieved_at) IS NOT NULL
        ORDER BY activity_at DESC
        LIMIT ?
        """,
        (int(limit),),
    )


# ---------------------------------------------------------------------------
# Sources / filters / documents
# ---------------------------------------------------------------------------


def list_sources() -> list[dict[str, Any]]:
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
    return fetch_all(
        """
        SELECT jurisdiction_id, jurisdiction_code, name
        FROM jurisdictions
        ORDER BY name
        """
    )


def list_document_types() -> list[str]:
    rows = fetch_all(
        """
        SELECT DISTINCT document_type
        FROM documents
        ORDER BY document_type
        """
    )
    return [r["document_type"] for r in rows]


def list_source_codes() -> list[str]:
    rows = fetch_all("SELECT source_code FROM sources ORDER BY source_code")
    return [r["source_code"] for r in rows]


def list_documents(
    source_code: Optional[str] = None,
    jurisdiction_id: Optional[int] = None,
    document_type: Optional[str] = None,
    search: Optional[str] = None,
    time_sensitive_only: bool = False,
) -> list[dict[str, Any]]:
    """Documents with active version metadata from v_document_current."""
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
        clauses.append(
            "(c.title LIKE ? OR c.doc_code LIKE ? OR c.publisher LIKE ? "
            "OR c.source_code LIKE ? OR CAST(c.document_id AS TEXT) LIKE ?)"
        )
        params.extend([q, q, q, q, q])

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
        FROM v_document_current c
        JOIN jurisdictions j ON j.jurisdiction_id = c.jurisdiction_id
        {where}
        ORDER BY c.title ASC
        """,
        tuple(params),
    )


def get_document_detail(document_id: int) -> Optional[dict[str, Any]]:
    """Active version detail including raw_text, tags, and endpoint provenance."""
    row = fetch_one(
        """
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
        FROM v_document_current c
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
    return row


def get_document_tags(document_id: int, version: int) -> list[str]:
    rows = fetch_all(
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

# Light V2G domain aliases for stub keyword match (no LLM / fuzzy lib).
_QUERY_SYNONYMS: dict[str, tuple[str, ...]] = {
    "iso 15118": ("iso15118", "vehicle-to-grid", "v2g", "plug and charge"),
    "iso15118": ("iso 15118", "vehicle-to-grid", "v2g"),
    "v2g": ("vehicle-to-grid", "vehicle to grid", "iso 15118", "iso15118"),
    "vehicle-to-grid": ("v2g", "iso 15118", "iso15118"),
    "vehicle to grid": ("v2g", "iso 15118"),
    "ocpp": ("open charge point protocol", "charge point protocol"),
    "open charge point": ("ocpp",),
    "vgi": ("vehicle-grid integration", "vehicle grid integration", "v2g"),
    "funding": ("incentive", "rebate", "grant", "subsidy"),
    "incentive": ("funding", "rebate", "grant"),
    "rebate": ("incentive", "funding"),
    "pilot": ("demonstration", "trial", "demo"),
    "demonstration": ("pilot", "trial"),
    "bc": ("british columbia", "cleanbc"),
    "british columbia": ("bc", "cleanbc"),
    "cleanbc": ("go electric", "british columbia", "bc"),
    "go electric": ("cleanbc",),
    "gif": ("green investment fund", "ontario"),
    "rule 29": ("rule29", "interconnection", "vgi"),
    "rule29": ("rule 29", "interconnection"),
    "interconnection": ("rule 29", "grid connection"),
}


def expand_query_aliases(query: str) -> str:
    """Append synonym tokens when a known V2G alias appears in the question."""
    text = (query or "").strip()
    if not text:
        return text
    lower = text.lower()
    extras: list[str] = []
    for key, alts in _QUERY_SYNONYMS.items():
        if key in lower:
            extras.extend(alts)
    if not extras:
        return text
    add: list[str] = []
    seen_lower = {lower}
    for term in extras:
        t = term.strip()
        if not t or t.lower() in seen_lower or t.lower() in lower:
            continue
        seen_lower.add(t.lower())
        add.append(t)
    if not add:
        return text
    return f"{text} {' '.join(add)}"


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
        clauses.append("(c.valid_from IS NULL OR date(c.valid_from) <= date(?))")
        params.append(as_of)
        clauses.append("(c.valid_to IS NULL OR date(c.valid_to) >= date(?))")
        params.append(as_of)

    tokens: list[str] = []
    if query:
        tokens = [t for t in query.strip().split() if len(t) >= 3][:6]
        if tokens:
            token_parts: list[str] = []
            for tok in tokens:
                like = f"%{tok}%"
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
        FROM v_document_current c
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
    row = fetch_one(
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
    if n == 0:
        return (
            "No documents in the Schema corpus matched your question and filters. "
            "Broaden jurisdiction or clear the as-of filter, then try again."
        )

    lines: list[str] = [
        "Here is a provisional reading of the Schema corpus for your question "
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

    Today: stub answer with inline [n] markers + real Schema v3 citation rows
    (including short excerpts) from mock SQLite.
    Light synonym expansion widens stub keyword match; answer text keeps
    the original question. Later: swap body to call the retriever; keep
    the same return shape.
    """
    expanded = expand_query_aliases(query)
    sources = list_stub_citations(
        query=expanded,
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
        "query_expanded": expanded if expanded != query else None,
    }
