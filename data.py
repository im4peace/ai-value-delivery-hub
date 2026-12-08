"""Synthetic banking demo data. Dates are relative to today so the demo never goes stale."""
from datetime import timedelta

import pandas as pd

from logic import fingerprint

OWNERS = ["Business", "Finance", "Risk", "Compliance", "Technology"]
PRODUCT = "Contact Centre Knowledge Assistant"
ADOPTION_TARGET = 0.85
PRIOR_ADOPTION = [0.22, 0.35, 0.48, 0.61, 0.72]  # five earlier months; current month comes from inputs
SCENARIOS = {"blocked": "Blocked release", "remediated": "Remediated release"}

VALUE_DEFAULTS = {
    "users": 100, "active": 80, "baseline": 5.0, "actual": 3.0, "tasks": 10,
    "days": 220, "rate": 100.0, "cost": 100000.0, "finance": 550000.0,
}


def release_evidence(product, tests, defects, deps, release_date):
    """Everything an approver is signing against."""
    return fingerprint(product, tests.values.tolist(), defects.values.tolist(),
                       deps[["ID", "Status"]].values.tolist(), release_date)


def seed(today, scenario="blocked"):
    fixed = scenario == "remediated"
    tests = pd.DataFrame(
        [["Grounded answer", "Pass"], ["Arabic query", "Pass"],
         ["Unauthorized document access", "Pass" if fixed else "Fail"],
         ["Human escalation", "Pass" if fixed else "Not run"]],
        columns=["Scenario", "Status"])
    defects = pd.DataFrame(
        [["D-101", "High", "Closed" if fixed else "Open", "Technology"], ["D-102", "Low", "Closed", "Business"]],
        columns=["ID", "Severity", "Status", "Owner"])
    deps = pd.DataFrame(
        [["DEP-1", "Access-control fix in document search index", "Technology",
          "Resolved" if fixed else "Open", today + timedelta(days=2), True],
         ["DEP-2", "Contact centre agent training", "Business", "Resolved", today - timedelta(days=3), False]],
        columns=["ID", "Dependency", "Owner", "Status", "Due", "Security"])
    uat_deadline = today + timedelta(days=3) if fixed else today - timedelta(days=2)
    release_date = today + timedelta(days=10)

    evidence = release_evidence(PRODUCT, tests, defects, deps, release_date)
    due = {"Business": -4, "Finance": -1, "Risk": 3, "Compliance": -2, "Technology": 1}
    comments = {"Business": "Scope accepted", "Compliance": "Controls reviewed", "Technology": "Ready to deploy"}
    rows = []
    for owner in OWNERS:
        ok = owner in comments
        rows.append([owner, "Approved" if ok else "Pending", "A. Demo" if ok else "", comments.get(owner, ""),
                     "seed" if ok else "", today + timedelta(days=due[owner]), evidence if ok else ""])
    approvals = pd.DataFrame(rows, columns=["Owner", "Status", "Approver", "Comment", "Timestamp", "Due", "Evidence"])
    return {"tests": tests, "defects": defects, "deps": deps, "approvals": approvals,
            "uat_deadline": uat_deadline, "release_date": release_date}
