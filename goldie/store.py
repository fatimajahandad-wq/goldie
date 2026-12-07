"""
Goldie's memory: what happened with each teacher over time.

Kept as a plain JSON file (data/runtime/state.json) so you can open it and read it.
For each teacher it stores the current plan version and the full coaching history:
which intervention was tried, on which criteria, the scores before, and the outcome.
Approved messages go to data/runtime/outbox.json.
"""

import json
from datetime import datetime
from pathlib import Path

RUNTIME = Path("data/runtime")
STATE_FILE = RUNTIME / "state.json"
OUTBOX_FILE = RUNTIME / "outbox.json"


def _read(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _write(path: Path, data) -> None:
    RUNTIME.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def load_state() -> dict:
    return _read(STATE_FILE, {})


def save_state(state: dict) -> None:
    _write(STATE_FILE, state)


def teacher_record(state: dict, tid: str) -> dict:
    """Get (or create) one teacher's record."""
    return state.setdefault(tid, {"version": 1, "cycle": 0, "status": "coaching", "awaiting_review": True,
                                  "history": [], "last_scores": None})


def add_to_outbox(entry: dict) -> None:
    outbox = _read(OUTBOX_FILE, [])
    outbox.append({**entry, "sent_at": datetime.now().isoformat(timespec="seconds")})
    _write(OUTBOX_FILE, outbox)


def load_outbox() -> list:
    return _read(OUTBOX_FILE, [])
