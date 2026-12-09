"""
Goldie's full coaching cycle for one teacher, as a LangGraph graph:

 START → intake → diagnose → track_outcome → coach → ⏸ approval → act → END
           │         │            │              │         │          │
           │         │            │              │         │          └ send (outbox / Classroom), remember
           │         │            │              │         └ PAUSES for the coordinator: approve / edit / reject
           │         │            │              └ choose intervention + draft message (Coach Agent)
           │         │            └ did the LAST intervention work? (memory)
           │         └ Reviewer ⇄ Critic loop (review_loop.py)
           └ load the latest plan version and mask personal data

The pause uses LangGraph's interrupt(). The graph's state is saved in SQLite
(data/runtime/checkpoints.db), so a cycle can wait for approval even if the app restarts.
"""

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Optional, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from config.rubric import CRITERIA
from goldie import classroom, store
from goldie.coach import decide, green_light_message, track_record
from goldie.privacy import mask, unmask
from goldie.review_loop import diagnose

DATA = Path("data/synthetic")
TEACHERS = {t["id"]: t for t in json.loads((DATA / "teachers.json").read_text(encoding="utf-8"))}


def refresh_live_teachers() -> None:
    """Add the real Google Classroom teachers (L01, L02...) to TEACHERS, in place."""
    TEACHERS.update(classroom.live_teachers())


refresh_live_teachers()


def plan_path(tid: str, version: int) -> Path:
    folder = classroom.PLANS if classroom.is_live(tid) else DATA / "plans"
    return folder / f"{tid}_v{version}.md"
VISIBLE = ("id", "campus", "subject", "grade", "years_experience", "pbl_confidence")  # never 'hidden'


class CycleState(TypedDict):
    teacher_id: str
    version: int
    masked_plan: str
    mapping: dict
    review: Optional[dict]
    review_log: list
    escalated: bool
    outcome_note: str
    decision: Optional[dict]
    approval: Optional[dict]
    log: list


# ---------- Pure helpers (tested without AI) ----------

def track_outcome(history: list, current_scores: dict) -> str:
    """If the last intervention is still pending, judge it against the new scores. Returns a note."""
    if not history or history[-1].get("outcome") != "pending":
        return "No pending intervention to evaluate."
    last = history[-1]
    before = last["scores_before"]
    gained = {c: current_scores[c] - before[c] for c in last["targets"]}
    last["scores_after"] = {c: current_scores[c] for c in last["targets"]}
    last["outcome"] = "improved" if any(g > 0 for g in gained.values()) else "no_change"
    names = ", ".join(f"{CRITERIA[c]['name']} {before[c]}→{current_scores[c]}" for c in last["targets"])
    return f"Last intervention '{last['intervention']}' → {last['outcome']} ({names})"


def choose_peer(tid: str, criterion: str, state: dict) -> Optional[str]:
    """A colleague whose latest reviewed plan scores 3+ on this criterion; same campus preferred."""
    campus = TEACHERS[tid]["campus"]
    candidates = [(other, rec) for other, rec in state.items()
                  if other != tid and rec.get("last_scores") and rec["last_scores"].get(criterion, 0) >= 3]
    candidates.sort(key=lambda x: (TEACHERS[x[0]]["campus"] != campus, -x[1]["last_scores"][criterion]))
    return TEACHERS[candidates[0][0]]["name"] if candidates else None


# ---------- Nodes ----------

def intake_node(s: CycleState) -> dict:
    tid = s["teacher_id"]
    t = TEACHERS[tid]
    version = store.teacher_record(store.load_state(), tid)["version"]
    plan = plan_path(tid, version).read_text(encoding="utf-8")
    masked, mapping = mask(plan, t["name"], t["students_mentioned"])
    return {"version": version, "masked_plan": masked, "mapping": mapping,
            "log": s["log"] + [{"step": "intake", "version": version, "masked_items": len(mapping)}]}


def plan_fingerprint(text: str) -> str:
    return hashlib.sha256(" ".join(text.split()).encode("utf-8")).hexdigest()[:16]


def diagnose_node(s: CycleState) -> dict:
    """Reviewer ⇄ Critic. If the teacher resubmitted the SAME text, reuse the earlier diagnosis:
    consistent scores (LLMs vary between runs) and no wasted cost."""
    tid = s["teacher_id"]
    t = TEACHERS[tid]
    fp = plan_fingerprint(s["masked_plan"])
    state = store.load_state()
    rec = store.teacher_record(state, tid)
    cached = rec.setdefault("diagnoses", {}).get(fp)
    if cached:
        return {"review": cached["review"], "review_log": cached["review_log"], "escalated": cached["escalated"],
                "log": s["log"] + [{"step": "diagnose", "reused": True,
                                    "note": "Plan unchanged since last review: previous diagnosis reused"}]}

    result = diagnose(s["masked_plan"], t["subject"], t["grade"])
    review = result["review"]
    rec["diagnoses"][fp] = {"review": review.model_dump(), "review_log": result["log"],
                            "escalated": result["escalate"]}
    store.save_state(state)
    return {"review": review.model_dump(), "review_log": result["log"], "escalated": result["escalate"],
            "log": s["log"] + [{"step": "diagnose", "total": review.total(), "rounds": result["rounds"],
                                "escalated": result["escalate"], "launch_ready": review.launch_ready()}]}


def track_outcome_node(s: CycleState) -> dict:
    state = store.load_state()
    rec = store.teacher_record(state, s["teacher_id"])
    scores = {j["criterion"]: j["score"] for j in s["review"]["judgments"]}
    note = track_outcome(rec["history"], scores)
    rec["last_scores"] = scores
    store.save_state(state)
    return {"outcome_note": note, "log": s["log"] + [{"step": "track_outcome", "note": note}]}


def coach_node(s: CycleState) -> dict:
    from goldie.reviewer import Review
    review = Review(**s["review"])
    tid = s["teacher_id"]
    state = store.load_state()
    history = store.teacher_record(state, tid)["history"]
    profile = {k: TEACHERS[tid][k] for k in VISIBLE}

    if review.launch_ready():
        decision = {"target_criteria": [], "intervention": "green_light",
                    "rationale": "The plan meets the launch-ready bar.",
                    "message": green_light_message(review), "follow_up_days": 14}
    else:
        decision = decide(review, profile, history).model_dump()

    mapping = dict(s["mapping"])
    if decision["intervention"] == "peer_support":
        peer = choose_peer(tid, decision["target_criteria"][0], state) if decision["target_criteria"] else None
        mapping["[PEER]"] = peer or "your campus PBL lead"
    return {"decision": decision, "mapping": mapping,
            "log": s["log"] + [{"step": "coach", "intervention": decision["intervention"],
                                "targets": decision["target_criteria"], "rationale": decision["rationale"]}]}


def approval_node(s: CycleState) -> dict:
    """⏸ Pause here. The coordinator sees everything and answers approve / edit / reject."""
    answer = interrupt({
        "teacher_id": s["teacher_id"],
        "total": sum(j["score"] for j in s["review"]["judgments"]),
        "escalated": s["escalated"],
        "outcome_note": s["outcome_note"],
        "decision": s["decision"],
        "preview": unmask(s["decision"]["message"], s["mapping"]),
        "rationale": unmask(s["decision"]["rationale"], s["mapping"]),
        "reused_diagnosis": any(e.get("reused") for e in s["log"]),
        "track_record": track_record(store.teacher_record(store.load_state(), s["teacher_id"])["history"]),
    })
    return {"approval": answer, "log": s["log"] + [{"step": "approval", "action": answer["action"]}]}


def act_node(s: CycleState) -> dict:
    tid = s["teacher_id"]
    action = s["approval"]["action"]
    state = store.load_state()
    rec = store.teacher_record(state, tid)
    decision = s["decision"]

    rec["cycle"] += 1   # every decision (even a rejection) closes this cycle
    rec["awaiting_review"] = False
    if action in ("approve", "edit"):
        text = s["approval"].get("message") or decision["message"]
        final = unmask(text, s["mapping"])            # real names only now, on our side
        delivery = "Simulated teacher: saved to outbox."
        if classroom.is_live(tid):
            try:
                delivery = classroom.deliver(tid, final)
            except Exception as e:                       # never lose an approved message
                delivery = f"Classroom delivery FAILED ({e}); message kept in outbox."
        store.add_to_outbox({"teacher_id": tid, "teacher": TEACHERS[tid]["name"], "cycle": rec["cycle"],
                             "intervention": decision["intervention"], "message": final, "delivery": delivery})
        if decision["intervention"] == "green_light":
            rec["status"] = "launch_ready"
        else:
            rec["history"].append({
                "cycle": rec["cycle"], "version": s["version"], "intervention": decision["intervention"],
                "targets": decision["target_criteria"], "outcome": "pending",
                "scores_before": {c: rec["last_scores"][c] for c in decision["target_criteria"]},
            })
    store.save_state(state)
    return {"log": s["log"] + [{"step": "act", "action": action}]}


# ---------- Graph ----------

def build_graph(db_path: str = "data/runtime/checkpoints.db"):
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    g = StateGraph(CycleState)
    for name, fn in [("intake", intake_node), ("diagnose", diagnose_node), ("track_outcome", track_outcome_node),
                     ("coach", coach_node), ("approval", approval_node), ("act", act_node)]:
        g.add_node(name, fn)
    g.add_edge(START, "intake")
    g.add_edge("intake", "diagnose")
    g.add_edge("diagnose", "track_outcome")
    g.add_edge("track_outcome", "coach")
    g.add_edge("coach", "approval")
    g.add_edge("approval", "act")
    g.add_edge("act", END)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    return g.compile(checkpointer=SqliteSaver(conn))


def thread_config(tid: str) -> dict:
    cycle = store.teacher_record(store.load_state(), tid)["cycle"]
    return {"configurable": {"thread_id": f"{tid}-cycle{cycle + 1}"}}


def start_cycle(graph, tid: str) -> dict:
    """Run until the approval pause. Returns what the coordinator needs to see."""
    config = thread_config(tid)
    graph.invoke({"teacher_id": tid, "version": 0, "masked_plan": "", "mapping": {}, "review": None,
                  "review_log": [], "escalated": False, "outcome_note": "", "decision": None,
                  "approval": None, "log": []}, config)
    return pending_approval(graph, tid)


def pending_approval(graph, tid: str) -> Optional[dict]:
    snap = graph.get_state(thread_config(tid))
    for task in snap.tasks:
        if task.interrupts:
            return task.interrupts[0].value
    return None


def resume_cycle(graph, tid: str, action: str, message: str = "") -> dict:
    """Continue after the coordinator's decision."""
    return graph.invoke(Command(resume={"action": action, "message": message}), thread_config(tid))
