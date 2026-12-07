"""Tests for the Reviewer's non-AI parts: the output format and evidence verification."""

import pytest
from pydantic import ValidationError

from config.rubric import CRITERIA
from goldie.reviewer import CriterionJudgment, Review, missing_criteria, unverified_evidence

PLAN = """### Driving Question
How can we reduce plastic waste in our school canteen?
### Reflection
Students write a **weekly reflection** in their journals."""


def make_review(quote="How can we reduce plastic waste in our school canteen?"):
    judgments = [
        CriterionJudgment(criterion=c, score=3, evidence=[], reasoning="ok") for c in CRITERIA
    ]
    judgments[0] = CriterionJudgment(criterion="driving_question", score=4, evidence=[quote], reasoning="ok")
    return Review(judgments=judgments, strengths=["clear DQ"], top_gaps=["reflection"])


def test_real_quote_is_verified():
    assert unverified_evidence(make_review(), PLAN) == []


def test_markdown_and_case_differences_are_tolerated():
    review = make_review(quote="students write a weekly reflection")
    assert unverified_evidence(review, PLAN) == []


def test_invented_quote_is_flagged():
    review = make_review(quote="Students will present to the city council")
    assert unverified_evidence(review, PLAN) == [("driving_question", "Students will present to the city council")]


def test_score_must_be_1_to_4():
    with pytest.raises(ValidationError):
        CriterionJudgment(criterion="reflection", score=5, evidence=[], reasoning="x")


def test_unknown_criterion_is_rejected():
    with pytest.raises(ValidationError):
        CriterionJudgment(criterion="vibes", score=3, evidence=[], reasoning="x")


def test_totals_and_missing_criteria():
    review = make_review()
    assert review.total() == 3 * 8 + 4
    assert missing_criteria(review) == []
