import unittest
from unittest.mock import Mock, patch

from src.evaluation.ragas_adapter import evaluate_with_ragas


class FakeScores:
    def iterrows(self):
        yield 0, {
            "faithfulness": 0.9,
            "answer_relevancy": 0.8,
            "answer_correctness": 0.7,
            "context_precision": 0.6,
            "context_recall": 0.5,
        }


class RagasAdapterTests(unittest.TestCase):
    def test_computes_context_precision_and_recall_from_reference_contexts(self):
        evaluation = Mock()
        evaluation.to_pandas.return_value = FakeScores()

        with (
            patch("ragas.EvaluationDataset.from_list", return_value=object()) as from_list,
            patch("ragas.evaluate", return_value=evaluation) as evaluate,
        ):
            result = evaluate_with_ragas([{
                "question": "What is supported?",
                "retrieved_contexts": ["Evidence from the source."],
                "answer": "A supported answer.",
                "reference_answer": "Expected answer.",
            }])

        metric_names = {metric.name for metric in evaluate.call_args.kwargs["metrics"]}
        self.assertEqual(metric_names, {
            "faithfulness",
            "answer_relevancy",
            "answer_correctness",
            "context_precision",
            "context_recall",
        })
        self.assertEqual(
            from_list.call_args.args[0][0],
            {
                "user_input": "What is supported?",
                "retrieved_contexts": ["Evidence from the source."],
                "response": "A supported answer.",
                "reference": "Expected answer.",
            },
        )
        self.assertEqual(result[0]["context_precision"], 0.6)
        self.assertEqual(result[0]["context_recall"], 0.5)


if __name__ == "__main__":
    unittest.main()
