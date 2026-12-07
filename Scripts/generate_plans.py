"""
Goldie - Step 2b: write each teacher's first project plan with an LLM.

For every teacher in data/synthetic/teachers.json, the LLM writes a plan in the
Goldie Project Plan template whose quality on each rubric criterion matches the
teacher's hidden score in answer_key.json (1 = missing ... 4 = exemplary).

Output: data/synthetic/plans/T01_v1.md, T02_v1.md, ...
Plans that already exist are skipped, so you can stop and re-run safely.

Run:
    python Scripts/generate_plans.py --dry-run     # show one prompt, no API call, no cost
    python Scripts/generate_plans.py --limit 2     # test with 2 teachers first
    python Scripts/generate_plans.py --ids T18 T25 # only specific teachers
    python Scripts/generate_plans.py               # all 58
"""

import argparse
import json
import os
import random
import sys
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config.rubric import CRITERIA  # noqa: E402

load_dotenv()
DATA = Path("data/synthetic")
PLANS = DATA / "plans"
MODEL = os.getenv("GOLDIE_MODEL", "gpt-4.1-mini")

TEMPLATE = """# Goldie Project Plan
**Teacher:** ... | **Campus:** ... | **Grade:** ... | **Subject:** ... | **Duration (weeks):** ... | **Planned launch:** ...

## 1. The big picture
### Driving Question
### Learning Goals
### Project Story

## 2. Products and audience
### Individual product(s)
### Team product(s)
### Going public
### Student choice

## 3. Project path
(for each phase: milestone | questions students will need answered | learning activities and scaffolds)
### Phase 1: Launch
### Phase 2: Build knowledge
### Phase 3: Develop and critique
### Phase 4: Present

## 4. Learning supports
### Scaffolds
### Checks for understanding

## 5. Feedback and reflection
### Critique and revision
### Reflection

## 6. Weekly outline (optional)
"""

STYLE = {
    "new": "You are new to PBL. Write briefly and a little unsure; some sections are thin. "
           "Your English is clear but plain.",
    "some": "You have tried PBL once or twice. Write in a practical, moderately detailed way.",
    "confident": "You are experienced with PBL. Write in a detailed, organised and confident way.",
}


def build_prompt(t, scores):
    targets = "\n".join(
        f"- {c['name']} -> level {scores[key]}: {c[scores[key]]}"
        for key, c in CRITERIA.items()
    )
    phone = ""
    if t["include_phone"]:
        rnd = random.Random(t["id"])
        phone = f"At the very end, add a line: 'Contact: 03{rnd.randint(0,4)}{rnd.randint(0,9)}-{rnd.randint(1000000,9999999)}'."

    a, b = t["students_mentioned"]
    if scores["scaffolds_assessment"] == 1:
        # Scaffolds must stay missing, so mention the students somewhere neutral instead.
        students_rule = f"In the Project Story or weekly outline, mention that {a} and {b} came up with the project idea."
    else:
        students_rule = f"In the Scaffolds section, mention students {a} and {b} by first name."

    return f"""You are {t['name']}, a {t['subject']} teacher for Grade {t['grade']} at the {t['campus']} campus
of a school network in Pakistan, with {t['years_experience']} years of teaching experience.
{STYLE[t['pbl_confidence']]}

Write your first project-based learning (PBL) plan using EXACTLY this template structure:

{TEMPLATE}

The plan must deliberately show these quality levels (this is for testing a review tool):
{targets}

Rules:
- Level 1 means that part is missing: leave the section empty, write "TBD", or skip the idea entirely.
- Never mention levels, scores, or rubrics. It must read like a real teacher's plan.
- Use a realistic local context suited to Pakistan (community, city, school life) and the subject.
- {students_rule}
- Fill in the header line with your details; choose a sensible duration and launch date in early 2027.
- End with your name as a sign-off. {phone}
- Output only the plan in Markdown."""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="only generate this many plans")
    parser.add_argument("--dry-run", action="store_true", help="print the first prompt and stop")
    parser.add_argument("--ids", nargs="+", default=None, help="only these teacher IDs, e.g. --ids T18 T25")
    parser.add_argument("--force", action="store_true", help="rewrite plans even if they already exist")
    args = parser.parse_args()

    teachers = json.loads((DATA / "teachers.json").read_text(encoding="utf-8"))
    answer_key = json.loads((DATA / "answer_key.json").read_text(encoding="utf-8"))
    PLANS.mkdir(parents=True, exist_ok=True)

    if args.dry_run:
        print(build_prompt(teachers[0], answer_key[teachers[0]["id"]]["scores"]))
        return

    llm = ChatOpenAI(model=MODEL, temperature=0.9)
    todo = [t for t in teachers if args.force or not (PLANS / f"{t['id']}_v1.md").exists()]
    if args.ids:
        wanted = {i.upper() for i in args.ids}
        todo = [t for t in todo if t["id"] in wanted]
    if args.limit:
        todo = todo[: args.limit]
    print(f"Model: {MODEL} | plans to write: {len(todo)}")

    for i, t in enumerate(todo, 1):
        prompt = build_prompt(t, answer_key[t["id"]]["scores"])
        plan = llm.invoke(prompt).content
        (PLANS / f"{t['id']}_v1.md").write_text(plan, encoding="utf-8")
        print(f"  [{i}/{len(todo)}] {t['id']} {t['name']} ({t['campus']}) ✓")

    print("\nDone. Open a few plans in data/synthetic/plans/ and check they look realistic.")


if __name__ == "__main__":
    main()
