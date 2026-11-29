"""Optional adapter for scoring existing RAG answers with RAGAS."""

from __future__ import annotations

import math
from typing import Any


def evaluate_with_ragas(cases: list[dict[str, Any]]) -> list[dict[str, float | None]]:
    """Score answer/context/reference triples without regenerating answers."""
    try:
        from ragas import EvaluationDataset, evaluate
        from ragas.metrics import (
            AnswerCorrectness,
            AnswerRelevancy,
            ContextPrecision,
            ContextRecall,
            Faithfulness,
        )
    except ImportError as error:
        raise RuntimeError(
            "RAGAS evaluation requires a compatible ragas installation. Install ragas 0.2.x "
            "and configure its judge LLM credentials, then rerun with --answer-evaluator ragas."
        ) from error

    samples = [
        {
            "user_input": case["question"],
            "retrieved_contexts": case["retrieved_contexts"],
            "response": case["answer"],
            "reference": case["reference_answer"],
        }
        for case in cases
    ]
    if not samples:
        return []
    dataset = EvaluationDataset.from_list(samples)
    scored = evaluate(
        dataset=dataset,
        metrics=[
            Faithfulness(),
            AnswerRelevancy(),
            AnswerCorrectness(),
            ContextPrecision(),
            ContextRecall(),
        ],
    ).to_pandas()
    metric_names = (
        "faithfulness",
        "answer_relevancy",
        "answer_correctness",
        "context_precision",
        "context_recall",
    )
    results = []
    for _, row in scored.iterrows():
        result = {}
        for metric_name in metric_names:
            value = row.get(metric_name)
            value = None if value is None else float(value)
            result[metric_name] = value if value is not None and math.isfinite(value) else None
        results.append(result)
    return results
