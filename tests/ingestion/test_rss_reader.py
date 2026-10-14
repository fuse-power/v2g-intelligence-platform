import hashlib
import sqlite3
import unittest
from unittest.mock import Mock, patch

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
        self.connection = sqlite3.connect(":memory:")
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.executescript(
            """
            CREATE TABLE jurisdictions (jurisdiction_id TEXT PRIMARY KEY);
            CREATE TABLE sources (
                source_id TEXT PRIMARY KEY,
                organization TEXT NOT NULL,
                discovery_url TEXT NOT NULL,
                jurisdiction_id TEXT NOT NULL,
                rank INTEGER NOT NULL,
                fetch_method TEXT,
                FOREIGN KEY (jurisdiction_id) REFERENCES jurisdictions(jurisdiction_id)
            );
            CREATE TABLE documents (
                doc_id TEXT PRIMARY KEY,
                source_id TEXT NOT NULL,
                canonical_url TEXT NOT NULL,
                title TEXT NOT NULL,
                publisher TEXT NOT NULL,
                jurisdiction_id TEXT NOT NULL,
                content_type TEXT NOT NULL,
                language TEXT NOT NULL DEFAULT 'en',
                is_time_sensitive INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(source_id, canonical_url),
                FOREIGN KEY(source_id) REFERENCES sources(source_id),
                FOREIGN KEY(jurisdiction_id) REFERENCES jurisdictions(jurisdiction_id)
            );
            CREATE TABLE document_versions (
                doc_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                supersedes_version INTEGER,
                published_at TEXT NOT NULL,
                retrieved_at TEXT NOT NULL,
                valid_from TEXT,
                valid_to TEXT,
                content_hash TEXT NOT NULL,
                etag TEXT,
                last_modified_http TEXT,
                raw_text TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL,
                PRIMARY KEY(doc_id, version),
                FOREIGN KEY(doc_id) REFERENCES documents(doc_id)
            );
            CREATE TABLE document_change_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                doc_id TEXT NOT NULL,
                from_version INTEGER,
                to_version INTEGER NOT NULL,
                detected_at TEXT NOT NULL,
                change_kind TEXT NOT NULL,
                content_hash_before TEXT,
                content_hash_after TEXT NOT NULL,
                summary TEXT,
                FOREIGN KEY(doc_id) REFERENCES documents(doc_id)
            );
            INSERT INTO jurisdictions VALUES ('bc');
            INSERT INTO sources VALUES
                ('BC-RSS', 'BC Hydro', 'https://example.com/feed.xml', 'bc', 1, 'rss'),
                ('BC-HTML', 'Other source', 'https://example.com', 'bc', 2, 'html');
            """
        )
        self.response = Mock()
        self.response.content = RSS
        self.response.headers = {"ETag": '"feed-v1"', "Last-Modified": "Tue, 06 Oct 2026 12:00:00 GMT"}

    def tearDown(self) -> None:
        self.connection.close()

    @patch("src.ingestion.rss_reader.requests.get")
    def test_ingests_rss_entries_into_document_and_version_tables(self, get: Mock) -> None:
        get.return_value = self.response

        versions_added = ingest_rss_sources(self.connection)

        self.assertEqual(versions_added, 1)
        document = self.connection.execute(
            "SELECT source_id, title, publisher, jurisdiction_id, content_type FROM documents"
        ).fetchone()
        self.assertEqual(document, ("BC-RSS", "V2G pilot launches", "BC Hydro", "bc", "rss"))
        version = self.connection.execute(
            """
            SELECT version, published_at, content_hash, etag, last_modified_http, raw_text, status
            FROM document_versions
            """
        ).fetchone()
        raw_text = "V2G pilot launches\n\nA new vehicle-to-grid pilot."
        self.assertEqual(version[0], 1)
        self.assertEqual(version[1], "2026-10-06T12:00:00Z")
        self.assertEqual(version[2], hashlib.sha256(raw_text.encode("utf-8")).hexdigest())
        self.assertEqual(version[3:5], ('"feed-v1"', "Tue, 06 Oct 2026 12:00:00 GMT"))
        self.assertEqual(version[5:], (raw_text, "active"))
        self.assertEqual(self.connection.execute("SELECT change_kind FROM document_change_events").fetchone(), ("created",))
        get.assert_called_once_with("https://example.com/feed.xml", timeout=(5, 30))

    @patch("src.ingestion.rss_reader.requests.get")
    def test_ingestion_is_idempotent_for_unchanged_entries(self, get: Mock) -> None:
        get.return_value = self.response

        self.assertEqual(ingest_rss_sources(self.connection), 1)
        self.assertEqual(ingest_rss_sources(self.connection), 0)
        self.assertEqual(self.connection.execute("SELECT count(*) FROM documents").fetchone()[0], 1)
        self.assertEqual(self.connection.execute("SELECT count(*) FROM document_versions").fetchone()[0], 1)
        self.assertEqual(self.connection.execute("SELECT count(*) FROM document_change_events").fetchone()[0], 1)

    @patch("src.ingestion.rss_reader.requests.get")
    def test_changed_entry_creates_a_new_version(self, get: Mock) -> None:
        get.return_value = self.response
        self.assertEqual(ingest_rss_sources(self.connection), 1)

        changed_response = Mock()
        changed_response.headers = {}
        changed_response.content = RSS.replace(b"A new <b>vehicle-to-grid</b> pilot.", b"An expanded <b>vehicle-to-grid</b> pilot.")
        get.return_value = changed_response

        self.assertEqual(ingest_rss_sources(self.connection), 1)
        versions = self.connection.execute(
            "SELECT version, supersedes_version, status FROM document_versions ORDER BY version"
        ).fetchall()
        self.assertEqual(versions, [(1, None, "superseded"), (2, 1, "active")])
        events = self.connection.execute(
            "SELECT change_kind, from_version, to_version FROM document_change_events ORDER BY event_id"
        ).fetchall()
        self.assertEqual(events, [("created", None, 1), ("updated", 1, 2)])

    @patch("src.ingestion.rss_reader.requests.get")
    def test_reingesting_withdrawn_content_restores_it(self, get: Mock) -> None:
        get.return_value = self.response
        self.assertEqual(ingest_rss_sources(self.connection), 1)
        self.connection.execute("UPDATE document_versions SET status = 'withdrawn'")

        self.assertEqual(ingest_rss_sources(self.connection), 1)
        events = self.connection.execute(
            "SELECT change_kind, from_version, to_version FROM document_change_events ORDER BY event_id"
        ).fetchall()
        self.assertEqual(events, [("created", None, 1), ("restored", 1, 2)])
        self.assertEqual(
            self.connection.execute(
                "SELECT version, status FROM document_versions ORDER BY version"
            ).fetchall(),
            [(1, "withdrawn"), (2, "active")],
        )


if __name__ == "__main__":
    unittest.main()