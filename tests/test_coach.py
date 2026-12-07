"""Tests for the Coach's memory rules and the teacher simulator rules (no AI calls)."""

from goldie.coach import (blocked_interventions, fallback_intervention, focus_criteria, intervention_stats,
                          track_record)
from goldie.coaching_graph import track_outcome
from simulation.teacher_simulator import new_true_scores, submits_this_week


def h(intervention, outcome, cycle=1):
    return {"cycle": cycle, "intervention": intervention, "targets": ["reflection"], "outcome": outcome}


def test_stats_count_only_finished_interventions():
    stats = intervention_stats([h("resource", "no_change"), h("worked_example", "improved"), h("resource", "pending")])
    assert stats["resource"] == {"tried": 1, "improved": 0}
    assert stats["worked_example"] == {"tried": 1, "improved": 1}


def test_intervention_that_just_failed_is_blocked():
    assert "resource" in blocked_interventions([h("resource", "no_change")])


def test_failed_methods_are_blocked_while_untried_ones_remain():
    history = [h("worked_example", "no_change", 1), h("targeted_feedback", "no_change", 2), h("resource", "no_change", 3)]
    assert blocked_interventions(history) == {"worked_example", "targeted_feedback", "resource"}
    assert fallback_intervention(history, {"pbl_confidence": "new"}) == "peer_support"


def test_track_record_is_factual():
    assert track_record([h("resource", "no_change")]).startswith("targeted_feedback untried")
    assert "resource 0/1" in track_record([h("resource", "no_change")])


def test_success_is_not_blocked():
    assert blocked_interventions([h("worked_example", "improved")]) == set()


def test_fallback_prefers_what_worked():
    history = [h("worked_example", "improved"), h("resource", "no_change", 2)]
    assert fallback_intervention(history, {"pbl_confidence": "some"}) == "worked_example"


def test_fallback_for_new_teacher_with_no_history_is_worked_example():
    assert fallback_intervention([], {"pbl_confidence": "new"}) == "worked_example"


def test_outcome_improved_when_a_target_score_rises():
    history = [{"intervention": "resource", "targets": ["reflection"], "outcome": "pending",
                "scores_before": {"reflection": 1}}]
    note = track_outcome(history, {"reflection": 3})
    assert history[-1]["outcome"] == "improved" and "1→3" in note


def test_outcome_no_change():
    history = [{"intervention": "resource", "targets": ["reflection"], "outcome": "pending",
                "scores_before": {"reflection": 2}}]
    track_outcome(history, {"reflection": 2})
    assert history[-1]["outcome"] == "no_change"


def test_simulator_improves_only_with_preferred_intervention():
    hidden = {"responsive_to_feedback": True, "preferred_intervention": "worked_example"}
    old = {"reflection": 1, "public_product": 2}
    assert new_true_scores(old, ["reflection"], "worked_example", hidden)["reflection"] == 3
    assert new_true_scores(old, ["reflection"], "resource", hidden)["reflection"] == 1


def test_unresponsive_teacher_never_improves():
    hidden = {"responsive_to_feedback": False, "preferred_intervention": "resource"}
    assert new_true_scores({"reflection": 1}, ["reflection"], "resource", hidden)["reflection"] == 1


def test_on_time_teachers_always_submit():
    assert all(submits_this_week("T01", c, "on_time") for c in range(10))


def test_focus_is_kept_after_a_failed_attempt():
    history = [{"cycle": 1, "intervention": "resource", "targets": ["reflection"], "outcome": "no_change"}]
    assert focus_criteria(history, {"reflection": 1}) == ["reflection"]


def test_no_forced_focus_after_success_or_when_target_is_fixed():
    assert focus_criteria([h("resource", "improved")], {"reflection": 1}) == []
    history = [{"cycle": 1, "intervention": "resource", "targets": ["reflection"], "outcome": "no_change"}]
    assert focus_criteria(history, {"reflection": 3}) == []
