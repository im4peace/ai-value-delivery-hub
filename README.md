# AI Value Delivery Hub
Interview demo using synthetic data. Two bounded workflows plus a hub overview, not autonomous production agents.

## Run
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
pytest            # gate and ROI logic tests
```
Optional: set OPENAI_API_KEY in your environment (and optionally OPENAI_MODEL). Without a key, reports use deterministic templates. Never commit credentials or send bank data to an unapproved model.

## Files
- `app.py` – Streamlit UI (UAT tab, Value tab, Hub overview & audit tab)
- `logic.py` – deterministic gates, ROI/reconciliation, fact check, cross-checks (no LLM, no I/O)
- `test_logic.py` – pytest cases covering the demo scenarios

## 3-minute demo script
1. **UAT**: initial state is NO-GO. Open "Why this recommendation?" to see each failing rule. Run the agent; note the per-owner reminder drafts (never sent).
2. **Approvals**: record Finance and Risk as Approved with an approver name. Try Rejected without a comment (blocked). Each decision appears in the audit log.
3. Set all tests to Pass and the defect to Closed. Gate becomes "Ready for human go/no-go review", still only a recommendation. Rerun; edit a table and see the "report is stale" banner.
4. **Value**: default data shows ~6.7% variance vs Finance, outside the 5% tolerance. Change the Finance estimate to 586666.67 to reconcile. Record a simulated Finance sign-off (name + note). Change any input and the sign-off turns stale.
5. **Hub overview**: shows gate, reconciliation and sign-off together, flags inconsistencies (e.g. value signed off while release is NO-GO), and lets you download the audit CSV.

## Controls demonstrated
- Calculations and release gates are deterministic and unit-tested; the LLM only drafts wording.
- LLM drafts are fact-checked: if key numbers or IDs are dropped or altered, the deterministic report is shown instead.
- Approvals and Finance sign-off need a named human; rejections need a comment; sign-off is invalidated when inputs change.
- Input sanity warnings (e.g. current time above baseline).

## Scope and limits
Manual editable tables; no Jira, Copilot Studio, Power Automate, real notifications or production integrations. The audit log is in-memory, per browser session, and lost on refresh. No authentication: approver names are typed, not verified. Reports are snapshots; rerun after edits. Capacity value is not cash savings. Illustrative 5% tolerance. Human validation required.

## Interview talking points
- Why deterministic gates plus optional language generation, and why the LLM never decides.
- How this would extend: Jira for defects and test results, Power Automate / Teams for reminders and approvals via SSO identity, an append-only audit store (database or SIEM), model access through an approved gateway with data-classification controls.
