# Goldie 🌟
### An autonomous AI coach for Project-Based Learning implementation

![tests](https://github.com/fatimajahandad-wq/goldie/actions/workflows/tests.yml/badge.svg)

**Live demo:** [goldie-pbl-coach.streamlit.app](https://goldie-pbl-coach.streamlit.app/) (password provided with the submission) · **Demo video:** [Watch the demo](https://drive.google.com/file/d/1WPJD6RaEwaiXjSbTdksw5M-mJpgQYCA6/view?usp=sharing)

> Agentic AI Bootcamp capstone (Atomcamp) by **Fatima Jahandad**

Goldie is a LangGraph supervisor-plus-specialist system that ingests teachers' PBL plans from **Google Classroom**, masks teacher and student names, and runs a **Reviewer ⇄ Critic** loop to produce evidence-cited diagnoses against a PBL rubric. A **Coach** agent then chooses a personalised intervention for each teacher, and Goldie posts the feedback privately in Google Classroom **only after the coordinator approves it**. It tracks outcomes, so it learns which interventions actually work for each teacher.

---

## 1. The problem
Most teacher training fails at **transfer**: teachers leave a workshop motivated, but without timely, personal follow-up, implementation drifts. In a real rollout of PBL to **58 teachers across 9 campuses**, one coordinator has to review every plan and revision, notice who is stuck and why, and choose the right support for each teacher. Done by hand, feedback arrives late, everyone gets the same generic comments, and struggling teachers are noticed only after their projects have stalled.

## 2. What Goldie does
Goldie pursues one goal for every teacher: **a launch-ready, high-quality project plan by the launch date, with minimal coordinator effort.** For each new submission, it runs a coaching cycle:

**Observe → Diagnose → Plan → ⏸ Coordinator approval → Act → Follow up → Learn**

| Step | What happens |
|---|---|
| **Observe** | A teacher turns in a Google Doc in Classroom; Goldie downloads it as a new plan version |
| **Diagnose** | The Reviewer scores 9 rubric criteria with exact quotes as evidence; code verifies every quote; the Critic challenges unsupported scores; up to 3 rounds, otherwise escalate |
| **Plan** | The Coach targets the 1–2 weakest criteria and chooses an intervention: targeted feedback, worked example, resource, or peer support (or a green light if the plan is launch-ready) |
| **Approve** | The graph **pauses**. The coordinator sees the plan side by side with Goldie's decision, its reasoning and a factual track record, then approves, edits or rejects |
| **Act** | The approved message is posted privately to that teacher in Google Classroom, and their submission is returned so they can revise |
| **Learn** | When the revision arrives, Goldie checks whether the targeted criteria improved and updates that teacher's track record |

## 3. Architecture

```mermaid
flowchart TD
    GC[(Google Classroom<br/>+ Drive)] -- sync: new Google Doc --> IN
    subgraph CYCLE["Coaching cycle (LangGraph, SQLite checkpointer)"]
        IN[Intake & Privacy<br/>load plan, mask names] --> DG
        subgraph DIAG["Diagnosis loop (LangGraph)"]
            DG[Reviewer<br/>9 scores + exact quotes] --> VF[Verify<br/>code: are quotes real?]
            VF --> CR[Critic<br/>audits every criterion]
            CR -- challenged, rounds left --> DG
        end
        CR -- approved --> TO
        CR -- 3 rounds, no agreement --> ESC[Escalate flag] --> TO
        TO[Outcome Tracker<br/>did the last intervention work?] --> CO[Coach<br/>choose intervention + draft message]
        CO --> AP{{⏸ Coordinator approval<br/>approve / edit / reject}}
        AP --> ACT[Act<br/>restore names, deliver, remember]
    end
    ACT -- private post + return work --> GC
    ACT --> MEM[(Memory<br/>history, track record, outbox)]
    MEM --> TO
    MEM --> CO
    UI[Streamlit dashboard] <--> AP
```

- **Two nested LangGraph graphs:** the diagnosis loop (`goldie/review_loop.py`) sits inside the coaching cycle (`goldie/coaching_graph.py`).
- **Human-in-the-loop** is a real LangGraph `interrupt()`. The paused state is saved in SQLite, so approvals survive restarts.
- **The LLM judges and writes; code decides.** Approval of a diagnosis, blocking failed interventions, the launch-ready rule and the factual track record are all deterministic Python.

## 4. Agents and prompt design

| Agent | Input | Output (Pydantic) | Key prompt rules | Code guards |
|---|---|---|---|---|
| **Reviewer** (`reviewer.py`) | Masked plan, subject, grade | 9 × {score 1–4, exact quotes, reasoning}, strengths, top gaps | Strict calibration ("a 4 is rare; when unsure choose the lower level"); evidence must be copy-pasted, never summarised; missing section = 1 | Pydantic rejects scores outside 1–4 or unknown criteria; every quote checked against the plan text |
| **Critic** (`critic.py`) | Plan + Reviewer's scores | One audit per criterion: supported / too high / too low + explanation | "Your role is to catch over- and under-scoring; approving without checking is a failure"; must audit all 9 criteria | **Approval decided in code**: only if all 9 audits are "supported" and no quote is fake; contradictory challenges ignored; can use a stronger model |
| **Coach** (`coach.py`) | Diagnosis, teacher profile, coaching history | Targets, intervention, rationale, message, follow-up days | Small steps (1–2 weakest criteria); the message must **contain** the help (the example, the steps, the questions); never claim an intervention worked unless the history says so | Block the method that just failed; explore untried methods before repeating failures; keep the same targets after a failure; factual track record shown next to the LLM's reasoning |

**Why these design choices** (each came from testing):
- The first Reviewer gave a strong plan 36/36 and paraphrased its "quotes" → calibration rules plus code verification of quotes.
- The first Critic approved everything (agreement bias) → per-criterion audits, with approval decided in code.
- The first Coach promised "a worked example" without including one, changed targets and methods at once, and repeated failed methods → the code rules above.

## 5. Tools and integrations
| Tool | Used for |
|---|---|
| **Google Classroom API** | Create the assignment, read turned-in submissions, post private announcements to one teacher, return work for revision |
| **Google Drive API** (read-only) | Export submitted Google Docs (and PDFs) as text |
| **OpenAI** (gpt-4.1-mini; Critic optionally gpt-4.1) | Reviewer, Critic, Coach |
| **LangGraph / LangChain** | Graphs, structured output, interrupts, SQLite checkpointing |
| **LangSmith** | Tracing every reasoning step |
| **Streamlit** | Coordinator dashboard |
| **Docker / GitHub Actions** | Container packaging; automated tests on every push |

## 6. Privacy and safety
- **Names never reach the LLM.** Teacher names (including "Ms. Surname"), student names from the roster, phone numbers and emails are replaced with placeholders before any AI call, and restored only in the approved message on our side. Measured leakage on the synthetic plans: **0%**.
- **Nothing reaches a teacher without approval.** Every message and every green light needs the coordinator.
- **Private delivery:** each Classroom post is visible only to its teacher (`INDIVIDUAL_STUDENTS`).
- **Real data stays local:** `data/live/` (real teachers) is git-ignored and Docker-ignored; the public demo runs only on synthetic data.
- **Licensing:** the rubric and template are written in our own words, informed by PBLWorks' Gold Standard PBL design elements. Goldie is independent and not affiliated with or endorsed by PBLWorks; no PBLWorks materials are in its prompts or data.

## 7. Evaluation
The coordinator independently scored **8 plans (62 judgments)** before seeing Goldie's scores. `python Scripts/evaluate.py` reproduces the results ([eval/results.md](eval/results.md)).

| Agreement with the coordinator | Exact | Within ±1 |
|---|---|---|
| Reviewer alone | 21% | 77% |
| **Reviewer + Critic** | **26%** | **90%** |
| *Context:* coordinator vs the generator's answer key | 47% | 92% |

- **Within one level, Goldie agrees with the coordinator (90%) about as often as the coordinator agrees with an independent reference (92%).**
- **The Critic matters:** it cuts large disagreements from 23% to 10%.
- **Direction of disagreement:** Goldie is more generous by **+0.55 levels** on average, concentrated in Driving Question, Sustained Inquiry, Reflection, Authenticity and Scaffolds, where the coordinator's expert expectations go beyond the written rubric.
- **Evidence:** 0 invented quotes in the final evaluation runs (verification catches any).
- **Speed:** about **40 s per plan** vs about 15 minutes of manual review.
- We did not tune Goldie on these 8 plans: they are the test set. Calibration is future work, to be evaluated on new plans.

**Coaching behaviour (simulation):** in the demo, teacher T18 secretly responds only to peer support. Goldie tried a worked example (no change), then targeted feedback (no change), then peer support (**Voice & Choice 1→3, Critique & Revision 1→3**), and then reused peer support for the next gaps. It discovered the teacher's preference in three cycles.

## 8. Screenshots
| | |
|---|---|
| ![Approval card](docs/images/approval_card.png) | ![Coaching journey](docs/images/coaching_journey.png) |
| Approval card: the plan and Goldie's decision side by side | Coaching journey: Goldie learns what works for T18 |
| ![Classroom post](docs/images/classroom_post.png) | ![LangSmith trace](docs/images/langsmith_trace.png) |
| Private feedback delivered in Google Classroom | LangSmith trace of the Reviewer ⇄ Critic loop |
| ![Docker](docs/images/docker_build.png) | ![Docker Desktop](docs/images/docker_desktop.png) |
| `docker compose up --build` | Container running |

## 9. Run it

### Local
```bash
python -m venv .venv
.venv\Scripts\activate            # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
```
Create a `.env` file:
```
OPENAI_API_KEY=sk-...
LANGSMITH_API_KEY=...
LANGSMITH_TRACING=true
LANGSMITH_PROJECT=goldie
GOLDIE_MODEL=gpt-4.1-mini
GOLDIE_CRITIC_MODEL=gpt-4.1
```
```bash
streamlit run app.py              # open http://localhost:8501
pytest                            # 42 tests, no API keys needed
```

### Docker
```bash
docker compose up --build         # uses your .env; open http://localhost:8501
docker compose down
```

### Live Google Classroom mode (optional)
1. Google Cloud project with the **Classroom** and **Drive** APIs enabled; OAuth client (Desktop app) saved as `credentials.json`
2. `python Scripts/connect_classroom.py`: log in once (creates `token.json`)
3. Create a class whose name starts with **"PBL Coordination"** and enrol the teachers (as students)
4. `python Scripts/classroom_setup.py`: creates the assignment and registers the teachers in `data/live/teachers.json` (edit their subject, grade and campus)
5. Teachers attach a Google Doc and click **Turn in** → **📥 Check Google Classroom** in the app → **Run Goldie** → approve

### Synthetic data and evaluation
```bash
python Scripts/generate_world.py      # 58 teachers, 9 campuses, hidden traits (seeded)
python Scripts/generate_plans.py      # LLM-written plans at each teacher's hidden quality level
python Scripts/check_privacy.py       # masking leakage check
python Scripts/evaluate.py            # agreement with coordinator scores in eval/
```

## 10. Project structure
```
goldie/          privacy, reviewer, critic, review_loop, coach, coaching_graph, store, classroom
simulation/      teacher simulator (NOT part of Goldie: plays teachers using hidden traits)
config/          rubric (9 criteria, launch-ready rule)
Scripts/         setup, sync, generation, evaluation and CLI tools
tests/           42 tests: privacy, reviewer, critic loop, coach rules, simulator, graph, Classroom (fake Google)
data/synthetic/  58 fictional teachers, 9 campuses named after trees of Pakistan, plans, answer key
eval/            coordinator scores and results
app.py           Streamlit dashboard
```

## 11. Limitations
- Goldie scores about half a level more generously than the coordinator on five criteria; green lights therefore always need approval.
- The Reviewer ⇄ Critic loop escalates often (50–75% of plans in evaluation), because any remaining disagreement escalates.
- LLM scores vary between runs; unchanged resubmissions reuse the previous diagnosis for consistency.
- Masking covers names on the roster; unlisted names would not be caught.
- The Coach's free-text reasoning can misstate history; the factual track record and human approval mitigate this.
- Peer support needs reviewed colleagues to pair with; otherwise it falls back to "your campus PBL lead".
- The teacher simulator is rule-based (one preferred intervention per teacher).
- Live Classroom mode runs on the coordinator's machine; Google Docs and PDFs only.
- Evaluation: 8 synthetic plans and one expert rater.

## 12. Future work
- Calibrate scoring with the coordinator's examples on the five generous criteria, evaluated on new plans
- Escalate only disagreements that change the launch-ready decision
- Campus- and school-level analytics; milestone tracking during project delivery
- A teacher Q&A assistant; Urdu support; WhatsApp delivery
- A second coordinator for inter-rater evaluation; a pilot with the real 58-teacher rollout

---
*Data in this repository is synthetic. Campus names are trees of Pakistan: Deodar, Chinar, Kachnar, Shisham, Peepal, Kikar, Neem, Jaman and Amaltas.*
