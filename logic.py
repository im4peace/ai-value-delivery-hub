"""Deterministic calculations, gates and report text. No I/O, no LLM: easy to test and explain."""
import hashlib
import json
import re
from datetime import timedelta

TOLERANCE = 0.05  # illustrative reconciliation tolerance
REAPPROVAL_DAYS = 2  # time allowed to re-approve after a revocation
BLOCKING = ("Critical", "High")
PRIORITY_ORDER = {"P1": 1, "P2": 2, "P3": 3}


# ---------------- UAT and release ----------------
def uat_gate(test_status, defects, approvals):
    """test_status: list[str]; defects/approvals: DataFrames. Returns facts + reasons."""
    total = len(test_status)
    passed = sum(s == "Pass" for s in test_status)
    failed = sum(s == "Fail" for s in test_status)
    not_run = sum(s == "Not run" for s in test_status)
    blockers = defects[(defects.Status != "Closed") & defects.Severity.isin(BLOCKING)]
    pending = approvals.loc[approvals.Status == "Pending", "Owner"].tolist()
    rejected = approvals.loc[approvals.Status == "Rejected", "Owner"].tolist()
    reasons = []
    if failed:
        reasons.append(f"{failed} UAT scenario(s) failed")
    if not_run:
        reasons.append(f"{not_run} UAT scenario(s) not run")
    if len(blockers):
        reasons.append("Open High/Critical defects: " + ", ".join(blockers.ID))
    if rejected:
        reasons.append("Approval rejected by: " + ", ".join(rejected))
    if pending:
        reasons.append("Approval pending from: " + ", ".join(pending))
    return {
        "total": total, "passed": passed, "pass_rate": passed / total if total else 0.0,
        "blockers": blockers, "pending": pending, "rejected": rejected,
        "reasons": reasons, "ready": total > 0 and not reasons,
    }


def days_overdue(due, today):
    return max((today - due).days, 0)


def assess_release(test_status, defects, approvals, deps, uat_deadline, release_date, today):
    """uat_gate plus dependency and schedule gates. 'ready' is True only if all five gates are met."""
    g = uat_gate(test_status, defects, approvals)
    open_deps = deps[deps.Status != "Resolved"]
    overdue = {r.Owner: days_overdue(r.Due, today)
               for r in approvals.itertuples() if r.Status != "Approved" and r.Due < today}
    complete = g["total"] > 0 and g["passed"] == g["total"]

    schedule = []
    if not complete and today > uat_deadline:
        schedule.append(f"UAT deadline missed by {days_overdue(uat_deadline, today)} day(s)")
    if release_date < today:
        schedule.append("Planned release date is in the past")
    if uat_deadline > release_date:
        schedule.append("UAT deadline falls after the planned release date")

    open_dep_text = "Open dependencies: " + ", ".join(open_deps.ID)
    approval_text = f"{len(approvals) - len(g['pending']) - len(g['rejected'])}/{len(approvals)} approved"
    if overdue:
        approval_text += "; overdue: " + ", ".join(overdue)
    gates = [
        {"Gate": "UAT tests", "Met": complete, "Detail": f"{g['passed']}/{g['total']} passed"},
        {"Gate": "Defects", "Met": not len(g["blockers"]),
         "Detail": f"{len(g['blockers'])} open High/Critical"},
        {"Gate": "Approvals", "Met": not g["pending"] and not g["rejected"], "Detail": approval_text},
        {"Gate": "Dependencies", "Met": not len(open_deps),
         "Detail": open_dep_text if len(open_deps) else "All resolved"},
        {"Gate": "Schedule", "Met": not schedule, "Detail": "; ".join(schedule) or "Dates on track"},
    ]
    reasons = g["reasons"] + ([open_dep_text] if len(open_deps) else []) + schedule
    g.update(gates=gates, gates_met=sum(x["Met"] for x in gates), reasons=reasons,
             ready=g["total"] > 0 and not reasons, open_deps=open_deps, overdue=overdue)
    return g


def owner_reminders(gate, defects):
    """Deterministic per-owner reminder lines (drafts only, never sent)."""
    lines = []
    for o in gate["rejected"] + gate["pending"]:
        lines.append(f"To {o}: please review the release evidence and confirm your approval or record blockers.")
    for _, d in gate["blockers"].iterrows():
        lines.append(f"To {d.Owner}: defect {d.ID} ({d.Severity}) is open and blocks release.")
    return lines


def stakeholder_reminders(release, defects, approvals, product, release_date, today):
    """One draft message per stakeholder with outstanding items. Drafts only, never sent."""
    items = {}
    for owner in release["rejected"] + release["pending"]:
        due = approvals.loc[approvals.Owner == owner, "Due"].iloc[0]
        late = f", {days_overdue(due, today)} day(s) overdue" if due < today else ""
        verb = "revisit your rejection" if owner in release["rejected"] else "record your approval"
        items.setdefault(owner, []).append(f"Review the release evidence and {verb} (due {due:%d %b %Y}{late}).")
    for d in release["blockers"].itertuples():
        items.setdefault(d.Owner, []).append(f"Resolve defect {d.ID} ({d.Severity}); it blocks release.")
    for d in release["open_deps"].itertuples():
        late = f", {days_overdue(d.Due, today)} day(s) overdue" if d.Due < today else ""
        items.setdefault(d.Owner, []).append(f"Close dependency {d.ID}: {d.Dependency} (due {d.Due:%d %b %Y}{late}).")
    return {
        owner: (f"Subject: Action needed for {product} release on {release_date:%d %b %Y}\n\n"
                f"Hello {owner} team,\n\n" + "\n".join(f"- {x}" for x in xs) +
                "\n\nPlease reply with status or blockers. Thank you.")
        for owner, xs in items.items()
    }


# ---------------- Evidence binding ----------------
def fingerprint(*parts):
    """Short, stable reference for the evidence or assumptions behind a decision."""
    return hashlib.sha256(json.dumps(parts, default=str).encode()).hexdigest()[:10]


def revoke_stale_approvals(approvals, evidence, today=None):
    """Return approvals to Pending if the evidence changed since they were given. Mutates; returns owners."""
    stale = (approvals.Status == "Approved") & (approvals.Evidence != evidence)
    owners = approvals.loc[stale, "Owner"].tolist()
    for i in approvals.index[stale]:
        approvals.loc[i, "Comment"] = f"Revoked: evidence changed (was approved by {approvals.loc[i, 'Approver']})"
        approvals.loc[i, ["Status", "Approver", "Timestamp", "Evidence"]] = ["Pending", "", "", ""]
        if today:  # a re-approval is a new request, so it is not instantly overdue
            approvals.loc[i, "Due"] = max(approvals.loc[i, "Due"], today + timedelta(days=REAPPROVAL_DAYS))
    return owners


def decision_stale(decision, evidence, ready):
    """A release decision is stale if its evidence changed, or a Go no longer has all gates met."""
    return decision["evidence"] != evidence or (decision["decision"] == "Go" and not ready)


# ---------------- Business value ----------------
def value_warnings(users, active, baseline, actual, cost):
    w = []
    if actual > baseline:
        w.append("Current minutes per task exceed baseline: savings are negative. Check inputs.")
    if baseline and actual == 0:
        w.append("Current minutes per task is 0: implausible, check inputs.")
    if active > users:
        w.append("Active users exceed eligible users.")
    if cost <= 0:
        w.append("Solution cost must be positive.")
    return w


def value_calc(users, active, baseline, actual, tasks, days, rate, cost, finance):
    hours = (baseline - actual) * active * tasks * days / 60
    gross = hours * rate
    net = gross - cost
    variance = gross - finance
    return {
        "adoption": active / users if users else 0.0, "hours": hours, "gross": gross,
        "net": net, "roi": net / cost * 100 if cost else 0.0, "variance": variance,
        "variance_pct": variance / finance if finance else None,
        "reconciled": abs(variance) <= max(abs(finance) * TOLERANCE, 1),
    }


def signoff_valid(signoff, variance, assumptions=None):
    """A Finance sign-off holds only for the variance and assumptions it was recorded against."""
    if not signoff or signoff.get("revoked"):
        return False
    if assumptions is not None and signoff.get("assumptions") != assumptions:
        return False
    return abs(signoff["variance"] - variance) < 0.5


def revoke_signoff(signoff, assumptions):
    """Permanently revoke on any assumption change. Returns True only when newly revoked."""
    if signoff and not signoff.get("revoked") and signoff.get("assumptions") != assumptions:
        signoff["revoked"] = True
        return True
    return False


# ---------------- Cross-checks and actions ----------------
def _norm(s):
    return re.sub(r"[,\s]", "", s)


def facts_preserved(text, facts):
    """True if every fact string appears in the text, ignoring commas/spaces."""
    t = _norm(text)
    return all(_norm(f) in t for f in facts)


def cross_check(gate, value, signoff):
    """Hub-level consistency warnings between the two workflows."""
    out = []
    valid = signoff_valid(signoff, value["variance"])
    if valid and not gate["ready"]:
        out.append("Value case is signed off but the release gate is NO-GO: benefits cannot be reported as realised.")
    if not valid and gate["ready"]:
        out.append("Release gate is clear but there is no valid Finance sign-off for the current value case.")
    if signoff and not valid:
        out.append("Finance sign-off is stale: inputs changed since it was recorded.")
    if valid and not value["reconciled"]:
        out.append("Finance signed off while variance exceeds tolerance: confirm the override is intended.")
    return out


def next_actions(release, approvals, value, signed, target, release_date, today):
    """Prioritised, owner-specific recommendations. P1 = overdue or hard blocker."""
    rows = []

    def add(priority, action, owner, due, reason):
        rows.append({"Priority": priority, "Action": action, "Owner": owner, "Due": due, "Reason": reason})

    if release["passed"] < release["total"]:
        add("P1", "Retest failed scenarios and run outstanding tests", "Business", release_date,
            f"{release['passed']}/{release['total']} UAT scenarios passed")
    for d in release["blockers"].itertuples():
        add("P1", f"Resolve defect {d.ID}", d.Owner, release_date, f"Open {d.Severity} defect blocks release")
    for owner in release["rejected"] + release["pending"]:
        due = approvals.loc[approvals.Owner == owner, "Due"].iloc[0]
        late = owner in release["overdue"]
        state = "rejected" if owner in release["rejected"] else "overdue" if late else "pending"
        add("P1" if state != "pending" else "P2", f"Obtain {owner} approval", owner, due, f"Approval {state}")
    for d in release["open_deps"].itertuples():
        add("P1" if d.Due < today else "P2", f"Close dependency {d.ID}", d.Owner, d.Due, d.Dependency)
    for g in release["gates"]:
        if g["Gate"] == "Schedule" and not g["Met"]:
            add("P1", "Re-plan UAT and release dates", "Business", release_date, g["Detail"])
    if not value["reconciled"]:
        add("P2", "Investigate Finance variance", "Finance", release_date,
            f"Variance AED {value['variance']:,.0f} exceeds {TOLERANCE:.0%} tolerance")
    elif not signed:
        add("P2", "Record Finance sign-off", "Finance", release_date, "No valid sign-off for current assumptions")
    if value["adoption"] < target:
        add("P3", "Run adoption follow-up", "Business", release_date,
            f"Adoption {value['adoption']:.0%} is below the {target:.0%} target")
    return sorted(rows, key=lambda r: (PRIORITY_ORDER[r["Priority"]], r["Due"]))


# ---------------- Report text ----------------
def md_safe(text):
    """Neutralise user-typed text before it goes into a Markdown report."""
    return re.sub(r"([\\`*_\[\]<>|$#])", r"\\\1", " ".join(str(text).split()))


def verdict(release):
    return "Ready for human go/no-go review" if release["ready"] else "NO-GO"


def _bullets(items, empty="None"):
    return "\n".join(f"- {x}" for x in items) or f"- {empty}"


def release_pack(product, release, uat_deadline, release_date, decision_text, reminders):
    drafts = "\n\n".join(f"**{o}**\n\n```text\n{t}\n```" for o, t in reminders.items()) or "None"
    return f"""## Release status pack: {md_safe(product)}

- **Agent recommendation:** {verdict(release)} ({release['gates_met']}/5 gates met)
- **Human release decision:** {decision_text}
- **UAT deadline:** {uat_deadline:%d %b %Y}
- **Planned release:** {release_date:%d %b %Y}

### Gates
{_bullets(f"{g['Gate']}: {'Met' if g['Met'] else 'NOT met'} ({g['Detail']})" for g in release['gates'])}

### Blocking reasons
{_bullets(release['reasons'])}

### Stakeholder reminder drafts (not sent)
{drafts}

### Release note draft
{md_safe(product)}: rollout subject to formal release authorisation by a named human.
"""


def value_pack(product, v, cost, finance, target, signoff_text):
    pct = "n/a" if v["variance_pct"] is None else f"{v['variance_pct']:.1%}"
    return f"""## Value status pack: {md_safe(product)}

- **Adoption:** {v['adoption']:.1%} (target {target:.0%})
- **Annual hours released:** {v['hours']:,.1f}
- **Gross capacity value:** AED {v['gross']:,.2f}
- **Annual cost:** AED {cost:,.2f}
- **Net estimated value:** AED {v['net']:,.2f}
- **Estimated ROI:** {v['roi']:.1f}%
- **Finance estimate:** AED {finance:,.2f}
- **Variance:** AED {v['variance']:,.2f} ({pct})
- **Reconciliation:** {"Within tolerance" if v['reconciled'] else "Investigate variance"}
- **Finance sign-off:** {signoff_text}

### Next action
Validate task volumes, time savings and cost assumptions with Finance. Capacity value is not cash savings.
"""


def executive_report(product, today, release_text, value_text, actions, warnings):
    rows = _bullets(f"{a['Priority']} · {a['Action']} · {a['Owner']} · due {a['Due']:%d %b} · {a['Reason']}"
                    for a in actions)
    return f"""# Executive status report: {md_safe(product)}
As of {today:%d %b %Y}. Prototype output from synthetic data; recommendations are not approvals.

## Recommended actions
{rows}

## Consistency warnings
{_bullets(warnings)}

{release_text}
{value_text}"""


def csv_safe(value):
    """Stop spreadsheet formula execution when the audit CSV is opened."""
    s = str(value)
    return "'" + s if s.startswith(("=", "+", "-", "@", "\t", "\r")) else s
