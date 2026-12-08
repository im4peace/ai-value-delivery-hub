"""End-to-end checks of the Streamlit app, plus the optional AI path with a fake client."""
from datetime import timedelta
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

import llm
import logic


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
])
def test_unsupported_ai_commentary_is_discarded(reply):
    text, source = llm.commentary(REPORT, BANNED, "test-key", client=fake_client(reply))
    assert text is None and "failed checks" in source


def test_supported_ai_commentary_is_kept():
    reply = "The release remains NO-GO while D-101 is open. Focus on remaining UAT work."
    text, source = llm.commentary(REPORT, BANNED, "test-key", client=fake_client(reply))
    assert text == reply and source == llm.SUCCESS


@pytest.mark.parametrize("name, code, shown", [
    ("AuthenticationError", "invalid_api_key", "API key was rejected"),
    ("RateLimitError", "insufficient_quota", "check billing"),
    ("NotFoundError", "model_not_found", "check OPENAI_MODEL"),
    ("SomethingNew", None, "see the app logs"),
])
def test_ai_failure_shows_a_plain_reason_and_logs_identifiers_only(name, code, shown, caplog):
    error = type(name, (Exception,), {"code": code})("secret detail sk-abc123")
    _, source = llm.commentary(REPORT, BANNED, "sk-abc123", client=fake_client(error))
    assert shown in source and name not in source
    assert name in caplog.text
    assert "secret detail" not in source + caplog.text and "sk-abc123" not in source + caplog.text


def test_credential_pasted_into_model_setting_is_not_logged(caplog):
    llm.commentary(REPORT, BANNED, "k", model="sk-oops123", client=fake_client(RuntimeError()))
    assert "sk-oops123" not in caplog.text


def test_empty_ai_reply_is_reported_separately():
    _, source = llm.commentary(REPORT, BANNED, "test-key", client=fake_client(None))
    assert "returned no text" in source


def test_settings_are_trimmed_and_fall_back_to_secrets():
    assert llm.setting("K", {}, {"K": "  abc \n"}) == "abc"
    assert llm.setting("K", {"K": "env"}, {"K": "secret"}) == "env"
    assert llm.setting("K", {}, {}) is None

    class NoSecretsFile:
        def get(self, _):
            raise FileNotFoundError
    assert llm.setting("K", {}, NoSecretsFile()) is None


def test_ai_failure_falls_back_without_leaking_the_key():
    text, source = llm.commentary(REPORT, BANNED, "sk-secret", client=fake_client(RuntimeError("sk-secret")))
    assert text is None and "unavailable" in source and "sk-secret" not in source


# ---------------- Reporting, revocation coverage and privacy ----------------
@pytest.mark.parametrize("label, value", [
    ("Eligible users", 120), ("Active users", 70), ("Baseline minutes per task", 6.0),
    ("Current minutes per task", 2.0), ("Tasks per active user per day", 12), ("Working days per year", 210),
    ("Hourly cost AED", 110.0), ("Annual solution cost AED", 120000.0),
    ("Finance estimate of annual gross capacity value AED", 560000.0),
])
def test_every_financial_input_revokes_signoff(app, label, value):
    widget(app.text_input, "Finance approver name").input("F. Approver")
    click(app, "Record Finance sign-off (simulated)")
    widget(app.number_input, label).set_value(value).run()
    assert app.session_state["signoff"]["revoked"]


def test_product_change_revokes_approvals(app):
    widget(app.text_input, "Product").input("Another Assistant").run()
    assert set(statuses(app).values()) == {"Pending"}


def test_report_reminders_and_summary(app):
    click(app, "Run UAT & Release Agent")
    boxes = [c.value for c in app.code]
    assert len(boxes) >= 3 and all(b.startswith("Subject:") for b in boxes)
    click(app, "Generate executive status report")
    pack = app.session_state["exec_pack"]
    for heading in ["Overall status: 🔴 RED", "Key risks", "Leadership decisions required",
                    "Release readiness", "Business value", "Prioritised actions"]:
        assert heading in pack["summary"]
    assert "Stakeholder reminder drafts" not in pack["report"]


def test_approver_names_are_not_sent_to_the_model(monkeypatch):
    sent = []

    def spy(report, banned, key, model):
        sent.append(report)
        return None, "Rules-based report (test)"

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(llm, "commentary", spy)
    at = AppTest.from_file("app.py", default_timeout=60).run()
    widget(at.selectbox, "Scenario").set_value("remediated").run()
    click(at, "Load scenario")
    approve(at, "Finance")
    approve(at, "Risk")
    widget(at.selectbox, "Release decision").set_value("Go")
    widget(at.text_input, "Release owner name").input("Zelda Releaseowner")
    click(at, "Record release decision")
    widget(at.text_input, "Finance approver name").input("Yusuf Financeperson")
    click(at, "Record Finance sign-off (simulated)")
    for label in ["Run UAT & Release Agent", "Run Value Delivery Agent", "Generate executive status report"]:
        click(at, label)
    assert len(sent) == 3
    assert not any("Zelda" in s or "Yusuf" in s for s in sent)
    assert "Zelda Releaseowner" in at.session_state["exec_pack"]["report"]


def test_app_recovers_when_an_outdated_module_is_still_loaded(monkeypatch):
    """After a deploy the server can hold the previous logic module while app.py is already new."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delattr(logic, "executive_appendix")
    at = AppTest.from_file("app.py", default_timeout=60).run()
    assert not at.exception

