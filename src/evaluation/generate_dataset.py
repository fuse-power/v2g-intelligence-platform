"""Generate five draft evaluation questions from Azure RawText per ingestion type.

    python -m src.evaluation.generate_dataset
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from ..database.connection import get_database_connection

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = Path(__file__).resolve().parent / "datasets" / "generated_questions.json"
DEFAULT_MODEL = "gpt-5.2"
QUESTIONS_PER_TYPE = 5
MAX_RAWTEXT_CHARS = 16000
TOPIC_TERMS = (
    "vehicle",
    "charging",
    "v2g",
    "electric",
    "grid",
    "battery",
    "utility",
    "energy",
    "ev",
    "transport",
)

SOURCE_QUERY = """
    SELECT e.IngestionMethod, e.ContentType, d.DocumentId, d.Title, d.CanonicalUrl,
           v.Version, v.Status, v.PublishedAt, v.ValidFrom, v.ValidTo, v.Notes,
           LEFT(v.RawText, ?) AS RawText, LEN(v.RawText) AS RawTextLength
    FROM dbo.SourceEndpoints AS e
    JOIN dbo.Documents AS d ON d.EndpointId = e.EndpointId
    JOIN dbo.DocumentVersions AS v ON v.DocumentId = d.DocumentId
    WHERE e.IsActive = 1
      AND v.Status IN ('active', 'superseded')
      AND NULLIF(LTRIM(RTRIM(v.RawText)), '') IS NOT NULL
    ORDER BY d.DocumentId, v.Version DESC
"""

SOURCE_TYPE_ORDER = ("rss", "manual_pdf", "crawl_html", "crawl_pdf")
SOURCE_TYPE_LABELS = {
    "rss": "RSS feed",
    "manual_pdf": "manually ingested PDF",
    "crawl_html": "crawled HTML page",
    "crawl_pdf": "crawled PDF",
}
SOURCE_TYPES_SQL = {
    "rss": ("feed", {"xml", "json"}),
    "manual_pdf": ("manual-pdf", {"pdf"}),
    "crawl_html": ("crawl", {"html"}),
    "crawl_pdf": ("crawl", {"pdf"}),
}


def _source_type(row: dict[str, Any]) -> str | None:
    method = str(row.get("IngestionMethod") or "").strip().casefold()
    content_type = str(row.get("ContentType") or "").strip().casefold()
    for source_type, (expected_method, content_types) in SOURCE_TYPES_SQL.items():
        if method == expected_method and content_type in content_types:
            return source_type
    return None


def _as_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _requested_date(row: dict[str, Any]) -> str | None:
    notes = str(row.get("Notes") or "").casefold()
    if "manual pdf metadata workbook" in notes:
        return None
    start = _as_date(row.get("ValidFrom"))
    end = _as_date(row.get("ValidTo"))
    if start is None or (end is not None and start >= end):
        return None
    return start.isoformat()


def _valid_on(row: dict[str, Any], requested_date: date) -> bool:
    start = _as_date(row.get("ValidFrom"))
    end = _as_date(row.get("ValidTo"))
    return (start is None or start <= requested_date) and (end is None or requested_date < end)


def _question_date(
    source_type: str,
    row: dict[str, Any],
    versions: list[dict[str, Any]],
) -> tuple[str | None, bool]:
    if source_type != "crawl_pdf":
        return _requested_date(row), False

    historical = [
        version for version in versions
        if str(version.get("Status", "")).casefold() == "superseded"
    ]
    if not historical:
        return _requested_date(row), False
    valid_to_dates = [_as_date(version.get("ValidTo")) for version in historical]
    if any(value is None for value in valid_to_dates):
        return None, True
    candidate = max(valid_to_dates) + timedelta(days=1)
    if not _valid_on(row, candidate) or any(
        _valid_on(version, candidate) for version in historical
    ):
        return None, True
    return candidate.isoformat(), True


def _date_source(
    sources: list[dict[str, Any]],
    source_type: str,
) -> dict[str, Any] | None:
    candidates = [source for source in sources if source.get("_QuestionDate")]
    if source_type == "crawl_pdf":
        historical = [
            source for source in candidates
            if source.get("_HasPriorVersion")
        ]
        if historical:
            return historical[0]
    return candidates[0] if candidates else None


def _is_topic_relevant(row: dict[str, Any]) -> bool:
    title = str(row.get("Title") or "").casefold()
    if "privacy" in title or "cookie" in title:
        return False
    text = str(row.get("RawText") or "").casefold()
    return any(term in title or term in text for term in TOPIC_TERMS)


def select_question_sources(
    rows: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, dict[str, list[dict[str, Any]]]] = {
        source_type: {} for source_type in SOURCE_TYPE_ORDER
    }
    for row in rows:
        source_type = _source_type(row)
        if source_type is None or len(str(row.get("RawText") or "").strip()) < 100:
            continue
        document_id = str(row.get("DocumentId"))
        grouped[source_type].setdefault(document_id, []).append(row)

    selected_by_type: dict[str, list[dict[str, Any]]] = {}
    for source_type in SOURCE_TYPE_ORDER:
        candidates = []
        for versions in grouped[source_type].values():
            active = [row for row in versions if str(row.get("Status", "")).casefold() == "active"]
            historical = [
                row for row in versions
                if str(row.get("Status", "")).casefold() == "superseded"
                and _requested_date(row) is not None
            ]
            if active:
                chosen = max(active, key=lambda row: int(row.get("RawTextLength") or 0))
            else:
                continue
            if _is_topic_relevant(chosen):
                question_date, has_prior_version = _question_date(source_type, chosen, versions)
                candidates.append({
                    **chosen,
                    "_QuestionDate": question_date,
                    "_HasPriorVersion": has_prior_version,
                })

        candidates.sort(
            key=lambda row: (
                bool(
                    source_type == "crawl_pdf"
                    and row.get("_HasPriorVersion")
                    and row.get("_QuestionDate")
                ),
                int(row.get("RawTextLength") or 0),
            ),
            reverse=True,
        )
        if len(candidates) < QUESTIONS_PER_TYPE:
            raise ValueError(
                f"Azure SQL has only {len(candidates)} usable {SOURCE_TYPE_LABELS[source_type]} "
                f"documents; {QUESTIONS_PER_TYPE} are required."
            )
        selected = candidates[:QUESTIONS_PER_TYPE]

        date_candidates = [
            row for row in candidates
            if row.get("_QuestionDate")
        ]
        if date_candidates and not any(row.get("_QuestionDate") for row in selected):
            preferred_date = _date_source(date_candidates, source_type)
            if preferred_date is not None:
                selected[-1] = preferred_date
        selected_by_type[source_type] = selected
    return selected_by_type


def load_azure_source_rows() -> list[dict[str, Any]]:
    with closing(get_database_connection()) as connection:
        cursor = connection.cursor()
        cursor.execute(SOURCE_QUERY, MAX_RAWTEXT_CHARS)
        columns = [column[0] for column in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def load_azure_sources() -> dict[str, list[dict[str, Any]]]:
    return select_question_sources(load_azure_source_rows())


def _generation_prompt(source_type: str, sources: list[dict[str, Any]]) -> str:
    source_blocks = []
    date_source = _date_source(sources, source_type)
    date_source_key = (
        (str(date_source["DocumentId"]), str(date_source["Version"]))
        if date_source is not None
        else None
    )
    for source in sources:
        key = (str(source["DocumentId"]), str(source["Version"]))
        requested_date = source.get("_QuestionDate") if key == date_source_key else None
        source_blocks.append(
            f"DOCUMENT ID: {source['DocumentId']}\n"
            f"VERSION: {source['Version']}\n"
            f"TITLE: {source['Title']}\n"
            f"CANONICAL URL: {source['CanonicalUrl']}\n"
            f"DATE SCOPE: {requested_date or 'No requested date; do not ask an as-of question.'}\n"
            f"RAWTEXT:\n{source['RawText']}"
        )
    return (
        f"Create exactly {QUESTIONS_PER_TYPE} answerable evaluation questions for the "
        f"{SOURCE_TYPE_LABELS[source_type]} sources below, exactly one question per source. "
        "Use only that source's RawText for its answer; do not combine documents or use outside knowledge. "
        "Questions and answers must test concrete facts stated in RawText. Keep answers concise. "
        "Avoid personal information such as individual contact details, postal/business addresses, or signatures. "
        "For the one source with a non-null date scope, ask explicitly 'As of YYYY-MM-DD' using that exact date. "
        "Do not add an as-of date to the other questions. "
        "Never invent facts, dates, document IDs, versions, or quotes. "
        "Return a JSON object with a 'questions' array. Each item must have question, reference_answer, "
        "document_id, and version_id.\n\n"
        + "\n\n".join(source_blocks)
    )


def _generate_category(
    source_type: str,
    sources: list[dict[str, Any]],
    model: str,
    client: Any,
) -> list[dict[str, Any]]:
    messages = [
        {
            "role": "system",
            "content": "Create evidence-grounded evaluation data. Do not use knowledge outside the supplied RawText.",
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
            raise RuntimeError(f"Question generation returned invalid JSON for {source_type}.") from error
        try:
            return _validate_category_questions(source_type, sources, generated)
        except ValueError as error:
            if attempt == 1:
                raise
            messages.extend([
                {"role": "assistant", "content": content},
                {
                    "role": "user",
                    "content": (
                        f"Correct the JSON to address this validation error: {error}. "
                        "Keep exactly one question per provided document/version. Return only the corrected JSON."
                    ),
                },
            ])
    raise RuntimeError(f"Question generation failed for {source_type}.")


def _validate_category_questions(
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
    seen_sources = set()
    validated = []
    date_source = _date_source(sources, source_type)
    for index, question in enumerate(questions, start=1):
        if not isinstance(question, dict):
            raise ValueError(f"{source_type} question {index} is not an object.")
        key = (str(question.get("document_id")), str(question.get("version_id")))
        source = source_by_key.get(key)
        if source is None or key in seen_sources:
            raise ValueError(f"{source_type} question {index} has an unknown or duplicate source version.")
        seen_sources.add(key)
        for field in ("question", "reference_answer"):
            if not isinstance(question.get(field), str) or not question[field].strip():
                raise ValueError(f"{source_type} question {index} has no {field}.")

        expected_date = (
            date_source.get("_QuestionDate")
            if date_source and key == (str(date_source["DocumentId"]), str(date_source["Version"]))
            else None
        )
        question_text = question["question"].strip()
        if expected_date and not re.search(
            rf"\bas of\s+{re.escape(expected_date)}\b",
            question_text,
            flags=re.IGNORECASE,
        ):
            question_text = f"As of {expected_date}, {question_text[0].lower() + question_text[1:]}"

        validated.append({
            "question": question_text,
            "reference_answer": question["reference_answer"].strip(),
            "requested_date": expected_date,
            "document_id": source["DocumentId"],
            "version_id": source["Version"],
        })
    if seen_sources != set(source_by_key):
        raise ValueError(f"Question generation did not use every selected {source_type} source.")
    return validated


def generate_dataset(model: str) -> dict[str, Any]:
    try:
        from openai import OpenAI
    except ImportError as error:
        raise RuntimeError("Question generation requires the project's existing OpenAI client.") from error

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set.")
    client = OpenAI(api_key=api_key)
    sources_by_type = load_azure_sources()
    questions = []
    for source_type in SOURCE_TYPE_ORDER:
        generated = _generate_category(
            source_type,
            sources_by_type[source_type],
            model,
            client,
        )
        for question in generated:
            question_id = f"Q{len(questions) + 1:03d}"
            questions.append({
                "question_id": question_id,
                "category": source_type,
                "question": question["question"],
                "reference_answer": question["reference_answer"],
                "requested_date": question["requested_date"],
                "relevant_documents": [{
                    "document_id": question["document_id"],
                    "expected_version_id": question["version_id"],
                }],
                "verified": False,
            })
    if len(questions) != QUESTIONS_PER_TYPE * len(SOURCE_TYPE_ORDER):
        raise RuntimeError("Generated dataset does not contain exactly 20 questions.")
    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "generation_model": model,
        "review_status": "pending_review",
        "verified": False,
        "review_notice": "LLM-generated draft only. Review and verify every question before evaluation.",
        "questions": questions,
    }


def main(argv: list[str] | None = None) -> int:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--model", default=os.getenv("EVAL_LLM_MODEL", DEFAULT_MODEL))
    args = parser.parse_args(argv)

    dataset = generate_dataset(args.model)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(dataset, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(dataset['questions'])} draft Azure RawText questions to {args.output}")
    print("All generated questions remain pending review and unverified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
