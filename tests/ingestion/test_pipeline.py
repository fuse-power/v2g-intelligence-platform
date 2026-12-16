import unittest
from unittest.mock import Mock, patch

from src.ingestion.pipeline import run_ingestion_pipeline


class IngestionPipelineTests(unittest.TestCase):
    @patch("src.ingestion.pipeline.ingest_html_sources", return_value=5)
    @patch("src.ingestion.pipeline.crawl_pdf_endpoints", return_value=4)
    @patch("src.ingestion.pipeline.ingest_rss_sources", return_value=3)
    def test_runs_both_stages_and_reports_versions(
        self, ingest_rss: Mock, crawl_pdfs: Mock, ingest_html: Mock
    ) -> None:
        connection_factory = Mock()

        result = run_ingestion_pipeline(connection_factory)

        self.assertEqual(result.rss_versions_added, 3)
        self.assertEqual(result.pdf_versions_added, 4)
        self.assertEqual(result.html_versions_added, 5)
        ingest_rss.assert_called_once_with(connection_factory)
        crawl_pdfs.assert_called_once_with(connection_factory)
        ingest_html.assert_called_once_with(connection_factory)

    @patch("src.ingestion.pipeline.ingest_html_sources", return_value=5)
    @patch("src.ingestion.pipeline.crawl_pdf_endpoints", return_value=4)
    @patch(
        "src.ingestion.pipeline.ingest_rss_sources",
        side_effect=ValueError("feed failure"),
    )
    def test_attempts_pdf_stage_and_surfaces_rss_failure(
        self, ingest_rss: Mock, crawl_pdfs: Mock, ingest_html: Mock
    ) -> None:
        with self.assertRaisesRegex(RuntimeError, r"RSS feeds \(ValueError\)"):
            run_ingestion_pipeline(Mock())

        ingest_rss.assert_called_once()
        crawl_pdfs.assert_called_once()
        ingest_html.assert_called_once()

    @patch("src.ingestion.pipeline.ingest_html_sources", return_value=5)
    @patch(
        "src.ingestion.pipeline.crawl_pdf_endpoints",
        side_effect=OSError("storage failure"),
    )
    @patch("src.ingestion.pipeline.ingest_rss_sources", return_value=3)
    def test_surfaces_pdf_failure_after_rss_succeeds(
        self, ingest_rss: Mock, crawl_pdfs: Mock, ingest_html: Mock
    ) -> None:
        with self.assertRaisesRegex(RuntimeError, r"PDF crawlers \(OSError\)"):
            run_ingestion_pipeline(Mock())

        ingest_rss.assert_called_once()
        crawl_pdfs.assert_called_once()
        ingest_html.assert_called_once()


if __name__ == "__main__":
    unittest.main()
