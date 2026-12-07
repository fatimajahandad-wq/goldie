"""
Goldie's review rubric (approved 03/12/2026).

Written in our own words, informed by the seven Gold Standard PBL design
elements plus scaffolding/assessment. Contains no PBLWorks text.
Used by: the synthetic plan writer and the Reviewer/Critic agents.

Change log:
  07/12/2026 - Scaffolds levels 1-2 made stricter (coordinator decision after reviewing T18).
  07/12/2026 - Driving Question 4 now requires grade-appropriate challenge; Reflection 4 now
               requires forward-looking reflection (coordinator decisions after reviewing T01).
"""

LAUNCH_READY_TOTAL = 27  # out of 36; plus no criterion may score 1

CRITERIA = {
    "driving_question": {
        "name": "Driving Question",
        "look_in": "Driving Question",
        4: "Open-ended, in student-friendly language, tied to the learning goals and a real context, "
           "and pitched at a level of challenge suited to the grade (e.g. older students tackle causes, "
           "trade-offs or solutions, not only awareness)",
        3: "Open-ended and linked to goals, but generic or in adult language",
        2: "Has one right answer, or only loosely linked to goals",
        1: "Missing, or a topic instead of a question",
    },
    "learning_goals": {
        "name": "Learning Goals",
        "look_in": "Learning Goals",
        4: "Specific standards and named success skills, both visibly taught and assessed in the plan",
        3: "Specific standards and skills, only partly reflected in activities",
        2: "Vague (e.g. 'science skills', 'teamwork')",
        1: "Missing",
    },
    "sustained_inquiry": {
        "name": "Sustained Inquiry",
        "look_in": "Project path: need-to-know questions and learning activities",
        4: "Students investigate across every phase; need-to-know questions evolve",
        3: "Inquiry across most phases",
        2: "Inquiry only at launch; otherwise teacher-delivered content",
        1: "No inquiry",
    },
    "authenticity": {
        "name": "Authenticity",
        "look_in": "Project Story, products",
        4: "Real problem, real audience or users, real-world tools or processes",
        3: "Realistic context, but the audience is simulated",
        2: "Textbook scenario",
        1: "None",
    },
    "voice_choice": {
        "name": "Student Voice & Choice",
        "look_in": "Student choice, products, learning activities",
        4: "Meaningful choices in product, process or roles",
        3: "Some choice of topic or product",
        2: "Token choice (format, colour)",
        1: "Fully teacher-directed",
    },
    "reflection": {
        "name": "Reflection",
        "look_in": "Feedback and reflection, weekly outline",
        4: "Structured reflection at several milestones on content, skills and process, including "
           "forward-looking reflection (what students would do differently or improve next)",
        3: "Planned at least twice",
        2: "Only once, at the end",
        1: "None",
    },
    "critique_revision": {
        "name": "Critique & Revision",
        "look_in": "Phase 3 (Develop and critique), Feedback and reflection",
        4: "Structured critique (peer, teacher or expert) with dedicated revision time",
        3: "Critique and revision planned once, with time for it",
        2: "Feedback mentioned, but no revision time",
        1: "None",
    },
    "public_product": {
        "name": "Public Product",
        "look_in": "Products, Going public",
        4: "Shown to a named audience beyond the classroom, in a clear format",
        3: "Presented publicly within the school",
        2: "Shared only with the teacher or class",
        1: "No product, or not made public",
    },
    "scaffolds_assessment": {
        "name": "Scaffolds & Formative Assessment",
        "look_in": "Learning supports, weekly outline",
        4: "Scaffolds for different learners, literacy supports and regular checks for understanding",
        3: "Some scaffolds and at least one formative check",
        2: "At least one concrete support or check is described, but it is generic or not matched to specific learners",
        1: "No concrete strategy. Naming students or saying they will 'get help' without describing HOW counts as none",
    },
}


def is_launch_ready(scores: dict) -> bool:
    """A plan is launch-ready if no criterion scores 1 and the total is at least 27/36."""
    return min(scores.values()) > 1 and sum(scores.values()) >= LAUNCH_READY_TOTAL
