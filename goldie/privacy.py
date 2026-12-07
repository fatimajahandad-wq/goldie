"""
Goldie's Intake & Privacy step: hide personal data before anything reaches the LLM.

How it works:
  mask(text, roster)  -> replaces names, phone numbers and emails with placeholders,
                         and returns a "mapping" that remembers what each placeholder hides.
  unmask(text, mapping) -> puts the real names back (used only on the final, approved
                         message, on our own computer).

The LLM only ever sees: "[TEACHER] wants [STUDENT_1] and [STUDENT_2] to ..."
"""

import re

PHONE = re.compile(r"(?:\+92[\s-]?|0)3\d{2}[\s-]?\d{7}")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def _word(name: str) -> re.Pattern:
    """Match a name only as a whole word, ignoring case ('Ali' must not match 'Alignment')."""
    return re.compile(rf"\b{re.escape(name)}\b", re.IGNORECASE)


def mask(text: str, teacher_name: str, student_names: list[str]) -> tuple[str, dict]:
    """Return (masked_text, mapping). mapping = {placeholder: original value}."""
    mapping = {}

    # 1. Contact details first (so names inside emails don't get half-replaced).
    for i, email in enumerate(dict.fromkeys(EMAIL.findall(text)), 1):
        ph = f"[EMAIL_{i}]"
        mapping[ph] = email
        text = text.replace(email, ph)
    for i, phone in enumerate(dict.fromkeys(PHONE.findall(text)), 1):
        ph = f"[PHONE_{i}]"
        mapping[ph] = phone
        text = text.replace(phone, ph)

    # 2. The teacher: full name, then "Ms. Khan"-style titles, then first name alone.
    mapping["[TEACHER]"] = teacher_name
    first, last = teacher_name.split()[0], teacher_name.split()[-1]
    text = _word(teacher_name).sub("[TEACHER]", text)
    titled = re.compile(rf"\b(?:Ms|Mrs|Miss|Mr|Sir|Madam|Teacher)\.?\s+{re.escape(last)}\b", re.IGNORECASE)
    text = titled.sub("[TEACHER]", text)
    text = _word(first).sub("[TEACHER]", text)

    # 3. Students, each with their own numbered placeholder.
    for i, student in enumerate(student_names, 1):
        ph = f"[STUDENT_{i}]"
        mapping[ph] = student
        text = _word(student).sub(ph, text)

    return text, mapping


def unmask(text: str, mapping: dict) -> str:
    """Put the real values back into an approved message."""
    for ph, original in mapping.items():
        text = text.replace(ph, original)
    return text


def leaks(masked_text: str, teacher_name: str, student_names: list[str]) -> list[str]:
    """Return any personal data still visible after masking (should always be empty)."""
    found = [n for n in [teacher_name, teacher_name.split()[0], *student_names]
             if _word(n).search(masked_text)]
    found += PHONE.findall(masked_text) + EMAIL.findall(masked_text)
    return found
