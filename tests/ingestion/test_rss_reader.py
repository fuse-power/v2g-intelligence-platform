import hashlib
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

import requests

from src.ingestion.rss_reader import ingest_rss_sources


RSS = b"""<?xml version="1.0"?>
<rss version="2.0">
  <channel>
    <title>Example feed</title>
    <item>
      <title>V2G pilot launches</title>
      <link>https://example.com/articles/pilot</link>
      <pubDate>Tue, 06 Oct 2026 12:00:00 GMT</pubDate>
      <description><![CDATA[<p>A new <b>vehicle-to-grid</b> pilot.</p>]]></description>
    </item>
  </channel>
</rss>
"""


class RssReaderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_directory.name, "test.db")
        self.connection = sqlite3.connect(self.database_path)
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.executescript(
            """
            CREATE TABLE Sources (
                SourceId INTEGER PRIMARY KEY,
                Organization TEXT NOT NULL
            );
            CREATE TABLE SourceEndpoints (
                EndpointId INTEGER PRIMARY KEY,
                SourceId INTEGER NOT NULL,
                EndpointName TEXT NOT NULL,
                Url TEXT NOT NULL,
                IngestionMethod TEXT NOT NULL,
                ContentType TEXT NOT NULL,
                IsActive INTEGER NOT NULL,
                LastFetchedAt TEXT,
                LastFetchIsSuccessful INTEGER,
                LastFetchError TEXT
            );
            CREATE TABLE Documents (
                DocumentId INTEGER PRIMARY KEY AUTOINCREMENT,
                DocCode TEXT NOT NULL UNIQUE,
                EndpointId INTEGER NOT NULL,
                CanonicalUrl TEXT NOT NULL,
                Title TEXT NOT NULL,
                Publisher TEXT NOT NULL,
                DocumentType TEXT NOT NULL,
                BlobStoragePath TEXT,
                Language TEXT NOT NULL DEFAULT 'en',
                IsTimeSensitive INTEGER NOT NULL DEFAULT 0,
                CreatedAt TEXT NOT NULL,
                UpdatedAt TEXT NOT NULL
            );
            CREATE TABLE DocumentVersions (
                DocumentId INTEGER NOT NULL,
                Version INTEGER NOT NULL,
                SupersedesVersion INTEGER,
                PublishedAt TEXT NOT NULL,
                RetrievedAt TEXT NOT NULL,
                ValidFrom TEXT,
                ValidTo TEXT,
                ContentHash TEXT NOT NULL,
                Etag TEXT,
                LastModifiedHttp TEXT,
                RawText TEXT NOT NULL,
                Status TEXT NOT NULL DEFAULT 'active',
                ClassificationConfidence REAL,
                Notes TEXT,
                CreatedAt TEXT NOT NULL,
                PRIMARY KEY(DocumentId, Version)
            );
            CREATE TABLE DocumentChangeEvents (
                EventId INTEGER PRIMARY KEY AUTOINCREMENT,
                DocumentId INTEGER NOT NULL,
                FromVersion INTEGER,
                ToVersion INTEGER NOT NULL,
                DetectedAt TEXT NOT NULL,
                ChangeKind TEXT NOT NULL,
                ContentHashBefore TEXT,
                ContentHashAfter TEXT NOT NULL,
                Summary TEXT
            );
            INSERT INTO Sources VALUES (1, 'BC Hydro'), (2, 'Other source');
            INSERT INTO SourceEndpoints VALUES
                (10, 1, 'RSS Feed', 'https://example.com/feed.xml', 'feed', 'xml', 1, NULL, NULL, NULL),
                (11, 2, 'Inactive Feed', 'https://example.com/inactive.xml', 'feed', 'xml', 0, NULL, NULL, NULL),
                (12, 2, 'HTML Feed', 'https://example.com/page', 'feed', 'html', 1, NULL, NULL, NULL);
            """
        )
        self.created_connections: list[sqlite3.Connection] = []
        self.response = Mock()
        self.response.content = RSS
        self.response.headers = {"ETag": '"feed-v1"', "Last-Modified": "Tue, 06 Oct 2026 12:00:00 GMT"}

    def tearDown(self) -> None:
        self.connection.close()
        self.temp_directory.cleanup()

    def _connection_factory(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.execute("PRAGMA foreign_keys = ON")
        self.created_connections.append(connection)
        return connection

    @patch("src.ingestion.rss_reader.requests.get")
    def test_ingests_rss_entries_into_document_and_version_tables(self, get: Mock) -> None:
        get.return_value = self.response

        versions_added = ingest_rss_sources(self._connection_factory)

        self.assertEqual(versions_added, 1)
        document = self.connection.execute(
            "SELECT EndpointId, Title, Publisher, DocumentType FROM Documents"
        ).fetchone()
        self.assertEqual(document, (10, "V2G pilot launches", "BC Hydro", "news"))
        version = self.connection.execute(
            """
            SELECT Version, PublishedAt, ContentHash, Etag, LastModifiedHttp, RawText, Status
            FROM DocumentVersions
            """
        ).fetchone()
        raw_text = "V2G pilot launches\n\nA new vehicle-to-grid pilot."
        self.assertEqual(version[0], 1)
        self.assertEqual(version[1], "2026-10-06T12:00:00Z")
        self.assertEqual(version[2], hashlib.sha256(raw_text.encode("utf-8")).hexdigest())
        self.assertEqual(version[3:5], ('"feed-v1"', "Tue, 06 Oct 2026 12:00:00 GMT"))
        self.assertEqual(version[5:], (raw_text, "active"))
        self.assertEqual(
            self.connection.execute("SELECT ChangeKind FROM DocumentChangeEvents").fetchone(),
            ("created",),
        )
        fetch_status = self.connection.execute(
            """
            SELECT LastFetchedAt, LastFetchIsSuccessful, LastFetchError
            FROM SourceEndpoints WHERE EndpointId = 10
            """
        ).fetchone()
        self.assertIsNotNone(fetch_status[0])
        self.assertEqual(fetch_status[1:], (1, None))
        get.assert_called_once_with("https://example.com/feed.xml", timeout=(5, 30))

    @patch("src.ingestion.rss_reader.requests.get")
    def test_can_ingest_only_the_selected_endpoint(self, get: Mock) -> None:
        self.connection.execute(
            """
            INSERT INTO SourceEndpoints
            VALUES (13, 2, 'Second RSS Feed', 'https://example.com/second.xml', 'feed', 'xml', 1, NULL, NULL, NULL)
            """
        )
        self.connection.commit()
        def assert_discovery_connection_closed(*_args: object, **_kwargs: object) -> Mock:
            with self.assertRaises(sqlite3.ProgrammingError):
                self.created_connections[0].execute("SELECT 1")
            return self.response

        get.side_effect = assert_discovery_connection_closed

        self.assertEqual(ingest_rss_sources(self._connection_factory, endpoint_id=10), 1)

        self.assertEqual(
            self.connection.execute("SELECT EndpointId FROM Documents").fetchall(),
            [(10,)],
        )
        get.assert_called_once_with("https://example.com/feed.xml", timeout=(5, 30))
        self.assertEqual(len(self.created_connections), 2)
        for connection in self.created_connections:
            with self.assertRaises(sqlite3.ProgrammingError):
                connection.execute("SELECT 1")

    @patch("src.ingestion.rss_reader.requests.get")
    def test_ingests_only_current_year_entries_from_json_feed(self, get: Mock) -> None:
        current_year = datetime.now(timezone.utc).year
        self.connection.execute(
            """
            INSERT INTO SourceEndpoints
            VALUES (
                13, 2, 'JSON Feed',
                'https://api.io.canada.ca/io-server/gc/news/en/v2?dept=naturalresourcescanada',
                'feed', 'json', 1, NULL, NULL, NULL
            )
            """
        )
        self.connection.commit()
        response = Mock()
        response.content = json.dumps(
            {
                "feed": {
                    "entry": [
                        {
                            "title": "Current year news",
                            "link": "https://example.com/current",
                            "teaser": "<p>Current year teaser</p>",
                            "publishedDate": f"{current_year}-06-15T10:00:00-05:00",
                        },
                        {
                            "title": "Older news",
                            "link": "https://example.com/older",
                            "teaser": "Older teaser",
                            "publishedDate": f"{current_year - 1}-12-10T10:00:00-05:00",
                        },
                    ]
                }
            }
        ).encode("utf-8")
        response.headers = {}
        get.return_value = response

        self.assertEqual(ingest_rss_sources(self._connection_factory, endpoint_id=13), 1)

        documents = self.connection.execute(
            "SELECT Title, CanonicalUrl, Publisher FROM Documents"
        ).fetchall()
        self.assertEqual(
            documents,
            [("Current year news", "https://example.com/current", "Other source")],
        )
        raw_text, published_at = self.connection.execute(
            "SELECT RawText, PublishedAt FROM DocumentVersions"
        ).fetchone()
        self.assertEqual(raw_text, "Current year news\n\nCurrent year teaser")
        self.assertEqual(published_at, f"{current_year}-06-15T15:00:00Z")
        get.assert_called_once_with(
            "https://api.io.canada.ca/io-server/gc/news/en/v2?dept=naturalresourcescanada",
            timeout=(5, 30),
        )

    @patch("src.ingestion.rss_reader.requests.get")
    def test_records_endpoint_fetch_error_before_raising(self, get: Mock) -> None:
        get.side_effect = requests.exceptions.Timeout("feed timed out")

        with self.assertRaisesRegex(RuntimeError, "EndpointId\\(s\\): 10"):
            ingest_rss_sources(self._connection_factory)

        status = self.connection.execute(
            """
            SELECT LastFetchedAt, LastFetchIsSuccessful, LastFetchError
            FROM SourceEndpoints WHERE EndpointId = 10
            """
        ).fetchone()
        self.assertIsNotNone(status[0])
        self.assertEqual(status[1], 0)
        self.assertEqual(status[2], "Timeout: feed timed out")
        self.assertEqual(self.connection.execute("SELECT COUNT(*) FROM Documents").fetchone()[0], 0)

    @patch("src.ingestion.rss_reader.requests.get")
    def test_ingestion_is_idempotent_for_unchanged_entries(self, get: Mock) -> None:
        get.return_value = self.response

        self.assertEqual(ingest_rss_sources(self._connection_factory), 1)
        self.assertEqual(ingest_rss_sources(self._connection_factory), 0)
        self.assertEqual(self.connection.execute("SELECT count(*) FROM Documents").fetchone()[0], 1)
        self.assertEqual(self.connection.execute("SELECT count(*) FROM DocumentVersions").fetchone()[0], 1)
        self.assertEqual(self.connection.execute("SELECT count(*) FROM DocumentChangeEvents").fetchone()[0], 1)

    @patch("src.ingestion.rss_reader.requests.get")
    def test_changed_entry_creates_a_new_version(self, get: Mock) -> None:
        get.return_value = self.response
        self.assertEqual(ingest_rss_sources(self._connection_factory), 1)

        changed_response = Mock()
        changed_response.headers = {}
        changed_response.content = RSS.replace(b"A new <b>vehicle-to-grid</b> pilot.", b"An expanded <b>vehicle-to-grid</b> pilot.")
        get.return_value = changed_response

        self.assertEqual(ingest_rss_sources(self._connection_factory), 1)
        versions = self.connection.execute(
            "SELECT Version, SupersedesVersion, Status FROM DocumentVersions ORDER BY Version"
        ).fetchall()
        self.assertEqual(versions, [(1, None, "superseded"), (2, 1, "active")])
        events = self.connection.execute(
            "SELECT ChangeKind, FromVersion, ToVersion FROM DocumentChangeEvents ORDER BY EventId"
        ).fetchall()
        self.assertEqual(events, [("created", None, 1), ("updated", 1, 2)])

    @patch("src.ingestion.rss_reader.requests.get")
    def test_reingesting_withdrawn_content_restores_it(self, get: Mock) -> None:
        get.return_value = self.response
        self.assertEqual(ingest_rss_sources(self._connection_factory), 1)
        self.connection.execute("UPDATE DocumentVersions SET Status = 'withdrawn'")
        self.connection.commit()

        self.assertEqual(ingest_rss_sources(self._connection_factory), 1)
        events = self.connection.execute(
            "SELECT ChangeKind, FromVersion, ToVersion FROM DocumentChangeEvents ORDER BY EventId"
        ).fetchall()
        self.assertEqual(events, [("created", None, 1), ("restored", 1, 2)])
        self.assertEqual(
            self.connection.execute(
                "SELECT Version, Status FROM DocumentVersions ORDER BY Version"
            ).fetchall(),
            [(1, "withdrawn"), (2, "active")],
        )


if __name__ == "__main__":
    unittest.main()