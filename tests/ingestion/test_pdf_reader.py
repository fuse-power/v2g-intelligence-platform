import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.ingestion.pdf_reader import extract_pdf, ingest_pdf_file


FIRST_PAGE = """1

September 15, 2026

Maryland Public Service Commission

Re: Case No. 9761 DRIVE Act Implementation - VGIC Comments
on Utilities Distribution System Capital Projects Deferral Potential Reports

Dear Mr. Johnston,

Effective Date: July 1, 2026
"""


class PdfReaderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_directory = tempfile.TemporaryDirectory()
        self.pdf_path = Path(self.temp_directory.name, "comments.pdf")
        self.pdf_path.write_bytes(b"%PDF sample")
        self.page = Mock()
        self.page.extract_text.return_value = FIRST_PAGE
        self.reader = Mock()
        self.reader.pages = [self.page]
        self.reader.metadata = Mock()
        self.reader.metadata.title = None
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
            INSERT INTO Sources VALUES (4, 'Vehicle-Grid Integration Council');
            INSERT INTO SourceEndpoints VALUES
                (17, 4, 'Manual PDF Upload', 'https://example.com/upload', 'manual_upload', 'pdf', 1, NULL, NULL, NULL);
            """
        )

    def tearDown(self) -> None:
        self.connection.close()
        self.temp_directory.cleanup()

    def _connection_factory(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    @patch("src.ingestion.pdf_reader.PdfReader")
    def test_extracts_first_page_title_publication_and_effective_dates(
        self, pdf_reader: Mock
    ) -> None:
        pdf_reader.return_value = self.reader

        extracted = extract_pdf(self.pdf_path)

        self.assertEqual(
            extracted.title,
            "Case No. 9761 DRIVE Act Implementation - VGIC Comments "
            "on Utilities Distribution System Capital Projects Deferral Potential Reports",
        )
        self.assertEqual(extracted.published_date, "2026-09-15")
        self.assertEqual(extracted.effective_date, "2026-07-01")
        self.assertEqual(extracted.content, FIRST_PAGE.strip())

    @patch("src.ingestion.pdf_reader.PdfReader")
    def test_uses_webpage_metadata_when_pdf_has_no_title_or_date(
        self, pdf_reader: Mock
    ) -> None:
        self.page.extract_text.return_value = "Report content without a title or date."
        pdf_reader.return_value = self.reader

        extracted = extract_pdf(
            self.pdf_path,
            webpage_title="Webpage report title",
            webpage_published_date="2026-08-12",
        )

        self.assertEqual(extracted.title, "Webpage report title")
        self.assertEqual(extracted.published_date, "2026-08-12")

    @patch("src.ingestion.pdf_reader.extract_pdf_ocr_text")
    @patch("src.ingestion.pdf_reader.PdfReader")
    def test_appends_ocr_text_without_saving_images(
        self, pdf_reader: Mock, extract_ocr_text: Mock
    ) -> None:
        pdf_reader.return_value = self.reader
        extract_ocr_text.return_value = [
            "[OCR text from PDF page 1]\nCapacity | Year\n50 MW | 2025"
        ]

        extracted = extract_pdf(self.pdf_path)

        self.assertIn("Capacity | Year\n50 MW | 2025", extracted.content)
        self.assertIn(FIRST_PAGE.strip(), extracted.content)

    @patch("src.ingestion.pdf_reader.PdfReader")
    def test_ingests_pdf_with_selected_endpoint(
        self, pdf_reader: Mock
    ) -> None:
        pdf_reader.return_value = self.reader

        added = ingest_pdf_file(
            self.connection,
            self.pdf_path,
            endpoint_id=17,
            title_override="Reviewed case filing title",
            retrieved_at="2026-10-14T23:00:00Z",
            notes="Jurisdiction confirmed from the Maryland PSC addressee.",
        )

        self.assertTrue(added)
        document = self.connection.execute(
            "SELECT EndpointId, Title, Publisher, DocumentType, BlobStoragePath FROM Documents"
        ).fetchone()
        self.assertEqual(
            document,
            (
                17,
                "Reviewed case filing title",
                "Vehicle-Grid Integration Council",
                "policy",
                None,
            ),
        )
        version = self.connection.execute(
            """
            SELECT PublishedAt, RetrievedAt, ValidFrom, RawText, Notes
            FROM DocumentVersions
            """
        ).fetchone()
        self.assertEqual(version[:3], (
            "2026-09-15",
            "2026-10-14T23:00:00Z",
            "2026-07-01",
        ))
        self.assertEqual(version[3], FIRST_PAGE.strip())
        self.assertIn("Maryland PSC addressee", version[4])
        self.assertIn("local file URI", version[4])

    @patch("src.ingestion.pdf_reader.PdfReader")
    def test_reingestion_preserves_manually_updated_document_type(
        self, pdf_reader: Mock
    ) -> None:
        pdf_reader.return_value = self.reader
        self.assertTrue(ingest_pdf_file(self.connection, self.pdf_path, endpoint_id=17))

        self.connection.execute(
            "UPDATE Documents SET DocumentType = 'article' WHERE EndpointId = 17"
        )
        self.assertFalse(ingest_pdf_file(self.connection, self.pdf_path, endpoint_id=17))

        document_type = self.connection.execute(
            "SELECT DocumentType FROM Documents WHERE EndpointId = 17"
        ).fetchone()
        self.assertEqual(document_type, ("article",))

    @patch("src.ingestion.pdf_reader.extract_pdf")
    @patch("src.ingestion.pdf_reader.upload_pdf_blobs")
    def test_folder_pipeline_uploads_and_persists_blob_path(
        self, upload: Mock, extract: Mock
    ) -> None:
        from src.ingestion.pdf_reader import ExtractedPdf, ingest_pdf_directory

        pdf_path = self.pdf_path
        extract.return_value = ExtractedPdf(
            title="PDF title",
            content=FIRST_PAGE.strip(),
            published_date="2026-09-15",
            effective_date="2026-07-01",
        )
        upload.side_effect = lambda files: {
            path: f"pdfs/{name}" for path, name in files
        }

        added = ingest_pdf_directory(
            self._connection_factory,
            endpoint_id=17,
            pdf_directory=self.temp_directory.name,
        )

        self.assertEqual(added, 1)
        upload.assert_called_once()
        document = self.connection.execute(
            "SELECT CanonicalUrl, BlobStoragePath FROM Documents"
        ).fetchone()
        self.assertEqual(document[0], pdf_path.resolve().as_uri())
        self.assertEqual(document[1], "pdfs/Manual-PDF-Upload/comments_v1.pdf")
        status = self.connection.execute(
            """
            SELECT LastFetchedAt, LastFetchIsSuccessful, LastFetchError
            FROM SourceEndpoints WHERE EndpointId = 17
            """
        ).fetchone()
        self.assertIsNotNone(status[0])
        self.assertEqual(status[1:], (1, None))

    @patch("src.ingestion.pdf_reader.extract_pdf")
    @patch("src.ingestion.pdf_reader.upload_pdf_blobs")
    def test_folder_uses_extracted_title_when_filename_changes(
        self, upload: Mock, extract: Mock
    ) -> None:
        from src.ingestion.pdf_reader import ExtractedPdf, ingest_pdf_directory

        extract.return_value = ExtractedPdf(
            title="PDF title",
            content=FIRST_PAGE.strip(),
            published_date="2026-09-15",
            effective_date="2026-07-01",
        )
        upload.side_effect = lambda files: {
            path: f"pdfs/{name}" for path, name in files
        }

        self.assertEqual(
            ingest_pdf_directory(
                self._connection_factory,
                endpoint_id=17,
                pdf_directory=self.temp_directory.name,
            ),
            1,
        )

        renamed_directory = tempfile.TemporaryDirectory()
        self.addCleanup(renamed_directory.cleanup)
        renamed_path = Path(renamed_directory.name, "renamed-file.pdf")
        renamed_path.write_bytes(b"%PDF sample changed filename")
        upload.reset_mock()

        self.assertEqual(
            ingest_pdf_directory(
                self._connection_factory,
                endpoint_id=17,
                pdf_directory=renamed_directory.name,
            ),
            0,
        )
        upload.assert_not_called()
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM Documents").fetchone()[0],
            1,
        )
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) FROM DocumentVersions").fetchone()[0],
            1,
        )


if __name__ == "__main__":
    unittest.main()
