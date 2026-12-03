# Goldie 🌟
**An autonomous AI coach for Project-Based Learning implementation.**

Goldie monitors Google Classroom for teachers' PBL plans, diagnoses them against a PBL rubric through a reviewer–critic loop, chooses a personalised intervention for each teacher, and posts feedback only after coordinator approval — learning over time which interventions work.

> 🚧 Work in progress — Agentic AI Bootcamp capstone (Atomcamp) by Fatima Jahandad.

## Progress
- [x] Google Classroom connection (OAuth, read class + roster)
- [ ] Synthetic data generator
- [ ] Agent core (LangGraph): Intake & Privacy → Reviewer ⇄ Critic → Coach → Approval → Outcome Tracker
- [ ] Streamlit UI
- [ ] Evaluation script
- [ ] Docker + deployment

## Setup (so far)
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
python Scripts/connect_classroom.py
```
Requires a Google Cloud OAuth client (`credentials.json`, Desktop app) with the Classroom and Drive APIs enabled. Secrets are never committed — see `.gitignore`.
