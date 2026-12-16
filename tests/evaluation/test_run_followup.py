from unittest.mock import patch

import pytest

from src.evaluation.run_followup import run_followup_evaluation, validate_dataset


def _case():
    return {
        "question_id": "FQ001",
        "category": "rss",
        "conversation_history": [
            {"role": "user", "content": "What is the forecast for Canada?"},
            {"role": "assistant", "content": "Electricity demand is expected to double by 2050."},
        ],
        "follow_up_question": "When is that?",
        "expected_standalone_question": "When is Canada's electricity demand expected to double?",
        "reference_answer": "By 2050.",
        "relevant_documents": [{"document_id": 214, "expected_version_id": 1}],
        "verified": True,
    }


def test_dataset_requires_review_unless_smoke_test_is_explicit():
    dataset = {"verified": False, "questions": [_case()]}

    with pytest.raises(ValueError, match="marked verified"):
        validate_dataset(dataset)

    assert validate_dataset(dataset, allow_unreviewed=True) == dataset["questions"]


def test_followup_rewrite_flows_into_existing_evaluation_and_keeps_context():
    case = _case()
    rewrite_client = object()
    run_result = {
        "schema_version": 2,
        "dataset_review_status": "provided by dataset",
        "overall": {},
        "by_category": {},
        "questions": [{"question": "When is Canada's electricity demand expected to double?"}],
    }
    with (
        patch(
            "src.evaluation.run_followup.rewrite_standalone",
            return_value="When is Canada's electricity demand expected to double?",
        ) as rewrite,
        patch(
            "src.evaluation.run_followup.run_evaluation",
            return_value=run_result,
        ) as evaluate,
    ):
        result = run_followup_evaluation([case], rewrite_client=rewrite_client)

    rewrite.assert_called_once_with(
        case["follow_up_question"],
        case["conversation_history"],
        client=rewrite_client,
        model="gpt-4o-mini",
    )
    assert evaluate.call_args.args[0][0]["question"] == (
        "When is Canada's electricity demand expected to double?"
    )
    assert result["evaluation_type"] == "follow_up"
    record = result["questions"][0]
    assert record["question"] == case["follow_up_question"]
    assert record["standalone_question"] == "When is Canada's electricity demand expected to double?"
    assert record["expected_standalone_question"] == case["expected_standalone_question"]
    assert record["conversation_history"] == case["conversation_history"]


def test_dataset_requires_expected_sources_and_conversation_history():
    case = _case()
    case["conversation_history"] = []

    with pytest.raises(ValueError, match="conversation_history"):
        validate_dataset({"verified": True, "questions": [case]})
