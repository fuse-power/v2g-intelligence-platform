from __future__ import annotations

import math
from datetime import date, datetime
from typing import Any


def _document_id(document: dict[str, Any]) -> str:
    value = document.get("DocumentId", document.get("document_id"))
    if value is None:
        raise ValueError("Each document must have a DocumentId or document_id.")
    return str(value)


def _version_id(document: dict[str, Any]) -> str | None:
    value = document.get("DocVersion", document.get("version_id", document.get("version")))
    return None if value is None else str(value)


def _as_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def retrieval_metrics(
    retrieved_documents: list[dict[str, Any]],
    relevant_document_ids: list[str | int],
    k: int = 5,
    relevant_documents: list[dict[str, Any]] | None = None,
) -> dict[str, float]:
    """Calculate document-level Recall@k and Precision@k plus document/version nDCG@k."""
    if k <= 0:
        raise ValueError("k must be greater than zero.")
    relevant = {str(document_id) for document_id in relevant_document_ids}
    ranked_ids = []
    seen = set()
    for document in retrieved_documents:
        document_id = _document_id(document)
        if document_id not in seen:
            ranked_ids.append(document_id)
            seen.add(document_id)
    top_ids = ranked_ids[:k]
    hits = sum(document_id in relevant for document_id in top_ids)
    recall = hits / len(relevant) if relevant else 0.0
    hit_rate = float(hits > 0)
    precision = hits / k
    precision_at_1 = float(bool(ranked_ids) and ranked_ids[0] in relevant)

    relevant_versions: set[tuple[str, str]] = set()
    for document in relevant_documents or []:
        document_id = _document_id(document)
        versions = document.get("expected_version_ids")
        if versions is None:
            version = document.get("expected_version_id", document.get("version_id"))
            versions = [] if version is None else [version]
        relevant_versions.update((document_id, str(version)) for version in versions)

    if relevant_versions:
        ranked_versions = []
        seen_versions = set()
        for document in retrieved_documents:
            document_id = _document_id(document)
            version_id = _version_id(document)
            document_version = (document_id, version_id)
            if document_version not in seen_versions:
                ranked_versions.append(document_version)
                seen_versions.add(document_version)
        top_relevance = [
            document_version in relevant_versions
            for document_version in ranked_versions[:k]
        ]
        ideal_hits = min(len(relevant_versions), k)
    else:
        top_relevance = [document_id in relevant for document_id in top_ids]
        ideal_hits = min(len(relevant), k)

    dcg = sum(
        1 / math.log2(rank + 1)
        for rank, is_relevant in enumerate(top_relevance, start=1)
        if is_relevant
    )
    ideal_dcg = sum(1 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return {
        f"recall_at_{k}": recall,
        f"hit_rate_at_{k}": hit_rate,
        f"precision_at_{k}": precision,
        "precision_at_1": precision_at_1,
        f"ndcg_at_{k}": dcg / ideal_dcg if ideal_dcg else 0.0,
    }


def temporal_metrics(
    retrieved_documents: list[dict[str, Any]],
    relevant_documents: list[dict[str, Any]],
    requested_date: str | date | None,
) -> dict[str, Any]:
    """Score expected versions and effective-date validity per relevant document.

    PublishedAt and RetrievedAt are retained as provenance, but only ValidFrom/ValidTo
    determine whether a version is valid for a requested date.
    """
    request_day = _as_date(requested_date)
    retrieved_by_id: dict[str, list[dict[str, Any]]] = {}
    for document in retrieved_documents:
        retrieved_by_id.setdefault(_document_id(document), []).append(document)

    details = []
    correct_count = 0
    expected_version_count = 0
    valid_count = 0
    if not relevant_documents:
        return {
            "correct_version_accuracy": 0.0,
            "valid_for_requested_date_accuracy": 0.0 if request_day else None,
            "requested_date": request_day.isoformat() if request_day else None,
            "documents": details,
        }

    for expected in relevant_documents:
        document_id = _document_id(expected)
        expected_versions = expected.get("expected_version_ids")
        if expected_versions is None:
            single_version = expected.get("expected_version_id", expected.get("version_id"))
            expected_versions = [] if single_version is None else [single_version]
        expected_versions = {str(version) for version in expected_versions}
        expected_version_count += max(len(expected_versions), 1)
        candidates = retrieved_by_id.get(document_id, [])
        version_matches = [
            item for item in candidates
            if _version_id(item) is not None and _version_id(item) in expected_versions
        ]
        matched_versions = {_version_id(item) for item in version_matches}
        correct = bool(expected_versions) and matched_versions >= expected_versions
        correct_count += len(matched_versions)
        valid = False
        valid_candidate = None
        if request_day is None:
            valid = None
        else:
            for candidate in candidates:
                start = _as_date(candidate.get("ValidFrom", candidate.get("valid_from")))
                end = _as_date(candidate.get("ValidTo", candidate.get("valid_to")))
                is_valid = (start is None or start <= request_day) and (end is None or request_day < end)
                if is_valid:
                    valid = True
                    valid_candidate = candidate
                    break
        if request_day is not None:
            valid_count += int(valid)
        details.append({
            "document_id": document_id,
            "expected_version_ids": sorted(expected_versions),
            "matched_expected_version_ids": sorted(matched_versions),
            "retrieved_version_ids": [_version_id(item) for item in candidates],
            "correct_version": correct,
            "valid_for_requested_date": valid,
            "valid_retrieved_version_id": _version_id(valid_candidate) if valid_candidate else None,
        })

    denominator = len(relevant_documents)
    return {
        "correct_version_accuracy": correct_count / expected_version_count if expected_version_count else 0.0,
        "valid_for_requested_date_accuracy": valid_count / denominator if request_day else None,
        "requested_date": request_day.isoformat() if request_day else None,
        "documents": details,
    }


def citation_metrics(
    cited_sources: list[dict[str, Any]],
    relevant_documents: list[dict[str, Any]],
    retrieved_documents: list[dict[str, Any]],
) -> dict[str, Any]:
    """Validate citation IDs/versions separately from whether the source is expected."""
    available = {
        (_document_id(document), _version_id(document))
        for document in retrieved_documents
    }
    relevant_ids = {_document_id(document) for document in relevant_documents}
    cited_ids = set()
    invalid_document_ids = []
    invalid_version_ids = []
    expected_matches = []
    valid_citations = []

    for source in cited_sources:
        document_id = source.get("DocumentId", source.get("document_id"))
        version_value = source.get("DocVersion", source.get("version_id", source.get("version")))
        if document_id is None:
            invalid_document_ids.append(None)
            continue
        document_id = str(document_id)
        version_id = None if version_value is None else str(version_value)
        cited_ids.add(document_id)
        matching = [item for item in available if item[0] == document_id]
        if not matching:
            invalid_document_ids.append(document_id)
            continue
        if version_id is None or (document_id, version_id) not in available:
            invalid_version_ids.append({"document_id": document_id, "version_id": version_id})
            continue
        valid_citations.append({"document_id": document_id, "version_id": version_id})
        if document_id in relevant_ids:
            expected_matches.append(document_id)

    return {
        "citation_count": len(cited_sources),
        "valid_citation_count": len(valid_citations),
        "invalid_document_ids": invalid_document_ids,
        "invalid_version_ids": invalid_version_ids,
        "missing_expected_document_ids": sorted(relevant_ids - cited_ids),
        "unexpected_document_ids": sorted(cited_ids - relevant_ids),
        "expected_source_match_count": len(set(expected_matches)),
        "existence_is_support": False,
    }
