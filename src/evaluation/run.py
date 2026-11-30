"""Run retrieval, temporal, citation, and optional answer evaluation against a reviewed dataset.

    python -m src.evaluation.run --dataset src/evaluation/datasets/approved.json
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from datetime import date, datetime, timezone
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
        "precision_at_1",
        "recall_at_5",
        "hit_rate_at_5",
        "precision_at_5",
        "ndcg_at_5",
        "correct_version_accuracy",
        "valid_for_requested_date_accuracy",
        "citation_validity",
        "citation_expected_source_match",
        "faithfulness",
        "answer_relevancy",
        "answer_correctness",
        "context_precision",
        "context_recall",
    )
    return {
        field: _average([record["metrics"] for record in records], field)
        for field in fields
    }


def _csv_value(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, default=str)
    return value


def _retrieved_document_result(document: dict[str, Any], rank: int) -> dict[str, Any]:
    distance = document.get("Distance")
    rerank_score = document.get("Score")
    return {
        "document_id": document.get("DocumentId"),
        "document_title": document.get("Title"),
        "chunk_id": document.get("ChunkId"),
        "DocVersion": document.get("DocVersion"),
        "URL": document.get("URL"),
        "rank": rank,
        "similarity_score": round(1 - float(distance), 6) if distance is not None else None,
        "rerank_score": round(float(rerank_score), 6) if rerank_score is not None else None,
    }


def _actual_citation_results(
    cited_sources: list[dict[str, Any]],
    retrieved_documents: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    citations = []
    for source in cited_sources:
        document_id = source.get("DocumentId", source.get("document_id"))
        version = source.get("DocVersion", source.get("version_id", source.get("version")))
        matches = [
            document for document in retrieved_documents
            if str(document.get("DocumentId")) == str(document_id)
            and (version is None or str(document.get("DocVersion")) == str(version))
        ]
        if not matches and document_id is None:
            source_url = source.get("URL", source.get("url"))
            if source_url is not None:
                matches = [
                    document for document in retrieved_documents
                    if str(document.get("URL")) == str(source_url)
                ]
        retrieved = matches[0] if matches else {}
        if document_id is None:
            document_id = retrieved.get("DocumentId")
        if version is None:
            version = retrieved.get("DocVersion")
        citation = {
            "document_id": document_id,
            "chunk_id": retrieved.get("ChunkId", source.get("ChunkId")),
            "DocVersion": version,
            "URL": source.get("URL", retrieved.get("URL")),
        }
        citations.append(citation)
    return citations


def run_evaluation(
    questions: list[dict[str, Any]],
    answer_enabled: bool = True,
    answer_evaluator: str = "none",
    local_db: bool = False,
) -> dict[str, Any]:
    from ..rag.retrieval import (
        MIN_FILTERED,
        USE_CATEGORY_FILTER,
        answer as rag_answer,
        classify_question,
        rerank,
        search,
    )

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

        candidates = []
        if USE_CATEGORY_FILTER:
            search_categories = [
                item for item in classify_question(question_text)
                if item != "Other"
            ]
            if search_categories:
                candidates = search(
                    question_text,
                    categories=search_categories,
                    local_db=local_db,
                )
        if len(candidates) < MIN_FILTERED:
            candidates = search(question_text, local_db=local_db)
        retrieved = rerank(
            question_text,
            candidates,
            keep=5,
            preserve_versions=True,
            requested_date=requested_date,
        )
        retrieval = retrieval_metrics(
            retrieved,
            relevant_ids,
            k=5,
            relevant_documents=expected,
        )
        temporal = temporal_metrics(retrieved, expected, requested_date)
        response_text = None
        cited_sources = []
        if answer_enabled:
            # answer() may return (text, sources) or (text, sources, followups).
            # Eval scores the answer body only — never invent follow-up / RAGAS scores.
            answered = rag_answer(question_text, retrieved)
            response_text, cited_sources = answered[0], answered[1]
        actual_citations = _actual_citation_results(cited_sources, retrieved)
        citation = citation_metrics(actual_citations, expected, retrieved) if answer_enabled else None
        citation_validity = (
            citation["valid_citation_count"] / citation["citation_count"]
            if citation and citation["citation_count"]
            else (0.0 if citation else None)
        )
        citation_expected_source_match = (
            citation["expected_source_match_count"] / len(expected)
            if citation and expected
            else (0.0 if citation else None)
        )
        metrics = {
            **retrieval,
            "correct_version_accuracy": temporal["correct_version_accuracy"],
            "valid_for_requested_date_accuracy": temporal["valid_for_requested_date_accuracy"],
            "citation_validity": citation_validity,
            "citation_expected_source_match": citation_expected_source_match,
            "faithfulness": None,
            "answer_relevancy": None,
            "answer_correctness": None,
            "context_precision": None,
            "context_recall": None,
        }
        retrieved_contexts = [item.get("ChunkText", "") for item in retrieved]
        record = {
            "question_id": question.get("question_id"),
            "category": category,
            "question": question_text,
            "expected_response_type": question.get("expected_response_type", "answer"),
            "requested_date": requested_date,
            "expected_answer": question.get("reference_answer"),
            "actual_answer": response_text,
            "actual_citations": actual_citations,
            "expected_citations": question.get("source_citations", []),
            "relevant_documents": expected,
            "retrieved_documents": [
                _retrieved_document_result(document, rank)
                for rank, document in enumerate(retrieved, start=1)
            ],
            "version_details": temporal["documents"],
            "citation_validation": citation,
            "metrics": metrics,
            "short_reasoning": question.get("short_reasoning"),
        }
        records.append(record)
        if answer_enabled and answer_evaluator == "ragas":
            ragas_cases.append({
                "question": question_text,
                "retrieved_contexts": retrieved_contexts,
                "answer": response_text or "",
                "reference_answer": question.get("reference_answer", ""),
            })

    if answer_evaluator == "ragas":
        from .ragas_adapter import evaluate_with_ragas

        answer_scores = evaluate_with_ragas(ragas_cases)
        score_index = 0
        for record in records:
            if answer_enabled:
                record["metrics"].update(answer_scores[score_index])
                score_index += 1
    elif answer_evaluator != "none":
        raise ValueError(f"Unsupported answer evaluator: {answer_evaluator}")

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        grouped[record["category"]].append(record)
    return {
        "schema_version": 2,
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
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    json_path = args.output_dir / f"evaluation_results_{timestamp}.json"
    csv_path = args.output_dir / f"evaluation_results_{timestamp}.csv"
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
