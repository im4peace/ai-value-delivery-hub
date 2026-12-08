# AI Value Delivery Hub

## Overview

AI Value Delivery Hub is a self-developed, AI-powered product operations accelerator, designed to reduce my day-to-day operational workload as a Product Owner delivering AI products in banking.

It brings UAT coordination, release readiness, stakeholder approvals, dependency management, business value tracking and Finance reconciliation into one place.

Deterministic business rules produce every figure, status and recommendation. Generative AI is an optional layer that adds a short commentary to reports when an OpenAI key is configured. Approvals and release decisions stay with named people.

The application uses synthetic banking data and includes two bounded agent workflows supported by a central delivery dashboard.

## Key Objectives

- Reduce manual effort in product delivery and stakeholder coordination.
- Automate UAT monitoring and release readiness assessments.
- Identify delivery blockers, risks, and pending approvals.
- Generate stakeholder reminders and executive status reports.
- Track product adoption, operational efficiency, and business value.
- Support Finance reconciliation and value realization.
- Maintain human oversight and auditable decisions.

## AI Agent Capabilities

### 1. AI UAT & Release Agent

Automates operational activities associated with User Acceptance Testing and release governance.

- UAT execution and test result monitoring.
- Defect tracking and blocker identification.
- Stakeholder approval and sign-off tracking.
- Rule-based release readiness assessment.
- Go/No-Go recommendations.
- UAT deadline, planned release date, approval due dates and dependency tracking.
- Rule-generated stakeholder reminder drafts with wrapped text and a copy button (never sent).
- Open security dependencies are always priority P1.
- Release status reporting.
- Human approval and decision tracking.

### 2. AI Value Delivery Agent

Supports product performance monitoring, business value measurement, and Finance reconciliation.

- Product adoption tracking.
- Operational efficiency measurement.
- Time and capacity savings calculations.
- Estimated annual business value.
- Return on Investment (ROI) calculations.
- Finance reconciliation and variance analysis.
- Finance approval and sign-off tracking.
- Rules-based business value reports with optional AI commentary.

### 3. Centralized Delivery Hub

Provides a consolidated view of product delivery performance and governance.

- Executive overview with KPI cards, prioritised actions and agent activity.
- Consolidated executive status report: RAG status, key risks, leadership decisions, release readiness, business value and prioritised actions, with full detail in an appendix (Markdown download).
- Demo scenarios and reset.
- Business value and Finance reconciliation status.
- Cross-workflow consistency checks.
- Human approval tracking.
- Session-based audit trail.
- Downloadable audit evidence in CSV format.

## Status and Priority Rules

| Overall status | Applies when |
|---|---|
| RED | A UAT scenario failed, a High or Critical defect or security dependency is open, an approval is rejected or overdue, a dependency is overdue, or a date is missed |
| AMBER | No RED condition, but release gates are incomplete, a No-Go is recorded, Finance variance is outside tolerance, Finance sign-off is missing, or adoption is below target |
| GREEN | None of the above |

| Priority | Applies to |
|---|---|
| P1 | Incomplete UAT, blocking defects, rejected or overdue approvals, security or overdue dependencies, missed dates |
| P2 | Other pending approvals and dependencies, Finance variance or sign-off |
| P3 | Adoption follow-up |

## Architecture

The platform follows a lightweight architecture that separates business-critical calculations and governance controls from Generative AI capabilities.

- **Presentation Layer:** Streamlit dashboard.
- **Business Logic Layer:** Python-based deterministic rules and calculations.
- **AI Layer:** Optional OpenAI commentary added alongside rule-generated reports.
- **Governance Layer:** Human approvals, validation controls, and audit logging.
- **Testing Layer:** Pytest-based validation of business rules and of the Streamlit app.

Generative AI assists with communication and reporting but does not independently authorize releases, approve financial values, or execute business-critical decisions.

## Technology Stack

| Component | Technology |
|---|---|
| Programming Language | Python |
| User Interface | Streamlit |
| Generative AI | OpenAI API |
| Business Rules | Python |
| Automated Testing | Pytest |
| Data Management | Synthetic Data and Session State |
| Version Control | Git and GitHub |
| Deployment | Streamlit Community Cloud |

## Getting Started

Clone the repository:

```bash
git clone https://github.com/im4peace/ai-value-delivery-hub.git
cd ai-value-delivery-hub
```

Create a virtual environment:

```bash
python -m venv .venv
```

Activate the virtual environment:

Windows:

```bash
.venv\Scripts\activate
```

macOS/Linux:

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Run the application:

```bash
streamlit run app.py
```

Run automated tests:

```bash
pytest
```

## AI Configuration

AI commentary is optional. Set these as environment variables or as top-level entries in Streamlit Secrets:

| Setting | Purpose |
|---|---|
| `OPENAI_API_KEY` | Enables AI commentary |
| `OPENAI_MODEL` | Optional. Defaults to `gpt-6-luna` |

```toml
# Streamlit Community Cloud: app settings > Secrets
OPENAI_API_KEY = "your-key"
```

How it behaves:

- Each report is labelled **Rules-based report** or **Rules-based report + AI-generated commentary**.
- Without a key, or if the call fails, every feature works using the rules-based report.
- On failure the screen shows a plain reason (for example a rejected key or no credit). The app log records only the error type, code, HTTP status, request ID and model name, never the key or the error message.
- Approver names are removed from the text sent to the model.
- Calls are capped at five per browser session with a 30-second timeout. The cap resets with a new session, so set a spending limit on the key if the app is public.
- After deploying a code change on Streamlit Community Cloud, reboot the app so all modules reload.

Never commit API credentials to the repository or send confidential banking data to an unapproved AI model.

## Project Structure

```text
ai-value-delivery-hub/
├── .streamlit/config.toml
├── app.py
├── logic.py
├── data.py
├── llm.py
├── ui.py
├── test_logic.py
├── test_app.py
├── requirements.txt
├── .gitignore
└── README.md
```

| File | Description |
|---|---|
| app.py | Streamlit interface and agent workflows |
| logic.py | Deterministic release gates, ROI calculations, reconciliation, revocation rules, actions and report text |
| data.py | Synthetic banking demo data |
| llm.py | Optional OpenAI commentary and its checks |
| ui.py | Header and KPI cards |
| .streamlit/config.toml | Navy theme |
| test_logic.py | Tests for business rules |
| test_app.py | App workflow and AI fallback tests |
| requirements.txt | Python dependencies |
| .gitignore | Version control exclusions |
| README.md | Project documentation |

## Example Workflow

### UAT and Release Management

1. Review UAT execution results and outstanding defects.
2. Identify release blockers and pending stakeholder approvals.
3. Run the UAT & Release Agent to generate recommendations and reminder drafts.
4. Record named stakeholder approvals or rejections.
5. Resolve outstanding defects and update test results.
6. Reassess release readiness.
7. Record the human Go or No-Go decision. Go is available only when all five gates (tests, defects, approvals, dependencies, schedule) are met.

### Business Value and Finance Reconciliation

1. Enter eligible users, active users, baseline processing time, and current processing time.
2. Calculate adoption, capacity savings, estimated annual value, and ROI.
3. Compare calculated business value against Finance estimates.
4. Identify variances outside the configured tolerance.
5. Reconcile financial assumptions and record Finance sign-off.
6. Generate a business value report.
7. Record a new sign-off whenever any value input changes; the earlier one is permanently revoked.

### Delivery Governance

The centralized hub consolidates release readiness, business value, Finance reconciliation, and approval status.

It also identifies inconsistencies between workflows, such as business value being signed off while the associated release remains in a NO-GO state.

## Demo Walkthrough

1. **Executive Overview**: the release is NO-GO. Walk through the KPI cards and the prioritised actions.
2. **UAT & Release Agent**: show the five gates and "Why this recommendation?". Run the agent and show the reminder drafts.
3. In the sidebar, load **Remediated release**. Record Finance and Risk approvals, then record **Go**.
4. Change one UAT result to Fail. Approvals and the Go decision are revoked, and the audit trail shows why.
5. **AI Value Delivery Agent**: variance is 6.7% against a 5% tolerance. Set the Finance estimate to 586666.67, then record a sign-off.
6. Change the annual solution cost. The sign-off is revoked even though the variance has not moved.
7. Generate the executive status report and download the audit CSV.

Loading a scenario resets all inputs, so load it before recording decisions you want to keep.

To start again, tick **Confirm reset** in the sidebar and click **Reset demo data**. This restores the seed data and clears the audit trail.

## AI Governance and Responsible AI

The platform incorporates human-in-the-loop principles suitable for controlled banking AI workflows.

- Business-critical calculations and release gates are deterministic and unit-tested.
- Facts, figures and recommendations in reports are always rule-generated; Generative AI only adds a separately labelled commentary.
- Commentary that introduces unknown numbers or unsupported status words is discarded. These checks reduce risk but cannot catch every wording error.
- Approvals and release decisions are revoked when the product name, test results, defects, dependency status or planned release date change.
- Approvals require a named human decision-maker.
- Rejections require supporting comments.
- Finance sign-offs are permanently revoked when any value input changes.
- Reports become stale when underlying data changes.
- Input validation and sanity warnings support data quality.
- Stakeholder reminders are drafted but never automatically sent.
- Final release and financial decisions remain human-owned.

## Business Benefits

The platform is designed to deliver the following operational benefits:

- Reduced manual preparation of delivery status reports.
- Faster identification of blockers and outstanding approvals.
- Improved visibility of UAT and release readiness.
- Reduced stakeholder coordination effort.
- Consistent business value and ROI calculations.
- Improved alignment between Product, Business, Finance, Risk, Compliance, and Technology teams.
- Better traceability of recommendations and decisions.
- Increased capacity for Product Owners to focus on strategic initiatives and customer outcomes.

## Current Scope and Limitations

The current version is a lightweight working prototype designed to validate AI-assisted product operations.

- Uses synthetic banking data.
- Supports manually editable operational data.
- Audit logs are maintained in memory for the browser session, are not tamper-proof and are not permanently stored. Reset clears them.
- Earlier months in the adoption trend are synthetic.
- Approver identities are manually entered and are not authenticated.
- Reports represent snapshots and must be regenerated after data changes.
- Finance reconciliation uses an illustrative 5% variance tolerance.
- Estimated capacity value does not represent realized cash savings.
- Human validation is required for all business-critical decisions.
- Enterprise integrations and automated notifications are not currently implemented.

## Future Roadmap

The platform can be extended through the following capabilities:

- Jira and Azure DevOps integration for backlog, defects, and UAT tracking.
- Microsoft Copilot Studio integration for enterprise AI agents.
- Power Automate for workflow orchestration.
- Microsoft Teams integration for stakeholder reminders and approvals.
- Dependency and deadline monitoring fed from source systems, with scheduled alerts.
- Multi-product and multi-pod delivery dashboards.
- Role-based access control and enterprise SSO.
- Persistent database and append-only audit logging.
- Enterprise-approved LLM gateway.
- Data classification and information security controls.
- Automated executive reporting and portfolio-level value tracking.

## Live Application

[AI Value Delivery Hub](https://ai-value-delivery-app-held8rhap3u6teue2rvybx.streamlit.app/)

## Author

**Kaishar Imam**

Product Owner | AI Product Management | Digital Banking & FinTech | Agentic AI | Product Innovation & Automation

GitHub: [github.com/im4peace](https://github.com/im4peace)

## Product Philosophy

AI should reduce operational complexity, not accountability.

The objective of AI Value Delivery Hub is to automate repetitive product operations, improve decision visibility, and enable Product Owners to spend more time delivering measurable business value while maintaining appropriate human oversight.

