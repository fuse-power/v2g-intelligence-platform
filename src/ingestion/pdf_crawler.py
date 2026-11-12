from __future__ import annotations

import hashlib
import re
import tempfile
from collections.abc import Callable
from contextlib import closing
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

import requests

from ..database.connection import DatabaseConnection
from ..database.document_repository import plan_document_version
from .document import Document
from .pdf_blob_uploader import upload_pdf_blobs
from .pdf_reader import (
    _blob_name,
    _persist_pdf_documents,
    _record_endpoint_status,
    _first_date,
    _versioned_blob_name,
    extract_pdf,
)


_MAX_PDF_SIZE = 50 * 1024 * 1024
_JURISDICTION_PREFIXES = {
    "bc": re.compile(r"^(?:BC\b|British[\s-]+Columbia\b)", re.IGNORECASE),
    "ca": re.compile(r"^(?:Canada\b|Canadian\b)", re.IGNORECASE),
    "intl": re.compile(r"^(?:International\b|Global\b)", re.IGNORECASE),
    "us-ca": re.compile(r"^(?:CA\b|CAISO\b|California\b)", re.IGNORECASE),
}
_YEAR_HEADING = re.compile(r"^\s*(20\d{2})\s*\(")
_YEAR_IN_TEXT = re.compile(r"\b(20\d{2})\b")
_PUBLISHED_META_NAMES = {
    "article:published_time",
    "date",
    "datepublished",
    "date_published",
    "dc.date",
    "dc.date.issued",
    "og:published_time",
    "publication_date",
}


class _PageMetadataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title: str | None = None
        self.published_date: str | None = None
        self.pdf_links: list[tuple[str, str | None, int | None]] = []
        self._in_title = False
        self._anchor_href: str | None = None
        self._anchor_text: list[str] = []
        self._current_year: int | None = None
        self._paragraph_text: list[str] = []
        self._paragraph_has_link = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key.lower(): value for key, value in attrs}
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            name = (attributes.get("name") or attributes.get("property") or "").lower()
            if name in {"og:title", "twitter:title"}:
                self.title = (attributes.get("content") or "").strip() or self.title
            if name in _PUBLISHED_META_NAMES and not self.published_date:
                self.published_date = _normalize_page_date(attributes.get("content"))
        elif tag == "time" and not self.published_date:
            self.published_date = _normalize_page_date(attributes.get("datetime"))
        elif tag == "a":
            self._anchor_href = attributes.get("href")
            self._anchor_text = []
            self._paragraph_has_link = True
        elif tag == "p":
            self._paragraph_text = []
            self._paragraph_has_link = False

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "a" and self._anchor_href:
            anchor_text = " ".join("".join(self._anchor_text).split())
            self.pdf_links.append(
                (self._anchor_href, anchor_text or None, self._current_year)
            )
            self._anchor_href = None
            self._anchor_text = []
        elif tag == "p":
            paragraph = " ".join("".join(self._paragraph_text).split())
            heading_match = _YEAR_HEADING.match(paragraph)
            if not self._paragraph_has_link and heading_match:
                self._current_year = int(heading_match.group(1))
            elif not self._paragraph_has_link and re.fullmatch(r"20\d{2}", paragraph):
                self._current_year = int(paragraph)

    def handle_data(self, data: str) -> None:
        if self._in_title and self.title is None:
            self.title = data.strip() or None
        if self._anchor_href:
            self._anchor_text.append(data)
        self._paragraph_text.append(data)


def _normalize_page_date(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.strip().replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return _first_date(value)


def _database_timestamp() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(tzinfo=None)
        .isoformat(timespec="milliseconds")
    )


def _is_pdf_url(url: str) -> bool:
    return urlparse(url).path.lower().endswith(".pdf")


def _is_vgic_filings_endpoint(url: str) -> bool:
    parsed_url = urlparse(url)
    hostname = (parsed_url.hostname or "").lower()
    return hostname in {"vgicouncil.org", "www.vgicouncil.org"} and (
        parsed_url.path.rstrip("/") == "/filings"
    )


def _matches_jurisdiction_prefix(value: str, jurisdiction_code: str) -> bool:
    pattern = _JURISDICTION_PREFIXES.get(jurisdiction_code.lower())
    if pattern is None:
        supported_codes = ", ".join(sorted(_JURISDICTION_PREFIXES))
        raise ValueError(
            f"Unsupported jurisdiction code {jurisdiction_code!r}; "
            f"choose one of: {supported_codes}."
        )
    return pattern.search(value) is not None


def _pdf_link_matches_jurisdiction(
    url: str, label: str | None, jurisdiction_code: str
) -> bool:
    path = unquote(urlparse(url).path)
    filename = Path(path).stem
    return _matches_jurisdiction_prefix(
        label or filename, jurisdiction_code
    ) or _matches_jurisdiction_prefix(filename, jurisdiction_code)


def _download_pdf(url: str) -> bytes:
    response = requests.get(url, timeout=(5, 30))
    response.raise_for_status()
    content = response.content
    if len(content) > _MAX_PDF_SIZE:
        raise ValueError(f"PDF exceeds the {_MAX_PDF_SIZE // (1024 * 1024)} MB size limit.")
    if not content.startswith(b"%PDF-"):
        raise ValueError(f"URL did not return a PDF file: {url}")
    return content


def crawl_pdf_endpoints(
    connection_factory: Callable[[], DatabaseConnection],
    endpoint_id: int | None = None,
    current_year: int | None = None,
) -> int:
    """Crawl PDF links matching each endpoint source's jurisdiction."""
    current_year = current_year or datetime.now().year
    endpoint_filter = ""
    parameters: tuple[object, ...] = ()
    if endpoint_id is not None:
        endpoint_filter = "AND e.EndpointId = ?"
        parameters = (endpoint_id,)
    with closing(connection_factory()) as connection:
        cursor = connection.cursor()
        cursor.execute(
            f"""
            SELECT e.EndpointId, e.EndpointName, s.Organization, e.Url, j.JurisdictionCode
            FROM SourceEndpoints AS e
            JOIN Sources AS s ON s.SourceId = e.SourceId
            JOIN Jurisdictions AS j ON j.JurisdictionId = s.JurisdictionId
            WHERE e.IngestionMethod = 'crawl'
              AND e.ContentType = 'pdf'
              AND e.IsActive = 1
              {endpoint_filter}
            ORDER BY e.EndpointId
            """,
            parameters,
        )
        endpoints = cursor.fetchall()
    if endpoint_id is not None and not endpoints:
        raise ValueError(f"No active crawl/PDF endpoint found for EndpointId {endpoint_id}.")
    if not endpoints:
        return 0

    documents: list[tuple[int, Document, str, str, str | None]] = []
    pdf_files: list[tuple[Path, str]] = []
    seen_content: dict[str, set[str]] = {}
    batch_versions: dict[str, int] = {}
    statuses: list[tuple[str, bool, str | None, int]] = []
    errors: list[tuple[int, str]] = []
    with tempfile.TemporaryDirectory(prefix="v2g-pdf-crawl-") as temporary_directory:
        temp_path = Path(temporary_directory)
        for (
            current_endpoint_id,
            endpoint_name,
            organization,
            page_url,
            jurisdiction_code,
        ) in endpoints:
            current_endpoint_id = int(current_endpoint_id)
            endpoint_errors: list[str] = []
            try:
                filter_by_current_year = _is_vgic_filings_endpoint(page_url)
                if _is_pdf_url(page_url):
                    page_title = None
                    page_date = None
                    filename_year = _YEAR_IN_TEXT.search(
                        unquote(urlparse(page_url).path)
                    )
                    pdf_links = [
                        (
                            page_url,
                            None,
                            int(filename_year.group(1)) if filename_year else None,
                        )
                    ]
                else:
                    page_response = requests.get(page_url, timeout=(5, 30))
                    page_response.raise_for_status()
                    parser = _PageMetadataParser()
                    parser.feed(page_response.text)
                    parser.close()
                    page_title = parser.title
                    page_date = parser.published_date
                    pdf_links = [
                        (urljoin(page_url, href), label, filing_year)
                        for href, label, filing_year in parser.pdf_links
                        if _is_pdf_url(urljoin(page_url, href))
                    ]

                unique_links = list(
                    dict.fromkeys(
                        url
                        for url, label, filing_year in pdf_links
                        if not filter_by_current_year or filing_year == current_year
                        if not filter_by_current_year
                        or _pdf_link_matches_jurisdiction(
                            url, label, jurisdiction_code
                        )
                    )
                )
                if not pdf_links:
                    raise ValueError(f"No PDF links found at crawl endpoint: {page_url}")

                labels = {url: label for url, label, _ in pdf_links}
                for link_index, pdf_url in enumerate(unique_links):
                    try:
                        pdf_bytes = _download_pdf(pdf_url)
                        local_pdf = temp_path / (
                            f"{current_endpoint_id}-{link_index}-"
                            f"{hashlib.sha256(pdf_url.encode('utf-8')).hexdigest()}.pdf"
                        )
                        local_pdf.write_bytes(pdf_bytes)
                        extracted = extract_pdf(
                            local_pdf,
                            webpage_title=labels.get(pdf_url) or page_title,
                            webpage_published_date=page_date,
                        )
                        retrieved_at = datetime.now(timezone.utc).isoformat(
                            timespec="seconds"
                        ).replace("+00:00", "Z")
                        document = Document(
                            title=extracted.title,
                            url=pdf_url,
                            content=extracted.content,
                            publisher=str(organization),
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
                                planning_connection, current_endpoint_id, document
                            )
                        if plan == "duplicate":
                            continue
                        if planned_version is None:
                            raise RuntimeError("A new document or version must have a version number.")
                        version = max(planned_version, batch_versions.get(normalized_title, 0) + 1)
                        batch_versions[normalized_title] = version
                        notes: list[str] = []
                        if extracted.published_date is None:
                            notes.append("Publication date was not found in the PDF or webpage metadata.")
                        if extracted.effective_date is None:
                            notes.append("No explicit effective date was found in the PDF.")
                        filename = Path(unquote(urlparse(pdf_url).path)).name
                        blob_files = (
                            local_pdf,
                            _versioned_blob_name(str(endpoint_name), filename, version),
                        )
                        pdf_files.append(blob_files)
                        documents.append(
                            (
                                current_endpoint_id,
                                document,
                                retrieved_at,
                                "",
                                " ".join(notes) or None,
                            )
                        )
                    except Exception as error:
                        endpoint_errors.append(f"{pdf_url}: {type(error).__name__}: {error}")
            except Exception as error:
                endpoint_errors.append(f"{type(error).__name__}: {error}")

            fetched_at = _database_timestamp()
            if endpoint_errors:
                message = " | ".join(endpoint_errors)[:1000]
                statuses.append((fetched_at, False, message, current_endpoint_id))
                errors.append((current_endpoint_id, message))
            else:
                statuses.append((fetched_at, True, None, current_endpoint_id))

        try:
            blob_paths = upload_pdf_blobs(pdf_files) if pdf_files else {}
            documents = [
                (ep_id, document, retrieved_at, blob_paths[path], notes)
                for (ep_id, document, retrieved_at, _, notes), (path, _) in zip(
                    documents, pdf_files, strict=True
                )
            ]
            versions_added = _persist_pdf_documents(
                connection_factory,
                documents,
                statuses,
            )
        except Exception as error:
            failure_at = _database_timestamp()
            failure_message = f"{type(error).__name__}: {error}"[:1000]
            _record_endpoint_status(
                connection_factory,
                [
                    (failure_at, False, failure_message, int(row[0]))
                    for row in endpoints
                ],
            )
            raise

    if errors:
        failed_ids = ", ".join(str(failed_id) for failed_id, _ in errors)
        raise RuntimeError(
            f"PDF crawling failed for EndpointId(s): {failed_ids}. "
            "See SourceEndpoints.LastFetchError for details."
        )
    return versions_added
