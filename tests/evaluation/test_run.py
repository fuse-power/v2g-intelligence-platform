import unittest
from unittest.mock import patch

from src.evaluation.run import _actual_citation_results, run_evaluation


class EvaluationResultTests(unittest.TestCase):
    def test_citation_without_ids_resolves_metadata_from_its_retrieved_url(self):
        citation = _actual_citation_results(
            [{"Number": 1, "URL": "https://example.com/doc"}],
            [{
                "DocumentId": 7,
                "DocVersion": 2,
                "ChunkId": 12,
                "URL": "https://example.com/doc",
            }],
        )

        self.assertEqual(citation, [{
            "document_id": 7,
            "chunk_id": 12,
            "DocVersion": 2,
            "URL": "https://example.com/doc",
        }])

    def test_question_results_compare_answers_and_rank_retrieved_chunks(self):
        retrieved = [
            {
                "ChunkId": 12,
                "DocumentId": 1,
                "DocVersion": 2,
                "Title": "Expected document",
                "URL": "https://example.com/expected",
                "Distance": 0.11,
                "Score": 0.86,
                "PublishedAt": "2025-01-01",
                "ValidFrom": "2025-01-01",
                "ValidTo": None,
                "Status": "active",
                "ChunkText": "Expected evidence.",
            },
            {
                "ChunkId": 25,
                "DocumentId": 3,
                "DocVersion": 1,
                "Title": "Other document",
                "URL": "https://example.com/other",
                "Distance": 0.18,
                "Score": 0.78,
                "PublishedAt": "2025-01-01",
                "ValidFrom": "2025-01-01",
                "ValidTo": None,
                "Status": "active",
                "ChunkText": "Other evidence.",
            },
        ]
        question = {
            "question_id": "Q001",
            "category": "test",
            "question": "What is the answer?",
            "reference_answer": "Expected answer.",
            "expected_response_type": "answer",
            "requested_date": "2025-02-01",
            "relevant_documents": [{"document_id": 1, "expected_version_id": 2}],
        }
        cited_sources = [{
            "Number": 1,
            "Title": "Expected document",
            "URL": "https://example.com/expected",
        }]

        with (
            patch("src.rag.retrieval.search", return_value=[]),
            patch("src.rag.retrieval.rerank", return_value=retrieved),
            patch("src.rag.retrieval.answer", return_value=("Actual answer.", cited_sources)),
        ):
            result = run_evaluation([question])

        self.assertEqual(
            list(result),
            ["schema_version", "dataset_review_status", "overall", "by_category", "questions"],
        )
        self.assertEqual(result["schema_version"], 2)
        record = result["questions"][0]
        self.assertEqual(record["expected_response_type"], "answer")
        self.assertEqual(record["expected_answer"], "Expected answer.")
        self.assertEqual(record["actual_answer"], "Actual answer.")
        self.assertEqual(record["actual_citations"], [{
            "document_id": 1,
            "chunk_id": 12,
            "DocVersion": 2,
            "URL": "https://example.com/expected",
        }])
        self.assertEqual(record["metrics"]["citation_validity"], 1.0)
        self.assertEqual(record["metrics"]["citation_expected_source_match"], 1.0)
        self.assertEqual(
            record["retrieved_documents"][0],
            {
                "document_id": 1,
                "document_title": "Expected document",
                "chunk_id": 12,
                "DocVersion": 2,
                "URL": "https://example.com/expected",
                "rank": 1,
                "similarity_score": 0.89,
                "rerank_score": 0.86,
            },
        )
        self.assertNotIn("ChunkText", record["retrieved_documents"][0])
        self.assertEqual(record["metrics"]["answer_correctness"], None)
        self.assertEqual(result["overall"]["recall_at_5"], 1.0)


if __name__ == "__main__":
    unittest.main()
