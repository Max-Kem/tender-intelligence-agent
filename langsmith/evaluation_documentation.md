# Tender Qualification Evaluation

**Status: executed; publication approved by the user on 2026-11-30.** All 10 synthetic cases completed with valid output structures and successful LangSmith EU traces. The user confirmed that the visible email address was removed from the screenshot before approval.

## Purpose and evaluation boundary

This evaluation measures the existing **GPT-5-mini qualification model component** against ten synthetic tender and supplier scenarios. The runner uses the system prompt and user-message template embedded in the final `n8n/workflow.json`, verifies that the system prompt matches `n8n/qualification_prompt.txt`, and requests the same JSON-object response format with `store: false` and no tools.

This is not end-to-end n8n evaluation. It does not execute the four n8n nodes, n8n Code-node behavior, manual-trigger path, credential assignment, or Tableau/dashboard components. The runner separately performs structural JSON and statement-coverage checks on the returned model response.

## Setup

The project dependencies are listed in the repository `requirements.txt`:

- `openai` for the OpenAI Responses API.
- `langsmith` for supported OpenAI client tracing. The LangSmith OpenAI wrapper supports Responses API tracing in versions 0.3.16 and later.
- `python-dotenv` to load the ignored local `.env` file.

Copy `.env.example` to `.env` if needed. Set `OPENAI_API_KEY`, `LANGSMITH_API_KEY`, and `LANGSMITH_TRACING=true`. The evaluation project is `tender-intelligence-round1` and uses the LangSmith EU endpoint `https://eu.api.smith.langchain.com`; the example configures both values. Keep project and endpoint settings consistent with the LangSmith workspace region. The runner does not display or write credentials. `.env` is ignored by Git; verify with `git check-ignore -v .env`.

The LangSmith `wrap_openai` wrapper records the OpenAI Responses API call as a trace. The runner also creates one parent trace per case, so actual messages, model output, elapsed time, usage, errors and a trace ID can be reviewed in the configured LangSmith project. Expected statuses and rationales are never passed to the model or included in trace inputs.

The official GPT-5-mini model page currently marks the model as deprecated. The evaluation keeps the POC's specified model unchanged; availability must be confirmed in the user's OpenAI project. If the API rejects it, do not silently substitute a different model—record the blocker and obtain approval for a configuration change.

## Test cases and expected answers

`test_cases.json` contains exactly ten synthetic, English-language scenarios with identifiers `SYNTH-IT-01` through `SYNTH-IT-10`. No real procurement notice, supplier record, personal data, or contact information is used. Each test case contains:

- `model_input`: tender fixture and fictional company profile sent to the model.
- `expected`: finding status by statement ID and a short pre-execution rationale, used only by the local evaluator after the response.

The scenarios cover clear alignment; insufficient capacity evidence; explicit capability mismatch; absent reference records; suitable private-sector references; explicitly unsuitable reference evidence; missing personnel self-declaration evidence; liability-insurance evidence; ambiguous requirement/lot applicability; and a service scope without an explicit reference or certification criterion. Across the cases, expected labels cover `supported_match`, `confirmed_gap`, `insufficient_evidence`, and `unclear_requirement`.

Expected labels are reviewable hypotheses for this small test set, not legal eligibility determinations. In particular, absence from a supplied profile is expected to map to insufficient evidence unless the synthetic input explicitly establishes non-fulfilment.

## Methodology

For each case the runner:

1. Builds the two messages from the exact workflow template, substituting only the case fixture and synthetic profile.
2. Makes one GPT-5-mini Responses API call with JSON-object output, `store: false`, no tools, and SDK retries disabled.
3. Records model output, response identifier, trace ID, elapsed request time, and reported usage where available. It continues with the next case if one fails.
4. Checks JSON validity, required output fields, one finding per input statement, IDs and types, allowed status values, question-array limits, and the required human-review flag.
5. Compares each actual finding status with the separate expected status and records the expected rationale for later review.

The principal quantitative metric is finding-status agreement: matching expected statuses divided by all expected statement statuses in the full test set. Invalid outputs or failed calls do not add correct matches. The runner also reports structurally valid/completed cases, per-case elapsed time, token counts, estimated cost and errors. This metric measures only the predeclared labels, not the completeness or quality of explanations. No second model is used as judge; people must manually review semantic quality, evidence citations, rationales and questions.

### Token usage and cost estimate

The runner records Responses API `input_tokens`, `input_tokens_details.cached_tokens`, `output_tokens`, `output_tokens_details.reasoning_tokens`, and `total_tokens` where returned. Cost is estimated from token usage using standard GPT-5-mini rates checked on **2026-11-30**: $0.25 per million uncached input tokens, $0.025 per million cached input tokens, and $2.00 per million output tokens. The estimate applies the corresponding input rates to uncached and cached input subsets. Reasoning tokens are reported separately for analysis but are already included in `output_tokens`; they are not counted a second time. If cached-token detail is absent, the runner explicitly assumes zero cached tokens for the estimate and records that assumption. These are estimates from published rates, not account invoices; billing settings, discounts, taxes and provider-side adjustments may differ.

Pricing source: [OpenAI GPT-5-mini model page](https://developers.openai.com/api/docs/models/gpt-5-mini). OpenAI documents reasoning tokens as part of output usage and exposes their count in `output_tokens_details`: [Reasoning models guide](https://developers.openai.com/api/docs/guides/reasoning). LangSmith tracing implementation reference: [LangSmith `wrap_openai`](https://reference.langchain.com/python/langsmith/wrappers/_openai/wrap_openai).

## Reproduction

Run these commands in PowerShell from the repository root after configuring the ignored `.env` file:

```powershell
python -m pip install -r requirements.txt
python scripts/run_evaluation.py --validate-only
python scripts/run_evaluation.py
```

The first runner command is offline and makes no API calls. The second command makes ten paid model requests and sends synthetic test inputs and outputs to LangSmith. Each case uses a single attempt; the runner disables automatic OpenAI SDK retries and continues after case-level failures.

The runner writes actual per-case data to `evaluation_results.json` and regenerates `evaluation_summary.md`. Trace IDs are stored for successful calls and API failures when the parent trace was created. The runner itself does not grant publication approval; the user's approval of the reviewed LangSmith evaluation artifacts is recorded above.

## Results and limitations

The recorded run completed **10/10 cases** with valid JSON output structures. The model matched **8 of 11 expected finding statuses (72.7%)**. Mean execution time was **28.79 seconds** per case and estimated total API cost was **USD 0.05946815**. All ten responses reported model version **`gpt-5-mini-2025-08-07`**. LangSmith EU tracing succeeded for all ten calls. The run is recorded in `evaluation_results.json`; the screenshots show the project and trace overviews.

- [LangSmith project overview](project_overview.png)
- [LangSmith trace overview](trace_overview.png)

### Manual review findings

- **TC02/R1 and TC08/R1:** Both expected `supported_match` but returned `insufficient_evidence`. These are conservative mismatches; status definitions and expected labels need refinement.
- **TC05:** The response asks a redundant clarification about private-sector references even though the tender explicitly accepts them.
- **TC09/R1:** The expected `unclear_requirement` status was returned as `insufficient_evidence`, treating unclear tender applicability as missing company evidence.
- **TC10/R1:** The status matched the expected `supported_match`, but the model still asked for at least two reference projects although the synthetic tender contained no reference requirement.

Across 11 findings, six were classified as `insufficient_evidence`; zero actual `supported_match` labels contradicted the original expected labels. Unknowns can be useful when they preserve uncertainty and avoid invented eligibility claims. However, status agreement alone does not establish semantic correctness: TC10 matched its expected status while producing an unsupported follow-up question. These observations come from this small synthetic evaluation and do not establish general model performance. Separating `company_questions` from `tender_clarification_questions`, with each linked to a requirement and evidence gap, remains a Round 2 implementation improvement.

The GPT-4o-mini versus GPT-5-mini development comparison documented in `n8n/workflow_documentation.md` used one development case. The LangSmith evaluation used ten separate synthetic test cases; its results are not additional trials of that comparison.

Ten hand-authored synthetic cases are too small and narrow to establish general model accuracy. Expected labels encode human assumptions and may require revision, as illustrated by TC02 and TC08. Status agreement cannot show that conclusions are well supported, complete, fair, or legally correct. Structural validation cannot establish semantic correctness. The model component is evaluated outside n8n and may differ in behavior from the full workflow runtime.

LangSmith is an observability system: traces help inspect the recorded request, response, usage and execution path. They do not expose or prove the model's internal reasoning, establish why a prediction was made, validate correctness, or replace human review. Although these fixtures are synthetic and sanitized, traces contain full prompts and outputs; apply suitable LangSmith project access controls and retention settings.
