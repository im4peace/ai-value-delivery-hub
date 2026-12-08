"""End-to-end checks of the Streamlit app, plus the optional AI path with a fake client."""
from datetime import timedelta
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

import llm


@pytest.fixture
def app(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    at = AppTest.from_file("app.py", default_timeout=60).run()
    assert not at.exception
    return at


def widget(elements, label):
    return next(e for e in elements if e.label == label)


def click(at, label):
    widget(at.button, label).click().run()
    assert not at.exception


def approve(at, owner, name="Test Approver"):
    widget(at.selectbox, "Owner").set_value(owner)
    widget(at.selectbox, "Decision").set_value("Approved")
    widget(at.text_input, "Approver name").input(name)
    click(at, "Record decision")


def statuses(at):
    a = at.session_state["approvals"]
    return dict(zip(a.Owner, a.Status))


def test_loads_blocked_and_go_is_unavailable(app):
    assert any("NO-GO" in e.value for e in app.error)
    assert widget(app.selectbox, "Release decision").options == ["No-Go"]


def test_agents_fall_back_to_rules_without_a_key(app):
    for label, slot in [("Run UAT & Release Agent", "uat_pack"), ("Run Value Delivery Agent", "value_pack"),
                        ("Generate executive status report", "exec_pack")]:
        click(app, label)
        pack = app.session_state[slot]
        assert pack["note"] is None and "no AI key" in pack["source"]


def test_go_decision_is_revoked_with_approvals_when_evidence_changes(app):
    widget(app.selectbox, "Scenario").set_value("remediated").run()
    click(app, "Load scenario")
    assert widget(app.selectbox, "Scenario").value == "remediated"
    approve(app, "Finance")
    approve(app, "Risk")
    assert set(statuses(app).values()) == {"Approved"}
    widget(app.selectbox, "Release decision").set_value("Go")
    widget(app.text_input, "Release owner name").input("Release Owner")
    click(app, "Record release decision")
    assert app.session_state["decision"]["decision"] == "Go"
    assert not app.session_state["decision"].get("stale")

    release = widget(app.date_input, "Planned release date")
    original = release.value
    release.set_value(original + timedelta(days=1)).run()
    assert set(statuses(app).values()) == {"Pending"}
    assert app.session_state["decision"]["stale"]

    widget(app.date_input, "Planned release date").set_value(original).run()
    assert set(statuses(app).values()) == {"Pending"}, "reverting must not restore approvals"


def test_finance_signoff_stays_revoked_after_assumptions_change(app):
    widget(app.text_input, "Finance approver name").input("F. Approver")
    click(app, "Record Finance sign-off (simulated)")
    assert not app.session_state["signoff"].get("revoked")

    # Cost changes ROI but not variance: the sign-off must still be revoked.
    widget(app.number_input, "Annual solution cost AED").set_value(500000.0).run()
    assert app.session_state["signoff"]["revoked"]
    widget(app.number_input, "Annual solution cost AED").set_value(100000.0).run()
    assert app.session_state["signoff"]["revoked"]
    assert any(e["Action"] == "Finance sign-off revoked" for e in app.session_state["audit"])


def test_lowering_eligible_users_caps_active_users(app):
    widget(app.number_input, "Eligible users").set_value(50).run()
    assert not app.exception
    assert widget(app.number_input, "Active users").value == 50


def test_reset_restores_seed_data_and_clears_audit(app):
    approve(app, "Risk")
    widget(app.number_input, "Annual solution cost AED").set_value(500000.0).run()
    assert widget(app.button, "Reset demo data").disabled
    widget(app.checkbox, "Confirm reset (clears audit trail)").check().run()
    click(app, "Reset demo data")
    assert statuses(app)["Risk"] == "Pending"
    assert widget(app.number_input, "Annual solution cost AED").value == 100000.0
    audit = app.session_state["audit"]
    assert audit[0]["Action"] == "Demo data reset"
    assert not any(e["Action"] == "Risk approval" for e in audit)


# ---------------- Optional AI commentary ----------------
def fake_client(reply):
    def create(**_):
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply))])
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


REPORT = "Recommendation: NO-GO. UAT 2/4 passed. Defect D-101 open."
BANNED = llm.banned_words(release_ready=False, reconciled=False, signed=False)


@pytest.mark.parametrize("reply", [
    "Recommendation: GO. UAT 2/4. D-101 closed.",
    "The release is ready.",
    "UAT shows 4 of 4 complete with 99 users.",
    "",
])
def test_unsupported_ai_commentary_is_discarded(reply):
    text, source = llm.commentary(REPORT, BANNED, "test-key", client=fake_client(reply))
    assert text is None and "failed checks" in source


def test_supported_ai_commentary_is_kept():
    reply = "The release remains NO-GO while D-101 is open. Focus on remaining UAT work."
    text, source = llm.commentary(REPORT, BANNED, "test-key", client=fake_client(reply))
    assert text == reply and "AI commentary" in source


def test_ai_failure_shows_the_provider_code():
    class RateLimitError(Exception):
        code = "insufficient_quota"
    _, source = llm.commentary(REPORT, BANNED, "test-key", client=fake_client(RateLimitError("details")))
    assert "RateLimitError insufficient_quota" in source and "details" not in source


def test_ai_failure_falls_back_without_leaking_the_key():
    text, source = llm.commentary(REPORT, BANNED, "sk-secret", client=fake_client(RuntimeError("sk-secret")))
    assert text is None and "unavailable" in source and "sk-secret" not in source
