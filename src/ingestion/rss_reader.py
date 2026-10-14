from __future__ import annotations

from datetime import datetime, timezone
from html.parser import HTMLParser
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
    entry: object, organization: str, jurisdiction_id: str, now: str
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
        source=organization,
        published_date=_timestamp(published, now),
        jurisdiction=jurisdiction_id,
    )


def _header(headers: requests.structures.CaseInsensitiveDict[str], name: str) -> str | None:
    value = headers.get(name)
    return str(value) if value else None


def _execute(connection: DatabaseConnection, sql: str) -> list[tuple[object, ...]]:
    cursor = connection.cursor()
    cursor.execute(sql)
    return cursor.fetchall()


def ingest_rss_sources(connection: DatabaseConnection) -> int:
    """Fetch RSS sources and store new document versions in SQLite or Azure SQL."""
    sources = _execute(
        connection,
        """
        SELECT source_id, organization, discovery_url, jurisdiction_id
        FROM sources
        WHERE lower(trim(fetch_method)) = 'rss'
        ORDER BY rank, source_id
        """,
    )
    versions_added = 0

    for source_id, organization, discovery_url, jurisdiction_id in sources:
        response = requests.get(discovery_url, timeout=(5, 30))
        response.raise_for_status()
        feed = feedparser.parse(response.content)
        if feed.bozo and not feed.entries:
            raise ValueError(
                f"Invalid RSS/Atom feed at {discovery_url}"
            ) from feed.bozo_exception

        retrieved_at = (
            datetime.now(timezone.utc)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z")
        )
        try:
            for entry in feed.entries:
                document = _entry_document(entry, organization, jurisdiction_id, retrieved_at)
                versions_added += store_document_version(
                    connection,
                    source_id,
                    document,
                    retrieved_at,
                    content_type="rss",
                    etag=_header(response.headers, "ETag"),
                    last_modified_http=_header(response.headers, "Last-Modified"),
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise

    return versions_added
