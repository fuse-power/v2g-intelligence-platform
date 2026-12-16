from __future__ import annotations

from collections.abc import Callable
from contextlib import closing
from ..database.connection import DatabaseConnection
from ..database.document_repository import store_document_version
from .document import Document
from .endpoint_crawler import crawl_endpoint


def _required_crawl_text(document: dict[str, object], field: str) -> str:
    value = document.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"HTML crawler output has an invalid {field}.")
    return value


def _optional_crawl_text(document: dict[str, object], field: str) -> str | None:
    value = document.get(field)
    if value is not None and not isinstance(value, str):
        raise ValueError(f"HTML crawler output has an invalid {field}.")
    return value


def ingest_html_sources(
    connection_factory: Callable[[], DatabaseConnection],
) -> int:
    """Crawl active HTML endpoints and persist changed documents and fetch statuses."""
    with closing(connection_factory()) as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT e.EndpointId, e.Url, s.Organization
            FROM SourceEndpoints AS e
            JOIN Sources AS s ON s.SourceId = e.SourceId
            WHERE e.IngestionMethod = 'crawl'
              AND e.ContentType = 'html'
              AND e.IsActive = 1
            ORDER BY e.EndpointId
            """
        )
        endpoints = cursor.fetchall()

    documents: dict[str, tuple[int, dict[str, object]]] = {}
    endpoint_status: list[tuple[str, bool, str | None, int]] = []
    failed_endpoint_ids: list[int] = []
    for endpoint_id, url, organization in endpoints:
        endpoint = {
            "EndpointId": int(endpoint_id),
            "Url": str(url),
            "Organization": str(organization),
        }
        crawled_documents, status = crawl_endpoint(endpoint)
        endpoint_id = int(endpoint_id)
        for document in crawled_documents:
            documents.setdefault(
                str(document["DocCode"]), (endpoint_id, document)
            )
        endpoint_status.append(
            (
                str(status["LastFetchedAt"]),
                bool(status["LastFetchIsSuccessful"]),
                status["LastFetchError"],
                endpoint_id,
            )
        )
        if not status["LastFetchIsSuccessful"]:
            failed_endpoint_ids.append(endpoint_id)

    if not endpoints:
        return 0

    versions_added = 0
    with closing(connection_factory()) as connection:
        try:
            for endpoint_id, crawled in documents.values():
                document = Document(
                    title=_required_crawl_text(crawled, "Title"),
                    url=_required_crawl_text(crawled, "CanonicalUrl"),
                    content=_required_crawl_text(crawled, "RawText"),
                    publisher=_required_crawl_text(crawled, "Publisher"),
                    published_date=_optional_crawl_text(crawled, "PublishedAt"),
                    effective_date=_optional_crawl_text(crawled, "ValidFrom"),
                    document_type="article",
                )
                versions_added += store_document_version(
                    connection,
                    endpoint_id,
                    document,
                    _required_crawl_text(crawled, "RetrievedAt"),
                    etag=_optional_crawl_text(crawled, "ETag"),
                    last_modified_http=_optional_crawl_text(crawled, "LastModified"),
                )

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

    if failed_endpoint_ids:
        failed_ids = ", ".join(str(endpoint_id) for endpoint_id in failed_endpoint_ids)
        raise RuntimeError(
            f"HTML crawling failed for EndpointId(s): {failed_ids}. "
            "See SourceEndpoints.LastFetchError for details."
        )

    return versions_added
