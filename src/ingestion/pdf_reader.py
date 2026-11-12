from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

from pypdf import PdfReader

from ..database.connection import DatabaseConnection
from ..database.document_repository import plan_document_version, store_document_version
from .document import Document
from .pdf_blob_uploader import upload_pdf_blobs
from .pdf_ocr import extract_pdf_ocr_text


_DATE_PATTERNS = (
    (re.compile(r"\b(20\d{2})-(\d{1,2})-(\d{1,2})\b"), "%Y-%m-%d"),
    (
        re.compile(
            r"\b(January|February|March|April|May|June|July|August|September|"
            r"October|November|December)\s+(\d{1,2}),?\s+(20\d{2})\b",
            re.IGNORECASE,
        ),
        "%B %d %Y",
    ),
    (
        re.compile(
            r"\b(\d{1,2})\s+(January|February|March|April|May|June|July|August|"
            r"September|October|November|December)\s+(20\d{2})\b",
            re.IGNORECASE,
        ),
        "%d %B %Y",
    ),
)
_EFFECTIVE_LABEL = re.compile(r"\beffective(?:\s+date|\s+as\s+of)?\s*[:\-]?", re.IGNORECASE)


@dataclass(frozen=True)
class ExtractedPdf:
    title: str
    content: str
    published_date: str | None
    effective_date: str | None


def _first_date(text: str) -> str | None:
    for pattern, date_format in _DATE_PATTERNS:
        for match in pattern.finditer(text):
            value = " ".join(match.groups())
            try:
                if date_format == "%Y-%m-%d":
                    parsed = date.fromisoformat(value)
                else:
                    parsed = datetime.strptime(value, date_format).date()
            except ValueError:
                continue
            return parsed.isoformat()
    return None


def _first_page_title(
    first_page: str,
    metadata_title: str | None,
    webpage_title: str | None,
    fallback: str,
) -> str:
    lines = first_page.splitlines()
    for index, line in enumerate(lines):
        match = re.match(r"^\s*(?:re|subject|title)\s*:\s*(.*)$", line, re.IGNORECASE)
        if not match:
            continue
        title_parts = [match.group(1).strip()] if match.group(1).strip() else []
        for continuation in lines[index + 1 :]:
            continuation = continuation.strip()
            if not continuation or re.match(r"^(?:dear|sincerely|respectfully)\b", continuation, re.I):
                break
            title_parts.append(continuation)
        title = " ".join(" ".join(title_parts).split())
        if title:
            return title

    if metadata_title and metadata_title.strip():
        return metadata_title.strip()
    if webpage_title and webpage_title.strip():
        return webpage_title.strip()

    fallback_title = re.sub(r"[+_]+", " ", Path(fallback).stem).strip()
    if not fallback_title:
        raise ValueError("Could not determine a title for the PDF.")
    return fallback_title


def extract_pdf(
    pdf_path: str | Path,
    webpage_title: str | None = None,
    webpage_published_date: str | None = None,
) -> ExtractedPdf:
    """Extract selectable text and first-page title/publication/effective dates."""
    path = Path(pdf_path)
    if not path.is_file():
        raise FileNotFoundError(f"PDF file does not exist: {path}")
    if path.suffix.lower() != ".pdf":
        raise ValueError(f"Expected a PDF file, got: {path.name}")

    reader = PdfReader(path)
    page_text = [(page.extract_text() or "") for page in reader.pages]
    try:
        ocr_page_text = extract_pdf_ocr_text(path)
    except RuntimeError as error:
        ocr_page_text = []
        if not any(text.strip() for text in page_text):
            raise ValueError(f"No selectable text found in {path.name}; OCR unavailable: {error}") from error
    page_text = [
        "\n\n".join(part for part in (text.strip(), ocr_text.strip()) if part)
        for text, ocr_text in zip(
            page_text,
            ocr_page_text if len(ocr_page_text) == len(page_text) else [""] * len(page_text),
            strict=True,
        )
    ]
    content = "\n\n".join(text.strip() for text in page_text if text.strip()).strip()
    if not content:
        raise ValueError(f"No selectable text or OCR text found in {path.name}.")

    first_page = page_text[0] if page_text else ""
    title = _first_page_title(
        first_page,
        str(reader.metadata.title) if reader.metadata and reader.metadata.title else None,
        webpage_title,
        path.name,
    )
    published_date = _first_date(first_page)
    if published_date is None and reader.metadata:
        try:
            metadata_date = reader.metadata.creation_date
        except (TypeError, ValueError):
            metadata_date = None
        if isinstance(metadata_date, datetime):
            published_date = metadata_date.date().isoformat()
    if published_date is None:
        published_date = webpage_published_date
    effective_match = _EFFECTIVE_LABEL.search(first_page)
    effective_date = (
        _first_date(first_page[effective_match.end() : effective_match.end() + 120])
        if effective_match
        else None
    )
    return ExtractedPdf(
        title=title,
        content=content,
        published_date=published_date,
        effective_date=effective_date,
    )


def _blob_name(endpoint_name: str, filename: str) -> str:
    endpoint_folder = re.sub(r"\s+", "-", endpoint_name.strip())
    endpoint_folder = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", endpoint_folder)
    endpoint_folder = endpoint_folder.strip(" .")
    safe_filename = Path(filename.replace("\\", "/")).name
    safe_filename = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", safe_filename).strip(" .")
    if not endpoint_folder or not safe_filename:
        raise ValueError("Endpoint name and PDF filename must be non-empty.")
    return f"{endpoint_folder}/{safe_filename}"


def _versioned_blob_name(endpoint_name: str, filename: str, version: int) -> str:
    blob_name = _blob_name(endpoint_name, filename)
    folder, safe_filename = blob_name.rsplit("/", 1)
    pdf_name = Path(safe_filename)
    return f"{folder}/{pdf_name.stem}_v{version}{pdf_name.suffix}"


def _record_endpoint_status(
    connection_factory: Callable[[], DatabaseConnection],
    endpoint_status: Sequence[tuple[str, bool, str | None, int]],
) -> None:
    if not endpoint_status:
        return
    with closing(connection_factory()) as connection:
        try:
            cursor = connection.cursor()
            cursor.executemany(
                """
                UPDATE SourceEndpoints
                SET LastFetchedAt = ?, LastFetchIsSuccessful = ?, LastFetchError = ?
                WHERE EndpointId = ?
                """,
                endpoint_status,
            )
            connection.commit()
        except Exception:
            connection.rollback()
            raise


def _persist_pdf_documents(
    connection_factory: Callable[[], DatabaseConnection],
    documents: Sequence[tuple[int, Document, str, str, str | None]],
    endpoint_status: Sequence[tuple[str, bool, str | None, int]],
) -> int:
    versions_added = 0
    with closing(connection_factory()) as connection:
        try:
            for endpoint_id, document, retrieved_at, blob_path, notes in documents:
                versions_added += store_document_version(
                    connection,
                    endpoint_id,
                    document,
                    retrieved_at,
                    notes=notes,
                    blob_storage_path=blob_path,
                )
            if endpoint_status:
                cursor = connection.cursor()
                cursor.executemany(
                    """
                    UPDATE SourceEndpoints
                    SET LastFetchedAt = ?, LastFetchIsSuccessful = ?, LastFetchError = ?
                    WHERE EndpointId = ?
                    """,
                    endpoint_status,
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
    return versions_added


def ingest_pdf_file(
    connection: DatabaseConnection,
    pdf_path: str | Path,
    endpoint_id: int,
    document_type: str = "policy",
    title_override: str | None = None,
    canonical_url: str | None = None,
    retrieved_at: str | None = None,
    notes: str | None = None,
    blob_storage_path: str | None = None,
) -> bool:
    """Extract and persist one PDF using an existing source and controlled metadata."""
    path = Path(pdf_path)
    extracted = extract_pdf(path)
    if title_override is not None and not title_override.strip():
        raise ValueError("title_override cannot be empty.")
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT e.EndpointName, s.Organization
            FROM SourceEndpoints AS e
            JOIN Sources AS s ON s.SourceId = e.SourceId
            WHERE e.EndpointId = ?
              AND e.ContentType = 'pdf'
              AND e.IsActive = 1
            """,
            (endpoint_id,),
        )
        endpoint_row = cursor.fetchone()
        if not endpoint_row:
            raise ValueError(f"Unknown or inactive PDF endpoint_id: {endpoint_id}")

        timestamp = retrieved_at or (
            datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        )
        document = Document(
            title=title_override.strip() if title_override else extracted.title,
            url=canonical_url or path.resolve().as_uri(),
            content=extracted.content,
            publisher=str(endpoint_row[1]),
            published_date=extracted.published_date,
            effective_date=extracted.effective_date,
            document_type=document_type,
        )
        note_parts = [notes] if notes else []
        if extracted.published_date is None:
            note_parts.append("Publication date was not found on the first page.")
        if extracted.effective_date is None:
            note_parts.append("No explicit effective date was found on the first page.")
        if canonical_url is None:
            note_parts.append(
                "No public PDF URL was provided; canonical_url is the local file URI."
            )

        added = store_document_version(
            connection,
            endpoint_id,
            document,
            timestamp,
            notes=" ".join(note_parts) or None,
            blob_storage_path=blob_storage_path,
        )
        connection.commit()
        return added
    except Exception:
        connection.rollback()
        raise


def ingest_pdf_directory(
    connection_factory: Callable[[], DatabaseConnection],
    endpoint_id: int,
    pdf_directory: str | Path | None = None,
) -> int:
    """Upload, extract, and persist PDFs from the local directory."""
    from .pdf_blob_uploader import _DEFAULT_PDF_DIRECTORY

    source_directory = (
        Path(pdf_directory) if pdf_directory is not None else _DEFAULT_PDF_DIRECTORY
    )
    if not source_directory.is_dir():
        raise FileNotFoundError(f"PDF directory does not exist: {source_directory}")
    pdf_paths = sorted(
        (
            path
            for path in source_directory.iterdir()
            if path.is_file() and path.suffix.lower() == ".pdf"
        ),
        key=lambda path: path.name.lower(),
    )
    if not pdf_paths:
        return 0

    with closing(connection_factory()) as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT e.EndpointName, s.Organization
            FROM SourceEndpoints AS e
            JOIN Sources AS s ON s.SourceId = e.SourceId
            WHERE e.EndpointId = ?
              AND e.ContentType = 'pdf'
              AND e.IsActive = 1
            """,
            (endpoint_id,),
        )
        endpoint = cursor.fetchone()
    if not endpoint:
        raise ValueError(
            f"Unknown or inactive manual PDF endpoint_id: {endpoint_id}"
        )

    retrieved_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )
    fetch_timestamp = (
        datetime.now(timezone.utc)
        .replace(tzinfo=None)
        .isoformat(timespec="milliseconds")
    )
    endpoint_status = [(fetch_timestamp, True, None, endpoint_id)]
    documents: list[tuple[int, Document, str, str, str | None]] = []
    try:
        uploads: list[tuple[Path, str]] = []
        seen_content: dict[str, set[str]] = {}
        batch_versions: dict[str, int] = {}
        for pdf_path in pdf_paths:
            canonical_url = pdf_path.resolve().as_uri()
            extracted = extract_pdf(pdf_path)
            document = Document(
                title=extracted.title,
                url=canonical_url,
                content=extracted.content,
                publisher=str(endpoint[1]),
                published_date=extracted.published_date,
                effective_date=extracted.effective_date,
                document_type="policy",
            )
            normalized_title = " ".join(document.title.split()).casefold()
            content_hash = hashlib.sha256(document.content.encode("utf-8")).hexdigest()
            if content_hash in seen_content.setdefault(normalized_title, set()):
                continue
            seen_content[normalized_title].add(content_hash)
            with closing(connection_factory()) as planning_connection:
                plan, planned_version = plan_document_version(
                    planning_connection, endpoint_id, document, pdf_path.name
                )
            if plan == "duplicate":
                continue
            if planned_version is None:
                raise RuntimeError("A new document or version must have a version number.")
            version = max(planned_version, batch_versions.get(normalized_title, 0) + 1)
            batch_versions[normalized_title] = version
            if version is None:
                raise RuntimeError("A new document or version must have a version number.")
            note_parts = []
            if extracted.published_date is None:
                note_parts.append("Publication date was not found in the PDF.")
            if extracted.effective_date is None:
                note_parts.append("No explicit effective date was found in the PDF.")
            uploads.append(
                (
                    pdf_path,
                    _versioned_blob_name(str(endpoint[0]), pdf_path.name, version),
                )
            )
            documents.append(
                (endpoint_id, document, retrieved_at, "", " ".join(note_parts) or None)
            )

        blob_paths = upload_pdf_blobs(uploads) if uploads else {}
        documents = [
            (ep_id, document, timestamp, blob_paths[path], notes)
            for (ep_id, document, timestamp, _, notes), (path, _) in zip(
                documents, uploads, strict=True
            )
        ]
        return _persist_pdf_documents(connection_factory, documents, endpoint_status)
    except Exception as error:
        error_message = f"{type(error).__name__}: {error}"[:1000]
        failed_at = (
            datetime.now(timezone.utc)
            .replace(tzinfo=None)
            .isoformat(timespec="milliseconds")
        )
        _record_endpoint_status(
            connection_factory,
            [(failed_at, False, error_message, endpoint_id)],
        )
        raise
