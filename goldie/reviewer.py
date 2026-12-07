"""
Goldie's Reviewer Agent: reads a (masked) project plan and scores it on the rubric.

Two things make this more than "one LLM call":
  1. Structured output: the LLM must return a typed object (Pydantic), never free text.
     Every criterion gets a score from 1-4, a reason, and evidence quotes from the plan.
  2. Evidence verification (plain Python, no AI): every quote the Reviewer cites is checked
     against the actual plan text. Invented quotes are flagged. The Critic agent will use
     these flags to challenge the Reviewer.
"""

import os
import re
from typing import Literal

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from config.rubric import CRITERIA, is_launch_ready

load_dotenv(override=True)
MODEL = os.getenv("GOLDIE_MODEL", "gpt-4.1-mini")

CriterionKey = Literal[tuple(CRITERIA.keys())]


# ---------- What the Reviewer must return ----------

class CriterionJudgment(BaseModel):
    criterion: CriterionKey
    score: int = Field(ge=1, le=4, description="Rubric level 1-4")
    evidence: list[str] = Field(
        description="Short EXACT quotes copied from the plan that justify the score. "
                    "Empty only if the relevant section is missing.",
    )
    reasoning: str = Field(description="One or two sentences linking the evidence to the rubric level")


class Review(BaseModel):
    judgments: list[CriterionJudgment]
    strengths: list[str] = Field(description="Two or three specific strengths of the plan")
    top_gaps: list[CriterionKey] = Field(description="The criteria most in need of improvement, weakest first")

    def scores(self) -> dict:
        return {j.criterion: j.score for j in self.judgments}

    def total(self) -> int:
        return sum(self.scores().values())

    def launch_ready(self) -> bool:
        return is_launch_ready(self.scores())


# ---------- The prompt ----------

def rubric_text() -> str:
    lines = []
    for key, c in CRITERIA.items():
        lines.append(f"{key} ({c['name']}), look in: {c['look_in']}")
        for level in (4, 3, 2, 1):
            lines.append(f"   {level}: {c[level]}")
    return "\n".join(lines)


SYSTEM = f"""You are Goldie's Reviewer, an expert project-based learning (PBL) coach.
You review teachers' PBL project plans fairly and precisely against this rubric:

{rubric_text()}

Rules:
- Score every one of the 9 criteria exactly once.
- Calibrate like a strict, experienced assessor. A 4 is rare: EVERY part of the level-4
  description must be clearly visible in the plan. When unsure between two levels, choose the lower one.
- A section that exists is not automatically good: generic or vague content scores 2.
- Base each score ONLY on what is written in the plan. Do not give credit for things the teacher might do.
- Evidence must be short quotes COPY-PASTED character for character from the plan (5-25 words each).
  Never summarise, shorten or reword inside evidence. If you cannot find an exact quote, give no evidence and score lower.
- If a section is missing, empty, or says TBD, the score is 1 and evidence is empty.
- Names appear as placeholders like [TEACHER] or [STUDENT_1]; keep them as they are.
"""


def review_plan(masked_plan: str, subject: str, grade: int,
                previous: "Review | None" = None, critique: str = "") -> Review:
    """Ask the LLM for a structured review. If a critique is given, revise the previous review."""
    llm = ChatOpenAI(model=MODEL, temperature=0).with_structured_output(Review)
    user = f"Subject: {subject} | Grade: {grade}\n\n--- PLAN START ---\n{masked_plan}\n--- PLAN END ---"
    if previous is not None:
        user += (
            "\n\nYour previous review was challenged by a Critic.\n"
            f"Your previous review:\n{previous.model_dump_json(indent=1)}\n\n"
            f"The Critic's challenges:\n{critique}\n\n"
            "Revise your review. Accept a challenge if the plan supports it; keep your score if the "
            "plan clearly supports you, and explain why in the reasoning. Replace any quote that is "
            "not copied exactly from the plan."
        )
    return llm.invoke([("system", SYSTEM), ("user", user)])


# ---------- Evidence verification (no AI) ----------

def _normalise(s: str) -> str:
    """Lower-case and ignore punctuation, Markdown and table symbols, so only the words must match."""
    s = s.lower()
    s = re.sub(r"[^\w\s\[\]]", " ", s)   # keep letters, digits and [PLACEHOLDER] brackets
    return re.sub(r"\s+", " ", s).strip()


def unverified_evidence(review: Review, plan_text: str) -> list[tuple[str, str]]:
    """Return (criterion, quote) pairs whose quote does NOT appear in the plan."""
    plan = _normalise(plan_text)
    bad = []
    for j in review.judgments:
        for quote in j.evidence:
            q = _normalise(quote)
            if q and q not in plan:
                bad.append((j.criterion, quote))
    return bad


def missing_criteria(review: Review) -> list[str]:
    """Criteria the Reviewer forgot to score (should be empty)."""
    return [c for c in CRITERIA if c not in review.scores()]
