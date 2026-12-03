"""Append draft questions that require synthesis across multiple Azure RawText documents.

    python -m src.evaluation.generate_multidoc_dataset
"""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from .generate_dataset import (
    DEFAULT_MODEL,
    DEFAULT_OUTPUT,
    SOURCE_TYPE_LABELS,
    SOURCE_TYPE_ORDER,
    _is_topic_relevant,
    _source_type,
    load_azure_source_rows,
)

ROOT = Path(__file__).resolve().parents[2]
QUESTIONS_PER_TYPE = 10
MAX_SOURCES_PER_TYPE = 12
MIN_SOURCES_PER_TYPE = 8
MAX_QUESTIONS_PER_SOURCE = 4


def select_multidoc_sources(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, dict[str, dict[str, Any]]] = {
        source_type: {} for source_type in SOURCE_TYPE_ORDER
    }
    for row in rows:
        source_type = _source_type(row)
        if source_type is None or str(row.get("Status") or "").casefold() != "active":
            continue
        if len(str(row.get("RawText") or "").strip()) < 500 or not _is_topic_relevant(row):
            continue
        document_id = str(row.get("DocumentId"))
        current = grouped[source_type].get(document_id)
        if current is None or int(row.get("Version") or 0) > int(current.get("Version") or 0):
            grouped[source_type][document_id] = row

    selected: dict[str, list[dict[str, Any]]] = {}
    for source_type in SOURCE_TYPE_ORDER:
        candidates = sorted(
            grouped[source_type].values(),
            key=lambda row: int(row.get("RawTextLength") or len(str(row.get("RawText") or ""))),
            reverse=True,
        )
        if len(candidates) < MIN_SOURCES_PER_TYPE:
            raise ValueError(
                f"Azure SQL has only {len(candidates)} usable {SOURCE_TYPE_LABELS[source_type]} "
                f"documents; at least {MIN_SOURCES_PER_TYPE} are required."
            )
        selected[source_type] = candidates[:MAX_SOURCES_PER_TYPE]
    return selected


def _generation_prompt(source_type: str, sources: list[dict[str, Any]]) -> str:
    source_blocks = [
        f"DOCUMENT ID: {source['DocumentId']}\n"
        f"VERSION: {source['Version']}\n"
        f"TITLE: {source['Title']}\n"
        f"CANONICAL URL: {source['CanonicalUrl']}\n"
        f"RAWTEXT:\n{source['RawText']}"
        for source in sources
    ]
    return (
        f"Create exactly {QUESTIONS_PER_TYPE} distinct evaluation questions from these "
        f"{SOURCE_TYPE_LABELS[source_type]} documents. Each question must require synthesizing "
        "evidence from 2 or 3 different documents to answer fully. Every listed document must "
        "contribute a specific, nonredundant fact to the reference answer; do not list a document "
        "that is not needed. Prefer coherent cross-document questions about a shared topic, "
        "program, policy, technology, organization, or development. Do not make questions that "
        "can be answered from only one listed document. Use only the supplied RawText, do not "
        "use outside knowledge, and keep each answer concise while covering each source's "
        "contribution. Do not ask date-scoped questions. Avoid personal contact details, postal "
        "or business addresses, and signatures. Use any one source in no more than "
        f"{MAX_QUESTIONS_PER_SOURCE} questions. Do not invent document IDs, versions, dates, "
        "facts, or quotes. Return a JSON object with a 'questions' array. Each item must have "
        "'question', 'reference_answer', and a 'sources' array of objects containing "
        "'document_id' and 'version_id'.\n\n"
        + "\n\n".join(source_blocks)
    )


def _validate_questions(
    source_type: str,
    sources: list[dict[str, Any]],
    generated: Any,
) -> list[dict[str, Any]]:
    if not isinstance(generated, dict):
        raise ValueError(f"Question generation must return a JSON object for {source_type}.")
    questions = generated.get("questions")
    if not isinstance(questions, list) or len(questions) != QUESTIONS_PER_TYPE:
        raise ValueError(
            f"Question generation must return exactly {QUESTIONS_PER_TYPE} questions for {source_type}."
        )

    source_by_key = {
        (str(source["DocumentId"]), str(source["Version"])): source
        for source in sources
    }
    usage_count: dict[tuple[str, str], int] = {}
    seen_questions: set[str] = set()
    validated = []
    for index, question in enumerate(questions, start=1):
        if not isinstance(question, dict):
            raise ValueError(f"{source_type} question {index} is not an object.")
        for field in ("question", "reference_answer"):
            if not isinstance(question.get(field), str) or not question[field].strip():
                raise ValueError(f"{source_type} question {index} has no {field}.")
        normalized_question = question["question"].strip().casefold()
        if normalized_question in seen_questions:
            raise ValueError(f"{source_type} question {index} duplicates an earlier question.")
        seen_questions.add(normalized_question)

        source_refs = question.get("sources")
        if not isinstance(source_refs, list) or not 2 <= len(source_refs) <= 3:
            raise ValueError(f"{source_type} question {index} must reference 2 or 3 documents.")
        expected_documents = []
        seen_document_ids = set()
        for source_ref in source_refs:
            if not isinstance(source_ref, dict):
                raise ValueError(f"{source_type} question {index} has an invalid source reference.")
            key = (str(source_ref.get("document_id")), str(source_ref.get("version_id")))
            source = source_by_key.get(key)
            if source is None or key[0] in seen_document_ids:
                raise ValueError(f"{source_type} question {index} has an unknown or duplicate source.")
            seen_document_ids.add(key[0])
            usage_count[key] = usage_count.get(key, 0) + 1
            expected_documents.append({
                "document_id": source["DocumentId"],
                "expected_version_id": source["Version"],
            })
        validated.append({
            "question": question["question"].strip(),
            "reference_answer": question["reference_answer"].strip(),
            "relevant_documents": expected_documents,
        })

    overused = [
        key for key, count in usage_count.items()
        if count > MAX_QUESTIONS_PER_SOURCE
    ]
    if overused:
        raise ValueError(
            f"{source_type} generation used a source in more than "
            f"{MAX_QUESTIONS_PER_SOURCE} questions."
        )
    return validated


def _generate_category(
    source_type: str,
    sources: list[dict[str, Any]],
    model: str,
    client: Any,
) -> list[dict[str, Any]]:
    messages = [
        {
            "role": "system",
            "content": (
                "Create evidence-grounded evaluation data. Do not use knowledge outside "
                "the supplied RawText, and cite only the supplied document IDs and versions."
            ),
        },
        {"role": "user", "content": _generation_prompt(source_type, sources)},
    ]
    for attempt in range(2):
        response = client.chat.completions.create(
            model=model,
            response_format={"type": "json_object"},
            messages=messages,
        )
        content = response.choices[0].message.content
        if not content:
            raise RuntimeError(f"Question generation returned an empty response for {source_type}.")
        try:
            generated = json.loads(content)
        except json.JSONDecodeError as error:
            raise RuntimeError(
                f"Question generation returned invalid JSON for {source_type}."
            ) from error
        try:
            return _validate_questions(source_type, sources, generated)
        except ValueError as error:
            if attempt == 1:
                raise
            messages.extend([
                {"role": "assistant", "content": content},
                {
                    "role": "user",
                    "content": (
                        f"Correct the JSON to address this validation error: {error}. "
                        "Keep exactly 10 questions; each must use 2 or 3 distinct supplied "
                        "documents and preserve their exact document IDs and versions. "
                        "Return only the corrected JSON."
                    ),
                },
            ])
    raise RuntimeError(f"Question generation failed for {source_type}.")


def append_questions(
    dataset: dict[str, Any],
    questions_by_type: dict[str, list[dict[str, Any]]],
    model: str,
) -> dict[str, Any]:
    existing_questions = dataset.get("questions")
    if not isinstance(existing_questions, list):
        raise ValueError("The dataset must contain a questions array.")
    if any(question.get("question_type") == "multi_document_synthesis" for question in existing_questions):
        raise ValueError("The dataset already contains generated multi-document questions.")

    question_numbers = [
        int(match.group(1))
        for question in existing_questions
        if isinstance(question, dict)
        and (match := re.fullmatch(r"Q(\d+)", str(question.get("question_id") or "")))
    ]
    next_number = max(question_numbers, default=len(existing_questions)) + 1
    appended = []
    for source_type in SOURCE_TYPE_ORDER:
        generated = questions_by_type.get(source_type)
        if not isinstance(generated, list) or len(generated) != QUESTIONS_PER_TYPE:
            raise ValueError(
                f"Expected {QUESTIONS_PER_TYPE} generated questions for {source_type}."
            )
        for question in generated:
            appended.append({
                "question_id": f"Q{next_number:03d}",
                "category": source_type,
                "question_type": "multi_document_synthesis",
                "question": question["question"],
                "reference_answer": question["reference_answer"],
                "requested_date": None,
                "relevant_documents": question["relevant_documents"],
                "verified": False,
            })
            next_number += 1

    dataset["questions"].extend(appended)
    dataset["generated_at"] = datetime.now(timezone.utc).isoformat()
    dataset["multi_document_generation_model"] = model
    dataset["review_status"] = "pending_review"
    dataset["verified"] = False
    dataset["review_notice"] = (
        "LLM-generated draft only. Review and verify every question and all expected "
        "documents before evaluation."
    )
    return dataset


def generate_and_append(dataset: dict[str, Any], model: str, client: Any) -> dict[str, Any]:
    sources_by_type = select_multidoc_sources(load_azure_source_rows())
    generated_by_type = {
        source_type: _generate_category(
            source_type,
            sources_by_type[source_type],
            model,
            client,
        )
        for source_type in SOURCE_TYPE_ORDER
    }
    return append_questions(dataset, generated_by_type, model)


def main(argv: list[str] | None = None) -> int:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--dataset", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--model", default=os.getenv("EVAL_LLM_MODEL", DEFAULT_MODEL))
    args = parser.parse_args(argv)
    if not args.dataset.is_file():
        parser.error(f"Dataset does not exist: {args.dataset}")

    try:
        from openai import OpenAI
    except ImportError as error:
        raise RuntimeError("Question generation requires the project's existing OpenAI client.") from error
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set.")

    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    updated = generate_and_append(dataset, args.model, OpenAI(api_key=api_key))
    args.dataset.write_text(
        json.dumps(updated, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Appended 40 multi-document draft questions to {args.dataset}.")
    print("All new questions remain unverified and require review.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
