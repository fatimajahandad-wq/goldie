"""
Goldie - try the Reviewer Agent on one teacher's plan.

Masks the plan, asks the Reviewer for a structured review, verifies its evidence,
and compares its scores with the hidden answer key.

Run:  python Scripts/review_one.py T18
"""

import json
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config.rubric import CRITERIA  # noqa: E402
from goldie.privacy import mask  # noqa: E402
from goldie.reviewer import missing_criteria, review_plan, unverified_evidence  # noqa: E402

DATA = Path("data/synthetic")

tid = (sys.argv[1] if len(sys.argv) > 1 else "T18").upper()
teacher = next(t for t in json.loads((DATA / "teachers.json").read_text(encoding="utf-8")) if t["id"] == tid)
truth = json.loads((DATA / "answer_key.json").read_text(encoding="utf-8"))[tid]["scores"]
plan = (DATA / "plans" / f"{tid}_v1.md").read_text(encoding="utf-8")

masked, _ = mask(plan, teacher["name"], teacher["students_mentioned"])
print(f"Reviewing {tid} ({teacher['campus']}, {teacher['subject']}, Grade {teacher['grade']})...\n")
review = review_plan(masked, teacher["subject"], teacher["grade"])

print(f"{'Criterion':<34}{'Goldie':>7}{'Truth':>7}   Evidence")
exact = close = 0
for j in review.judgments:
    t = truth[j.criterion]
    exact += j.score == t
    close += abs(j.score - t) <= 1
    mark = "✓" if j.score == t else ("~" if abs(j.score - t) == 1 else "✗")
    quote = (j.evidence[0][:55] + "...") if j.evidence else "(none: section missing)"
    print(f"{CRITERIA[j.criterion]['name']:<34}{j.score:>6} {t:>6} {mark}  \"{quote}\"")

print(f"\nTotal: Goldie {review.total()}/36 | Truth {sum(truth.values())}/36 | "
      f"Launch-ready (Goldie): {'yes' if review.launch_ready() else 'no'}")
print(f"Agreement: exact {exact}/9 | within ±1 {close}/9")
print(f"Strengths: {review.strengths}")
print(f"Top gaps:  {review.top_gaps}")

bad = unverified_evidence(review, masked)
missing = missing_criteria(review)
print(f"\nEvidence check: {'all quotes found in the plan ✓' if not bad else f'{len(bad)} quote(s) NOT found in plan:'}")
for c, q in bad:
    print(f"   - {c}: \"{q}\"")
if missing:
    print(f"Criteria not scored: {missing}")
