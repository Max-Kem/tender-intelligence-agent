# AI Tender & Opportunity Intelligence Agent

An AI consulting capstone exploring transparent, human-reviewed tender qualification for the fictional Teuto Business Systems GmbH (Teuto Business Systems). Company details and discovery pain points are synthetic assumptions; business outcomes have not been validated.

## Status

Round 1 research, dashboard, and POC artifacts are available. The n8n UC-02 POC has a successful recorded execution using an earlier fixture version; the current fixture has not been executed in n8n or included in a model evaluation. A separate LangSmith model-component evaluation is documented in `langsmith/evaluation_documentation.md`. No customer outcomes have been validated.

## Project map

- `research/` — sector evidence, opportunities, risks, and use cases.
- `data/` — reviewed public or synthetic data only; raw data stays local until reviewed.
- `dashboard/` — Tableau communication-layer documentation and publication details.
- `n8n/`, `langsmith/` — proof-of-concept and observability documentation.
- `cost_estimation/`, `feedback/` — assumptions, timeline, and Round 1 decision record.

## Local configuration

Copy `.env.example` to `.env` and set credentials locally when needed. Never commit `.env` or real credentials. Install the evaluation dependencies from `requirements.txt` only when preparing to run the LangSmith evaluation.

## Evidence and safety

The qualification workflow reports source-linked findings, explicit unknowns, and structural checks; people retain responsibility for eligibility and bid decisions. The company profile and workload examples are synthetic assumptions. The POC and evaluation do not establish compliance, production readiness, or business outcomes.

## Deliverables

The Round 1 dashboard deliverables are `dashboard/tender_opportunity_dashboard.twbx`, `dashboard/dashboard_metrics.csv`, and `dashboard/dashboard_documentation.md`. View the [Executive Opportunity Assessment on Tableau Public](https://public.tableau.com/app/profile/maximilian.kempa/viz/UnlockingPublicTenderOpportunities/ExecutiveOpportunityAssessment). Its metrics reflect the documented source periods and are not a live feed. A static [dashboard screenshot](dashboard/dashboard_screenshot.png) is included for reference.

### n8n Tender Qualification POC

Files: `n8n/workflow.json`, `n8n/qualification_prompt.txt`, `n8n/workflow_documentation.md`, and the recorded `n8n/execution_output.json`. The export specifies GPT-5-mini and does not embed credential values. To regenerate the minimized fixture, run `python scripts/prepare_ted.py --tender-demo-only`; this requires local `data/raw/TED_review_sample.json` and `data/raw/TED_IT_sector_overview.json`, which are excluded from the repository. The script uses these local files and makes no network requests. In n8n, import the workflow, assign an existing OpenAI credential to **AI Tender Qualification**, save, then select **Execute workflow**. The supplied execution record completed and requires human review. The minimized TED excerpt retains source provenance; the complete original notice and referenced documents were not independently reviewed.

Round 2 plans one working end-to-end MVP in n8n or LangGraph, optionally with a Streamlit or similar UI. It will build on the existing UC-02 workflow with tender selection, structured company evidence, simplified reference matching, targeted questions, reassessment, and human review. See [`poc/poc_documentation.md`](poc/poc_documentation.md).

Illustrative synthetic workload scenario: at 40 assessments per month, 45 minutes per manual assessment implies 30 staff hours monthly. Assuming 25 minutes per assisted assessment including human review, the scenario implies 13 hours 20 minutes of potential capacity released monthly. These are planning assumptions, not measured client data, observed time savings, or validated savings.

### LangSmith model-component evaluation

Ten synthetic cases completed for the GPT-5-mini model component with the POC prompt and message structure; this is not an end-to-end n8n evaluation. Results: 10/10 structurally valid outputs, 8/11 expected finding statuses matched (72.7%), mean execution time 28.79 seconds, and estimated API cost USD 0.05946815. The actual model version was `gpt-5-mini-2025-08-07`. Status agreement does not establish semantic correctness; the manual review and limitations are documented in `langsmith/evaluation_documentation.md`.

LangSmith EU tracing succeeded. See the [project overview](langsmith/project_overview.png) and [trace overview](langsmith/trace_overview.png). Trace inputs and outputs use synthetic cases.

PowerShell reproduction commands after configuring the ignored `.env` file:

```powershell
python -m pip install -r requirements.txt
python scripts/run_evaluation.py --validate-only
python scripts/run_evaluation.py
```

### Cost and timeline assessment

Round 1 planning documents: [cost analysis](cost_estimation/cost_analysis.md) and [proposed client timeline](cost_estimation/timeline_estimate.md). Cost scenarios are based on explicit planning assumptions and measured evaluation usage; they are not a validated client budget or ROI forecast. The two-week prototype and eight-week pilot are proposed client durations.
