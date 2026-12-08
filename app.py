import importlib
import os
from datetime import date, datetime, timezone

import pandas as pd
import streamlit as st

import data
import llm
import logic
import ui

# Streamlit Cloud can keep earlier modules in memory after a deploy. Reload them if they are out of date.
if not (hasattr(logic, "executive_appendix") and hasattr(llm, "setting")):
    for module in (logic, data, llm, ui):  # logic first: data imports from it
        importlib.reload(module)
from data import (ADOPTION_TARGET, OWNERS, PRIOR_ADOPTION, PRODUCT, SCENARIOS, VALUE_DEFAULTS,
                  release_evidence, seed)
from logic import (TOLERANCE, assess_release, cross_check, csv_safe, decision_stale, executive_appendix,
                   executive_summary, fingerprint, leadership_decisions, md_safe, next_actions, rag_status,
                   release_pack, reminder_section, revoke_signoff, revoke_stale_approvals, signoff_valid,
                   stakeholder_reminders, value_calc, value_pack, value_warnings, verdict)

st.set_page_config(page_title="AI Value Delivery Hub", layout="wide")
ss = st.session_state
today = date.today()


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def log(actor_type, actor, action, outcome, evidence=""):
    ss.audit.append({"No": len(ss.audit) + 1, "Time (UTC)": now(), "Type": actor_type, "Actor": actor,
                     "Action": action, "Outcome": outcome, "Evidence ref": evidence})


def load_demo(scenario, event=None):
    """Replace all demo state. Bumping 'ver' gives every input widget a fresh key."""
    keep = {"llm_calls": ss.get("llm_calls", 0), "ai_status": ss.get("ai_status"), "ver": ss.get("ver", 0) + 1}
    audit = [] if event == "reset" else ss.get("audit", [])
    ss.clear()
    ss.update(keep, audit=audit, scenario=scenario, base=seed(today, scenario),
              approvals=seed(today, scenario)["approvals"])
    if event:
        log("Human", "Demo user", "Demo data reset" if event == "reset" else "Demo scenario loaded",
            SCENARIOS[scenario])


if "base" not in ss:
    load_demo("blocked")
ver = ss.ver


KEY = llm.setting("OPENAI_API_KEY", os.environ, st.secrets)
MODEL = llm.setting("OPENAI_MODEL", os.environ, st.secrets) or llm.DEFAULT_MODEL

# ---------------- Sidebar ----------------
with st.sidebar:
    st.markdown("### Demo controls")
    scenario = st.selectbox("Scenario", list(SCENARIOS), index=list(SCENARIOS).index(ss.scenario),
                            format_func=SCENARIOS.get, key=f"scenario_{ver}")
    st.button("Load scenario", on_click=load_demo, args=(scenario, "load"), width="stretch")
    sure = st.checkbox("Confirm reset (clears audit trail)", key=f"confirm_{ver}")
    st.button("Reset demo data", on_click=load_demo, args=("blocked", "reset"), disabled=not sure,
              width="stretch")
    st.divider()
    ai_panel = st.empty()  # filled at the end, so it reflects a call made during this run
    st.caption(f"As of {today:%d %b %Y}. Synthetic data only. The audit trail lasts for this browser session. "
               "No authentication.")
    st.caption("A self-developed product operations accelerator for reducing Product Owner workload.")

ui.header("AI Value Delivery Hub",
          "AI-powered product operations | Synthetic banking data | Human-owned approvals")
overview_tab, uat_tab, value_tab, audit_tab = st.tabs(
    ["Executive Overview", "UAT & Release Agent", "AI Value Delivery Agent", "Audit Trail"])

# Tabs are filled out of order: the overview needs the results of the two workflows.

# ---------------- UAT and release: inputs ----------------
with uat_tab:
    st.subheader("Release plan")
    c1, c2, c3 = st.columns([2, 1, 1])
    product = c1.text_input("Product", PRODUCT, max_chars=80, key=f"product_{ver}")
    uat_deadline = c2.date_input("UAT deadline", ss.base["uat_deadline"], key=f"uat_deadline_{ver}")
    release_date = c3.date_input("Planned release date", ss.base["release_date"], key=f"release_date_{ver}")

    left, right = st.columns(2)
    with left:
        st.markdown("**UAT scenarios**")
        tests = st.data_editor(
            ss.base["tests"], hide_index=True, width="stretch", disabled=["Scenario"], key=f"tests_{ver}",
            column_config={"Status": st.column_config.SelectboxColumn(options=["Pass", "Fail", "Not run"],
                                                                      required=True)})
    with right:
        st.markdown("**Defects**")
        defects = st.data_editor(
            ss.base["defects"], hide_index=True, width="stretch", disabled=["ID"], key=f"defects_{ver}",
            column_config={
                "Severity": st.column_config.SelectboxColumn(options=["Critical", "High", "Medium", "Low"],
                                                             required=True),
                "Status": st.column_config.SelectboxColumn(options=["Open", "Closed"], required=True),
                "Owner": st.column_config.SelectboxColumn(options=OWNERS, required=True)})
    st.markdown("**Dependencies**")
    deps = st.data_editor(
        ss.base["deps"], hide_index=True, width="stretch", disabled=["ID", "Dependency", "Owner", "Due", "Security"],
        key=f"deps_{ver}",
        column_config={"Status": st.column_config.SelectboxColumn(options=["Open", "Resolved"], required=True),
                       "Due": st.column_config.DateColumn(format="DD MMM YYYY"),
                       "Security": st.column_config.CheckboxColumn(help="Open security blockers are always P1")})

evidence = release_evidence(product, tests, defects, deps, release_date)
revoked = revoke_stale_approvals(ss.approvals, evidence, today)
if revoked:
    log("System", "Hub rules", "Approvals revoked", "Evidence changed: " + ", ".join(revoked), evidence)
    ss.revoked_notice = revoked

release = assess_release(tests.Status.tolist(), defects, ss.approvals, deps, uat_deadline, release_date, today)
decision_ref = fingerprint(evidence, ss.approvals[["Owner", "Status", "Approver"]].values.tolist())
decision = ss.get("decision")
if decision and not decision.get("stale") and decision_stale(decision, decision_ref, release["ready"]):
    decision["stale"] = True
    log("System", "Hub rules", "Release decision revoked",
        f"{decision['decision']} by {decision['name']} no longer matches the evidence", decision_ref)

# The *_anon versions are what the AI model sees: no approver names.
if not decision:
    decision_state, decision_text, decision_anon = None, "Not recorded", "Not recorded"
elif decision.get("stale"):
    decision_state = "Revoked"
    decision_text = f"Revoked: {decision['decision']} by {md_safe(decision['name'])} (evidence changed)"
    decision_anon = f"Revoked: {decision['decision']} (evidence changed)"
else:
    decision_state = decision["decision"]
    decision_text = f"{decision['decision']} recorded by {md_safe(decision['name'])}"
    decision_anon = f"{decision['decision']} recorded by a named human"

assessment = f"{verdict(release)} ({release['gates_met']}/5 gates met)"
if ss.get("last_assessment") != assessment:
    log("Agent", "UAT & Release Agent", "Release assessment", assessment, evidence)
    ss.last_assessment = assessment

reminders = stakeholder_reminders(release, defects, ss.approvals, product, release_date, today)
uat_core = release_pack(product, release, uat_deadline, release_date, decision_text)
uat_core_anon = release_pack(product, release, uat_deadline, release_date, decision_anon)
uat_report = uat_core + reminder_section(reminders)


def run_agent(slot, agent, report, model_input, signed, reconciled, ref, **view):
    """Snapshot the rules-based report and optionally ask for AI commentary on the name-free version."""
    key = KEY if ss.llm_calls < llm.MAX_CALLS else None
    if key:
        ss.llm_calls += 1
    banned = llm.banned_words(release["ready"], reconciled, signed)
    note, source = llm.commentary(model_input, banned, key, MODEL)
    if KEY and not key:
        source = "Rules-based report (session AI call limit reached)"
    elif key:
        ss.ai_status = source
    ss[slot] = {"report": report, "note": note, "source": source, **view}
    log("Agent", agent, "Status pack generated", source, ref)


def show_pack(slot, current, filename):
    """Optional view keys: summary (shown first), detail (collapsed), drafts (copyable reminder boxes)."""
    pack = ss.get(slot)
    if not pack:
        return
    if pack["report"] != current:
        st.warning("Inputs changed since this report was generated. Run the agent again.")
    if pack["note"]:
        st.badge("Rules-based report + AI-generated commentary", color="violet")
    else:
        st.badge("Rules-based report (no AI content)", color="gray")
    st.caption(f"Source: {pack['source']}")
    ai = ""
    if pack["note"]:
        ai = f"\n### AI-generated commentary (verify before use)\n{md_safe(pack['note'])}\n"
    summary = pack.get("summary", pack["report"])
    with st.container(border=True):
        st.markdown(summary + ai)
    if pack.get("detail"):
        with st.expander("Full detail (appendix)"):
            st.markdown(pack["detail"])
    if "drafts" in pack:
        st.markdown("**Stakeholder reminder drafts (not sent)**")
        st.caption("Hover over a draft to show its copy button.")
        for owner, text in pack["drafts"].items():
            st.markdown(f"*To: {owner}*")
            st.code(text, language=None, wrap_lines=True)
        if not pack["drafts"]:
            st.write("No reminders needed.")
    download = f"Source: {pack['source']}\n\n{summary}{ai}{pack.get('detail', '')}"
    if "drafts" in pack:
        download += reminder_section(pack["drafts"])
    st.download_button("Download pack", download, filename, key=f"download_{slot}")


# ---------------- UAT and release: assessment and decisions ----------------
with uat_tab:
    st.subheader("Release readiness")
    x, y, z = st.columns(3)
    x.metric("UAT pass rate", f"{release['pass_rate']:.0%}")
    y.metric("High / critical open", len(release["blockers"]))
    z.metric("Gates met", f"{release['gates_met']}/5")
    if release["ready"]:
        st.success("Ready for human go/no-go review (a recommendation, not a release approval)")
    else:
        st.error("NO-GO recommendation: release gates incomplete")
    st.dataframe(pd.DataFrame(release["gates"]).assign(
        Met=lambda d: d.Met.map({True: "✔ Met", False: "✖ Not met"})), hide_index=True, width="stretch")
    with st.expander("Why this recommendation?", expanded=not release["ready"]):
        st.markdown("Rules: every UAT scenario passes; no open High/Critical defect; every owner has approved; "
                    "every dependency is resolved; dates are on track.")
        for r in release["reasons"] or ["All rules satisfied."]:
            st.markdown(f"- {r}")

    st.subheader("Approvals")
    st.caption("Recorded by a named human. Changing tests, defects, dependencies, product or release date "
               "revokes earlier approvals.")
    if ss.get("revoked_notice"):
        st.warning("Approvals revoked because the evidence changed: " + ", ".join(ss.revoked_notice))
    view = ss.approvals.drop(columns="Evidence").assign(
        Overdue=[f"{release['overdue'][o]} day(s)" if o in release["overdue"] else "" for o in ss.approvals.Owner])
    st.dataframe(view, hide_index=True, width="stretch",
                 column_config={"Due": st.column_config.DateColumn(format="DD MMM YYYY")})
    with st.form("approval_form", clear_on_submit=True):
        f1, f2, f3, f4 = st.columns([1, 1, 1, 2])
        owner = f1.selectbox("Owner", OWNERS)
        choice = f2.selectbox("Decision", ["Approved", "Rejected", "Pending"])
        who = f3.text_input("Approver name", max_chars=60)
        why = f4.text_input("Comment (required for rejection)", max_chars=200)
        if st.form_submit_button("Record decision"):
            if not who.strip():
                st.error("Approver name is required.")
            elif choice == "Rejected" and not why.strip():
                st.error("A rejection needs a comment.")
            else:
                ss.approvals.loc[ss.approvals.Owner == owner,
                                 ["Status", "Approver", "Comment", "Timestamp", "Evidence"]] = [
                    choice, who.strip(), why.strip(), now(), evidence if choice == "Approved" else ""]
                log("Human", who.strip(), f"{owner} approval",
                    choice + (f": {why.strip()}" if why.strip() else ""), evidence)
                ss.pop("revoked_notice", None)
                st.rerun()

    st.subheader("Human release decision")
    if decision and decision.get("stale"):
        st.warning(decision_text)
    elif decision:
        (st.success if decision["decision"] == "Go" else st.error)(decision_text)
    if not release["ready"]:
        st.caption("Go is unavailable until all five gates are met.")
    with st.form("release_form", clear_on_submit=True):
        g1, g2, g3 = st.columns([1, 1, 2])
        call = g1.selectbox("Release decision", ["Go", "No-Go"] if release["ready"] else ["No-Go"])
        name = g2.text_input("Release owner name", max_chars=60)
        comment = g3.text_input("Rationale (required for No-Go)", max_chars=200)
        if st.form_submit_button("Record release decision"):
            if not name.strip():
                st.error("Release owner name is required.")
            elif call == "No-Go" and not comment.strip():
                st.error("A No-Go needs a rationale.")
            elif call == "Go" and not release["ready"]:
                st.error("Go is not allowed while gates are unmet.")
            else:
                ss.decision = {"decision": call, "name": name.strip(), "evidence": decision_ref}
                log("Human", name.strip(), "Release decision",
                    call + (f": {comment.strip()}" if comment.strip() else ""), decision_ref)
                st.rerun()

    st.subheader("Agent output")
    st.caption("Drafts stakeholder reminders and a release status pack. Nothing is sent.")
    if st.button("Run UAT & Release Agent", type="primary"):
        run_agent("uat_pack", "UAT & Release Agent", uat_report, uat_core_anon, False, True, evidence,
                  summary=uat_core, drafts=reminders)
    show_pack("uat_pack", uat_report, "release-pack.md")

# ---------------- Value delivery ----------------
with value_tab:
    st.subheader("Value assumptions")
    keys = {k: f"{k}_{ver}" for k in VALUE_DEFAULTS}
    for k, default in VALUE_DEFAULTS.items():
        ss.setdefault(keys[k], default)
    ss[keys["active"]] = min(ss[keys["active"]], ss[keys["users"]])
    c, d = st.columns(2)
    users = c.number_input("Eligible users", min_value=1, key=keys["users"])
    active = d.number_input("Active users", min_value=0, key=keys["active"])
    baseline = c.number_input("Baseline minutes per task", min_value=0.0, key=keys["baseline"])
    actual = d.number_input("Current minutes per task", min_value=0.0, key=keys["actual"])
    tasks = c.number_input("Tasks per active user per day", min_value=0, key=keys["tasks"])
    days = d.number_input("Working days per year", min_value=1, key=keys["days"])
    rate = c.number_input("Hourly cost AED", min_value=0.0, key=keys["rate"])
    cost = d.number_input("Annual solution cost AED", min_value=1.0, key=keys["cost"])
    finance = st.number_input("Finance estimate of annual gross capacity value AED", min_value=0.0,
                              key=keys["finance"])
    for w in value_warnings(users, active, baseline, actual, cost):
        st.warning(w)

inputs = [users, active, baseline, actual, tasks, days, rate, cost, finance]
v = value_calc(*inputs)
assumptions = fingerprint(*[float(x) for x in inputs])
signoff = ss.get("signoff")
if revoke_signoff(signoff, assumptions):
    log("System", "Hub rules", "Finance sign-off revoked",
        f"Assumptions changed since sign-off by {signoff['name']}", assumptions)
signed = signoff_valid(signoff, v["variance"], assumptions)
if signed:
    signoff_text, signoff_anon = f"Recorded by {md_safe(signoff['name'])}", "Recorded by a named human"
else:
    signoff_text = signoff_anon = "Revoked (assumptions changed)" if signoff else "Not recorded"

if ss.get("last_reconciled") != v["reconciled"]:
    log("Agent", "AI Value Delivery Agent",
        "Reconciliation cleared" if v["reconciled"] else "Variance alert",
        f"Variance AED {v['variance']:,.2f}", assumptions)
    ss.last_reconciled = v["reconciled"]

value_report = value_pack(product, v, cost, finance, ADOPTION_TARGET, signoff_text)
value_anon = value_pack(product, v, cost, finance, ADOPTION_TARGET, signoff_anon)
pct = "n/a" if v["variance_pct"] is None else f"{v['variance_pct']:+.1%}"

with value_tab:
    st.subheader("Adoption and business value")
    x, y, z = st.columns(3)
    x.metric("Adoption", f"{v['adoption']:.0%}")
    y.metric("Annual hours released", f"{v['hours']:,.0f}")
    z.metric("Estimated ROI", f"{v['roi']:.1f}%")
    x, y, z = st.columns(3)
    x.metric("Gross capacity value", f"AED {v['gross']:,.0f}")
    y.metric("Net estimated value", f"AED {v['net']:,.0f}")
    z.metric("Finance variance", f"AED {v['variance']:,.0f}", pct, delta_color="off")

    month = today.year * 12 + today.month - 1
    labels = [f"{m // 12}-{m % 12 + 1:02d}" for m in range(month - len(PRIOR_ADOPTION), month + 1)]
    trend = pd.DataFrame({"Adoption %": [a * 100 for a in PRIOR_ADOPTION] + [v["adoption"] * 100],
                          "Target %": [ADOPTION_TARGET * 100] * len(labels)}, index=labels)
    st.markdown("**Adoption trend** (earlier months are synthetic; the latest follows your inputs)")
    st.line_chart(trend, color=["#17427E", "#B26A00"], height=260)

    st.subheader("Finance reconciliation")
    if v["reconciled"]:
        st.success(f"Within illustrative {TOLERANCE:.0%} tolerance (variance {pct})")
    else:
        st.warning(f"Variance {pct} exceeds illustrative {TOLERANCE:.0%} tolerance: investigate assumptions")
    st.caption("Capacity value is not cash savings. Finance sign-off is a manual human input, not an agent "
               "decision. Any change to the assumptions above revokes it permanently.")
    if signed:
        note = f" Note: {md_safe(signoff['note'])}" if signoff["note"] else ""
        st.success(f"Signed off by {md_safe(signoff['name'])} at {signoff['time']} UTC against variance "
                   f"AED {signoff['variance']:,.2f}.{note}")
    elif signoff:
        st.warning(f"Previous sign-off by {md_safe(signoff['name'])} was revoked because assumptions changed "
                   f"(variance was AED {signoff['variance']:,.2f}). A new sign-off is needed.")
    with st.form("signoff_form", clear_on_submit=True):
        s1, s2 = st.columns([1, 2])
        sname = s1.text_input("Finance approver name", max_chars=60)
        snote = s2.text_input("Note (e.g. basis for accepting variance)", max_chars=200)
        if st.form_submit_button("Record Finance sign-off (simulated)"):
            if not sname.strip():
                st.error("Approver name is required.")
            else:
                ss.signoff = {"name": sname.strip(), "note": snote.strip(), "variance": v["variance"],
                              "assumptions": assumptions, "time": now()}
                log("Human", sname.strip(), "Finance sign-off",
                    f"Variance AED {v['variance']:,.2f}; within tolerance: {'yes' if v['reconciled'] else 'no'}",
                    assumptions)
                st.rerun()

    st.subheader("Agent output")
    if st.button("Run Value Delivery Agent", type="primary"):
        run_agent("value_pack", "AI Value Delivery Agent", value_report, value_anon, signed, v["reconciled"],
                  assumptions)
    show_pack("value_pack", value_report, "value-pack.md")

# ---------------- Executive overview ----------------
actions = next_actions(release, ss.approvals, v, signed, ADOPTION_TARGET, release_date, today)
warnings = cross_check(release, v, signoff)
status, risks = rag_status(release, v, signed, ADOPTION_TARGET, decision_state)
decisions = leadership_decisions(release, v, signed, release_date, decision_state)


def exec_parts(decision_label, signoff_label, release_text, value_text):
    summary = executive_summary(product, today, release, release_date, v, ADOPTION_TARGET, signoff_label,
                                decision_label, status, risks, decisions, actions)
    return summary, executive_appendix(actions, warnings, release_text, value_text)


exec_summary, exec_detail = exec_parts(decision_text, signoff_text, uat_core, value_report)
exec_report = exec_summary + exec_detail

with overview_tab:
    severity = release["blockers"].Severity
    waiting = len(release["pending"]) + len(release["rejected"])
    ui.kpi_cards([
        ("Release readiness", "Ready for review" if release["ready"] else "NO-GO",
         f"{release['gates_met']}/5 gates · release {release_date:%d %b}", "good" if release["ready"] else "bad"),
        ("UAT pass rate", f"{release['pass_rate']:.0%}",
         f"{release['passed']}/{release['total']} · deadline {uat_deadline:%d %b}",
         "good" if release["passed"] == release["total"] else "bad"),
        ("Critical / High defects", f"{(severity == 'Critical').sum()} / {(severity == 'High').sum()}",
         "Open defects that block release", "bad" if len(severity) else "good"),
        ("Pending approvals", str(waiting),
         f"{len(release['overdue'])} overdue · {len(release['rejected'])} rejected",
         "bad" if release["overdue"] or release["rejected"] else "warn" if waiting else "good"),
        ("Adoption", f"{v['adoption']:.0%}", f"Target {ADOPTION_TARGET:.0%}",
         "good" if v["adoption"] >= ADOPTION_TARGET else "warn"),
        ("Estimated ROI", f"{v['roi']:.1f}%", f"Net AED {v['net']:,.0f} (capacity, not cash)",
         "good" if v["roi"] > 0 else "bad"),
        ("Finance reconciliation", "Within tolerance" if v["reconciled"] else "Investigate",
         f"Variance {pct}", "good" if v["reconciled"] else "warn"),
        ("Finance sign-off", "Valid" if signed else "Revoked" if signoff else "Not recorded",
         "Human decision", "good" if signed else "bad" if signoff else "warn"),
    ])
    st.markdown(f"**Human release decision:** {decision_text}")
    for m in warnings:
        st.warning(m)

    st.subheader("Recommended actions")
    if actions:
        st.dataframe(pd.DataFrame(actions), hide_index=True, width="stretch",
                     column_config={"Due": st.column_config.DateColumn(format="DD MMM YYYY")})
    else:
        st.success("No outstanding actions from the rules.")

    st.subheader("Agent activity")
    st.caption("Both agents are bounded, rules-based workflows. They recommend and draft; people decide.")
    recent = [e for e in ss.audit if e["Type"] != "Human"][::-1][:6]
    st.dataframe(pd.DataFrame(recent)[["Time (UTC)", "Actor", "Action", "Outcome"]],
                 hide_index=True, width="stretch")

    st.subheader("Executive status report")
    if st.button("Generate executive status report", type="primary"):
        run_agent("exec_pack", "Executive reporting", exec_report,
                  "".join(exec_parts(decision_anon, signoff_anon, uat_core_anon, value_anon)),
                  signed, v["reconciled"], fingerprint(evidence, assumptions),
                  summary=exec_summary, detail=exec_detail)
    show_pack("exec_pack", exec_report, "executive-status-report.md")

# ---------------- Audit ----------------
with audit_tab:
    st.subheader("Audit trail")
    st.caption("Agent recommendations, rule-driven revocations and human decisions. Held in this browser "
               "session only; not tamper-proof and not a system of record.")
    df = pd.DataFrame(ss.audit)
    st.dataframe(df, hide_index=True, width="stretch")
    st.download_button("Download audit log (CSV)", df.map(csv_safe).to_csv(index=False), "audit-log.csv")

# ---------------- AI status (last, so it includes any call made in this run) ----------------
with ai_panel.container():
    if not KEY:
        st.markdown("**AI commentary: no key configured.** Reports are rules-based.")
    else:
        st.markdown(f"**AI commentary: key configured** ({ss.llm_calls}/{llm.MAX_CALLS} calls used). Only the "
                    "synthetic report text, without approver names, is sent to the model.")
        if not ss.get("ai_status"):
            st.caption("Not yet tested in this session.")
        elif ss.ai_status == llm.SUCCESS:
            st.caption("Last AI call: succeeded.")
        else:
            st.caption(f"Last AI call: {ss.ai_status}")
