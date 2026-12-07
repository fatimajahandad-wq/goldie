"""End-to-end test of the coaching cycle with FAKE AI: checks the pause, approval and memory."""

import goldie.coaching_graph as cg
from config.rubric import CRITERIA
from goldie import store
from goldie.coach import CoachDecision
from goldie.reviewer import CriterionJudgment, Review


def fake_review(score):
    return Review(judgments=[CriterionJudgment(criterion=c, score=score, evidence=[], reasoning="x") for c in CRITERIA],
                  strengths=["clear goals"], top_gaps=["reflection"])


def setup(tmp_path, monkeypatch, score):
    monkeypatch.setattr(store, "RUNTIME", tmp_path)
    monkeypatch.setattr(store, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(store, "OUTBOX_FILE", tmp_path / "outbox.json")
    plans = tmp_path / "plans"
    plans.mkdir()
    (plans / "T18_v1.md").write_text("Plan by the teacher.", encoding="utf-8")
    monkeypatch.setattr(cg, "DATA", tmp_path)
    monkeypatch.setattr(cg, "diagnose", lambda *a: {"review": fake_review(score), "log": [], "escalate": False, "rounds": 1})
    monkeypatch.setattr(cg, "decide", lambda *a: CoachDecision(
        target_criteria=["reflection"], intervention="worked_example", rationale="new to PBL",
        message="Dear [TEACHER], here is an example.", follow_up_days=5))
    return cg.build_graph(str(tmp_path / "cp.db"))


def test_cycle_pauses_for_approval_then_sends(tmp_path, monkeypatch):
    graph = setup(tmp_path, monkeypatch, score=2)
    pending = cg.start_cycle(graph, "T18")
    assert pending["decision"]["intervention"] == "worked_example"
    assert "[TEACHER]" not in pending["preview"]          # real name shown to the coordinator
    assert store.load_outbox() == []                       # nothing sent before approval

    cg.resume_cycle(graph, "T18", "approve")
    outbox = store.load_outbox()
    assert len(outbox) == 1 and cg.TEACHERS["T18"]["name"] in outbox[0]["message"]
    rec = store.load_state()["T18"]
    assert rec["history"][-1]["outcome"] == "pending" and rec["cycle"] == 1


def test_rejected_message_is_not_sent(tmp_path, monkeypatch):
    graph = setup(tmp_path, monkeypatch, score=2)
    cg.start_cycle(graph, "T18")
    cg.resume_cycle(graph, "T18", "reject")
    assert store.load_outbox() == []
    assert store.load_state()["T18"]["history"] == []


def test_launch_ready_plan_gets_green_light(tmp_path, monkeypatch):
    graph = setup(tmp_path, monkeypatch, score=4)
    pending = cg.start_cycle(graph, "T18")
    assert pending["decision"]["intervention"] == "green_light"
    cg.resume_cycle(graph, "T18", "approve")
    assert store.load_state()["T18"]["status"] == "launch_ready"


def test_unchanged_plan_reuses_previous_diagnosis(tmp_path, monkeypatch):
    graph = setup(tmp_path, monkeypatch, score=2)
    calls = []
    monkeypatch.setattr(cg, "diagnose", lambda *a: calls.append(1) or
                        {"review": fake_review(2), "log": [], "escalate": False, "rounds": 1})
    cg.start_cycle(graph, "T18")
    cg.resume_cycle(graph, "T18", "approve")
    pending = cg.start_cycle(graph, "T18")        # same plan file, second cycle
    assert len(calls) == 1 and pending["reused_diagnosis"]
