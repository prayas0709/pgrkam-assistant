"""The assistant cites, and refuses when the sample data does not cover the question."""

import pytest

from app import assistant


def test_listing_answer_carries_a_citation():
    result = assistant.answer("staff nurse eligibility")
    assert result["refused"] is False
    assert [c["id"] for c in result["citations"]] == ["L4"]
    assert "Staff Nurse" in result["answer"]


def test_rule_answer_cites_the_rule():
    result = assistant.answer("what is the application fee?")
    assert result["citations"][0]["id"] == "R3"
    assert "500 rupees" in result["answer"]


def test_qualification_question_lists_matching_posts():
    result = assistant.answer("what can I apply for with 12th pass?")
    ids = [c["id"] for c in result["citations"]]
    assert ids[0] == "L1" and "L8" in ids
    assert result["refused"] is False


@pytest.mark.parametrize("question", [
    "tell me about the weather in Ludhiana",
    "who won the world cup",
    "how do I file my income tax",
])
def test_unrelated_questions_are_refused_without_citations(question):
    result = assistant.answer(question)
    assert result["refused"] is True
    assert result["citations"] == []
    assert result["refusal_reason"] in {"no_match", "weak_match"}


@pytest.mark.parametrize("question", ["what is the salary?", "syllabus for constable", "when are results out"])
def test_topics_outside_the_dataset_are_refused(question):
    result = assistant.answer(question)
    assert result["refused"] is True
    assert result["refusal_reason"] == "topic_not_in_dataset"
    assert result["citations"] == []


def test_empty_question_gets_guidance_not_a_crash():
    result = assistant.answer("   ")
    assert result["refused"] is False
    assert result["citations"] == []


def test_every_answer_that_is_not_a_refusal_has_a_citation():
    for question in ["patwari", "junior engineer", "age relaxation", "domicile", "physical standards"]:
        result = assistant.answer(question)
        if not result["refused"]:
            assert result["citations"], question
