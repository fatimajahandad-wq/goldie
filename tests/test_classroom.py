"""Tests for the Classroom loop with a FAKE Google (no internet, no account needed)."""

import goldie.classroom as gc
from goldie import store


class Call:
    def __init__(self, result=None, log=None, name=""):
        self.result, self.log, self.name = result, log, name

    def execute(self):
        return self.result


class FakeClassroom:
    """Pretends to be the Classroom API: one submission, one Google Doc."""
    def __init__(self, update_time="2026-12-09T10:00:00Z"):
        self.update_time, self.posted, self.returned = update_time, [], []

    def courses(self): return self
    def courseWork(self): return self
    def studentSubmissions(self): return self
    def announcements(self): return self

    def list(self, **kw):
        return Call({"studentSubmissions": [{
            "id": "sub1", "userId": "u1", "updateTime": self.update_time,
            "assignmentSubmission": {"attachments": [{"driveFile": {"id": "doc1"}}]}}]})

    def create(self, courseId, body):
        self.posted.append(body)
        return Call({})

    def return_(self, **kw):
        self.returned.append(kw["id"])
        return Call({})


class FakeDrive:
    def files(self): return self
    def get(self, **kw): return Call({"mimeType": "application/vnd.google-apps.document", "name": "My plan"})
    def export(self, **kw): return Call("Driving Question: How can we...".encode("utf-8"))


def setup_live(tmp_path, monkeypatch, fake):
    monkeypatch.setattr(store, "RUNTIME", tmp_path)
    monkeypatch.setattr(store, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(store, "OUTBOX_FILE", tmp_path / "outbox.json")
    monkeypatch.setattr(gc, "CONFIG_FILE", tmp_path / "classroom.json")
    monkeypatch.setattr(gc, "TEACHERS_FILE", tmp_path / "teachers.json")
    monkeypatch.setattr(gc, "PLANS", tmp_path / "plans")
    gc._write(gc.CONFIG_FILE, {"course_id": "c1", "coursework_id": "w1", "processed": {}, "last_submission": {}})
    gc._write(gc.TEACHERS_FILE, {"L01": {"id": "L01", "user_id": "u1", "name": "Real Teacher"}})
    monkeypatch.setattr(gc, "_services", lambda: (fake, FakeDrive()))


def test_sync_downloads_a_new_submission(tmp_path, monkeypatch):
    setup_live(tmp_path, monkeypatch, FakeClassroom())
    report = gc.sync()
    assert "plan v1 downloaded" in report[0]
    assert (tmp_path / "plans" / "L01_v1.md").read_text(encoding="utf-8").startswith("Driving Question")
    assert store.load_state()["L01"]["awaiting_review"] is True


def test_same_turn_in_is_not_downloaded_twice(tmp_path, monkeypatch):
    setup_live(tmp_path, monkeypatch, FakeClassroom())
    gc.sync()
    assert gc.sync() == ["No new submissions."]


def test_resubmission_after_feedback_becomes_v2(tmp_path, monkeypatch):
    setup_live(tmp_path, monkeypatch, FakeClassroom())
    gc.sync()
    state = store.load_state()                       # pretend Goldie reviewed v1 and feedback was sent
    state["L01"]["diagnoses"] = {"x": {}}
    state["L01"]["awaiting_review"] = False
    store.save_state(state)
    monkeypatch.setattr(gc, "_services", lambda: (FakeClassroom("2026-12-10T09:00:00Z"), FakeDrive()))
    assert "plan v2 downloaded" in gc.sync()[0]


def test_deliver_posts_privately_and_returns_work(tmp_path, monkeypatch):
    fake = FakeClassroom()
    setup_live(tmp_path, monkeypatch, fake)
    gc.sync()
    gc.deliver("L01", "Dear Real Teacher, ...")
    assert fake.posted[0]["assigneeMode"] == "INDIVIDUAL_STUDENTS"
    assert fake.posted[0]["individualStudentsOptions"]["studentIds"] == ["u1"]
    assert fake.returned == ["sub1"]
