"""
One-time setup for live Google Classroom mode.

- Finds your 'PBL Coordination' class
- Creates the 'PBL Project Plan' assignment (Goldie must create it, so it is allowed to return it)
- Registers every enrolled teacher as L01, L02... in data/live/teachers.json
  (open that file and correct campus, subject, grade, experience for each real teacher)

Run:  python Scripts/classroom_setup.py
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from goldie.classroom import setup  # noqa: E402

for line in setup():
    print(line)
print("\nNext: edit data/live/teachers.json, then ask a teacher to attach a Google Doc and Turn in.")
