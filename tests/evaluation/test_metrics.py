import json
import math
import unittest
from datetime import date, datetime
from unittest.mock import Mock, patch

from src.evaluation.metrics import citation_metrics, retrieval_metrics, temporal_metrics
from src.rag.retrieval import rerank, search, vector_parameter


class RetrievalMetricTests(unittest.TestCase):
    def test_recall_precision_and_ndcg_with_multiple_relevant_documents(self):
        retrieved = [
            {"DocumentId": 2, "DocVersion": 1},
            {"DocumentId": 1, "DocVersion": 1},
            {"DocumentId": 1, "DocVersion": 2},
            {"DocumentId": 3, "DocVersion": 1},
        ]

        metrics = retrieval_metrics(retrieved, [1, 2], k=5)

        self.assertEqual(metrics["recall_at_5"], 1.0)
        self.assertEqual(metrics["hit_rate_at_5"], 1.0)
        self.assertEqual(metrics["precision_at_5"], 0.4)
        self.assertEqual(metrics["precision_at_1"], 1.0)
        self.assertEqual(metrics["ndcg_at_5"], 1.0)

    def test_empty_retrieval_returns_zero_metrics(self):
        metrics = retrieval_metrics([], [1, 2], k=5)

        self.assertEqual(metrics, {
            "recall_at_5": 0.0,
            "hit_rate_at_5": 0.0,
            "precision_at_5": 0.0,
            "precision_at_1": 0.0,
            "ndcg_at_5": 0.0,
        })

    def test_no_relevant_documents_returns_zero_metrics(self):
        metrics = retrieval_metrics([{"DocumentId": 1}], [], k=5)

        self.assertEqual(metrics["recall_at_5"], 0.0)
        self.assertEqual(metrics["hit_rate_at_5"], 0.0)
        self.assertEqual(metrics["precision_at_5"], 0.0)
        self.assertEqual(metrics["ndcg_at_5"], 0.0)

    def test_hit_rate_is_one_if_any_relevant_document_is_retrieved(self):
        metrics = retrieval_metrics(
            [{"DocumentId": 2}, {"DocumentId": 4}],
            [1, 2, 3],
            k=5,
        )

        self.assertEqual(metrics["hit_rate_at_5"], 1.0)
        self.assertAlmostEqual(metrics["recall_at_5"], 1 / 3)

    def test_ndcg_rewards_the_expected_version_for_date_scoped_questions(self):
        retrieved = [
            {"DocumentId": 7, "DocVersion": 3},
            {"DocumentId": 7, "DocVersion": 2},
        ]

        metrics = retrieval_metrics(
            retrieved,
            [7],
            k=5,
            relevant_documents=[{"document_id": 7, "expected_version_id": 2}],
        )

        self.assertEqual(metrics["recall_at_5"], 1.0)
        self.assertEqual(metrics["precision_at_5"], 0.2)
        self.assertEqual(metrics["precision_at_1"], 1.0)
        self.assertAlmostEqual(metrics["ndcg_at_5"], 1 / math.log2(3))

    def test_query_vector_is_split_into_bounded_varchar_parameters(self):
        vector = [0.1] * 1536

        expression, parts, sizes = vector_parameter(vector)

        self.assertIn("CAST(? AS VARCHAR(MAX))", expression)
        self.assertIn("AS VARCHAR(3000)", expression)
        self.assertIn("AS VECTOR(1536)", expression)
        self.assertTrue(all(len(part) <= 3000 for part in parts))
        self.assertEqual(len(parts), len(sizes))
        self.assertEqual(sizes[0][1], 3000)
        self.assertEqual("".join(parts), json.dumps(vector, separators=(",", ":")))

    def test_search_binds_top_k_and_split_vector_params(self):
        cursor = Mock()
        cursor.description = [("DocumentId",)]
        cursor.fetchall.return_value = [(1,)]
        connection = Mock()
        connection.cursor.return_value = cursor
        vector = [0.1] * 1536

        with (
            patch("src.rag.retrieval.embed_question", return_value=vector),
            patch("src.rag.retrieval.get_database_connection", return_value=connection),
        ):
            result = search("test question", top_k=7, local_db=True)

        self.assertEqual(result, [{"DocumentId": 1}])
        connection.cursor.assert_called_once_with()
        self.assertEqual(cursor.execute.call_args.args[1], 7)
        self.assertTrue(all(len(part) <= 3000 for part in cursor.execute.call_args.args[2:]))
        self.assertIn("VECTOR(1536)", cursor.execute.call_args.args[0])
        connection.close.assert_called_once_with()


class TemporalMetricTests(unittest.TestCase):
    def setUp(self):
        self.versions = [
            {
                "DocumentId": 7,
                "DocVersion": 1,
                "PublishedAt": "2024-01-15",
                "ValidFrom": "2024-02-01",
                "ValidTo": "2025-04-01",
                "RetrievedAt": "2024-01-20",
            },
            {
                "DocumentId": 7,
                "DocVersion": 2,
                "PublishedAt": "2025-03-01",
                "ValidFrom": "2025-04-01",
                "ValidTo": "2026-04-01",
                "RetrievedAt": "2025-03-05",
            },
            {
                "DocumentId": 7,
                "DocVersion": 3,
                "PublishedAt": "2026-03-15",
                "ValidFrom": "2026-04-01",
                "ValidTo": None,
                "RetrievedAt": "2026-03-20",
            },
        ]

    def test_correct_version_accuracy_for_historical_and_current_questions(self):
        historical = temporal_metrics(
            self.versions,
            [{"document_id": 7, "expected_version_id": 2}],
            "2025-06-01",
        )
        current = temporal_metrics(
            self.versions,
            [{"document_id": 7, "expected_version_id": 3}],
            "2026-06-01",
        )

        self.assertEqual(historical["correct_version_accuracy"], 1.0)
        self.assertEqual(historical["valid_for_requested_date_accuracy"], 1.0)
        self.assertEqual(current["correct_version_accuracy"], 1.0)
        self.assertEqual(current["valid_for_requested_date_accuracy"], 1.0)

    def test_published_and_ingested_dates_do_not_replace_effective_dates(self):
        retrieved = [{
            "DocumentId": 7,
            "DocVersion": 3,
            "PublishedAt": date(2026, 3, 15),
            "RetrievedAt": datetime(2026, 3, 20),
            "ValidFrom": date(2026, 4, 1),
            "ValidTo": None,
        }]

        result = temporal_metrics(
            retrieved,
            [{"document_id": 7, "expected_version_id": 3}],
            "2026-03-25",
        )

        self.assertEqual(result["correct_version_accuracy"], 1.0)
        self.assertEqual(result["valid_for_requested_date_accuracy"], 0.0)

    def test_empty_retrieval_has_zero_temporal_accuracy(self):
        result = temporal_metrics([], [{"document_id": 7, "expected_version_id": 1}], "2025-01-01")

        self.assertEqual(result["correct_version_accuracy"], 0.0)
        self.assertEqual(result["valid_for_requested_date_accuracy"], 0.0)

    def test_comparison_without_requested_date_does_not_claim_date_validity(self):
        result = temporal_metrics(
            self.versions,
            [{"document_id": 7, "expected_version_ids": [1, 2, 3]}],
            None,
        )

        self.assertEqual(result["correct_version_accuracy"], 1.0)
        self.assertIsNone(result["valid_for_requested_date_accuracy"])

    def test_comparison_version_accuracy_requires_every_expected_version(self):
        result = temporal_metrics(
            self.versions[:1],
            [{"document_id": 7, "expected_version_ids": [1, 2, 3]}],
            None,
        )

        self.assertAlmostEqual(result["correct_version_accuracy"], 1 / 3)


class CitationMetricTests(unittest.TestCase):
    def test_validity_is_separate_from_expected_source_match(self):
        retrieved = [{"DocumentId": 7, "DocVersion": 2}]
        result = citation_metrics(
            [{"DocumentId": 7, "DocVersion": 2}, {"DocumentId": 8, "DocVersion": 1}],
            [{"document_id": 7, "expected_version_id": 2}],
            retrieved,
        )

        self.assertEqual(result["valid_citation_count"], 1)
        self.assertEqual(result["invalid_document_ids"], ["8"])
        self.assertEqual(result["missing_expected_document_ids"], [])
        self.assertEqual(result["unexpected_document_ids"], ["8"])
        self.assertEqual(result["expected_source_match_count"], 1)
        self.assertFalse(result["existence_is_support"])

    def test_nonexistent_version_is_reported_as_invalid(self):
        result = citation_metrics(
            [{"DocumentId": 7, "DocVersion": 9}],
            [{"document_id": 7, "expected_version_id": 2}],
            [{"DocumentId": 7, "DocVersion": 2}],
        )

        self.assertEqual(result["valid_citation_count"], 0)
        self.assertEqual(
            result["invalid_version_ids"],
            [{"document_id": "7", "version_id": "9"}],
        )
        self.assertEqual(result["expected_source_match_count"], 0)


class VersionRerankingTests(unittest.TestCase):
    def setUp(self):
        self.questions = [
            {"question": "What is the current policy?", "requested_date": "2026-06-01"},
            {"question": "What was the historical policy?", "requested_date": "2025-06-01"},
            {"question": "Compare all policy versions.", "requested_date": None},
        ]
        self.rows = [
            {
                "DocumentId": 7,
                "DocVersion": 1,
                "PublishedAt": date(2024, 1, 15),
                "ValidFrom": date(2024, 2, 1),
                "ValidTo": date(2025, 4, 1),
                "Distance": 0.01,
            },
            {
                "DocumentId": 7,
                "DocVersion": 2,
                "PublishedAt": date(2025, 3, 1),
                "ValidFrom": date(2025, 4, 1),
                "ValidTo": date(2026, 4, 1),
                "Distance": 0.02,
            },
            {
                "DocumentId": 7,
                "DocVersion": 3,
                "PublishedAt": date(2026, 3, 15),
                "ValidFrom": date(2026, 4, 1),
                "ValidTo": None,
                "Distance": 0.03,
            },
        ]

    def test_current_historical_and_comparison_queries_select_expected_versions(self):
        current_question, historical_question, comparison_question = self.questions
        current = rerank(
            current_question["question"],
            self.rows,
            keep=5,
            preserve_versions=True,
            requested_date=current_question["requested_date"],
        )
        historical = rerank(
            historical_question["question"],
            self.rows,
            keep=5,
            preserve_versions=True,
            requested_date=historical_question["requested_date"],
        )
        comparison = rerank(
            comparison_question["question"],
            self.rows,
            keep=5,
            preserve_versions=True,
        )

        self.assertEqual([row["DocVersion"] for row in current], [3])
        self.assertEqual([row["DocVersion"] for row in historical], [2])
        self.assertEqual({row["DocVersion"] for row in comparison}, {2, 3})

    def test_default_reranking_keeps_at_most_two_chunks_per_document(self):
        results = rerank("current policy", self.rows, keep=5)

        self.assertEqual(len(results), 2)


if __name__ == "__main__":
    unittest.main()
