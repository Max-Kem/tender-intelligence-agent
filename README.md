# AI Tender & Opportunity Intelligence Agent

An AI consulting capstone exploring transparent, human-reviewed tender qualification for the fictional Teuto Business Systems GmbH. The project tests whether an evidence-based assistant can release bid-management capacity without replacing human judgment. Company information and workload assumptions are synthetic; no client outcomes have been validated.

## Current status (4 December 2026)

The original Round 1 research, Tableau dashboard and n8n proof of concept are retained. The historical successful n8n execution used an earlier fixture version; the editorially cleaned fixture was not rerun in n8n or evaluated as that execution. See [POC documentation](poc/poc_documentation.md). The LangGraph/Streamlit MVP completed a live-search-to-decision-report demonstration using selected TED notice content and synthetic Company Knowledge V2. A fresh 12-case synthetic evaluation of the frozen MVP implementation completed but failed its acceptance gates. The system remains a local development prototype, not a production service or an eligibility certification tool.

The demonstrated case includes four service descriptions (including procedure context), three unresolved formal requirements, two potential formal reference candidates, seven company questions, three deferred tender clarifications, a partial company answer and a revision-2 human decision to defer pending clarification. The exported HTML report retains source limitations, response provenance and human decision authority.

The full offline suite last recorded **273 passing tests** on 4 December 2026. The final frozen evaluation recorded 12/12 structurally complete cases, 9/13 status matches and 5/7 expected question links; the original gate verdict is **FAIL**. Its original grounding score of 0/13 was caused by a scorer lookup defect. A separate audit verified 13/13 source citations and exact quotations, which does not establish semantic correctness. Two synthetic LangSmith traces were recorded as submitted and flushed, but their remote availability was not independently checked. See [MVP documentation](mvp_documentation.md) and the [evaluation review](mvp/evaluation/final/evaluation_documentation.md). Neither the demonstration nor evaluation establishes general model accuracy or realised staff savings.

## Run the MVP locally

From the repository root in PowerShell, create a virtual environment and local configuration if needed. Install the dependencies declared in the repository. Set the required OpenAI API credential in the ignored `.env` file; never commit credentials.

```powershell
python -m venv .venv
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# Set OPENAI_API_KEY in .env before running model-dependent actions.
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run mvp\streamlit_app.py --server.address 127.0.0.1
```

Use the existing environment instead of recreating it if already configured. See [MVP documentation](mvp_documentation.md) for workflow, configuration, source restrictions and failure handling, [model configuration](mvp/model_configuration.md) for provider settings, and [data sources](mvp/data_sources.md) for provenance.

### Employee workflow

1. **Discover opportunities:** explicitly search live TED for German software/IT tenders using controlled CPV service-area and publication filters. Results are ordered by publication date, not AI ranking. The local app offers a labelled snapshot recovery option after live retrieval failure; an empty valid result does not trigger fallback. Its expanded fixture requires separate publication clearance.
2. **Qualification:** select a notice, inspect exact retained excerpts, source coverage, screening and observed deadlines, and authorise the reviewed content before the separate model action. Compare against structured company evidence and project inventory; distinguish service relevance, delivery readiness, formal requirements and unknowns. Unresolved lot mapping stays unresolved.
3. **Clarifications:** review separate company and potential contracting-authority questions. Record scoped self-reported answers and reassess affected findings. Authority questions may be deferred until detailed procurement documents are reviewed; no automatic messages are sent.
4. **Human Review:** review the findings and record an explicit business decision and rationale for the current assessment revision. Download a local HTML Opportunity Decision Report. It makes no model call and is intended for authorised internal review, not automatic publication or bid approval.

The MVP uses a fixed synthetic company profile and an OpenAI Responses API model with typed outputs, deterministic validation and bounded semantic ID-mismatch recovery. Provider automatic retries and hosted tracing are disabled by default. Local execution does not mean model inference is local. No full procurement dossier ingestion, binding eligibility determination, autonomous bidding, production authentication or real client-data processing is provided. If a valid assessment cannot be produced, stop and use the manual process. Do not bypass source or evidence validation.

### Offline evaluation validation

The frozen synthetic evaluation package includes a no-network validation test for its runner:

```powershell
.\.venv\Scripts\python.exe -m unittest mvp.evaluation.final.test_final_runner -v
```

The full local suite last recorded 273 passing tests. Some historical regression modules depend on private captured outputs and are not included in the publication set, so the full local count cannot be reproduced from a clean public clone. Tests with injected providers do not constitute independent model evaluation.

## Consulting deliverables

| Document | Purpose |
|---|---|
| [Use case definition](use_case_definition.md) | Client hypothesis, scope, evidence rubric and acceptance targets |
| [MVP documentation](mvp_documentation.md) | Installation, architecture, demonstration and evaluation evidence |
| [ROI and risk assessment](roi_risk_assessment.md) | Conditional workload and investment scenarios, sensitivity, risk register |
| [EU AI Act assessment](compliance/eu_ai_act_compliance.md) | Intended-use classification, conformity readiness and AI literacy |
| [GDPR documentation](compliance/gdpr_documentation.md) | Intended operational data flow, safeguards and privacy readiness |
| [Strategic plan](strategic_plan.md) | Bounded discovery, supervised pilot, deployment gates and commercial roadmap |

The recommended business decision is a staged discovery and supervised pilot, conditional on quality, legal, security and economic gates, not immediate rollout. The central planning scenario estimates 19.5 assisted detailed qualifications/month, 34.1 released staff hours/month, EUR 17,930 one-time and EUR 601.25 monthly economic cost, with modeled ROI of -47.9% at 12 months and +21.4% at 36 months. These are scenario assumptions, not measured savings. See the ROI assessment for the complete model and conservative/upside cases.

## MVP Demonstration

- [MVP Demo Recording](https://drive.google.com/file/d/152-mkjzzsbvKpYDL1PVeAvdV2ajDsJt_/view?usp=sharing)
- [Final Executive Presentation](presentation.pdf)

## Project map

- `mvp/` — typed models, LangGraph engine, TED adapter, local UI, report generation, synthetic knowledge, technical evidence and evaluation.
- `tests/` — offline tests and regression coverage.
- `research/`, `data/`, `dashboard/` — Round 1 market evidence, reviewed public/synthetic data and Tableau executive communication.
- `n8n/`, `poc/`, `langsmith/`, `cost_estimation/` — retained Round 1 POC, model-component evaluation and historical planning evidence.
- `compliance/` — intended operational AI Act and GDPR assessments.

## Historical Round 1 artifacts

The Round 1 dashboard deliverables are `dashboard/tender_opportunity_dashboard.twbx`, `dashboard/dashboard_metrics.csv`, and `dashboard/dashboard_documentation.md`. View the [Executive Opportunity Assessment on Tableau Public](https://public.tableau.com/app/profile/maximilian.kempa/viz/UnlockingPublicTenderOpportunities/ExecutiveOpportunityAssessment). Its metrics reflect the documented source periods and are not a live feed. A static [dashboard screenshot](dashboard/dashboard_screenshot.png) is included for reference.

### n8n Tender Qualification POC

Files: `n8n/workflow.json`, `n8n/qualification_prompt.txt`, `n8n/workflow_documentation.md`, and the recorded `n8n/execution_output.json`. The export specifies GPT-5-mini and does not embed credential values. To regenerate the minimized fixture, run `python scripts/prepare_ted.py --tender-demo-only`; this requires local `data/raw/TED_review_sample.json` and `data/raw/TED_IT_sector_overview.json`, which are excluded from the repository. The script uses these local files and makes no network requests. In n8n, import the workflow, assign an existing OpenAI credential to **AI Tender Qualification**, save, then select **Execute workflow**. The supplied execution record completed and requires human review. The minimized TED excerpt retains source provenance; the complete original notice and referenced documents were not independently reviewed.
### LangSmith model-component evaluation

Ten synthetic cases completed for the GPT-5-mini model component with the POC prompt and message structure; this is not an end-to-end n8n evaluation. Results: 10/10 structurally valid outputs, 8/11 expected finding statuses matched (72.7%), mean execution time 28.79 seconds, and estimated API cost USD 0.05946815. The actual model version was `gpt-5-mini-2025-08-07`. Status agreement does not establish semantic correctness; the manual review and limitations are documented in `langsmith/evaluation_documentation.md`.

LangSmith EU tracing succeeded for this Round 1 model-component evaluation. See the [project overview](langsmith/project_overview.png) and [trace overview](langsmith/trace_overview.png). Trace inputs and outputs use synthetic cases. The final synthetic evaluation's trace status is described below and in its evaluation review.

PowerShell reproduction commands after configuring the ignored `.env` file:

```powershell
python -m pip install -r requirements.txt
python scripts/run_evaluation.py --validate-only
python scripts/run_evaluation.py
```

### Cost and timeline assessment

Round 1 planning documents: [cost analysis](cost_estimation/cost_analysis.md) and [proposed client timeline](cost_estimation/timeline_estimate.md). Cost scenarios are based on explicit planning assumptions and measured evaluation usage; they are not a validated client budget or ROI forecast. The two-week prototype and eight-week pilot are proposed client durations.

## Evaluation limits and data handling

Earlier frozen synthetic evaluations also failed their respective acceptance gates. A 12-case set completed 12/12 cases with 10/13 status matches and 6/7 expected question links. A separate 12-case set completed 11/12 cases; later scoring recorded 13/13 status matches and 7/7 expected question links, but its gate still failed because one optional ISO clause was omitted and the completion threshold was missed. The final 12-case set is distinct and also failed its frozen gates. These results are not general accuracy claims. The [final evaluation review](mvp/evaluation/final/evaluation_documentation.md) preserves its scores, manual review and scorer limitation. Its local record reports two synthetic LangSmith traces submitted and flushed; no remote read-back was performed, so this does not establish continuous observability.

The MVP transmits only content that passes its local source-review gate. Credentials, raw notices, private source reviews, diagnostic captures and actual client or personal data are excluded from this repository. Screenshots, videos, report exports and traces require their own content review before sharing. Traceability and passing tests do not establish full explainability, legal compliance or production security.
