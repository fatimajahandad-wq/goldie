import streamlit as st
import pandas as pd


st.set_page_config(page_title="Goldie · PBL Coach", page_icon="🌟", layout="wide")

import os

APP_PASSWORD = os.getenv("APP_PASSWORD")
if APP_PASSWORD and not st.session_state.get("authed"):
    st.title("🌟 Goldie")
    entered = st.text_input("Password", type="password")
    if entered == APP_PASSWORD:
        st.session_state.authed = True
        st.rerun()
    st.stop()

from config.rubric import CRITERIA
from goldie.coach import track_record
from goldie import store
from goldie.coaching_graph import TEACHERS, build_graph, pending_approval, resume_cycle, start_cycle, plan_path


@st.cache_resource
def get_graph():
    return build_graph()


graph = get_graph()


def label(tid):
    t = TEACHERS[tid]
    return f"{tid} · {t['name']} ({t['campus']}, {t['subject']} G{t['grade']})"


state = store.load_state()
pending = {}
for tid in TEACHERS:
    p = pending_approval(graph, tid)
    if p:
        pending[tid] = p


# ---------------- Sidebar ----------------
with st.sidebar:
    st.markdown("## 🌟 Goldie")
    st.caption("Autonomous PBL implementation coach")
    page = st.radio("Go to", ["Approval Queue", "Teacher Profile", "Cohort Board", "Simulation"])


# ---------------- Approval Queue ----------------
if page == "Approval Queue":
    st.title("Approval Queue")
    st.caption("Nothing reaches a teacher until you approve it.")
        # --- Part 0: fetch new submissions from Google Classroom ---
        # --- Part 0: fetch new submissions from Google Classroom (only where live mode is set up) ---
    from goldie.classroom import CONFIG_FILE
    if CONFIG_FILE.exists():
        if st.button("📥 Check Google Classroom"):
            from goldie.classroom import sync
            try:
                with st.spinner("Checking Google Classroom for new submissions..."):
                    st.session_state.sync_report = sync()
            except Exception as e:
                st.session_state.sync_report = [f"Could not reach Google Classroom: {e}"]
            st.rerun()
        for line in st.session_state.get("sync_report", []):
            st.write("•", line)
    else:
        st.info("🔒 Live Google Classroom mode runs on the coordinator's own computer, so real teachers' "
                "data never leaves the school. This online demo uses 58 simulated teachers.")

    # --- Part 1: ask Goldie to review new submissions ---
    waiting = [tid for tid in TEACHERS
               if tid not in pending
               and store.teacher_record(state, tid).get("awaiting_review", True)
               and store.teacher_record(state, tid).get("status") != "launch_ready"]
    chosen = st.multiselect("Submissions waiting for review", waiting, format_func=label)
    if st.button("Run Goldie", type="primary", disabled=not chosen):
        for tid in chosen:
            with st.spinner(f"Goldie is reviewing {TEACHERS[tid]['name']}'s plan..."):
                start_cycle(graph, tid)
        st.rerun()

        # --- Part 2: one card per decision waiting for approval ---
    for tid, p in pending.items():
        d = p["decision"]
        version = store.teacher_record(state, tid)["version"]
        with st.container(border=True):
            st.subheader(label(tid))
            left, right = st.columns([1, 1], gap="large")

            # LEFT: the plan exactly as the teacher wrote it
            with left:
                st.markdown(f"**📄 Plan Goldie reviewed (v{version})**")
                with st.container(height=650):
                    path = plan_path(tid, version)
                    if path.exists():
                        st.markdown(path.read_text(encoding="utf-8"))
                    else:
                        st.caption("Plan file not found.")

            # RIGHT: Goldie's diagnosis, decision and draft message
            with right:
                st.metric("Diagnosis", f"{p['total']}/36")
                if p["escalated"]:
                    st.warning("⚠ Escalated: the Reviewer and Critic could not agree after 3 rounds.")
                st.markdown(f"**Memory:** {p['outcome_note']}")
                st.markdown(f"**Track record (facts):** `{p['track_record']}`")
                targets = ", ".join(CRITERIA[c]["name"] for c in d["target_criteria"]) or "-"
                st.markdown(f"**Goldie's decision:** `{d['intervention']}` on **{targets}**")
                st.markdown(f"**Why:** {p['rationale']}")

                msg = st.text_area("Message to the teacher (you can edit it)", p["preview"],
                                   height=300, key=f"msg_{tid}")
                col1, col2 = st.columns(2)
                if col1.button("✅ Approve & send", key=f"ok_{tid}", type="primary"):
                    action = "edit" if msg != p["preview"] else "approve"
                    resume_cycle(graph, tid, action, msg)
                    st.rerun()
                if col2.button("✖ Reject", key=f"no_{tid}"):
                    resume_cycle(graph, tid, "reject")
                    st.rerun()
    


# ---------------- Cohort Board (next step) ----------------
elif page == "Cohort Board":
    st.title("Cohort Board")

    rows = []
    for tid, t in TEACHERS.items():
        rec = state.get(tid, {})
        diags = list(rec.get("diagnoses", {}).values())
        total = sum(j["score"] for j in diags[-1]["review"]["judgments"]) if diags else None
        last = rec["history"][-1] if rec.get("history") else {}
        if tid in pending:
            status = "⏸ awaiting approval"
        elif rec.get("status") == "launch_ready":
            status = "✅ launch-ready"
        elif diags:
            status = "🔄 coaching"
        else:
            status = "· not reviewed yet"
        rows.append({"ID": tid, "Teacher": t["name"], "Campus": t["campus"], "Subject": t["subject"],
                     "Grade": t["grade"], "Status": status, "Score /36": total,
                     "Cycles": rec.get("cycle", 0),
                     "Last intervention": last.get("intervention", "-"),
                     "Outcome": last.get("outcome", "-")})
    df = pd.DataFrame(rows)

    # --- Campus summary ---
    st.subheader("Campuses")
    campuses = df.groupby("Campus").agg(
        Teachers=("ID", "count"),
        Reviewed=("Score /36", lambda s: s.notna().sum()),
        Avg_score=("Score /36", "mean"),
        Launch_ready=("Status", lambda s: (s == "✅ launch-ready").sum()),
    ).reset_index()
    st.dataframe(campuses, hide_index=True, use_container_width=True,
                 column_config={"Avg_score": st.column_config.NumberColumn("Avg score /36", format="%.1f"),
                                "Launch_ready": "Launch-ready"})

    # --- All teachers, with a campus filter ---
    st.subheader("Teachers")
    picked = st.multiselect("Filter by campus", sorted(df["Campus"].unique()))
    st.dataframe(df[df["Campus"].isin(picked)] if picked else df, hide_index=True, use_container_width=True)

# ---------------- Simulation ----------------
elif page == "Simulation":
    st.title("Simulation")
    st.caption("The teacher simulator is NOT part of Goldie. It plays the 58 teachers using hidden traits. "
               "Goldie never sees these; it has to learn them from outcomes.")

    if st.button("⏭ Advance one week", type="primary"):
        from simulation.teacher_simulator import advance_week
        with st.spinner("Teachers are revising their plans..."):
            st.session_state.week_report = advance_week()
        st.rerun()

    for line in st.session_state.get("week_report", []):
        st.write("•", line)

elif page == "Teacher Profile":
    st.title("Teacher Profile")
    reviewed = [tid for tid in TEACHERS if state.get(tid, {}).get("diagnoses")]
    if not reviewed:
        st.info("No teacher has been reviewed yet. Run Goldie from the Approval Queue first.")
        st.stop()
    tid = st.selectbox("Teacher", reviewed, format_func=label)
    rec = state[tid]

    # --- Headline numbers ---
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Status", rec.get("status", "coaching").replace("_", " "))
    c2.metric("Plan version", f"v{rec['version']}")
    c3.metric("Coaching cycles", rec["cycle"])
    c4.metric("PBL confidence", TEACHERS[tid]["pbl_confidence"])
    st.markdown(f"**Track record (facts):** `{track_record(rec['history'])}`")

    # --- Latest diagnosis as a bar chart ---
    diag = list(rec["diagnoses"].values())[-1]
    scores = {CRITERIA[j["criterion"]]["name"]: j["score"] for j in diag["review"]["judgments"]}
    st.subheader(f"Latest diagnosis: {sum(scores.values())}/36")
    st.bar_chart(pd.Series(scores, name="Score (1-4)"), horizontal=True)

    # --- Goldie's Thinking: the Reviewer ⇄ Critic debate ---
    with st.expander("🧠 Goldie's Thinking: the Reviewer ⇄ Critic debate", expanded=True):
        for e in diag["review_log"]:
            if e["step"] == "reviewer":
                st.markdown(f"**Round {e['round']} · Reviewer** scored the plan **{e['total']}/36**")
            elif e["step"] == "verify":
                n = e["unverified_quotes"]
                st.markdown(f"Round {e['round']} · Evidence check: "
                            + ("all quotes found in the plan ✓" if n == 0 else f"**{n} quote(s) NOT in the plan** ✗"))
            elif e["step"] == "critic":
                if e["approved"]:
                    st.markdown(f"**Round {e['round']} · Critic** approved ✓")
                else:
                    st.markdown(f"**Round {e['round']} · Critic** raised {len(e['challenges'])} challenge(s):")
                    for c in e["challenges"]:
                        st.markdown(f"- *{CRITERIA[c['criterion']]['name']}*: "
                                    f"{c['issue'].replace('_', ' ')}. {c['explanation']}")
            elif e["step"] == "escalate":
                st.warning("No agreement after 3 rounds → escalated to the coordinator")

    # --- Evidence behind every score ---
    with st.expander("Evidence behind each score"):
        for j in diag["review"]["judgments"]:
            st.markdown(f"**{CRITERIA[j['criterion']]['name']}: {j['score']}**. {j['reasoning']}")
            for q in j["evidence"]:
                st.caption(f"“{q}”")

    # --- Coaching journey ---
    if rec["history"]:
        st.subheader("Coaching journey")
        rows = []
        for h in rec["history"]:
            rows.append({
                "Cycle": h["cycle"],
                "Intervention": h["intervention"],
                "Targets": ", ".join(CRITERIA[c]["name"] for c in h["targets"]),
                "Before": ", ".join(str(v) for v in h["scores_before"].values()),
                "After": ", ".join(str(v) for v in h.get("scores_after", {}).values()) or "-",
                "Outcome": h["outcome"],
            })
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)