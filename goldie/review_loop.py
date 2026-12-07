"""
Goldie's diagnosis loop, built as a LangGraph graph:

        ┌──────────┐     ┌────────┐     ┌────────┐
 START ─► reviewer ├────►│ verify ├────►│ critic │
        └────▲─────┘     └────────┘     └───┬────┘
             │   not approved and           │ approved          → END (diagnosis accepted)
             └── rounds left  ◄─────────────┤ no rounds left    → END (escalate to coordinator)

- reviewer : LLM scores the plan (or revises after a critique)
- verify   : plain Python checks every quote really appears in the plan
- critic   : LLM challenges unsupported scores and fake quotes
"""

from typing import Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from goldie.critic import Critique, critique_review
from goldie.reviewer import Review, review_plan, unverified_evidence

MAX_ROUNDS = 3


class ReviewState(TypedDict):
    plan: str                    # masked plan text
    subject: str
    grade: int
    review: Optional[Review]
    critique: Optional[Critique]
    unverified: list
    rounds: int
    log: list                    # step-by-step record for "Goldie's Thinking"
    escalate: bool


def reviewer_node(state: ReviewState) -> dict:
    review = review_plan(state["plan"], state["subject"], state["grade"],
                         previous=state["review"],
                         critique=state["critique"].as_text() if state["critique"] else "")
    rounds = state["rounds"] + 1
    entry = {"step": "reviewer", "round": rounds, "scores": review.scores(), "total": review.total()}
    return {"review": review, "rounds": rounds, "log": state["log"] + [entry]}


def verify_node(state: ReviewState) -> dict:
    bad = unverified_evidence(state["review"], state["plan"])
    entry = {"step": "verify", "round": state["rounds"], "unverified_quotes": len(bad)}
    return {"unverified": bad, "log": state["log"] + [entry]}


def critic_node(state: ReviewState) -> dict:
    critique = critique_review(state["plan"], state["review"], state["unverified"])
    entry = {"step": "critic", "round": state["rounds"], "approved": critique.approved,
             "challenges": [c.model_dump() for c in critique.challenges]}
    return {"critique": critique, "log": state["log"] + [entry]}


def after_critic(state: ReviewState) -> str:
    """Decide what happens next. Plain Python, so it is easy to test."""
    if state["critique"].approved:
        return "accept"
    if state["rounds"] >= MAX_ROUNDS:
        return "escalate"
    return "revise"


def escalate_node(state: ReviewState) -> dict:
    return {"escalate": True, "log": state["log"] + [{"step": "escalate", "round": state["rounds"]}]}


def build_graph():
    g = StateGraph(ReviewState)
    g.add_node("reviewer", reviewer_node)
    g.add_node("verify", verify_node)
    g.add_node("critic", critic_node)
    g.add_node("escalate", escalate_node)
    g.add_edge(START, "reviewer")
    g.add_edge("reviewer", "verify")
    g.add_edge("verify", "critic")
    g.add_conditional_edges("critic", after_critic,
                            {"accept": END, "revise": "reviewer", "escalate": "escalate"})
    g.add_edge("escalate", END)
    return g.compile()


def diagnose(masked_plan: str, subject: str, grade: int) -> ReviewState:
    """Run the full Reviewer ⇄ Critic loop on one masked plan."""
    graph = build_graph()
    return graph.invoke({
        "plan": masked_plan, "subject": subject, "grade": grade,
        "review": None, "critique": None, "unverified": [],
        "rounds": 0, "log": [], "escalate": False,
    })
