from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass

from ..database.connection import DatabaseConnection, get_database_connection
from .html_crawler import ingest_html_sources
from .pdf_crawler import crawl_pdf_endpoints
from .rss_reader import ingest_rss_sources


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IngestionRunResult:
    rss_versions_added: int
    pdf_versions_added: int
    html_versions_added: int


def run_ingestion_pipeline(
    connection_factory: Callable[[], DatabaseConnection] | None = None,
) -> IngestionRunResult:
    """Run feed and PDF-crawl ingestion, attempting both stages before reporting failures."""
    factory = connection_factory or get_database_connection
    failures: list[str] = []
    results: dict[str, int] = {}

    for name, ingest in (
        ("RSS feeds", ingest_rss_sources),
        ("PDF crawlers", crawl_pdf_endpoints),
        ("HTML crawlers", ingest_html_sources),
    ):
        try:
            results[name] = ingest(factory)
        except Exception as error:
            logger.exception("%s ingestion stage failed", name)
            failures.append(f"{name} ({type(error).__name__})")

    if failures:
        raise RuntimeError(
            "Ingestion pipeline failed: " + ", ".join(failures)
        ) from None

    return IngestionRunResult(
        rss_versions_added=results["RSS feeds"],
        pdf_versions_added=results["PDF crawlers"],
        html_versions_added=results["HTML crawlers"],
    )
