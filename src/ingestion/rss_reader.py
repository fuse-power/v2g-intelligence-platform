from __future__ import annotations

from collections.abc import Callable
from contextlib import closing
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
from time import struct_time

import feedparser
import requests

from ..database.connection import DatabaseConnection
from ..database.document_repository import store_document_version
from .document import Document


_IGNORED_HTML_TAGS = {"script", "style"}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._ignored_tag_depth = 0

    def handle_starttag(self, tag: str, _attrs: list[tuple[str, str | None]]) -> None:
        super().handle_starttag(tag, _attrs)
        if tag in _IGNORED_HTML_TAGS:
            self._ignored_tag_depth += 1
        elif tag in {"br", "p", "div", "li"}:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in _IGNORED_HTML_TAGS and self._ignored_tag_depth:
            self._ignored_tag_depth -= 1
        elif tag in {"p", "div", "li"}:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self._ignored_tag_depth:
            self.parts.append(data)


def _plain_text(value: str) -> str:
    parser = _TextExtractor()
    parser.feed(value)
    parser.close()
    return " ".join("".join(parser.parts).split())


def _timestamp(value: struct_time | None, fallback: str) -> str:
    if value is None:
        return fallback
    published = datetime(*value[:6], tzinfo=timezone.utc)
    return published.isoformat(timespec="seconds").replace("+00:00", "Z")


def _entry_document(
    entry: object, organization: str, now: str
) -> Document:
    title = str(getattr(entry, "title", "")).strip()
    url = str(getattr(entry, "link", "")).strip()
    if not title or not url:
        raise ValueError("RSS entries must include both a title and a link")

    body = ""
    for item in getattr(entry, "content", []):
        body = _plain_text(str(item.get("value", "")))
        if body:
            break
    if not body:
        summary = getattr(entry, "summary", "") or getattr(entry, "description", "")
        body = _plain_text(str(summary))

    raw_text = f"{title}\n\n{body}".strip()
    published = getattr(entry, "published_parsed", None) or getattr(
        entry, "updated_parsed", None
    )
    return Document(
        title=title,
        url=url,
        content=raw_text,
        publisher=organization,
        published_date=_timestamp(published, now),
        document_type="news",
    )


def _json_entry_document(
    entry: object, organization: str, current_year: int
) -> Document | None:
    if not isinstance(entry, dict):
        raise ValueError("JSON feed entries must be objects")
    title = str(entry.get("title", "")).strip()
    url = str(entry.get("link", "")).strip()
    published_value = entry.get("publishedDate")
    if not title or not url or not isinstance(published_value, str):
        raise ValueError("JSON feed entries must include title, link, and publishedDate")
    try:
        published = datetime.fromisoformat(published_value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"Invalid JSON feed publishedDate: {published_value}") from error
    if published.tzinfo is None:
        published = published.replace(tzinfo=timezone.utc)
    else:
        published = published.astimezone(timezone.utc)
    if published.year != current_year:
        return None

    published_at = published.isoformat(timespec="seconds").replace("+00:00", "Z")
    teaser = _plain_text(str(entry.get("teaser", "")))
    return Document(
        title=title,
        url=url,
        content=f"{title}\n\n{teaser}".strip(),
        publisher=organization,
        published_date=published_at,
        document_type="news",
    )


def _header(headers: requests.structures.CaseInsensitiveDict[str], name: str) -> str | None:
    value = headers.get(name)
    return str(value) if value else None


def _execute(
    connection: DatabaseConnection,
    sql: str,
    parameters: tuple[object, ...] = (),
) -> list[tuple[object, ...]]:
    cursor = connection.cursor()
    cursor.execute(sql, parameters)
    return cursor.fetchall()


def _fetch_error(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"[:1000]


def _database_timestamp() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(tzinfo=None)
        .isoformat(timespec="milliseconds")
    )


def ingest_rss_sources(
    connection_factory: Callable[[], DatabaseConnection],
    endpoint_id: int | None = None,
) -> int:
    """Fetch active XML and JSON feeds without holding a database connection during HTTP."""
    endpoint_filter = ""
    parameters: tuple[object, ...] = ()
    if endpoint_id is not None:
        endpoint_filter = "AND e.EndpointId = ?"
        parameters = (endpoint_id,)
    with closing(connection_factory()) as connection:
        endpoints = _execute(
            connection,
            f"""
            SELECT e.EndpointId, s.Organization, e.Url, e.ContentType
            FROM SourceEndpoints AS e
            JOIN Sources AS s ON s.SourceId = e.SourceId
            WHERE e.IngestionMethod = 'feed'
              AND e.ContentType IN ('xml', 'json')
              AND e.IsActive = 1
              {endpoint_filter}
            ORDER BY e.EndpointId
            """,
            parameters,
        )
    if endpoint_id is not None and not endpoints:
        raise ValueError(f"No active XML or JSON feed endpoint found for EndpointId {endpoint_id}.")

    documents_to_store: list[
        tuple[int, Document, str, str | None, str | None]
    ] = []
    endpoint_fetch_status: list[tuple[datetime, bool, str | None, int]] = []
    fetch_errors: list[tuple[int, str]] = []
    for endpoint_id, organization, feed_url, content_type in endpoints:
        endpoint_id = int(endpoint_id)
        try:
            response = requests.get(feed_url, timeout=(5, 30))
            response.raise_for_status()

            retrieved_at = (
                datetime.now(timezone.utc)
                .isoformat(timespec="seconds")
                .replace("+00:00", "Z")
            )
            etag = _header(response.headers, "ETag")
            last_modified_http = _header(response.headers, "Last-Modified")
            if str(content_type).lower() == "json":
                payload = json.loads(response.content)
                if not isinstance(payload, dict):
                    raise ValueError(f"Invalid JSON feed at {feed_url}")
                feed_data = payload.get("feed")
                entries = feed_data.get("entry") if isinstance(feed_data, dict) else None
                if not isinstance(entries, list):
                    raise ValueError(f"Invalid JSON feed at {feed_url}")
                current_year = datetime.now(timezone.utc).year
                for entry in entries:
                    document = _json_entry_document(
                        entry, organization, current_year
                    )
                    if document is not None:
                        documents_to_store.append(
                            (endpoint_id, document, retrieved_at, etag, last_modified_http)
                        )
            else:
                feed = feedparser.parse(response.content)
                if feed.bozo and not feed.entries:
                    raise ValueError(f"Invalid RSS/Atom feed at {feed_url}") from feed.bozo_exception
                for entry in feed.entries:
                    document = _entry_document(entry, organization, retrieved_at)
                    documents_to_store.append(
                        (endpoint_id, document, retrieved_at, etag, last_modified_http)
                    )
            fetched_at = _database_timestamp()
            endpoint_fetch_status.append((fetched_at, True, None, endpoint_id))
        except Exception as error:
            fetch_error = _fetch_error(error)
            fetched_at = _database_timestamp()
            endpoint_fetch_status.append((fetched_at, False, fetch_error, endpoint_id))
            fetch_errors.append((endpoint_id, fetch_error))

    if not endpoint_fetch_status:
        return 0

    versions_added = 0
    with closing(connection_factory()) as connection:
        try:
            for endpoint_id, document, retrieved_at, etag, last_modified_http in documents_to_store:
                versions_added += store_document_version(
                    connection,
                    endpoint_id,
                    document,
                    retrieved_at,
                    etag=etag,
                    last_modified_http=last_modified_http,
                )
            cursor = connection.cursor()
            cursor.executemany(
                """
                UPDATE SourceEndpoints
                SET LastFetchedAt = ?, LastFetchIsSuccessful = ?, LastFetchError = ?
                WHERE EndpointId = ?
                """,
                endpoint_fetch_status,
            )
            connection.commit()
        except Exception:
            connection.rollback()
            raise

    if fetch_errors:
        failed_ids = ", ".join(str(failed_id) for failed_id, _ in fetch_errors)
        raise RuntimeError(
            f"RSS fetch failed for EndpointId(s): {failed_ids}. "
            "See SourceEndpoints.LastFetchError for details."
        )

    return versions_added
