"""Generate a draft ground-truth question set from PDFs in data/eval-pdf.

    python -m src.evaluation.generate_pdf_dataset --output src/evaluation/datasets/generated_questions.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PDF_DIR = ROOT / "data" / "eval-pdf"
DEFAULT_OUTPUT = Path(__file__).resolve().parent / "datasets" / "generated_questions.json"
DEFAULT_MODEL = "gpt-5.2"


def _stable_document_id(path: Path) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", path.stem).strip("-").lower()
    fingerprint = hashlib.sha256(path.name.encode("utf-8")).hexdigest()[:10]
    return f"eval-{slug}-{fingerprint}"


def _metadata_value(value: Any) -> str | None:
    return str(value) if value is not None else None


def extract_pdf_document(path: Path, document_map: dict[str, Any]) -> dict[str, Any]:
    reader = PdfReader(path)
    pages = [
        {"page_number": page_number, "text": page.extract_text() or ""}
        for page_number, page in enumerate(reader.pages, start=1)
    ]
    if not any(page["text"].strip() for page in pages):
        raise ValueError(f"No selectable text found in {path.name}; OCR is required for this PDF.")

    override = document_map.get(path.name, {})
    metadata = reader.metadata
    document_id = str(override.get("document_id") or _stable_document_id(path))
    version_id = override.get("version_id")
    if version_id is None:
        version_id = override.get("version", 1)
    return {
        "document_id": document_id,
        "version_id": version_id,
        "version": override.get("version", 1),
        "filename": path.name,
        "page_count": len(pages),
        "title": override.get("title") or (_metadata_value(metadata.title) if metadata else None) or path.stem,
        "pdf_metadata": {
            "title": _metadata_value(metadata.title) if metadata else None,
            "author": _metadata_value(metadata.author) if metadata else None,
            "subject": _metadata_value(metadata.subject) if metadata else None,
            "creator": _metadata_value(metadata.creator) if metadata else None,
            "producer": _metadata_value(metadata.producer) if metadata else None,
            "creation_date": _metadata_value(metadata.creation_date) if metadata else None,
            "modification_date": _metadata_value(metadata.modification_date) if metadata else None,
        },
        "published_at": override.get("published_at"),
        "effective_from": override.get("effective_from"),
        "effective_to": override.get("effective_to"),
        "ingested_at": override.get("ingested_at"),
        "pages": pages,
    }


def _normalized(text: str) -> str:
    return " ".join(text.casefold().split())


def _validate_citation(
    citation: dict[str, Any],
    documents: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any]:
    citation = dict(citation)
    document_id = str(citation.get("document_id", ""))
    version_id = str(citation.get("version_id", ""))
    document = documents.get((document_id, version_id))
    page_number = citation.get("page_number")
    page = None
    if document is not None and isinstance(page_number, int):
        page = next((item for item in document["pages"] if item["page_number"] == page_number), None)
    quote = citation.get("quote")
    quote_found = bool(
        page and isinstance(quote, str) and quote.strip()
        and _normalized(quote) in _normalized(page["text"])
    )
    citation["citation_valid"] = bool(
        document
        and page is not None
        and quote_found
    )
    citation["quote_found"] = quote_found
    return citation


def _generation_prompt(documents: list[dict[str, Any]]) -> str:
    source_blocks = []
    for document in documents:
        page_text = "\n\n".join(
            f"[PAGE {page['page_number']}]\n{page['text']}" for page in document["pages"]
        )
        source_blocks.append(
            f"DOCUMENT ID: {document['document_id']}\n"
            f"VERSION ID: {document['version_id']}\n"
            f"TITLE: {document['title']}\n"
            f"CONTENT (page labels are authoritative):\n{page_text}"
        )
    return (
        "Create a draft evaluation question set using only the supplied document contents. "
        "Return a JSON object with a 'questions' array. Include a variety of factual, eligibility, "
        "technical, comparative, and unanswerable questions. Include at least one of each category "
        "when the source contents make it possible. Comparative questions should compare supported facts "
        "across supplied documents or versions. At least one unanswerable question must request information "
        "that the supplied contents do not establish. Do not answer an unanswerable question by guessing.\n\n"
        "Each question object must contain: category, question, reference_answer, short_reasoning, "
        "expected_response_type ('answer' or 'insufficient_information'), requested_date (ISO date or null), "
        "and citations (array of objects with document_id, version_id, page_number, and a short exact quote). "
        "Use inline citation markers such as [1] in the reference_answer and keep it concise, in the RAG "
        "assistant's short factual-answer style. For eligibility questions include a brief explanation of "
        "which stated conditions are or are not met. For insufficient-information cases, the reference answer "
        "must explicitly say the supplied sources do not contain enough information. Never invent a date, "
        "amount, eligibility rule, document ID, version ID, page, or quote. Cite every factual answer claim. "
        "For unanswerable questions citations should be empty. Use only these categories: factual, eligibility, "
        "technical, comparative, unanswerable.\n\n"
        + "\n\n".join(source_blocks)
    )


def generate_questions(
    documents: list[dict[str, Any]],
    model: str,
    api_key: str | None = None,
) -> dict[str, Any]:
    try:
        from openai import OpenAI
    except ImportError as error:
        raise RuntimeError(
            "The PDF question generator needs the existing OpenAI client; install the openai package "
            "in the project environment."
        ) from error

    api_key = api_key or os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set.")
    client = OpenAI(api_key=api_key)
    response = client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "system",
                "content": "You create evidence-grounded evaluation data. Do not use knowledge outside the supplied documents.",
            },
            {"role": "user", "content": _generation_prompt(documents)},
        ],
    )
    content = response.choices[0].message.content
    if not content:
        raise RuntimeError("The question-generation model returned an empty response.")
    try:
        generated = json.loads(content)
    except json.JSONDecodeError as error:
        raise RuntimeError("The question-generation model did not return valid JSON.") from error
    questions = generated.get("questions")
    if not isinstance(questions, list):
        raise ValueError("The generated JSON must contain a questions array.")

    documents_by_version = {
        (document["document_id"], str(document["version_id"])): document
        for document in documents
    }
    output_questions = []
    for index, generated_question in enumerate(questions, start=1):
        if not isinstance(generated_question, dict):
            raise ValueError(f"Generated question {index} is not a JSON object.")
        required_fields = {
            "category",
            "question",
            "reference_answer",
            "short_reasoning",
            "expected_response_type",
            "requested_date",
            "citations",
        }
        missing_fields = required_fields - generated_question.keys()
        if missing_fields:
            raise ValueError(f"Generated question {index} is missing fields: {sorted(missing_fields)}.")
        category = generated_question.get("category")
        if category not in {"factual", "eligibility", "technical", "comparative", "unanswerable"}:
            raise ValueError(f"Generated question {index} has an unsupported category: {category!r}.")
        question_text = generated_question.get("question")
        reference_answer = generated_question.get("reference_answer")
        if not isinstance(question_text, str) or not question_text.strip():
            raise ValueError(f"Generated question {index} has no question text.")
        if not isinstance(reference_answer, str) or not reference_answer.strip():
            raise ValueError(f"Generated question {index} has no reference answer.")
        reasoning = generated_question["short_reasoning"]
        if not isinstance(reasoning, str):
            raise ValueError(f"Generated question {index} short_reasoning must be a string.")
        expected_response_type = generated_question["expected_response_type"]
        if expected_response_type not in {"answer", "insufficient_information"}:
            raise ValueError(f"Generated question {index} has an unsupported expected response type.")
        if (category == "unanswerable") != (expected_response_type == "insufficient_information"):
            raise ValueError(f"Generated question {index} category and expected response type disagree.")
        requested_date = generated_question.get("requested_date")
        if requested_date is not None:
            try:
                datetime.fromisoformat(requested_date)
            except (TypeError, ValueError) as error:
                raise ValueError(f"Generated question {index} has an invalid requested_date.") from error
        raw_citations = generated_question["citations"]
        if not isinstance(raw_citations, list):
            raise ValueError(f"Generated question {index} citations must be an array.")
        if not all(isinstance(citation, dict) for citation in raw_citations):
            raise ValueError(f"Generated question {index} contains a citation that is not an object.")
        if expected_response_type == "answer" and not raw_citations:
            raise ValueError(f"Answerable question {index} must include source citations.")
        if expected_response_type == "insufficient_information" and raw_citations:
            raise ValueError(f"Unanswerable question {index} must not include source citations.")
        citations = [
            _validate_citation(citation, documents_by_version)
            for citation in raw_citations
        ]
        cited_versions: dict[str, dict[str, dict[str, Any]]] = {}
        for citation in citations:
            document_id = str(citation.get("document_id"))
            version_id = str(citation.get("version_id"))
            document = documents_by_version.get((document_id, version_id))
            if document is not None:
                cited_versions.setdefault(document_id, {})[version_id] = document
        supporting_document_ids = sorted(cited_versions)
        relevant_documents = []
        for document_id, versions in sorted(cited_versions.items()):
            ordered_versions = sorted(versions.values(), key=lambda item: str(item["version_id"]))
            version_ids = [item["version_id"] for item in ordered_versions]
            relevant = {
                "document_id": document_id,
                "expected_version_ids": version_ids,
                "versions": [
                    {
                        "version_id": item["version_id"],
                        "version": item["version"],
                        "published_at": item["published_at"],
                        "effective_from": item["effective_from"],
                        "effective_to": item["effective_to"],
                        "ingested_at": item["ingested_at"],
                    }
                    for item in ordered_versions
                ],
            }
            if len(version_ids) == 1:
                relevant["expected_version_id"] = version_ids[0]
                relevant["version"] = ordered_versions[0]["version"]
            relevant_documents.append(relevant)
        output_questions.append({
            "question_id": f"generated-{index:03d}",
            "category": category,
            "question": question_text,
            "reference_answer": reference_answer,
            "short_reasoning": reasoning,
            "expected_response_type": expected_response_type,
            "insufficient_information_expected": expected_response_type == "insufficient_information",
            "requested_date": generated_question.get("requested_date"),
            "supporting_document_ids": supporting_document_ids,
            "relevant_documents": relevant_documents,
            "source_citations": citations,
            "review_status": "pending_review",
            "reviewed": False,
            "verified": False,
        })

    categories = {question["category"] for question in output_questions}
    required_categories = {"factual", "eligibility", "technical", "comparative", "unanswerable"}
    missing_categories = required_categories - categories
    if missing_categories:
        raise ValueError(f"Generated dataset is missing question categories: {sorted(missing_categories)}.")

    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "generation_model": model,
        "review_status": "pending_review",
        "verified": False,
        "review_notice": "LLM-generated draft only. Team review is required before use as ground truth.",
        "source_documents": [
            {key: value for key, value in document.items() if key != "pages"}
            for document in documents
        ],
        "questions": output_questions,
    }


def main(argv: list[str] | None = None) -> int:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pdf-dir", type=Path, default=DEFAULT_PDF_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--document-map", type=Path, help="Optional JSON mapping PDF filenames to production IDs and dates.")
    parser.add_argument("--model", default=os.getenv("EVAL_LLM_MODEL", DEFAULT_MODEL))
    args = parser.parse_args(argv)

    mapping = {}
    if args.document_map:
        mapping = json.loads(args.document_map.read_text(encoding="utf-8"))
        if not isinstance(mapping, dict):
            parser.error("--document-map must contain a JSON object keyed by PDF filename.")
    pdf_paths = sorted(args.pdf_dir.glob("*.pdf"))
    if not pdf_paths:
        parser.error(f"No PDF files found in {args.pdf_dir}")
    if len(pdf_paths) != 3:
        parser.error(f"Expected the three representative evaluation PDFs; found {len(pdf_paths)} in {args.pdf_dir}")

    documents = [extract_pdf_document(path, mapping) for path in pdf_paths]
    dataset = generate_questions(documents, args.model)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(dataset, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(dataset['questions'])} draft questions to {args.output}")
    print("All generated questions remain pending review and unverified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
