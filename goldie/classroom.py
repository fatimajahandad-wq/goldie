"""
Goldie ⇄ Google Classroom: the real-world loop.

  setup()            : create the "PBL Project Plan" assignment once, register enrolled teachers
  sync()             : download newly turned-in plans (Google Docs / PDFs) as new plan versions
  deliver(tid, text) : post an approved message privately to that teacher and return their
                       submission so they can revise and resubmit

Live data lives in data/live/ (kept out of GitHub):
  classroom.json : course id, assignment id, last processed submission per teacher
  teachers.json  : the real teachers (L01, L02...), editable: campus, subject, grade...
  plans/         : L01_v1.md, L01_v2.md ...
"""

import io
import json
import os
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

from goldie import store

LIVE = Path("data/live")
CONFIG_FILE = LIVE / "classroom.json"
TEACHERS_FILE = LIVE / "teachers.json"
PLANS = LIVE / "plans"
CLASS_NAME = "PBL Coordination"
ASSIGNMENT_TITLE = "PBL Project Plan"

SCOPES = [
    "https://www.googleapis.com/auth/classroom.courses.readonly",
    "https://www.googleapis.com/auth/classroom.rosters.readonly",
    "https://www.googleapis.com/auth/classroom.profile.emails",
    "https://www.googleapis.com/auth/classroom.coursework.students",
    "https://www.googleapis.com/auth/classroom.announcements",
    "https://www.googleapis.com/auth/drive.readonly",
]


# ---------- Small JSON helpers ----------

def _read(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def live_teachers() -> dict:
    return _read(TEACHERS_FILE, {})


def is_live(tid: str) -> bool:
    return tid in live_teachers()


# ---------- Google connection ----------

def _credentials() -> Credentials:
    """token.json locally, or the GOOGLE_TOKEN_JSON environment variable when deployed."""
    if os.getenv("GOOGLE_TOKEN_JSON"):
        creds = Credentials.from_authorized_user_info(json.loads(os.environ["GOOGLE_TOKEN_JSON"]), SCOPES)
    else:
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
    return creds


def _services():
    creds = _credentials()
    return build("classroom", "v1", credentials=creds), build("drive", "v3", credentials=creds)


# ---------- One-time setup ----------

def setup() -> list[str]:
    """Find the class, create the assignment (once), register enrolled teachers as L01, L02..."""
    classroom, _ = _services()
    report = []
    courses = classroom.courses().list(teacherId="me").execute().get("courses", [])
    course = next((c for c in courses if c["name"].lower().startswith(CLASS_NAME.lower())), None)
    if course is None:
        return [f"No class starting with '{CLASS_NAME}' found."]

    cfg = _read(CONFIG_FILE, {})
    cfg["course_id"] = course["id"]
    if not cfg.get("coursework_id"):
        work = classroom.courses().courseWork().create(courseId=course["id"], body={
            "title": ASSIGNMENT_TITLE,
            "description": ("Attach your PBL project plan as a Google Doc, using the Goldie Project Plan template, "
                            "and click Turn in. Goldie will review it and your PBL Coordinator will send feedback. "
                            "When your work is returned, revise the same Doc and resubmit."),
            "workType": "ASSIGNMENT", "state": "PUBLISHED", "maxPoints": 36,
        }).execute()
        cfg["coursework_id"] = work["id"]
        report.append(f"Created assignment '{ASSIGNMENT_TITLE}' in {course['name']}.")
    else:
        report.append("Assignment already exists.")
    cfg.setdefault("processed", {})
    cfg.setdefault("last_submission", {})
    _write(CONFIG_FILE, cfg)

    teachers = live_teachers()
    known = {t["user_id"] for t in teachers.values()}
    students = classroom.courses().students().list(courseId=course["id"]).execute().get("students", [])
    for s in students:
        if s["userId"] in known:
            continue
        tid = f"L{len(teachers) + 1:02d}"
        teachers[tid] = {
            "id": tid, "user_id": s["userId"], "name": s["profile"]["name"]["fullName"],
            "email": s["profile"].get("emailAddress", ""),
            # Edit these in data/live/teachers.json to match the real teacher:
            "campus": "Live", "subject": "General", "grade": 6, "years_experience": 5,
            "pbl_confidence": "some", "students_mentioned": [],
        }
        report.append(f"Registered {tid}: {teachers[tid]['name']}")
    _write(TEACHERS_FILE, teachers)
    return report


# ---------- Reading submissions ----------

def _download_text(drive, file_id: str) -> tuple[str, str]:
    """Return (text, note). Google Docs are exported as plain text; PDFs are read with pypdf."""
    meta = drive.files().get(fileId=file_id, fields="mimeType,name").execute()
    mime, name = meta["mimeType"], meta["name"]
    if mime == "application/vnd.google-apps.document":
        data = drive.files().export(fileId=file_id, mimeType="text/plain").execute()
        return data.decode("utf-8-sig"), name
    if mime == "application/pdf":
        from pypdf import PdfReader
        buf = io.BytesIO()
        downloader = MediaIoBaseDownload(buf, drive.files().get_media(fileId=file_id))
        done = False
        while not done:
            _, done = downloader.next_chunk()
        buf.seek(0)
        return "\n".join(page.extract_text() or "" for page in PdfReader(buf).pages), name
    return "", f"{name} (unsupported type {mime}: please submit a Google Doc)"


def save_new_version(tid: str, text: str) -> int:
    """Store a plan as the teacher's next version and mark it for review. Returns the version number."""
    state = store.load_state()
    rec = store.teacher_record(state, tid)
    reviewed_before = bool(rec.get("diagnoses"))
    if reviewed_before and not rec.get("awaiting_review"):
        rec["version"] += 1                     # a genuinely new submission after feedback
    PLANS.mkdir(parents=True, exist_ok=True)
    (PLANS / f"{tid}_v{rec['version']}.md").write_text(text, encoding="utf-8")
    rec["awaiting_review"] = True
    store.save_state(state)
    return rec["version"]


def sync() -> list[str]:
    """Download every newly turned-in (or re-turned-in) plan."""
    cfg = _read(CONFIG_FILE, {})
    if not cfg.get("coursework_id"):
        return ["Run setup first: python Scripts/classroom_setup.py"]
    classroom, drive = _services()
    by_user = {t["user_id"]: tid for tid, t in live_teachers().items()}
    subs = classroom.courses().courseWork().studentSubmissions().list(
        courseId=cfg["course_id"], courseWorkId=cfg["coursework_id"], states=["TURNED_IN"]).execute()

    report = []
    for sub in subs.get("studentSubmissions", []):
        tid = by_user.get(sub["userId"])
        if tid is None:
            report.append("A submission from an unregistered account was skipped (run setup again).")
            continue
        if cfg["processed"].get(sub["id"]) == sub["updateTime"]:
            continue                            # already downloaded this turn-in
        texts, notes = [], []
        for att in sub.get("assignmentSubmission", {}).get("attachments", []):
            if "driveFile" in att:
                text, note = _download_text(drive, att["driveFile"]["id"])
                if text.strip():
                    texts.append(text)
                notes.append(note)
        if not texts:
            report.append(f"{tid}: turned in, but no readable Google Doc/PDF attached ({'; '.join(notes) or 'no files'}).")
            continue
        version = save_new_version(tid, "\n\n".join(texts))
        cfg["processed"][sub["id"]] = sub["updateTime"]
        cfg["last_submission"][tid] = sub["id"]
        report.append(f"{tid} ({live_teachers()[tid]['name']}): plan v{version} downloaded from Classroom.")
    _write(CONFIG_FILE, cfg)
    return report or ["No new submissions."]


# ---------- Delivering approved messages ----------

def deliver(tid: str, message: str) -> str:
    """Post privately to one teacher, then return their submission so they can resubmit."""
    cfg = _read(CONFIG_FILE, {})
    classroom, _ = _services()
    user_id = live_teachers()[tid]["user_id"]
    classroom.courses().announcements().create(courseId=cfg["course_id"], body={
        "text": message, "state": "PUBLISHED",
        "assigneeMode": "INDIVIDUAL_STUDENTS",
        "individualStudentsOptions": {"studentIds": [user_id]},
    }).execute()
    sub_id = cfg.get("last_submission", {}).get(tid)
    if sub_id:
        classroom.courses().courseWork().studentSubmissions().return_(
            courseId=cfg["course_id"], courseWorkId=cfg["coursework_id"], id=sub_id, body={}).execute()
    return "Posted privately in Google Classroom" + (" and returned the submission." if sub_id else ".")
