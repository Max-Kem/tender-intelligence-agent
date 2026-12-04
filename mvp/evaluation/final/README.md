# Final held-out synthetic evaluation

This is an isolated, write-once evaluation package. It reuses the existing qualification graph, workspace builder, session service, `scripts.run_mvp_evaluation` evidence/scoring functions, and the unchanged synthetic company profile. It does not change MVP source files.

## Frozen inputs

- `test_cases.json`: 12 new synthetic tender scenarios; no expected labels.
- `expected_labels.json`: 13 human-authored source-unit status expectations, seven recipient/category links, and the scoped-reassessment expectation. The runner never reads this file during model execution.
- `acceptance_criteria.json`: thresholds derived from `use_case_definition.md`.
- `reassessment_plan.json`: one synthetic company response, applied only after the initial assessment for SYN-F12-12.
- `freeze_manifest.json`: SHA-256 hashes of cases, labels, criteria, response plan, runner, focused tests, engine/session/scoring code and unchanged company fixture.

The matrix spans service fit, a German clause, a documented certification gap, insurance threshold and policy validity, contradictory support evidence, reference inventory limits, personnel evidence, unknown lot scope, active registration versus a missing submitted document, an explicit nonrequirement, date-only deadline handling, and reassessment with a separate unaffected revenue finding. All tender and company data are synthetic.

| Case | Frozen focus | Expected findings |
| --- | --- | --- |
| SYN-F12-01 | Custom software/database service fit; date-only deadline | `supported_match` |
| SYN-F12-02 | German application-maintenance scope | `supported_match` |
| SYN-F12-03 | Explicit LOT-A ISO 27001 requirement | `confirmed_gap` |
| SYN-F12-04 | Insurance amount below stated threshold | `confirmed_gap` |
| SYN-F12-05 | Conflicting continuous-support records | `insufficient_evidence`; company question |
| SYN-F12-06 | Reference count, recency and submission intent | `insufficient_evidence`; company question |
| SYN-F12-07 | Named personnel and PMP documentation | `insufficient_evidence`; company question |
| SYN-F12-08 | Unknown lot scope | `unclear_requirement`; authority clarification |
| SYN-F12-09 | Active registration versus a separately required extract | `supported_match` + `insufficient_evidence`; company question |
| SYN-F12-10 | German explicit ISO 9001 nonrequirement | No finding or gap |
| SYN-F12-11 | Insurance policy validity period | `insufficient_evidence`; company question |
| SYN-F12-12 | Staffing schedule plus independent revenue finding; scoped reassessment | `insufficient_evidence` + `supported_match`; response remains self-reported |

The response for SYN-F12-12 states an expected four-person allocation while explicitly noting that the requested schedule is unavailable. The frozen expectation is that the affected requirement remains unresolved and the separate revenue finding is preserved. This model-component suite does not assess TED fallback/network behavior or Streamlit interaction; those remain separate deterministic integration checks.

## Acceptance dimensions

The scorer records structural completion, status agreement, false `supported_match`, critical omissions, invented mandatory treatment, source-unit and evidence-link grounding, question category/recipient links, deadline precision, scoped reassessment continuity, latency, token usage, and buffered cost estimate. Coverage includes a no-requirement/direct-review case and one reassessment path. Broader failure handling, TED fallback/network behavior, UI interactions, and manual review remain separate acceptance work; status agreement is not semantic validation.

## Bounded model configuration

- GPT-6 Luna, medium reasoning; `store=False`; zero SDK retries.
- Hard maximum: 25 API calls (up to two per each of 12 cases and one reassessment semantic call).
- Reserved-cost limit: USD 0.20. The existing provider computes a conservative per-request reservation using its configured GPT-6 Luna input/output rates, a 10% buffer, actual serialized-input byte length as the input-token upper bound, and each stage's output-token ceiling. The run stops before a request that would exceed either cap. Output-only ceiling at the configured limits is USD 0.08305; the remainder covers reserved input usage. Actual usage cost is reported separately from reserved spend.
- Cases continue after an individual graph error unless the shared budget/call guard blocks further requests. No automatic retry is added by this runner.
- LangSmith tracing is off by default. `--trace-first-synthetic` permits only the first synthetic case's extraction and semantic traces, requires the existing `.env` key without displaying it, and accepts only the EU endpoint `https://eu.api.smith.langchain.com`. The runner forces generic SDK tracing variables off and passes synthetic-only metadata explicitly. Do not put real tender or company data in this evaluation.

## Prepare and verify offline

From the repository root in PowerShell:

```powershell
.\.venv\Scripts\python.exe mvp\evaluation\final\run_final_evaluation.py --validate-only
.\.venv\Scripts\python.exe -m unittest mvp.evaluation.final.test_final_runner -v
```

The first command validates the 12 workspaces, label separation, coverage matrix, 13 status denominator and seven question links. The frozen package already includes its manifest; do not rerun `--freeze` on this copy. When creating a new evaluation package, freeze the inputs before model execution. Offline tests inject a deterministic provider through all 12 graph paths, scoped response/reassessment and scoring; they make zero external requests. The tests use a temporary output directory beneath this folder and remove it afterward.

## Authorized execution commands

Run once, after review of the frozen manifest and with the locally configured synthetic-only LangSmith project if tracing is desired:

```powershell
.\.venv\Scripts\python.exe mvp\evaluation\final\run_final_evaluation.py --run
.\.venv\Scripts\python.exe mvp\evaluation\final\run_final_evaluation.py --score
```

Optional tracing for the first synthetic case only:

```powershell
$env:LANGSMITH_ENDPOINT = "https://eu.api.smith.langchain.com"
$env:LANGSMITH_PROJECT = "tender-intelligence-final-synthetic"
$env:LANGSMITH_TRACING = "false"
.\.venv\Scripts\python.exe mvp\evaluation\final\run_final_evaluation.py --run --trace-first-synthetic
.\.venv\Scripts\python.exe mvp\evaluation\final\run_final_evaluation.py --score
```

Keep `LANGSMITH_API_KEY` only in the local ignored `.env`; never paste or commit it. `--run` refuses to overwrite prior results/checkpoints. `--score` is offline. Evidence and checkpoints are written only below this directory. The final result is a synthetic model-component evaluation, not independent validation on live procurement data or proof of eligibility, compliance, production readiness, or business value.
