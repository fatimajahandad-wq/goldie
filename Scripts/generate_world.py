"""
Goldie - Step 2a: build the synthetic world (no AI, no cost).

Creates 58 fictional teachers across 9 campuses named after trees of Pakistan.
Each teacher gets visible details (subject, grade, experience...) and HIDDEN
traits that only the simulation and the answer key know:
  - a hidden quality score (1-4) for each rubric criterion
  - the intervention type that actually works for them
  - whether they act on feedback at all

Goldie never sees the hidden traits. Our evaluation checks whether it discovers them.

Run:  python Scripts/generate_world.py
"""

import json
import random
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from config.rubric import CRITERIA, is_launch_ready  # noqa: E402

SEED = 42  # same seed = same world every time (reproducible)
OUT = Path("data/synthetic")

INTERVENTIONS = ["targeted_feedback", "worked_example", "resource", "peer_support"]

# campus: (number of teachers, base plan quality 1-4)
CAMPUSES = {
    "Deodar":  (8, 3.5),   # star campus
    "Chinar":  (7, 3.2),   # strong plans, delivery lags
    "Kachnar": (7, 1.8),   # cluster of new teachers
    "Shisham": (6, 2.6),   # average across the board
    "Peepal":  (6, 3.0),   # good plans, weak public product
    "Kikar":   (6, 2.5),   # two teachers ignore feedback
    "Neem":    (6, 2.3),   # improve after worked examples
    "Jaman":   (6, None),  # mixed: set per teacher below
    "Amaltas": (6, 2.8),   # late submitters
}

FIRST = ["Ayesha", "Sana", "Hina", "Mehwish", "Rabia", "Nadia", "Saima", "Farah", "Amna",
         "Zainab", "Iqra", "Maryam", "Sadia", "Kiran", "Bushra", "Uzma", "Shazia", "Fariha",
         "Ali", "Usman", "Bilal", "Hamza", "Imran", "Kamran", "Faisal", "Asad", "Omer",
         "Zeeshan", "Adeel", "Tariq", "Rubina", "Asma", "Naveed", "Sobia"]
LAST = ["Khan", "Malik", "Butt", "Qureshi", "Siddiqui", "Chaudhry", "Sheikh", "Raza",
        "Hussain", "Akhtar", "Iqbal", "Mirza", "Rana", "Abbasi", "Javed", "Aslam", "Nawaz"]
STUDENTS = ["Ahmed", "Zara", "Hassan", "Aliza", "Rayan", "Inaya", "Musa", "Hania",
            "Ibrahim", "Eman", "Yusuf", "Anaya", "Saad", "Minahil", "Daniyal", "Areeba",
            "Haris", "Mahnoor", "Taha", "Alishba"]
SUBJECTS = ["Science", "Mathematics", "English", "Urdu", "Social Studies",
            "Computer Science", "Art", "General Science", "Geography"]


def clamp(x):
    return max(1, min(4, round(x)))


def make_profile(rng, base, campus):
    """Hidden 1-4 score per criterion, shaped by the campus personality."""
    scores = {c: clamp(base + rng.uniform(-0.9, 0.9)) for c in CRITERIA}
    if campus == "Peepal":       # the whole campus keeps work inside the classroom
        scores["public_product"] = rng.choice([1, 2])
        scores["authenticity"] = min(scores["authenticity"], 2)
    if campus == "Kachnar":      # new teachers often skip reflection and critique
        scores["reflection"] = min(scores["reflection"], 2)
        scores["critique_revision"] = min(scores["critique_revision"], 2)
    return scores


def main():
    rng = random.Random(SEED)
    used_names = set()
    teachers, answer_key = [], {}
    n = 0

    for campus, (count, base) in CAMPUSES.items():
        for i in range(count):
            n += 1
            tid = f"T{n:02d}"

            # a unique fictional name
            while True:
                name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
                if name not in used_names:
                    used_names.add(name)
                    break

            # campus personalities
            b = base if campus != "Jaman" else [3.4, 3.4, 1.8, 1.8, 2.6, 2.6][i]
            confidence = "new" if b < 2.2 else ("some" if b < 3.0 else "confident")

            reliability = rng.choices(["on_time", "sometimes_late", "chronically_late"], [6, 3, 1])[0]
            if campus == "Deodar":
                reliability = "on_time"
            if campus == "Chinar":
                reliability = rng.choice(["sometimes_late", "chronically_late"])
            if campus == "Amaltas":
                reliability = "chronically_late"

            preferred = "worked_example" if campus == "Neem" else rng.choice(INTERVENTIONS)
            responsive = not (campus == "Kikar" and i < 2)

            profile = make_profile(rng, b, campus)
            teachers.append({
                "id": tid,
                "name": name,
                "email": f"{name.lower().replace(' ', '.')}@example.edu.pk",
                "campus": campus,
                "subject": rng.choice(SUBJECTS),
                "grade": rng.randint(1, 10),
                "years_experience": rng.randint(1, 4) if confidence == "new" else rng.randint(3, 18),
                "pbl_confidence": confidence,
                "students_mentioned": rng.sample(STUDENTS, 2),
                "include_phone": rng.random() < 0.2,
                # ---- HIDDEN: only the simulator and the answer key use these ----
                "hidden": {
                    "reliability": reliability,
                    "preferred_intervention": preferred,
                    "responsive_to_feedback": responsive,
                },
            })
            answer_key[tid] = {
                "scores": profile,
                "total": sum(profile.values()),
                "launch_ready": is_launch_ready(profile),
            }

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "teachers.json").write_text(json.dumps(teachers, indent=2), encoding="utf-8")
    (OUT / "answer_key.json").write_text(json.dumps(answer_key, indent=2), encoding="utf-8")

    # summary so you can sanity-check the world
    print(f"Created {len(teachers)} teachers across {len(CAMPUSES)} campuses.\n")
    print(f"{'Campus':<9} {'Teachers':>8} {'Avg score /36':>14} {'Launch-ready':>13}")
    for campus in CAMPUSES:
        ids = [t["id"] for t in teachers if t["campus"] == campus]
        avg = sum(answer_key[i]["total"] for i in ids) / len(ids)
        ready = sum(answer_key[i]["launch_ready"] for i in ids)
        print(f"{campus:<9} {len(ids):>8} {avg:>14.1f} {ready:>10}/{len(ids)}")


if __name__ == "__main__":
    main()
