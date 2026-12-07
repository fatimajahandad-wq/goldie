"""
Simulate one week passing: teachers who got an intervention may submit a revised plan.
(Uses the teacher simulator, which knows each teacher's hidden traits. Goldie does not.)

Run:  python Scripts/advance_week.py
Then: python Scripts/run_cycle.py <teacher id>   for each teacher who submitted.
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from simulation.teacher_simulator import advance_week  # noqa: E402

report = advance_week()
print("One week later...\n" + ("\n".join(report) if report else "No teachers had pending interventions."))
