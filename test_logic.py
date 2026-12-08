from datetime import date

import pandas as pd
from logic import (uat_gate, value_calc, value_warnings, facts_preserved,
                   signoff_valid, cross_check, owner_reminders, assess_release,
                   stakeholder_reminders, revoke_stale_approvals, revoke_signoff, csv_safe,
                   next_actions, rag_status, leadership_decisions)
from data import release_evidence, seed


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


# ---------------- Release dates, evidence binding and revocation ----------------
def release_case(statuses, today=date(2030, 1, 10), uat=date(2030, 1, 12), go_live=date(2030, 1, 20),
                 dep_status="Resolved"):
    a = approvals(statuses).assign(Due=date(2030, 1, 8), Approver="X", Comment="", Timestamp="", Evidence="e1")
    deps = pd.DataFrame([["DEP-1", "Index fix", "Technology", dep_status, date(2030, 1, 9)]],
                        columns=["ID", "Dependency", "Owner", "Status", "Due"])
    d = defects([["D-1", "Low", "Open", "Business"]])
    return assess_release(["Pass"], d, a, deps, uat, go_live, today), d, a


def test_all_five_gates_met():
    r, _, _ = release_case(["Approved"] * 5)
    assert r["ready"] and r["gates_met"] == 5


def test_open_dependency_and_past_release_date_block():
    r, _, _ = release_case(["Approved"] * 5, dep_status="Open", go_live=date(2030, 1, 1))
    assert not r["ready"] and r["gates_met"] == 3


def test_overdue_approval_and_reminder_draft():
    r, d, a = release_case(["Approved", "Pending"] + ["Approved"] * 3)
    assert r["overdue"] == {"Finance": 2}
    drafts = stakeholder_reminders(r, d, a, "Assistant", date(2030, 1, 20), date(2030, 1, 10))
    assert list(drafts) == ["Finance"] and "2 day(s) overdue" in drafts["Finance"]


def test_changed_evidence_revokes_approvals_but_not_rejections():
    _, _, a = release_case(["Approved", "Rejected"] + ["Approved"] * 3)
    assert revoke_stale_approvals(a, "e1") == []
    assert len(revoke_stale_approvals(a, "e2")) == 4
    assert a.Status.tolist() == ["Pending", "Rejected", "Pending", "Pending", "Pending"]


def test_revoked_approval_gets_a_new_due_date():
    _, _, a = release_case(["Approved"] * 5)
    revoke_stale_approvals(a, "e2", date(2030, 1, 10))
    assert set(a.Due) == {date(2030, 1, 12)}


def test_assumption_change_revokes_signoff_even_if_variance_is_unchanged():
    s = {"variance": 10.0, "assumptions": "a"}
    assert signoff_valid(s, 10.0, "a") and not signoff_valid(s, 10.0, "b")
    assert revoke_signoff(s, "b") and not revoke_signoff(s, "b")
    assert not signoff_valid(s, 10.0, "a")


def test_csv_formula_injection_is_neutralised():
    assert csv_safe("=HYPERLINK(1)").startswith("'") and csv_safe("Asha") == "Asha"


# ---------------- Security priority, RAG status and evidence coverage ----------------
TODAY = date(2030, 1, 10)


def assess_seed(s):
    return assess_release(s["tests"].Status.tolist(), s["defects"], s["approvals"], s["deps"],
                          s["uat_deadline"], s["release_date"], TODAY)


def good_value():
    return value_calc(100, 90, 5, 3, 10, 220, 100, 100000, 660000)


def dep1_action(s):
    actions = next_actions(assess_seed(s), s["approvals"], good_value(), True, 0.85, s["release_date"], TODAY)
    return next(a for a in actions if "DEP-1" in a["Action"])


def test_open_security_dependency_is_p1_before_it_is_due():
    s = seed(TODAY)
    row = dep1_action(s)
    assert row["Priority"] == "P1" and row["Reason"].startswith("Security blocker") and row["Due"] > TODAY
    s["deps"]["Security"] = False
    assert dep1_action(s)["Priority"] == "P2"


def test_rag_status_red_amber_green():
    status, risks = rag_status(assess_seed(seed(TODAY)), good_value(), True, 0.85)
    assert status == "RED" and any("security" in x for x in risks)

    s = seed(TODAY, "remediated")
    s["approvals"]["Status"] = "Approved"
    ready = assess_seed(s)
    assert rag_status(ready, good_value(), True, 0.85) == ("GREEN", [])
    assert rag_status(ready, good_value(), False, 0.85)[0] == "AMBER"
    assert rag_status(ready, good_value(), True, 0.95)[0] == "AMBER"
    assert rag_status(ready, good_value(), True, 0.85, "No-Go")[0] == "AMBER"
    assert leadership_decisions(ready, good_value(), True, s["release_date"], "Go") == []
    assert "Record Go or No-Go" in leadership_decisions(ready, good_value(), True, s["release_date"])[0]


def test_every_release_evidence_field_changes_the_reference():
    def ref(s, product="P"):
        return release_evidence(product, s["tests"], s["defects"], s["deps"], s["release_date"])

    base = ref(seed(TODAY))
    for table, row, column, value in [
            ("tests", 2, "Status", "Pass"), ("defects", 0, "Severity", "Critical"),
            ("defects", 0, "Status", "Closed"), ("defects", 0, "Owner", "Risk"),
            ("deps", 0, "Status", "Resolved")]:
        changed = seed(TODAY)
        changed[table].loc[row, column] = value
        assert ref(changed) != base, (table, column)
    assert ref(seed(TODAY), "Q") != base
    moved = seed(TODAY)
    moved["release_date"] = TODAY
    assert ref(moved) != base
