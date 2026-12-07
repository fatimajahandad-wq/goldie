"""
Goldie - privacy check on every synthetic plan.

Masks each plan exactly as Goldie will, then counts any personal data still visible.
This gives the 'privacy leakage rate' metric for the README and demo (target: 0%).

Run:  python Scripts/check_privacy.py
"""

import json
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from goldie.privacy import leaks, mask  # noqa: E402

DATA = Path("data/synthetic")
teachers = {t["id"]: t for t in json.loads((DATA / "teachers.json").read_text(encoding="utf-8"))}

plans = sorted((DATA / "plans").glob("*_v1.md"))
leaky = 0
for path in plans:
    t = teachers[path.name.split("_")[0]]
    masked, mapping = mask(path.read_text(encoding="utf-8"), t["name"], t["students_mentioned"])
    found = leaks(masked, t["name"], t["students_mentioned"])
    status = "LEAK: " + ", ".join(found) if found else "clean"
    leaky += bool(found)
    print(f"{t['id']}  masked {len(mapping):>2} items  {status}")

if plans:
    print(f"\nPlans checked: {len(plans)} | with leaks: {leaky} | leakage rate: {leaky / len(plans):.0%}")
