"""
Goldie's Coach Agent: decides WHAT TO DO about a teacher's plan.

Input : the diagnosis (scores, evidence, top gaps), the teacher's visible profile,
        and their coaching history (which interventions worked before).
Output: a structured decision - which 1-2 criteria to target, which intervention,
        why, and a draft message for the coordinator to approve.

Memory and learning:
  - intervention_stats() turns the history into a success record per intervention.
  - Code rules (not the LLM) block an intervention that just failed for this teacher,
    so Goldie cannot keep repeating something that does not work.
"""

import os
from typing import Literal

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from config.rubric import CRITERIA
from goldie.reviewer import CriterionKey, Review

load_dotenv(override=True)
MODEL = os.getenv("GOLDIE_MODEL", "gpt-4.1-mini")

INTERVENTIONS = {
    "targeted_feedback": "Specific written feedback on the gap, with 2-3 concrete changes to make.",
    "worked_example": "A short example of what a strong version of that section looks like, "
                      "written for this teacher's subject and grade.",
    "resource": "A practical classroom protocol or routine the teacher can use directly "
                "(e.g. a reflection routine or a peer-critique protocol), described in a few steps.",
    "peer_support": "Pair the teacher with a colleague whose plan is strong on that criterion, "
                    "with a suggested 20-minute conversation focus. Refer to the colleague as [PEER].",
}
InterventionKey = Literal["targeted_feedback", "worked_example", "resource", "peer_support"]


class CoachDecision(BaseModel):
    target_criteria: list[CriterionKey] = Field(description="The 1-2 criteria to work on next, weakest first")
    intervention: InterventionKey
    rationale: str = Field(description="Why this intervention, for this teacher, now (refer to their history)")
    message: str = Field(description="Draft message to the teacher that CONTAINS the intervention itself, max 250 words")
    follow_up_days: int = Field(description="Days until Goldie checks for a revised plan (3-10)")


# ---------- Memory: what has worked for this teacher? (plain Python) ----------

def intervention_stats(history: list) -> dict:
    """{intervention: {"tried": n, "improved": k}} from finished interventions."""
    stats = {k: {"tried": 0, "improved": 0} for k in INTERVENTIONS}
    for h in history:
        if h.get("outcome") in ("improved", "no_change") and h.get("intervention") in stats:
            stats[h["intervention"]]["tried"] += 1
            stats[h["intervention"]]["improved"] += h["outcome"] == "improved"
    return stats


def blocked_interventions(history: list) -> set:
    """Rules:
    1. Never repeat the intervention that just failed.
    2. Explore before repeating: while some interventions are still untried, block every
       intervention that has failed for this teacher and never worked.
    3. Drop any intervention that failed twice.
    """
    stats = intervention_stats(history)
    finished = [h for h in history if h.get("outcome") in ("improved", "no_change")]
    blocked = set()
    if finished and finished[-1]["outcome"] == "no_change":
        blocked.add(finished[-1]["intervention"])
    untried = [k for k, v in stats.items() if v["tried"] == 0]
    if untried:
        blocked |= {k for k, v in stats.items() if v["tried"] > 0 and v["improved"] == 0}
    blocked |= {k for k, v in stats.items() if v["tried"] - v["improved"] >= 2}
    if len(blocked) == len(INTERVENTIONS):          # never block everything
        blocked = {finished[-1]["intervention"]} if finished else set()
    return blocked


def track_record(history: list) -> str:
    """Factual one-line summary computed in code (shown to the coordinator next to the LLM's reasoning)."""
    stats = intervention_stats(history)
    return " · ".join(f"{k} {v['improved']}/{v['tried']}" if v["tried"] else f"{k} untried"
                      for k, v in stats.items())


def fallback_intervention(history: list, profile: dict) -> str:
    """Choose an allowed intervention without the LLM: best success rate, else untried, else default order."""
    allowed = [k for k in INTERVENTIONS if k not in blocked_interventions(history)] or list(INTERVENTIONS)
    stats = intervention_stats(history)
    proven = [k for k in allowed if stats[k]["improved"] > 0]
    if proven:
        return max(proven, key=lambda k: stats[k]["improved"] / stats[k]["tried"])
    untried = [k for k in allowed if stats[k]["tried"] == 0]
    if profile.get("pbl_confidence") == "new" and "worked_example" in untried:
        return "worked_example"
    return (untried or allowed)[0]


def focus_criteria(history: list, current_scores: dict) -> list:
    """Rule: if the last intervention did not work, keep working on the SAME criteria
    (if they are still below 3). Changing the target AND the method at once would make it
    impossible to learn which method works for this teacher."""
    finished = [h for h in history if h.get("outcome") in ("improved", "no_change")]
    if finished and finished[-1]["outcome"] == "no_change":
        return [c for c in finished[-1]["targets"] if current_scores.get(c, 4) < 3]
    return []


def history_text(history: list) -> str:
    if not history:
        return "No previous coaching. This is the first cycle."
    lines = []
    for h in history:
        targets = ", ".join(CRITERIA[c]["name"] for c in h.get("targets", []))
        lines.append(f"- Cycle {h['cycle']}: {h['intervention']} on {targets} -> {h.get('outcome', 'pending')}")
    stats = intervention_stats(history)
    lines.append("Success record: " + "; ".join(
        f"{k} {v['improved']}/{v['tried']}" for k, v in stats.items() if v["tried"]))
    return "\n".join(lines)


SYSTEM = f"""You are Goldie's Coach, a warm, practical PBL coach who supports teachers on behalf of
the school's PBL Coordinator. You decide the single most useful next step for one teacher.

Interventions you can choose:
{chr(10).join(f"- {k}: {v}" for k, v in INTERVENTIONS.items())}

Principles:
- Target only the 1-2 weakest criteria (scores of 1 before scores of 2). Small steps.
- Learn from the history: prefer interventions that worked for this teacher; do not repeat one that did not.
- Be factually accurate about the history: never claim an intervention helped unless its outcome is "improved".
- With no history, consider the teacher's profile (teachers new to PBL often benefit from worked examples).
- The message must be warm, specific and actionable: name what is already strong (use the evidence),
  then DELIVER the intervention inside the message itself. Never promise something you do not include:
    * worked_example: include the example itself - a short sample of that plan section (3-6 lines),
      written for this teacher's subject and grade
    * resource: include the routine or protocol itself, as 3-5 numbered steps
    * targeted_feedback: include 2-3 concrete changes, each pointing to a specific part of their plan
    * peer_support: include the colleague ([PEER]) and 2-3 questions to discuss in a 20-minute conversation
  End with one small, clear next step. Max 250 words.
- Address the teacher as [TEACHER]. If you choose peer_support, refer to the colleague as [PEER].
- Sign off as: Goldie, PBL Coach (on behalf of the PBL Coordinator)
"""


def decide(review: Review, profile: dict, history: list) -> CoachDecision:
    """Ask the LLM for a coaching decision, then enforce the memory rules in code."""
    blocked = blocked_interventions(history)
    focus = focus_criteria(history, review.scores())
    weakest = sorted(review.scores().items(), key=lambda kv: kv[1])
    user = (
        f"Teacher profile: {profile['subject']}, Grade {profile['grade']}, "
        f"{profile['years_experience']} years teaching, PBL confidence: {profile['pbl_confidence']}.\n\n"
        f"Current diagnosis (total {review.total()}/36, launch-ready needs 27 with no 1s):\n"
        + "\n".join(f"- {CRITERIA[j.criterion]['name']}: {j.score}. {j.reasoning}" for j in review.judgments)
        + f"\n\nStrengths: {review.strengths}\nWeakest first: {[k for k, _ in weakest[:4]]}\n\n"
        f"Coaching history:\n{history_text(history)}\n\n"
        f"Interventions NOT allowed this time: {sorted(blocked) or 'none'}\n"
        + (f"You MUST target exactly these criteria again (the last method did not work for them): {focus}"
           if focus else "")
    )
    llm = ChatOpenAI(model=MODEL, temperature=0.3).with_structured_output(CoachDecision)
    decision = llm.invoke([("system", SYSTEM), ("user", user)])

    # Code guard 1: keep the focus after a failed attempt.
    if focus and set(decision.target_criteria) != set(focus):
        decision.rationale = f"[Rule: keeping focus on {focus} after a failed attempt.] " + decision.rationale
        decision.target_criteria = focus
        decision.message = draft_again(decision, review, profile)

    # Code guard 2: the LLM may not pick a blocked intervention.
    if decision.intervention in blocked:
        chosen = fallback_intervention(history, profile)
        decision.rationale = (f"[Rule override: '{decision.intervention}' did not work last time, "
                              f"switched to '{chosen}'.] " + decision.rationale)
        decision.intervention = chosen
        decision.message = draft_again(decision, review, profile)
    return decision


def draft_again(decision: CoachDecision, review: Review, profile: dict) -> str:
    """Rewrite the message for the intervention chosen by the rule."""
    llm = ChatOpenAI(model=MODEL, temperature=0.3)
    prompt = (f"{SYSTEM}\n\nWrite the message (only the message) for a {profile['subject']} Grade "
              f"{profile['grade']} teacher using the intervention '{decision.intervention}' "
              f"({INTERVENTIONS[decision.intervention]}) on: "
              f"{[CRITERIA[c]['name'] for c in decision.target_criteria]}. "
              f"Strengths to mention: {review.strengths[:2]}")
    return llm.invoke(prompt).content


def green_light_message(review: Review) -> str:
    """No LLM needed: the plan meets the launch-ready bar."""
    strengths = "; ".join(review.strengths[:2])
    return (f"Dear [TEACHER],\n\nGreat news: your project plan meets the launch-ready standard "
            f"({review.total()}/36). Particular strengths: {strengths}.\n\n"
            f"You're ready to launch. I'll check in at your first milestone.\n\n"
            f"Goldie, PBL Coach (on behalf of the PBL Coordinator)")
