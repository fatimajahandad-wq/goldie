"""
Goldie - run one full coaching cycle for a teacher, with YOU approving in the terminal.

  intake → diagnose (Reviewer ⇄ Critic) → track outcome → coach → ⏸ your approval → act

Run:  python Scripts/run_cycle.py T18
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config.rubric import CRITERIA  # noqa: E402
from goldie.coaching_graph import build_graph, pending_approval, resume_cycle, start_cycle  # noqa: E402

tid = (sys.argv[1] if len(sys.argv) > 1 else "T18").upper()
graph = build_graph()

p = pending_approval(graph, tid)
if p is None:
    print(f"Starting a coaching cycle for {tid}... (1-3 minutes)\n")
    p = start_cycle(graph, tid)
else:
    print(f"{tid} already has a cycle waiting for your approval.\n")

d = p["decision"]
print(f"Diagnosis total: {p['total']}/36" + ("   ⚠ ESCALATED: Reviewer and Critic disagreed" if p["escalated"] else ""))
print(f"Memory: {p['outcome_note']}")
print(f"Track record (facts): {p.get('track_record', '')}")
if p.get("reused_diagnosis"):
    print("Note: plan text unchanged since last review, so the previous diagnosis was reused.")
print(f"\nGoldie's decision: {d['intervention']}"
      + (f" on {', '.join(CRITERIA[c]['name'] for c in d['target_criteria'])}" if d["target_criteria"] else ""))
print(f"Why: {p.get('rationale', d['rationale'])}")
print(f"Follow up in: {d['follow_up_days']} days")
print("\n" + "-" * 70 + "\n" + p["preview"] + "\n" + "-" * 70)

choice = input("\nApprove (a), edit (e) or reject (r)? ").strip().lower()
if choice == "e":
    print("Type your edited message. Use [TEACHER] for the name. Finish with an empty line:")
    lines = []
    while (line := input()) != "":
        lines.append(line)
    resume_cycle(graph, tid, "edit", "\n".join(lines))
elif choice == "r":
    resume_cycle(graph, tid, "reject")
else:
    resume_cycle(graph, tid, "approve")
print(f"\nDone: {'message sent to the outbox (data/runtime/outbox.json)' if choice != 'r' else 'rejected, nothing sent'}.")
