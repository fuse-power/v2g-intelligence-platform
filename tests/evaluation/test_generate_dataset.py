import unittest

from src.evaluation.generate_dataset import (
    _requested_date,
    _source_type,
    select_question_sources,
)


class GenerateDatasetTests(unittest.TestCase):
    def test_source_types_are_classified_from_azure_ingestion_metadata(self):
        cases = [
            ({"IngestionMethod": "feed", "ContentType": "xml"}, "rss"),
            ({"IngestionMethod": "feed", "ContentType": "json"}, "rss"),
            ({"IngestionMethod": "manual-pdf", "ContentType": "pdf"}, "manual_pdf"),
            ({"IngestionMethod": "crawl", "ContentType": "html"}, "crawl_html"),
            ({"IngestionMethod": "crawl", "ContentType": "pdf"}, "crawl_pdf"),
        ]

        for row, expected_type in cases:
            with self.subTest(row=row):
                self.assertEqual(_source_type(row), expected_type)

    def test_selects_five_documents_per_type_and_a_historical_crawl_pdf(self):
        rows = []
        for source_type, method, content_type in (
            ("rss", "feed", "xml"),
            ("manual_pdf", "manual-pdf", "pdf"),
            ("crawl_html", "crawl", "html"),
            ("crawl_pdf", "crawl", "pdf"),
        ):
            for index in range(5):
                is_crawled_pdf = source_type == "crawl_pdf"
                versions = (1, 2) if is_crawled_pdf else (1,)
                for version in versions:
                    rows.append({
                        "IngestionMethod": method,
                        "ContentType": content_type,
                        "DocumentId": f"{source_type}-{index}",
                        "Version": version,
                        "Status": "superseded" if is_crawled_pdf and version == 1 else "active",
                        "Title": f"Vehicle grid document {index}",
                        "RawText": "Vehicle grid charging details. " * 20,
                        "RawTextLength": 620,
                        "ValidFrom": "2025-01-01" if source_type != "crawl_html" else None,
                        "ValidTo": (
                            "2025-10-01" if is_crawled_pdf and version == 1 else None
                        ),
                        "Notes": (
                            "Imported from the manual PDF metadata workbook."
                            if source_type == "manual_pdf"
                            else None
                        ),
                    })

        selected = select_question_sources(rows)

        self.assertEqual(set(selected), {"rss", "manual_pdf", "crawl_html", "crawl_pdf"})
        self.assertTrue(all(len(sources) == 5 for sources in selected.values()))
        self.assertEqual(selected["crawl_pdf"][0]["Status"], "active")
        self.assertEqual(selected["crawl_pdf"][0]["_QuestionDate"], "2025-10-02")
        self.assertTrue(all(_requested_date(row) is None for row in selected["crawl_html"]))
        self.assertTrue(all(_requested_date(row) is None for row in selected["manual_pdf"]))


if __name__ == "__main__":
    unittest.main()
