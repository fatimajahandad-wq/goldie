"""Tests for the loop's decision logic (no AI calls)."""

from goldie.critic import Challenge, Critique
from goldie.review_loop import MAX_ROUNDS, after_critic, build_graph


def state(approved, rounds):
    challenges = [] if approved else [
        Challenge(criterion="reflection", issue="score_too_high", suggested_score=2, explanation="Only one reflection.")
    ]
    return {"critique": Critique(approved=approved, challenges=challenges), "rounds": rounds}


def test_approved_review_is_accepted():
    assert after_critic(state(True, 1)) == "accept"


def test_challenged_review_goes_back_to_reviewer():
    assert after_critic(state(False, 1)) == "revise"


def test_disagreement_after_max_rounds_is_escalated():
    assert after_critic(state(False, MAX_ROUNDS)) == "escalate"


def test_critique_text_is_readable():
    text = state(False, 1)["critique"].as_text()
    assert "Reflection" in text and "suggest 2" in text


def test_graph_builds():
    assert build_graph() is not None


# ---- The Critic's decision is made in code, not by the LLM ----
from goldie.critic import Audit, CriterionAudit, build_critique  # noqa: E402


def audit(verdict="supported"):
    return Audit(audits=[
        CriterionAudit(criterion="reflection", verdict=verdict,
                       suggested_score=None if verdict == "supported" else 2, explanation="x"),
    ])


def test_all_supported_and_real_quotes_is_approved():
    assert build_critique(audit("supported"), unverified=[]).approved


def test_any_unsupported_score_blocks_approval():
    critique = build_critique(audit("score_too_high"), unverified=[])
    assert not critique.approved and critique.challenges[0].suggested_score == 2


def test_fake_quote_blocks_approval_even_if_scores_look_fine():
    critique = build_critique(audit("supported"), unverified=[("reflection", "made-up quote")])
    assert not critique.approved and critique.challenges[0].issue == "quote_not_in_plan"


def test_contradictory_challenge_is_ignored():
    # The Critic says "too high, suggest 2" but the score already IS 2: nothing to fix.
    critique = build_critique(audit("score_too_high"), unverified=[], current_scores={"reflection": 2})
    assert critique.approved
