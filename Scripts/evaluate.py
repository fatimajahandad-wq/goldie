"""
Goldie - evaluation against the coordinator's own scores.

For every plan you scored in eval/human_scores*.csv, Goldie runs the full Reviewer ⇄ Critic
loop and we measure:
  - agreement with you: Reviewer alone (round 1) vs final (with Critic)
  - agreement with the generator's answer key (secondary)
  - evidence accuracy (quotes not found in the plan, round 1)
  - rounds needed, escalation rate, time per plan
  - direction of disagreement per criterion: average (Goldie - you)
  - how often YOU agree with the answer key (context: two assessors rarely agree exactly)
Results are printed and saved to eval/results.md; raw scores go to eval/raw_scores.json.

Run:  python Scripts/evaluate.py            (runs Goldie on every scored plan)
      python Scripts/evaluate.py --raw      (re-builds the report from eval/raw_scores.json, no AI cost)
"""

import csv
import json
import sys
import time
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config.rubric import CRITERIA  # noqa: E402
from goldie.privacy import mask  # noqa: E402
from goldie.review_loop import diagnose  # noqa: E402

DATA = Path("data/synthetic")
TEACHERS = {t["id"]: t for t in json.loads((DATA / "teachers.json").read_text(encoding="utf-8"))}
KEY = json.loads((DATA / "answer_key.json").read_text(encoding="utf-8"))


def load_human_scores() -> dict:
    """{plan_id: {criterion: (low, high)}} from every eval/human_scores*.csv, skipping blanks."""
    human = {}
    for path in sorted(Path("eval").glob("human_scores*.csv")):
        for row in csv.DictReader(path.open(encoding="utf-8-sig")):
            score = (row.get("score") or "").strip()
            if not score:
                continue
            lo, _, hi = score.partition("-")
            human.setdefault(row["plan_id"].strip().upper(), {})[row["criterion"].strip()] = (int(lo), int(hi or lo))
    return human


def agree(scores: dict, truth: dict) -> tuple[int, int, int]:
    """(exact, within one, total) over the criteria present in truth."""
    exact = sum(truth[c][0] <= scores[c] <= truth[c][1] for c in truth)
    close = sum(truth[c][0] - 1 <= scores[c] <= truth[c][1] + 1 for c in truth)
    return exact, close, len(truth)


def offset(score: int, rng: tuple) -> int:
    """Signed distance from your acceptable range: 0 if inside, +1 if Goldie is one level above, etc."""
    lo, hi = rng
    return score - hi if score > hi else score - lo if score < lo else 0


def bias_table(raw: dict, human: dict) -> str:
    lines = ["| Criterion | Your judgments | Goldie higher | Goldie lower | Average (Goldie − you) |",
             "|---|---|---|---|---|"]
    for c, meta in CRITERIA.items():
        diffs = [offset(raw[t]["final"][c], human[t][c]) for t in raw if c in human.get(t, {})]
        if not diffs:
            continue
        avg = sum(diffs) / len(diffs)
        lines.append(f"| {meta['name']} | {len(diffs)} | {sum(d > 0 for d in diffs)} | "
                     f"{sum(d < 0 for d in diffs)} | {avg:+.2f} |")
    all_d = [offset(raw[t]["final"][c], human[t][c]) for t in raw for c in human.get(t, {})]
    lines.append(f"| **All criteria** | {len(all_d)} | {sum(d > 0 for d in all_d)} | "
                 f"{sum(d < 0 for d in all_d)} | **{sum(all_d) / len(all_d):+.2f}** |")
    return "\n".join(lines)


def pct(a, b):
    return f"{100 * a / b:.0f}%" if b else "-"


def run_goldie(human: dict) -> dict:
    """Run the Reviewer ⇄ Critic loop on every scored plan and keep the raw results."""
    raw = {}
    for tid in sorted(human):
        t = TEACHERS[tid]
        plan = (DATA / "plans" / f"{tid}_v1.md").read_text(encoding="utf-8")
        masked, _ = mask(plan, t["name"], t["students_mentioned"])
        print(f"Evaluating {tid} ({t['campus']}, {len(human[tid])} of your scores)...", flush=True)
        start = time.time()
        result = diagnose(masked, t["subject"], t["grade"])
        raw[tid] = {
            "first": next(e["scores"] for e in result["log"] if e["step"] == "reviewer"),
            "final": result["review"].scores(),
            "fake_quotes": next(e["unverified_quotes"] for e in result["log"] if e["step"] == "verify"),
            "rounds": result["rounds"], "escalated": result["escalate"],
            "seconds": round(time.time() - start, 1),
        }
    Path("eval/raw_scores.json").write_text(json.dumps(raw, indent=2), encoding="utf-8")
    return raw


def main():
    human = load_human_scores()
    if not human:
        print("No scores found in eval/human_scores*.csv")
        return
    if "--raw" in sys.argv:
        raw = json.loads(Path("eval/raw_scores.json").read_text(encoding="utf-8"))
        human = {t: v for t, v in human.items() if t in raw}
    else:
        raw = run_goldie(human)

    totals = {k: [0, 0, 0] for k in ("first", "final", "key_first", "key_final", "you_vs_key")}
    rows = []
    for tid in sorted(raw):
        r, t = raw[tid], TEACHERS[tid]
        key = {c: (v, v) for c, v in KEY[tid]["scores"].items()}
        for name, scores, truth in [("first", r["first"], human[tid]), ("final", r["final"], human[tid]),
                                    ("key_first", r["first"], key), ("key_final", r["final"], key)]:
            for i, v in enumerate(agree(scores, truth)):
                totals[name][i] += v
        # How often do YOU agree with the answer key? (your range contains the key's score)
        for c, (lo, hi) in human[tid].items():
            k = KEY[tid]["scores"][c]
            totals["you_vs_key"][0] += lo <= k <= hi
            totals["you_vs_key"][1] += lo - 1 <= k <= hi + 1
            totals["you_vs_key"][2] += 1
        e1, _, n = agree(r["first"], human[tid])
        e2, c2, _ = agree(r["final"], human[tid])
        rows.append(f"| {tid} | {t['campus']} | {n} | {e1}/{n} | {e2}/{n} | {c2}/{n} | {r['rounds']} | "
                    f"{'yes' if r['escalated'] else 'no'} | {r['fake_quotes']} | {r['seconds']:.0f}s |")

    n_plans = len(raw)
    f, fi, kf, kfi, yk = (totals[k] for k in ("first", "final", "key_first", "key_final", "you_vs_key"))
    escalations = sum(r["escalated"] for r in raw.values())
    report = f"""# Goldie evaluation

Plans evaluated: **{n_plans}** · Coordinator judgments: **{f[2]}**

## Agreement with the coordinator (gold standard)
| | Exact match | Within ±1 |
|---|---|---|
| Reviewer alone (round 1) | {pct(f[0], f[2])} ({f[0]}/{f[2]}) | {pct(f[1], f[2])} |
| **Reviewer + Critic (final)** | **{pct(fi[0], fi[2])}** ({fi[0]}/{fi[2]}) | **{pct(fi[1], fi[2])}** |

## Direction of disagreement (final scores vs your range)
Positive = Goldie scores higher (more generous) than you; negative = stricter.

{bias_table(raw, human)}

## Context: how often do two "assessors" agree?
| | Exact match | Within ±1 |
|---|---|---|
| You vs the generator's answer key | {pct(yk[0], yk[2])} | {pct(yk[1], yk[2])} |
| Goldie (final) vs the answer key | {pct(kfi[0], kfi[2])} | {pct(kfi[1], kfi[2])} |
| Goldie (Reviewer alone) vs the answer key | {pct(kf[0], kf[2])} | {pct(kf[1], kf[2])} |

## Process
- Average rounds per plan: {sum(r['rounds'] for r in raw.values()) / n_plans:.1f}
- Escalated to coordinator: {escalations}/{n_plans} ({pct(escalations, n_plans)})
- Quotes not found in plan (round 1, caught by verification): {sum(r['fake_quotes'] for r in raw.values())}
- Average time per plan: {sum(r['seconds'] for r in raw.values()) / n_plans:.0f} s (manual review: ~15 min)

## Per plan
| Plan | Campus | Your scores | Reviewer alone exact | Final exact | Final ±1 | Rounds | Escalated | Fake quotes | Time |
|---|---|---|---|---|---|---|---|---|---|
""" + "\n".join(rows) + "\n"

    Path("eval/results.md").write_text(report, encoding="utf-8")
    print("\n" + report + "\nSaved to eval/results.md")


if __name__ == "__main__":
    main()
