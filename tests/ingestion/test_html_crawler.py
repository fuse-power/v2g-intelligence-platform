import unittest
from unittest.mock import Mock, patch

from src.ingestion.html_crawler import ingest_html_sources


class HtmlCrawlerTests(unittest.TestCase):
    def test_crawls_active_endpoints_and_persists_document_versions(self) -> None:
        read_cursor = Mock()
        read_cursor.fetchall.return_value = [
            (7, "https://example.com/policy", "Example Org")
        ]
        read_connection = Mock()
        read_connection.cursor.return_value = read_cursor

        write_cursor = Mock()
        write_connection = Mock()
        write_connection.cursor.return_value = write_cursor
        connection_factory = Mock(side_effect=[read_connection, write_connection])

        crawled_document = {
            "DocCode": "doc-code",
            "Title": "Policy",
            "CanonicalUrl": "https://example.com/policy",
            "RawText": "Policy text",
            "Publisher": "Example Org",
            "PublishedAt": "2026-01-02T00:00:00+00:00",
            "ValidFrom": None,
            "RetrievedAt": "2026-02-01T00:00:00+00:00",
            "ETag": '"etag"',
            "LastModified": None,
        }
        status = {
            "EndpointId": 7,
            "LastFetchedAt": "2026-02-01T00:00:00+00:00",
            "LastFetchIsSuccessful": 1,
            "LastFetchError": None,
        }
        with (
            patch(
                "src.ingestion.html_crawler.crawl_endpoint",
                return_value=([crawled_document], status),
            ) as crawl,
            patch(
                "src.ingestion.html_crawler.store_document_version",
                return_value=True,
            ) as store,
        ):
            added = ingest_html_sources(connection_factory)

        self.assertEqual(added, 1)
        crawl.assert_called_once_with(
            {
                "EndpointId": 7,
                "Url": "https://example.com/policy",
                "Organization": "Example Org",
            }
        )
        stored_document = store.call_args.args[2]
        self.assertEqual(stored_document.title, "Policy")
        self.assertEqual(stored_document.content, "Policy text")
        self.assertEqual(store.call_args.kwargs["etag"], '"etag"')
        write_cursor.executemany.assert_called_once()
        write_connection.commit.assert_called_once()

    def test_persists_failed_endpoint_status_before_reporting_failure(self) -> None:
        read_cursor = Mock()
        read_cursor.fetchall.return_value = [
            (8, "https://example.com/broken", "Example Org")
        ]
        read_connection = Mock()
        read_connection.cursor.return_value = read_cursor

        write_cursor = Mock()
        write_connection = Mock()
        write_connection.cursor.return_value = write_cursor
        connection_factory = Mock(side_effect=[read_connection, write_connection])
        failed_status = {
            "EndpointId": 8,
            "LastFetchedAt": "2026-02-01T00:00:00+00:00",
            "LastFetchIsSuccessful": 0,
            "LastFetchError": "network failure",
        }

        with (
            patch(
                "src.ingestion.html_crawler.crawl_endpoint",
                return_value=([], failed_status),
            ),
            self.assertRaisesRegex(RuntimeError, "EndpointId\\(s\\): 8"),
        ):
            ingest_html_sources(connection_factory)

        write_cursor.executemany.assert_called_once()
        write_connection.commit.assert_called_once()


if __name__ == "__main__":
    unittest.main()
