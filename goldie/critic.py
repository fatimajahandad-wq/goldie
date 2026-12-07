"""
Goldie's Critic Agent: a sceptical second assessor that challenges the Reviewer.

Version 2 (after the first test showed the Critic rubber-stamping the Reviewer):
  - The Critic must AUDIT EVERY criterion and give a verdict for each one.
    It can no longer simply say "approved".
  - The approval decision is made in CODE, not by the LLM:
    a review is approved only if every audit says "supported" AND every quote was found.
  - The Critic can use a different (stronger) model than the Reviewer,
    so the two assessors don't share the same blind spots. Set GOLDIE_CRITIC_MODEL in .env.
"""

import os
from typing import Literal, Optional

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from config.rubric import CRITERIA
from goldie.reviewer import CriterionKey, Review, rubric_text

load_dotenv(override=True)
MODEL = os.getenv("GOLDIE_CRITIC_MODEL", os.getenv("GOLDIE_MODEL", "gpt-4.1-mini"))


# ---------- What the LLM returns: one audit per criterion ----------

class CriterionAudit(BaseModel):
    criterion: CriterionKey
    verdict: Literal["supported", "score_too_high", "score_too_low"]
    suggested_score: Optional[int] = Field(description="Your corrected score (1-4) if not supported, else null")
    explanation: str = Field(description="Which part of the level description is or is not evidenced in the plan")


class Audit(BaseModel):
    audits: list[CriterionAudit]


# ---------- What the rest of Goldie uses (built in code) ----------

class Challenge(BaseModel):
    criterion: CriterionKey
    issue: Literal["score_too_high", "score_too_low", "quote_not_in_plan"]
    suggested_score: Optional[int]
    explanation: str


class Critique(BaseModel):
    approved: bool
    challenges: list[Challenge]

    def as_text(self) -> str:
        return "\n".join(
            f"- {CRITERIA[c.criterion]['name']}: {c.issue}"
            + (f" (suggest {c.suggested_score})" if c.suggested_score else "")
            + f". {c.explanation}"
            for c in self.challenges
        )


def build_critique(audit: Audit, unverified: list[tuple[str, str]],
                   current_scores: dict | None = None) -> Critique:
    """Turn the LLM's audits plus our quote check into a decision. Plain Python, fully testable.

    Guard: a challenge that suggests the score the Reviewer ALREADY gave is contradictory
    (the Critic is arguing with itself), so it is ignored.
    """
    current_scores = current_scores or {}
    challenges = [
        Challenge(criterion=a.criterion, issue=a.verdict,
                  suggested_score=a.suggested_score, explanation=a.explanation)
        for a in audit.audits
        if a.verdict != "supported"
        and not (a.suggested_score is not None and a.suggested_score == current_scores.get(a.criterion))
    ]
    challenges += [
        Challenge(criterion=c, issue="quote_not_in_plan", suggested_score=None,
                  explanation=f'This quote is not in the plan: "{q}". Replace it with an exact quote.')
        for c, q in unverified
    ]
    return Critique(approved=not challenges, challenges=challenges)


SYSTEM = f"""You are Goldie's Critic, a strict senior PBL assessor. Another assessor (the Reviewer)
has scored a plan. Your role is to catch OVER-SCORING and UNDER-SCORING. Approving a generous
review without checking is a failure of your role.

The rubric:
{rubric_text()}

For EACH of the 9 criteria, audit the Reviewer's score:
1. Read the description for the level the Reviewer gave.
2. Check the plan text: is EVERY part of that description clearly present?
   - If any part is missing or only vaguely implied -> verdict "score_too_high", suggest the lower level.
   - If the plan clearly meets the level above -> verdict "score_too_low".
   - Only if the plan fully matches the level -> "supported".
3. Explain which part of the description is or is not evidenced.

Strictness guide:
- A 4 needs every element of the level-4 description. Most real plans have few 4s.
- For scaffolds, mentioning that students "will get help" without saying HOW counts as no strategy (level 1).
- A section that exists is not automatically good.
Return exactly one audit per criterion.
"""


def critique_review(masked_plan: str, review: Review, unverified: list[tuple[str, str]]) -> Critique:
    llm = ChatOpenAI(model=MODEL, temperature=0).with_structured_output(Audit)
    user = (
        f"--- PLAN START ---\n{masked_plan}\n--- PLAN END ---\n\n"
        f"The Reviewer's review:\n{review.model_dump_json(indent=1)}"
    )
    audit = llm.invoke([("system", SYSTEM), ("user", user)])
    return build_critique(audit, unverified, review.scores())
