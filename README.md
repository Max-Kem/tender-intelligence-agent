# AI Tender & Opportunity Intelligence Agent

An Ironhack AI Consulting Capstone exploring transparent, human-reviewed tender qualification for the fictional Teuto Business Systems GmbH (Teuto Business Systems). Company details and discovery pain points are synthetic assumptions. Publication of the reviewed minimized TED fixture and identified derivatives was approved on 2026-11-30; broader project validation and review remain in progress.

## Status

Round 1 research and dashboard artifacts are available for review. The n8n UC-02 POC has a successful recorded execution. A separate 10-case model-component evaluation completed with valid output structures and successful LangSmith EU traces; manual evaluation review remains pending. The reviewed minimized TED fixture and its derivatives, plus the reviewed LangSmith evaluation artifacts, were approved for publication on 2026-11-30. No validated customer outcome is claimed.

## Project map

- `research/` — sector evidence, opportunities, risks, and use cases.
- `data/` — reviewed public or synthetic data only; raw data stays local until reviewed.
- `dashboard/` — Tableau communication-layer documentation and publication details.
- `n8n/`, `langsmith/` — proof-of-concept and observability documentation.
- `cost_estimation/`, `feedback/` — assumptions, timeline, and Round 1 decision record.

## Local configuration

Copy `.env.example` to `.env` and set credentials locally when needed. Never commit `.env` or real credentials. Install the evaluation dependencies from `requirements.txt` only when preparing to run the LangSmith evaluation.

## Evidence and safety

Use cited public evidence and clearly labeled synthetic assumptions. Do not present hypotheses as measured client pain, validated outcomes, eligibility decisions, or production readiness. Keep humans responsible for final bid/no-bid decisions. Follow `AGENTS.md`; local governance documents may provide additional authoritative project context but are not required for a fresh clone.

## Deliverables

The Round 1 dashboard deliverables are `dashboard/tender_opportunity_dashboard.twbx`, `dashboard/dashboard_metrics.csv`, and `dashboard/dashboard_documentation.md`. View the published [Executive Opportunity Assessment on Tableau Public](https://public.tableau.com/app/profile/maximilian.kempa/viz/UnlockingPublicTenderOpportunities/ExecutiveOpportunityAssessment). A static [dashboard screenshot](dashboard/dashboard_screenshot.png) is included for reference; the Tableau Public view is the live dashboard.

### n8n Tender Qualification POC

Files: `n8n/workflow.json`, `n8n/qualification_prompt.txt`, `n8n/workflow_documentation.md`, and the recorded `n8n/execution_output.json`. The export specifies GPT-5-mini and contains no account credential binding. To rebuild the local reviewed fixture only, run `python scripts/prepare_ted.py --tender-demo-only`. In n8n, import the workflow, assign an existing OpenAI credential to **AI Tender Qualification**, save, then select **Execute workflow**. The supplied execution record completed and requires human review. Publication of the reviewed minimized fixture and these derivative artifacts was approved on 2026-11-30; the complete original notice and referenced documents were not independently reviewed.

The existing Round 1 POC is retained unchanged; no separate or stronger POC or POC recording is required. Round 2 plans one working end-to-end MVP in n8n or LangGraph, optionally with a Streamlit or similar UI. Record a 2–5 minute MVP demo; the final presentation uses a 2–4 minute live MVP demo with that recording as backup and has no separate POC section. See [`poc/poc_documentation.md`](poc/poc_documentation.md).

Illustrative synthetic workload scenario: at 40 assessments per month, 45 minutes per manual assessment implies 30 staff hours monthly. Assuming 25 minutes per assisted assessment including human review, the scenario implies 13 hours 20 minutes of potential capacity released monthly. These are planning assumptions, not measured client data, observed time savings, or validated savings.

Other unfinished deliverables remain pending in their documentation. No validated customer outcome is claimed.

### LangSmith model-component evaluation

Ten synthetic cases completed for the GPT-5-mini model component with the POC prompt and message structure; this is not an end-to-end n8n evaluation. Results: 10/10 structurally valid outputs, 8/11 expected finding statuses matched (72.7%), mean execution time 28.79 seconds, and estimated API cost USD 0.05946815. The actual model version was `gpt-5-mini-2025-08-07`. Status agreement does not establish semantic correctness; the manual review and limitations are documented in `langsmith/evaluation_documentation.md`.

LangSmith EU tracing succeeded. See the [project overview](langsmith/project_overview.png) and [trace overview](langsmith/trace_overview.png). Trace inputs and outputs use synthetic cases. The user approved publication of the reviewed evaluation artifacts on 2026-11-30 and confirmed that the visible email address was removed from the screenshot.

PowerShell reproduction commands after configuring the ignored `.env` file:

```powershell
python -m pip install -r requirements.txt
python scripts/run_evaluation.py --validate-only
python scripts/run_evaluation.py
```

### Cost and timeline assessment

Round 1 planning documents: [cost analysis](cost_estimation/cost_analysis.md) and [proposed client timeline](cost_estimation/timeline_estimate.md). Cost scenarios are based on explicit planning assumptions and measured evaluation usage; they are not a validated client budget or ROI forecast. The two-week prototype and eight-week pilot are proposed client durations, separate from the Ironhack submission schedule.
