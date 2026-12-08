import pandas as pd
from logic import (uat_gate, value_calc, value_warnings, facts_preserved,
                   signoff_valid, cross_check, owner_reminders)


def defects(rows):
    return pd.DataFrame(rows, columns=["ID", "Severity", "Status", "Owner"])


def approvals(statuses):
    owners = ["Business", "Finance", "Risk", "Compliance", "Technology"]
    return pd.DataFrame({"Owner": owners, "Status": statuses})


INITIAL_DEFECTS = [["D-101", "High", "Open", "Technology"], ["D-102", "Low", "Closed", "Business"]]


def test_initial_state_is_no_go():
    g = uat_gate(["Pass", "Pass", "Fail", "Not run"], defects(INITIAL_DEFECTS),
                 approvals(["Approved", "Pending", "Pending", "Approved", "Approved"]))
    assert not g["ready"] and g["passed"] == 2
    assert g["pending"] == ["Finance", "Risk"] and list(g["blockers"].ID) == ["D-101"]


def test_all_clear_is_ready_for_human_review():
    g = uat_gate(["Pass"] * 4, defects([["D-101", "High", "Closed", "Technology"]]), approvals(["Approved"] * 5))
    assert g["ready"] and g["reasons"] == []


def test_rejection_blocks_and_open_low_defect_does_not():
    g = uat_gate(["Pass"] * 2, defects([["D-9", "Low", "Open", "Business"]]),
                 approvals(["Approved", "Rejected", "Approved", "Approved", "Approved"]))
    assert not g["ready"] and g["rejected"] == ["Finance"] and len(g["blockers"]) == 0


def test_reminders_per_owner():
    g = uat_gate(["Pass"], defects(INITIAL_DEFECTS), approvals(["Approved", "Pending"] + ["Approved"] * 3))
    r = owner_reminders(g, defects(INITIAL_DEFECTS))
    assert any(l.startswith("To Finance") for l in r) and any("D-101" in l for l in r)


def test_value_defaults_match_readme():
    v = value_calc(100, 80, 5, 3, 10, 220, 100, 100000, 550000)
    assert round(v["gross"], 2) == 586666.67 and not v["reconciled"]
    v = value_calc(100, 80, 5, 3, 10, 220, 100, 100000, 586666.67)
    assert v["reconciled"] and round(v["roi"], 1) == 486.7


def test_value_warnings():
    assert value_warnings(100, 80, 3, 5, 1000)


def test_facts_preserved_ignores_formatting():
    assert facts_preserved("Gross AED 586,666.67", ["586666.67"])
    assert not facts_preserved("Gross AED 590,000", ["586,666.67"])


def test_signoff_staleness_and_cross_check():
    g = uat_gate(["Fail"], defects(INITIAL_DEFECTS), approvals(["Approved"] * 5))
    v = value_calc(100, 80, 5, 3, 10, 220, 100, 100000, 586666.67)
    s = {"variance": v["variance"]}
    assert signoff_valid(s, v["variance"]) and not signoff_valid(s, v["variance"] + 100)
    assert any("NO-GO" in m for m in cross_check(g, v, s))
