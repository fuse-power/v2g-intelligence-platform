import unittest

from src.evaluation.generate_dataset import SOURCE_TYPE_ORDER
from src.evaluation.generate_multidoc_dataset import (
    append_questions,
    select_multidoc_sources,
    _validate_questions,
)


class MultiDocumentDatasetTests(unittest.TestCase):
    def test_selects_active_rawtext_sources_per_ingestion_type(self):
        rows = []
        for source_type, method, content_type in (
            ("rss", "feed", "xml"),
            ("manual_pdf", "manual-pdf", "pdf"),
            ("crawl_html", "crawl", "html"),
            ("crawl_pdf", "crawl", "pdf"),
        ):
            for index in range(8):
                rows.append({
                    "IngestionMethod": method,
                    "ContentType": content_type,
                    "DocumentId": f"{source_type}-{index}",
                    "Version": 1,
                    "Status": "active",
                    "Title": f"Vehicle grid document {index}",
                    "RawText": "Vehicle grid charging details. " * 20,
                    "RawTextLength": 620,
                })
            rows.append({
                "IngestionMethod": method,
                "ContentType": content_type,
                "DocumentId": f"{source_type}-inactive",
                "Version": 1,
                "Status": "superseded",
                "Title": "Vehicle grid inactive document",
                "RawText": "Vehicle grid charging details. " * 20,
                "RawTextLength": 620,
            })

        selected = select_multidoc_sources(rows)

        self.assertEqual(set(selected), set(SOURCE_TYPE_ORDER))
        self.assertTrue(all(len(sources) == 8 for sources in selected.values()))
        self.assertTrue(all(
            source["Status"] == "active"
            for sources in selected.values()
            for source in sources
        ))

    def test_validates_two_or_more_known_documents_as_expected_sources(self):
        sources = [
            {"DocumentId": index, "Version": 1}
            for index in range(10)
        ]
        questions = []
        for index in range(10):
            pair = (index // 2) * 2
            questions.append({
                "question": f"How do the two documents relate in case {index}?",
                "reference_answer": f"Combined evidence for case {index}.",
                "sources": [
                    {"document_id": pair, "version_id": 1},
                    {"document_id": pair + 1, "version_id": 1},
                ],
            })

        validated = _validate_questions(
            "rss",
            sources,
            {"questions": questions},
        )

        self.assertEqual(len(validated), 10)
        self.assertEqual(validated[0]["relevant_documents"], [
            {"document_id": 0, "expected_version_id": 1},
            {"document_id": 1, "expected_version_id": 1},
        ])

    def test_rejects_questions_with_only_one_expected_document(self):
        sources = [
            {"DocumentId": index, "Version": 1}
            for index in range(10)
        ]
        questions = [{
            "question": f"Question {index}?",
            "reference_answer": f"Answer {index}.",
            "sources": [{"document_id": index, "version_id": 1}],
        } for index in range(10)]

        with self.assertRaisesRegex(ValueError, "must reference 2 or 3 documents"):
            _validate_questions("rss", sources, {"questions": questions})

    def test_appends_forty_unverified_questions_without_replacing_existing(self):
        dataset = {
            "questions": [{"question_id": "Q060", "verified": True}],
            "verified": True,
        }
        questions_by_type = {
            source_type: [{
                "question": f"{source_type} synthesis question {index}?",
                "reference_answer": f"{source_type} synthesis answer {index}.",
                "relevant_documents": [
                    {"document_id": index * 2, "expected_version_id": 1},
                    {"document_id": index * 2 + 1, "expected_version_id": 1},
                ],
            } for index in range(10)]
            for source_type in SOURCE_TYPE_ORDER
        }

        updated = append_questions(dataset, questions_by_type, "test-model")

        self.assertEqual(len(updated["questions"]), 41)
        self.assertEqual(updated["questions"][0]["question_id"], "Q060")
        self.assertEqual(updated["questions"][1]["question_id"], "Q061")
        self.assertEqual(updated["questions"][-1]["question_id"], "Q100")
        self.assertTrue(updated["questions"][0]["verified"])
        self.assertTrue(all(
            question["verified"] is False
            and question["question_type"] == "multi_document_synthesis"
            and len(question["relevant_documents"]) == 2
            for question in updated["questions"][1:]
        ))
        self.assertFalse(updated["verified"])


if __name__ == "__main__":
    unittest.main()
