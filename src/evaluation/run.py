"""Run retrieval, temporal, citation, and optional answer evaluation against a reviewed dataset.

    python -m src.evaluation.run --dataset src/evaluation/datasets/approved.json
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

from ..database.connection import add_local_db_argument
from .metrics import citation_metrics, retrieval_metrics, temporal_metrics

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET = Path(__file__).resolve().parent / "datasets" / "approved.json"
DEFAULT_OUTPUT_DIR = ROOT / "data" / "evaluation-results"


def _expected_documents(question: dict[str, Any]) -> list[dict[str, Any]]:
    documents = question.get("relevant_documents")
    if documents is not None:
        return documents
    return [
        {"document_id": document_id}
        for document_id in question.get("supporting_document_ids", [])
    ]


def _average(records: list[dict[str, Any]], field: str) -> float | None:
    values = [record[field] for record in records if isinstance(record.get(field), (int, float))]
    return sum(values) / len(values) if values else None


def _aggregate(records: list[dict[str, Any]]) -> dict[str, Any]:
    fields = (
        "recall_at_5",
        "precision_at_5",
        "ndcg_at_5",
        "correct_version_accuracy",
        "valid_for_requested_date_accuracy",
        "citation_validity",
        "citation_expected_source_match",
        "faithfulness",
        "answer_relevancy",
        "answer_correctness",
    )
    return {field: _average(records, field) for field in fields}


def _csv_value(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, default=str)
    return value


def run_evaluation(
    questions: list[dict[str, Any]],
    answer_enabled: bool = True,
    answer_evaluator: str = "none",
    local_db: bool = False,
) -> dict[str, Any]:
    from ..rag.retrieval import answer as rag_answer
    from ..rag.retrieval import rerank, search

    records = []
    ragas_cases = []
    for question in questions:
        question_text = question["question"]
        category = question.get("category", "uncategorized")
        expected = _expected_documents(question)
        relevant_ids = [document["document_id"] for document in expected]
        requested_date = question.get("requested_date")
        if requested_date is None and category.lower() not in {"comparative", "comparison"}:
            requested_date = date.today().isoformat()

        candidates = search(question_text, local_db=local_db)
        retrieved = rerank(
            question_text,
            candidates,
            keep=5,
            preserve_versions=True,
            requested_date=requested_date,
        )
        retrieval = retrieval_metrics(retrieved, relevant_ids, k=5)
        temporal = temporal_metrics(retrieved, expected, requested_date)
        response_text = None
        cited_sources = []
        if answer_enabled:
            response_text, cited_sources = rag_answer(question_text, retrieved)
        citation = citation_metrics(cited_sources, expected, retrieved) if answer_enabled else None
        record = {
            "question_id": question.get("question_id"),
            "category": category,
            "question": question_text,
            "expected_response_type": question.get("expected_response_type", "answer"),
            "requested_date": requested_date,
            "relevant_documents": expected,
            "retrieved_documents": retrieved,
            **retrieval,
            **temporal,
            "answer": response_text,
            "cited_sources": cited_sources,
            "expected_citations": question.get("source_citations", []),
            "citation_validation": citation,
            "citation_validity": (
                citation["valid_citation_count"] / citation["citation_count"]
                if citation and citation["citation_count"]
                else (0.0 if citation else None)
            ),
            "citation_expected_source_match": (
                citation["expected_source_match_count"] / len(expected)
                if citation and expected
                else (0.0 if citation else None)
            ),
            "reference_answer": question.get("reference_answer"),
            "short_reasoning": question.get("short_reasoning"),
            "retrieved_contexts": [item.get("ChunkText", "") for item in retrieved],
        }
        records.append(record)
        if answer_enabled and answer_evaluator == "ragas":
            ragas_cases.append({
                "question": question_text,
                "retrieved_contexts": record["retrieved_contexts"],
                "answer": response_text or "",
                "reference_answer": question.get("reference_answer", ""),
            })

    if answer_evaluator == "ragas":
        from .ragas_adapter import evaluate_with_ragas

        answer_scores = evaluate_with_ragas(ragas_cases)
        score_index = 0
        for record in records:
            if answer_enabled:
                record.update(answer_scores[score_index])
                score_index += 1
    elif answer_evaluator != "none":
        raise ValueError(f"Unsupported answer evaluator: {answer_evaluator}")

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        grouped[record["category"]].append(record)
    return {
        "schema_version": 1,
        "dataset_review_status": "provided by dataset; generated datasets remain pending_review",
        "overall": _aggregate(records),
        "by_category": {category: _aggregate(items) for category, items in sorted(grouped.items())},
        "questions": records,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--skip-answers", action="store_true", help="evaluate retrieval/temporal metrics without generating RAG answers")
    parser.add_argument("--answer-evaluator", choices=("none", "ragas"), default="none")
    add_local_db_argument(parser)
    parser.add_argument(
        "--allow-unreviewed",
        action="store_true",
        help="allow a draft dataset for an explicit smoke test; results are not ground-truth scores",
    )
    args = parser.parse_args(argv)

    if not args.dataset.is_file():
        parser.error(f"Dataset does not exist: {args.dataset}")
    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    questions = dataset.get("questions")
    if not isinstance(questions, list) or not questions:
        parser.error("Dataset must contain a non-empty questions array.")
    if not all(
        isinstance(question, dict) and isinstance(question.get("question"), str)
        for question in questions
    ):
        parser.error("Each dataset question must be an object with question text.")
    if args.skip_answers and args.answer_evaluator != "none":
        parser.error("--answer-evaluator requires answers; do not combine it with --skip-answers.")
    if not args.allow_unreviewed and (
        dataset.get("verified") is not True
        or any(question.get("verified") is not True for question in questions)
    ):
        parser.error(
            "Dataset and every question must be reviewed and marked verified before evaluation. "
            "Use --allow-unreviewed only for a smoke test, not for ground-truth reporting."
        )
    if args.allow_unreviewed and dataset.get("verified") is not True:
        print("WARNING: running against an unreviewed draft; do not report these as ground-truth scores.", file=sys.stderr)

    result = run_evaluation(
        questions,
        answer_enabled=not args.skip_answers,
        answer_evaluator=args.answer_evaluator,
        local_db=args.local_db,
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    json_path = args.output_dir / "evaluation_results.json"
    csv_path = args.output_dir / "evaluation_results.csv"
    json_path.write_text(json.dumps(result, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    fieldnames = sorted({key for record in result["questions"] for key in record})
    with csv_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows({
            key: _csv_value(value) for key, value in record.items()
        } for record in result["questions"])
    print(f"Wrote evaluation results to {json_path} and {csv_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
