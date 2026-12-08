"""Deterministic calculations and gates. No I/O, no LLM: easy to test and explain."""
import re

TOLERANCE = 0.05  # illustrative reconciliation tolerance
BLOCKING = ("Critical", "High")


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


def owner_reminders(gate, defects):
    """Deterministic per-owner reminder lines (drafts only, never sent)."""
    lines = []
    for o in gate["rejected"] + gate["pending"]:
        lines.append(f"To {o}: please review the release evidence and confirm your approval or record blockers.")
    for _, d in gate["blockers"].iterrows():
        lines.append(f"To {d.Owner}: defect {d.ID} ({d.Severity}) is open and blocks release.")
    return lines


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
        "reconciled": abs(variance) <= max(abs(finance) * TOLERANCE, 1),
    }


def signoff_valid(signoff, variance):
    """A Finance sign-off only holds for the variance it was recorded against."""
    return bool(signoff) and abs(signoff["variance"] - variance) < 0.5


def _norm(s):
    return re.sub(r"[,\s]", "", s)


def facts_preserved(text, facts):
    """True if every fact string appears in the (LLM) text, ignoring commas/spaces."""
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
