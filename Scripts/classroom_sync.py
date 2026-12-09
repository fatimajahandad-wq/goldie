"""
Fetch newly turned-in plans from Google Classroom.
(The same thing as the 'Check Google Classroom' button in the app.)

Run:  python Scripts/classroom_sync.py
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from goldie.classroom import sync  # noqa: E402

for line in sync():
    print(line)
