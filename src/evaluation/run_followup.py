"""Evaluate contextual follow-up questions without changing the standard RAG evaluation.

    python -m src.evaluation.run_followup --dataset src/evaluation/datasets/followup_questions.json
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..database.connection import add_local_db_argument
from ..rag.conversation import clean_turns, rewrite_standalone
from .run import DEFAULT_OUTPUT_DIR, _csv_value, run_evaluation

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET = Path(__file__).resolve().parent / "datasets" / "followup_questions.json"


def validate_dataset(dataset: dict[str, Any], allow_unreviewed: bool = False) -> list[dict[str, Any]]:
    if not isinstance(dataset, dict):
        raise ValueError("Dataset must be a JSON object.")
    questions = dataset.get("questions")
    if not isinstance(questions, list) or not questions:
        raise ValueError("Dataset must contain a non-empty questions array.")
    if not all(isinstance(question, dict) for question in questions):
        raise ValueError("Each follow-up case must be an object.")

    for question in questions:
        if not isinstance(question.get("follow_up_question"), str) or not question["follow_up_question"].strip():
            raise ValueError("Each follow-up case must have non-empty follow_up_question text.")
        if not isinstance(question.get("expected_standalone_question"), str) or not question["expected_standalone_question"].strip():
            raise ValueError("Each follow-up case must have expected_standalone_question text.")
        history = question.get("conversation_history")
        if not isinstance(history, list) or not clean_turns(history):
            raise ValueError("Each follow-up case must have non-empty conversation_history.")
        if not isinstance(question.get("relevant_documents"), list):
            raise ValueError("Each follow-up case must have a relevant_documents array.")

    if not allow_unreviewed and (
        dataset.get("verified") is not True
        or any(question.get("verified") is not True for question in questions)
    ):
        raise ValueError(
            "Dataset and every question must be reviewed and marked verified before evaluation. "
            "Use --allow-unreviewed only for a smoke test, not for ground-truth reporting."
        )
    return questions


def run_followup_evaluation(
    questions: list[dict[str, Any]],
    *,
    rewrite_client: Any = None,
    rewrite_model: str = "gpt-4o-mini",
    answer_enabled: bool = True,
    answer_evaluator: str = "none",
    local_db: bool = False,
) -> dict[str, Any]:
    """Rewrite follow-ups with their history, then use the existing RAG evaluator."""
    prepared = []
    for question in questions:
        history = clean_turns(question["conversation_history"])
        standalone_question = rewrite_standalone(
            question["follow_up_question"],
            history,
            client=rewrite_client,
            model=rewrite_model,
        )
        prepared.append({
            **question,
            "question": standalone_question,
        })

    result = run_evaluation(
        prepared,
        answer_enabled=answer_enabled,
        answer_evaluator=answer_evaluator,
        local_db=local_db,
    )
    for question, record in zip(questions, result["questions"]):
        record["conversation_history"] = clean_turns(question["conversation_history"])
        record["follow_up_question"] = question["follow_up_question"]
        record["expected_standalone_question"] = question["expected_standalone_question"]
        record["standalone_question"] = record["question"]
        record["question"] = question["follow_up_question"]
    result["evaluation_type"] = "follow_up"
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR / "followups",
    )
    parser.add_argument("--rewrite-model", default="gpt-4o-mini")
    parser.add_argument("--skip-answers", action="store_true")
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
    try:
        questions = validate_dataset(dataset, allow_unreviewed=args.allow_unreviewed)
    except ValueError as error:
        parser.error(str(error))
    if args.skip_answers and args.answer_evaluator != "none":
        parser.error("--answer-evaluator requires answers; do not combine it with --skip-answers.")
    if args.allow_unreviewed and dataset.get("verified") is not True:
        print(
            "WARNING: running against an unreviewed draft; do not report these as ground-truth scores.",
            file=sys.stderr,
        )

    from ..rag.retrieval import openai_client

    result = run_followup_evaluation(
        questions,
        rewrite_client=openai_client(),
        rewrite_model=args.rewrite_model,
        answer_enabled=not args.skip_answers,
        answer_evaluator=args.answer_evaluator,
        local_db=args.local_db,
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    json_path = args.output_dir / f"followup_evaluation_results_{timestamp}.json"
    csv_path = args.output_dir / f"followup_evaluation_results_{timestamp}.csv"
    json_path.write_text(
        json.dumps(result, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )
    fieldnames = sorted({key for record in result["questions"] for key in record})
    with csv_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows({
            key: _csv_value(value) for key, value in record.items()
        } for record in result["questions"])
    print(f"Wrote follow-up evaluation results to {json_path} and {csv_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
