import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import requests

from src.ingestion.pdf_crawler import crawl_pdf_endpoints
from src.ingestion.pdf_reader import ExtractedPdf


class PdfCrawlerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_directory.name, "test.db")
        self.connection = sqlite3.connect(self.database_path)
        self.connection.executescript(
            """
            CREATE TABLE Sources (
                SourceId INTEGER PRIMARY KEY,
                Organization TEXT NOT NULL,
                JurisdictionId INTEGER NOT NULL
            );
            CREATE TABLE Jurisdictions (
                JurisdictionId INTEGER PRIMARY KEY,
                JurisdictionCode TEXT NOT NULL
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
            INSERT INTO Jurisdictions VALUES (1, 'us-ca');
            INSERT INTO Sources VALUES (1, 'VGIC', 1);
            INSERT INTO SourceEndpoints VALUES
                (20, 1, 'PDF crawl', 'https://www.vgicouncil.org/filings', 'crawl', 'pdf', 1, NULL, NULL, NULL);
            """
        )
        self.created_connections: list[sqlite3.Connection] = []

    def tearDown(self) -> None:
        self.connection.close()
        self.temp_directory.cleanup()

    def _connection_factory(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        self.created_connections.append(connection)
        return connection

    @patch("src.ingestion.pdf_crawler.upload_pdf_blobs")
    @patch("src.ingestion.pdf_crawler.extract_pdf")
    @patch("src.ingestion.pdf_crawler.requests.get")
    def test_crawls_multiple_pdf_links_and_persists_blob_paths(
        self, get: Mock, extract: Mock, upload: Mock
    ) -> None:
        page = Mock()
        page.text = """
            <html><head><title>Reports</title>
            <meta property="og:title" content="Clean Energy Reports">
            <meta name="date" content="2026-08-12">
            </head><body><p><strong>2026 (3 filings)</strong></p>
            <p>October 15 - <a href="/a.pdf">CA Demand Response Comments</a></p>
            <p>October 5 - <a href="/b.pdf">MD NEM Petition Comments</a></p>
            <p>September 3 - <a href="/CAISO-export-comments.pdf">CAISO Export Compensation Comments</a></p>
            <p><strong>2025 (1 filing)</strong></p>
            <p>December 15 - <a href="/2025-CA-older-filing.pdf">CA Older Filing</a></p>
            </body></html>
        """
        pdf_response = Mock()
        pdf_response.content = b"%PDF-1.7 test"
        get.side_effect = [page, pdf_response, pdf_response]
        extract.side_effect = [
            ExtractedPdf("PDF Title One", "Extracted PDF text one", "2026-08-12", None),
            ExtractedPdf("PDF Title Two", "Extracted PDF text two", "2026-08-12", None),
        ]
        upload.side_effect = lambda files: {
            path: f"pdfs/{name}" for path, name in files
        }

        added = crawl_pdf_endpoints(
            self._connection_factory, endpoint_id=20, current_year=2026
        )

        self.assertEqual(added, 2)
        self.assertEqual(get.call_count, 3)
        self.assertEqual(
            [call.args[0] for call in get.call_args_list],
            [
                "https://www.vgicouncil.org/filings",
                "https://www.vgicouncil.org/a.pdf",
                "https://www.vgicouncil.org/CAISO-export-comments.pdf",
            ],
        )
        self.assertEqual(extract.call_count, 2)
        self.assertEqual(
            {call.kwargs["webpage_title"] for call in extract.call_args_list},
            {"CA Demand Response Comments", "CAISO Export Compensation Comments"},
        )
        document_rows = self.connection.execute(
            "SELECT CanonicalUrl, BlobStoragePath FROM Documents"
        ).fetchall()
        self.assertEqual(
            {row[0] for row in document_rows},
            {
                "https://www.vgicouncil.org/a.pdf",
                "https://www.vgicouncil.org/CAISO-export-comments.pdf",
            },
        )
        paths = [row[1] for row in document_rows]
        self.assertEqual(len(paths), 2)
        self.assertEqual(
            set(paths),
            {
                "pdfs/PDF-crawl/a_v1.pdf",
                "pdfs/PDF-crawl/CAISO-export-comments_v1.pdf",
            },
        )
        status = self.connection.execute(
            """
            SELECT LastFetchedAt, LastFetchIsSuccessful, LastFetchError
            FROM SourceEndpoints WHERE EndpointId = 20
            """
        ).fetchone()
        self.assertIsNotNone(status[0])
        self.assertEqual(status[1:], (1, None))

    @patch("src.ingestion.pdf_crawler.upload_pdf_blobs")
    @patch("src.ingestion.pdf_crawler.extract_pdf")
    @patch("src.ingestion.pdf_crawler.requests.get")
    def test_non_vgic_endpoint_does_not_require_year_heading(
        self, get: Mock, extract: Mock, upload: Mock
    ) -> None:
        self.connection.execute(
            "UPDATE SourceEndpoints SET Url = ? WHERE EndpointId = 20",
            ("https://example.com/reports",),
        )
        self.connection.commit()
        page = Mock()
        page.text = '<a href="/CA-report.pdf">CA Report (FY 2025-26)</a>'
        pdf_response = Mock()
        pdf_response.content = b"%PDF-1.7 test"
        get.side_effect = [page, pdf_response, pdf_response]
        extract.return_value = ExtractedPdf("Report", "text", None, None)
        upload.side_effect = lambda files: {
            path: f"pdfs/{name}" for path, name in files
        }

        added = crawl_pdf_endpoints(self._connection_factory, endpoint_id=20)

        self.assertEqual(added, 1)
        self.assertEqual(
            [call.args[0] for call in get.call_args_list],
            ["https://example.com/reports", "https://example.com/CA-report.pdf"],
        )

    def test_california_filter_does_not_match_canada_code(self) -> None:
        from src.ingestion.pdf_crawler import _matches_jurisdiction_prefix

        self.assertTrue(_matches_jurisdiction_prefix("CA Demand Response", "us-ca"))
        self.assertTrue(_matches_jurisdiction_prefix("California filing", "us-ca"))
        self.assertTrue(_matches_jurisdiction_prefix("CAISO proposal", "us-ca"))
        self.assertFalse(_matches_jurisdiction_prefix("Canada filing", "us-ca"))
        self.assertFalse(_matches_jurisdiction_prefix("MD filing", "us-ca"))

    def test_california_filter_requires_ca_prefix(self) -> None:
        from src.ingestion.pdf_crawler import _pdf_link_matches_jurisdiction

        self.assertTrue(
            _pdf_link_matches_jurisdiction(
                "https://example.com/filing.pdf", "CA filing title", "us-ca"
            )
        )
        self.assertTrue(
            _pdf_link_matches_jurisdiction(
                "https://example.com/CA-filing.pdf", "Filing title", "us-ca"
            )
        )
        self.assertFalse(
            _pdf_link_matches_jurisdiction(
                "https://example.com/filing.pdf", "New CA filing title", "us-ca"
            )
        )

    @patch("src.ingestion.pdf_crawler.upload_pdf_blobs")
    @patch("src.ingestion.pdf_crawler.extract_pdf")
    @patch("src.ingestion.pdf_crawler.requests.get")
    def test_non_vgic_endpoint_does_not_apply_jurisdiction_prefix(
        self, get: Mock, extract: Mock, upload: Mock
    ) -> None:
        self.connection.execute("INSERT INTO Jurisdictions VALUES (2, 'bc')")
        self.connection.execute("INSERT INTO Sources VALUES (2, 'BC Hydro', 2)")
        self.connection.execute(
            """
            INSERT INTO SourceEndpoints
            VALUES (21, 2, 'BC PDF crawl', 'https://example.com/reports',
                    'crawl', 'pdf', 1, NULL, NULL, NULL)
            """
        )
        self.connection.commit()
        page = Mock()
        page.text = """
            <p><strong>2026 (2 filings)</strong></p>
            <p><a href="/california-report.pdf">California filing</a></p>
            <p><a href="/british-columbia-report.pdf">Utility filing</a></p>
        """
        pdf_response = Mock()
        pdf_response.content = b"%PDF-1.7 test"
        get.side_effect = [page, pdf_response, pdf_response]
        extract.side_effect = [
            ExtractedPdf("BC report one", "text one", None, None),
            ExtractedPdf("BC report two", "text two", None, None),
        ]
        upload.side_effect = lambda files: {
            path: f"pdfs/{name}" for path, name in files
        }

        added = crawl_pdf_endpoints(
            self._connection_factory, endpoint_id=21, current_year=2026
        )

        self.assertEqual(added, 2)
        self.assertEqual(
            [call.args[0] for call in get.call_args_list],
            [
                "https://example.com/reports",
                "https://example.com/california-report.pdf",
                "https://example.com/british-columbia-report.pdf",
            ],
        )
        self.assertEqual(
            self.connection.execute(
                "SELECT EndpointId FROM Documents ORDER BY CanonicalUrl"
            ).fetchall(),
            [(21,), (21,)],
        )

    @patch("src.ingestion.pdf_crawler.requests.get")
    def test_records_endpoint_fetch_error(self, get: Mock) -> None:
        get.side_effect = requests.exceptions.Timeout("page timed out")

        with self.assertRaisesRegex(RuntimeError, "EndpointId\\(s\\): 20"):
            crawl_pdf_endpoints(self._connection_factory, endpoint_id=20)

        status = self.connection.execute(
            """
            SELECT LastFetchedAt, LastFetchIsSuccessful, LastFetchError
            FROM SourceEndpoints WHERE EndpointId = 20
            """
        ).fetchone()
        self.assertIsNotNone(status[0])
        self.assertEqual(status[1], 0)
        self.assertIn("Timeout", status[2])
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM Documents").fetchone()[0],
            0,
        )


if __name__ == "__main__":
    unittest.main()
