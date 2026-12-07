"""
Goldie - run the full Reviewer ⇄ Critic loop on one plan and compare with the answer key.

Run:  python Scripts/review_with_critic.py T01
"""

import json
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config.rubric import CRITERIA  # noqa: E402
from goldie.privacy import mask  # noqa: E402
from goldie.review_loop import diagnose  # noqa: E402

DATA = Path("data/synthetic")
tid = (sys.argv[1] if len(sys.argv) > 1 else "T01").upper()
teacher = next(t for t in json.loads((DATA / "teachers.json").read_text(encoding="utf-8")) if t["id"] == tid)
truth = json.loads((DATA / "answer_key.json").read_text(encoding="utf-8"))[tid]["scores"]

# Your own judgments (eval/human_scores.csv) override the answer key: you are the gold standard.
human = set()
hs = Path("eval/human_scores.csv")
if hs.exists():
    import csv
    for row in csv.DictReader(hs.open(encoding="utf-8")):
        if row["plan_id"].strip().upper() == tid:
            # A score can be a range like "3-4" when either level is acceptable to you.
            lo, _, hi = row["score"].strip().partition("-")
            truth[row["criterion"].strip()] = (int(lo), int(hi or lo))
            human.add(row["criterion"].strip())
plan = (DATA / "plans" / f"{tid}_v1.md").read_text(encoding="utf-8")
masked, _ = mask(plan, teacher["name"], teacher["students_mentioned"])


def rng(c):
    """Truth as a (low, high) range; a single score is a range of one."""
    return truth[c] if isinstance(truth[c], tuple) else (truth[c], truth[c])


def agreement(scores):
    exact = sum(rng(c)[0] <= scores[c] <= rng(c)[1] for c in CRITERIA)
    close = sum(rng(c)[0] - 1 <= scores[c] <= rng(c)[1] + 1 for c in CRITERIA)
    return exact, close


print(f"Diagnosing {tid} ({teacher['campus']}) with Reviewer ⇄ Critic...\n")
result = diagnose(masked, teacher["subject"], teacher["grade"])

# ---- Goldie's Thinking: round by round ----
for e in result["log"]:
    if e["step"] == "reviewer":
        ex, cl = agreement(e["scores"])
        print(f"Round {e['round']} · Reviewer  total {e['total']}/36  (vs truth: exact {ex}/9, ±1 {cl}/9)")
    elif e["step"] == "verify":
        print(f"Round {e['round']} · Verify    {e['unverified_quotes']} quote(s) not found in plan")
    elif e["step"] == "critic":
        verdict = "APPROVED" if e["approved"] else f"{len(e['challenges'])} challenge(s)"
        print(f"Round {e['round']} · Critic    {verdict}")
        for c in e["challenges"]:
            sug = f" → suggests {c['suggested_score']}" if c["suggested_score"] else ""
            print(f"      - {CRITERIA[c['criterion']]['name']}: {c['issue']}{sug}")
    elif e["step"] == "escalate":
        print(f"Round {e['round']} · ⚠ No agreement after max rounds → escalated to coordinator")

# ---- Final result vs truth ----
final = result["review"].scores()
first = result["log"][0]["scores"]
print(f"\n{'Criterion':<34}{'First':>6}{'Final':>6}{'Truth':>6}")
for c in CRITERIA:
    who = "  (your score)" if c in human else ""
    lo, hi = rng(c)
    shown = f"{lo}" if lo == hi else f"{lo}-{hi}"
    print(f"{CRITERIA[c]['name']:<34}{first[c]:>6}{final[c]:>6}{shown:>6}{who}")
fe, fc = agreement(first)
le, lc = agreement(final)
print(f"\nReviewer alone : total {sum(first.values())}/36 | exact {fe}/9 | ±1 {fc}/9")
print(f"With Critic    : total {sum(final.values())}/36 | exact {le}/9 | ±1 {lc}/9")
print(f"Truth          : total {sum(rng(c)[1] for c in CRITERIA)}/36 (upper end of any ranges)")
