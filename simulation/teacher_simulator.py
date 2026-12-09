"""
Teacher simulator: NOT part of Goldie. It plays the role of the 58 teachers in the demo.

When a week passes, each teacher who received an intervention may submit a revised plan.
How they respond depends on HIDDEN traits that Goldie never sees:
  - responsive_to_feedback = False   -> resubmits without real changes
  - intervention == preferred         -> targeted criteria improve by 2 levels (max 4)
  - any other intervention            -> no real improvement
  - chronically late                  -> may not submit at all this week
Goldie's job is to notice what works for each teacher and adapt.
"""

import json
import os
import random
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

from config.rubric import CRITERIA
from goldie import store

load_dotenv(override=True)
MODEL = os.getenv("GOLDIE_MODEL", "gpt-4.1-mini")
DATA = Path("data/synthetic")
TRUTH_FILE = Path("data/runtime/truth_versions.json")


def new_true_scores(old: dict, targets: list, intervention: str, hidden: dict) -> dict:
    """The simulation rule (pure function, tested)."""
    new = dict(old)
    if hidden["responsive_to_feedback"] and intervention == hidden["preferred_intervention"]:
        for c in targets:
            new[c] = min(4, old[c] + 2)
    return new


def submits_this_week(tid: str, cycle: int, reliability: str) -> bool:
    if reliability != "chronically_late":
        return True
    return random.Random(f"{tid}-{cycle}").random() < 0.5


def _truth() -> dict:
    if TRUTH_FILE.exists():
        return json.loads(TRUTH_FILE.read_text(encoding="utf-8"))
    key = json.loads((DATA / "answer_key.json").read_text(encoding="utf-8"))
    return {tid: {"1": v["scores"]} for tid, v in key.items()}


def _revise_plan(plan: str, targets: dict) -> str:
    """Ask the LLM to rewrite only the targeted parts of the plan to their new level."""
    goals = "\n".join(f"- {CRITERIA[c]['name']} -> level {lvl}: {CRITERIA[c][lvl]}" for c, lvl in targets.items())
    prompt = (f"You are the teacher who wrote this PBL plan. After coaching, revise it so that these parts "
              f"now clearly show the following quality, and change NOTHING else:\n{goals}\n\n"
              f"Keep the same template, voice and names. Output only the revised plan in Markdown.\n\n{plan}")
    return ChatOpenAI(model=MODEL, temperature=0.7).invoke(prompt).content


def advance_week() -> list[str]:
    """Simulate one week for every teacher with a pending intervention. Returns a report."""
    teachers = {t["id"]: t for t in json.loads((DATA / "teachers.json").read_text(encoding="utf-8"))}
    state, truth, report = store.load_state(), _truth(), []

    for tid, rec in state.items():
        if tid not in teachers:          # real Classroom teachers are not simulated
            continue
        if not rec["history"] or rec["history"][-1].get("outcome") != "pending" or rec.get("awaiting_review"):
            continue
        hidden = teachers[tid]["hidden"]
        last = rec["history"][-1]
        if not submits_this_week(tid, rec["cycle"], hidden["reliability"]):
            report.append(f"{tid}: no submission this week (late)")
            continue

        v = rec["version"]
        old = truth[tid][str(v)]
        new = new_true_scores(old, last["targets"], last["intervention"], hidden)
        plan = (DATA / "plans" / f"{tid}_v{v}.md").read_text(encoding="utf-8")
        changed = {c: new[c] for c in last["targets"] if new[c] != old[c]}
        revised = _revise_plan(plan, changed) if changed else plan   # no real change: same plan resubmitted
        (DATA / "plans" / f"{tid}_v{v + 1}.md").write_text(revised, encoding="utf-8")

        truth[tid][str(v + 1)] = new
        rec["version"] = v + 1
        rec["awaiting_review"] = True
        report.append(f"{tid}: submitted v{v + 1} ({'revised' if changed else 'no real changes'})")

    store.save_state(state)
    TRUTH_FILE.parent.mkdir(parents=True, exist_ok=True)
    TRUTH_FILE.write_text(json.dumps(truth, indent=2), encoding="utf-8")
    return report
