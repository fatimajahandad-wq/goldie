"""Tests for Goldie's privacy masking. Run with:  pytest"""

from goldie.privacy import leaks, mask, unmask

TEACHER = "Farah Khan"
STUDENTS = ["Mahnoor", "Minahil"]
PLAN = (
    "Driving Question: How can we keep our school canteen clean?\n"
    "Scaffolds: Mahnoor needs reading support; minahil will get sentence starters.\n"
    "Alignment with Grade 9 standards is shown below.\n"
    "Regards, Ms. Farah — Farah Khan. Students call me Ms. Khan.\n"
    "Contact: 0312-4567890 | farah.khan@example.edu.pk"
)


def test_no_personal_data_left():
    masked, _ = mask(PLAN, TEACHER, STUDENTS)
    assert leaks(masked, TEACHER, STUDENTS) == []


def test_placeholders_are_used():
    masked, _ = mask(PLAN, TEACHER, STUDENTS)
    assert "[STUDENT_1] needs reading support" in masked
    assert "[STUDENT_2] will get sentence starters" in masked   # lower-case name still caught
    assert "[TEACHER]" in masked
    assert "[PHONE_1]" in masked and "[EMAIL_1]" in masked


def test_title_and_surname_is_masked():
    masked, _ = mask(PLAN, TEACHER, STUDENTS)
    assert "Ms. Khan" not in masked


def test_ordinary_words_are_not_damaged():
    masked, _ = mask(PLAN, TEACHER, STUDENTS)
    assert "Alignment with Grade 9" in masked   # 'Ali'-like fragments are left alone
    assert "canteen" in masked


def test_unmask_restores_names_in_a_message():
    _, mapping = mask(PLAN, TEACHER, STUDENTS)
    feedback = "Dear [TEACHER], great scaffolds for [STUDENT_1]!"
    assert unmask(feedback, mapping) == "Dear Farah Khan, great scaffolds for Mahnoor!"
