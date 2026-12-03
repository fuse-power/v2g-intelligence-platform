"""Document read/write helpers over an Azure SQL (or local SQL Server) connection.

Used by ingestion (RSS / PDF) to plan versions, insert documents, and persist
editions. Not used by the Streamlit UI read path (``src/ui/db.py``).
"""

from __future__ import annotations

import hashlib
import uuid
from typing import Sequence

from .connection import DatabaseConnection, DatabaseCursor
from ..ingestion.document import Document, DocumentVersion


def _execute(
    connection: DatabaseConnection,
    sql: str,
    parameters: Sequence[object] = (),
    input_sizes: Sequence[tuple[int, int, int] | None] | None = None,
) -> DatabaseCursor:
    cursor = connection.cursor()
    if input_sizes is not None:
        set_input_sizes = getattr(cursor, "setinputsizes", None)
        if set_input_sizes is None:
            raise TypeError("The database cursor does not support input-size binding.")
        set_input_sizes(input_sizes)
    cursor.execute(sql, parameters)
    return cursor


def _doc_code(endpoint_id: int, canonical_url: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{endpoint_id}:{canonical_url}"))


def _normalized_title(title: str) -> str:
    return " ".join(title.split()).casefold()


def plan_document_version(
    connection: DatabaseConnection,
    endpoint_id: int,
    document: Document,
    filename: str | None = None,
) -> tuple[str, int | None]:
    """Return duplicate/new/new_version and the version to use for a blob."""
    import re
    from pathlib import Path

    content_hash = hashlib.sha256(document.content.encode("utf-8")).hexdigest()
    rows = _execute(
        connection,
        "SELECT DocumentId, Title, BlobStoragePath FROM Documents WHERE EndpointId = ?",
        (endpoint_id,),
    ).fetchall()
    document_id = None
    if filename:
        normalized_filename = Path(filename).stem.casefold()
        for row in rows:
            blob_path = str(row[2] or "")
            blob_filename = Path(blob_path.replace("\\", "/")).stem.casefold()
            blob_filename = re.sub(r"_v\d+$", "", blob_filename)
            if blob_filename == normalized_filename:
                document_id = int(row[0])
                break
    if document_id is None:
        document_id = next(
            (
                int(row[0])
                for row in rows
                if _normalized_title(str(row[1])) == _normalized_title(document.title)
            ),
            None,
        )
    if document_id is None:
        return "new", 1

    latest_row = _execute(
        connection,
        """
        SELECT Version, ContentHash, Status
        FROM DocumentVersions
        WHERE DocumentId = ?
        ORDER BY Version DESC
        """,
        (document_id,),
    ).fetchone()
    if latest_row and latest_row[1] == content_hash and latest_row[2] == "active":
        return "duplicate", None
    return "new_version", (int(latest_row[0]) if latest_row else 0) + 1


def _sql_server_input_sizes(
    parameters: Sequence[object],
) -> list[tuple[int, int, int] | None]:
    import pyodbc

    input_sizes: list[tuple[int, int, int] | None] = []
    for value in parameters:
        if isinstance(value, str):
            size = len(value.encode("utf-16-le")) // 2
            if size > 4000:
                raise ValueError("SQL Server text parameters must be chunked at 4000 UTF-16 code units.")
            input_sizes.append((pyodbc.SQL_WVARCHAR, max(1, size), 0))
        else:
            input_sizes.append(None)
    return input_sizes


def store_document_version(
    connection: DatabaseConnection,
    endpoint_id: int,
    document: Document,
    retrieved_at: str,
    etag: str | None = None,
    last_modified_http: str | None = None,
    classification_confidence: float | None = None,
    notes: str | None = None,
    blob_storage_path: str | None = None,
) -> bool:
    """Persist a document and its new version, without committing the transaction."""
    if document.document_type not in {"article", "news", "event", "policy"}:
        raise ValueError(f"Unsupported document type: {document.document_type}")
    doc_code = _doc_code(endpoint_id, document.url)
    existing_document = None
    title_rows = _execute(
        connection,
        "SELECT DocumentId, Title FROM Documents WHERE EndpointId = ?",
        (endpoint_id,),
    ).fetchall()
    title_document_id = next(
        (
            int(row[0])
            for row in title_rows
            if _normalized_title(str(row[1])) == _normalized_title(document.title)
        ),
        None,
    )
    if title_document_id is not None:
        existing_document = (title_document_id,)
    else:
        existing_document = _execute(
            connection,
            """
            SELECT DocumentId
            FROM Documents
            WHERE DocCode = ?
            """,
            (doc_code,),
        ).fetchone()
    doc_id = int(existing_document[0]) if existing_document else None
    content_hash = hashlib.sha256(document.content.encode("utf-8")).hexdigest()

    latest_row = (
        _execute(
            connection,
            """
            SELECT Version, ContentHash, Status
            FROM DocumentVersions
            WHERE DocumentId = ?
            ORDER BY Version DESC
            """,
            (doc_id,),
        ).fetchone()
        if doc_id is not None
        else None
    )
    latest_version = int(latest_row[0]) if latest_row else None
    previous_hash = str(latest_row[1]) if latest_row else None
    previous_status = str(latest_row[2]) if latest_row else None

    if existing_document:
        _execute(
            connection,
            """
            UPDATE Documents
            SET Title = ?, Publisher = ?, UpdatedAt = ?,
                BlobStoragePath = COALESCE(?, BlobStoragePath)
            WHERE DocumentId = ?
            """,
            (
                document.title,
                document.publisher,
                retrieved_at,
                blob_storage_path,
                doc_id,
            ),
        )
    else:
        _execute(
            connection,
            """
            INSERT INTO Documents (
                DocCode, EndpointId, CanonicalUrl, Title, Publisher, DocumentType,
                BlobStoragePath, CreatedAt, UpdatedAt
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                doc_code,
                endpoint_id,
                document.url,
                document.title,
                document.publisher,
                document.document_type,
                blob_storage_path,
                retrieved_at,
                retrieved_at,
            ),
        )
        doc_id = int(
            _execute(
                connection,
                "SELECT DocumentId FROM Documents WHERE DocCode = ?",
                (doc_code,),
            ).fetchone()[0]
        )
    if doc_id is None:
        raise RuntimeError("Document insert completed without returning a DocumentId.")

    if (
        latest_row
        and previous_hash == content_hash
        and previous_status == "active"
    ):
        return False

    version = (latest_version or 0) + 1
    version_record = DocumentVersion(
        document_id=doc_id,
        version=version,
        supersedes_version=latest_version,
        published_at=document.published_date or retrieved_at,
        retrieved_at=retrieved_at,
        valid_from=document.effective_date or document.published_date or retrieved_at,
        content_hash=content_hash,
        raw_text=document.content,
        created_at=retrieved_at,
        etag=etag,
        last_modified_http=last_modified_http,
        classification_confidence=classification_confidence,
        notes=notes,
    )
    raw_text_expression = "?"
    raw_text_parts = (version_record.raw_text,)
    is_pyodbc = type(connection).__module__.split(".", maxsplit=1)[0] == "pyodbc"
    if is_pyodbc and len(version_record.raw_text.encode("utf-16-le")) // 2 > 4000:
        raw_text_parts = tuple(
            version_record.raw_text[index : index + 2000]
            for index in range(0, len(version_record.raw_text), 2000)
        )
        raw_text_expression = "CAST(? AS NVARCHAR(MAX))" + "".join(
            " + CAST(? AS NVARCHAR(4000))" for _ in raw_text_parts[1:]
        )

    if latest_version is not None:
        _execute(
            connection,
            """
            UPDATE DocumentVersions
            SET Status = 'superseded', ValidTo = ?
            WHERE DocumentId = ? AND Version = ? AND Status = 'active'
            """,
            (retrieved_at, doc_id, latest_version),
        )

    version_parameters: tuple[object, ...] = (
        version_record.document_id,
        version_record.version,
        version_record.supersedes_version,
        version_record.published_at,
        version_record.retrieved_at,
        version_record.valid_from,
        version_record.content_hash,
        version_record.etag,
        version_record.last_modified_http,
        *raw_text_parts,
        version_record.status,
        version_record.created_at,
        version_record.classification_confidence,
        version_record.notes,
    )
    input_sizes = _sql_server_input_sizes(version_parameters) if is_pyodbc else None

    _execute(
        connection,
        f"""
        INSERT INTO DocumentVersions (
            DocumentId, Version, SupersedesVersion, PublishedAt, RetrievedAt,
            ValidFrom, ContentHash, Etag, LastModifiedHttp, RawText,
            Status, CreatedAt, ClassificationConfidence, Notes
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, {raw_text_expression}, ?, ?, ?, ?)
        """,
        version_parameters,
        input_sizes=input_sizes,
    )
    if latest_version is None:
        change_kind = "created"
    elif previous_status == "withdrawn":
        change_kind = "restored"
    else:
        change_kind = "updated"
    _execute(
        connection,
        """
        INSERT INTO DocumentChangeEvents (
            DocumentId, FromVersion, ToVersion, DetectedAt, ChangeKind,
            ContentHashBefore, ContentHashAfter, Summary
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            doc_id,
            latest_version,
            version,
            retrieved_at,
            change_kind,
            previous_hash,
            content_hash,
            f"{document.document_type} document {change_kind}",
        ),
    )
    return True
