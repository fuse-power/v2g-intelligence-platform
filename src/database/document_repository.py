from __future__ import annotations

import hashlib
import uuid
from typing import Sequence

from .connection import DatabaseConnection, DatabaseCursor
from ..ingestion.document import Document, DocumentVersion


def _execute(
    connection: DatabaseConnection, sql: str, parameters: Sequence[object] = ()
) -> DatabaseCursor:
    cursor = connection.cursor()
    cursor.execute(sql, parameters)
    return cursor


def _document_id(source_id: str, canonical_url: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{source_id}:{canonical_url}"))


def store_document_version(
    connection: DatabaseConnection,
    source_id: str,
    document: Document,
    retrieved_at: str,
    content_type: str,
    etag: str | None = None,
    last_modified_http: str | None = None,
) -> bool:
    """Persist a document and its new version, without committing the transaction."""
    if not document.jurisdiction:
        raise ValueError("Documents must include a jurisdiction before they can be stored.")

    existing_document = _execute(
        connection,
        """
        SELECT doc_id
        FROM documents
        WHERE source_id = ? AND canonical_url = ?
        """,
        (source_id, document.url),
    ).fetchone()
    doc_id = (
        str(existing_document[0])
        if existing_document
        else _document_id(source_id, document.url)
    )
    content_hash = hashlib.sha256(document.content.encode("utf-8")).hexdigest()

    latest_row = _execute(
        connection,
        """
        SELECT version, content_hash, status
        FROM document_versions
        WHERE doc_id = ?
        ORDER BY version DESC
        """,
        (doc_id,),
    ).fetchone()
    latest_version = int(latest_row[0]) if latest_row else None
    previous_hash = str(latest_row[1]) if latest_row else None
    previous_status = str(latest_row[2]) if latest_row else None

    if existing_document:
        _execute(
            connection,
            """
            UPDATE documents
            SET title = ?, publisher = ?, jurisdiction_id = ?, content_type = ?,
                updated_at = ?
            WHERE doc_id = ?
            """,
            (
                document.title,
                document.source,
                document.jurisdiction,
                content_type,
                retrieved_at,
                doc_id,
            ),
        )
    else:
        _execute(
            connection,
            """
            INSERT INTO documents (
                doc_id, source_id, canonical_url, title, publisher, jurisdiction_id,
                content_type, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                doc_id,
                source_id,
                document.url,
                document.title,
                document.source,
                document.jurisdiction,
                content_type,
                retrieved_at,
                retrieved_at,
            ),
        )

    if (
        latest_row
        and previous_hash == content_hash
        and previous_status == "active"
    ):
        return False

    version = (latest_version or 0) + 1
    version_record = DocumentVersion(
        doc_id=doc_id,
        version=version,
        supersedes_version=latest_version,
        published_at=document.published_date or retrieved_at,
        retrieved_at=retrieved_at,
        valid_from=document.published_date or retrieved_at,
        content_hash=content_hash,
        raw_text=document.content,
        created_at=retrieved_at,
        etag=etag,
        last_modified_http=last_modified_http,
    )

    if latest_version is not None:
        _execute(
            connection,
            """
            UPDATE document_versions
            SET status = 'superseded', valid_to = ?
            WHERE doc_id = ? AND version = ? AND status = 'active'
            """,
            (retrieved_at, doc_id, latest_version),
        )

    _execute(
        connection,
        """
        INSERT INTO document_versions (
            doc_id, version, supersedes_version, published_at, retrieved_at,
            valid_from, content_hash, etag, last_modified_http, raw_text,
            status, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            version_record.doc_id,
            version_record.version,
            version_record.supersedes_version,
            version_record.published_at,
            version_record.retrieved_at,
            version_record.valid_from,
            version_record.content_hash,
            version_record.etag,
            version_record.last_modified_http,
            version_record.raw_text,
            version_record.status,
            version_record.created_at,
        ),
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
        INSERT INTO document_change_events (
            doc_id, from_version, to_version, detected_at, change_kind,
            content_hash_before, content_hash_after, summary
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
            f"{content_type} document {change_kind}",
        ),
    )
    return True
