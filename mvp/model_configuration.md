# MVP Model Configuration

The active local Streamlit MVP uses OpenAI's Responses API with model `gpt-6-luna` and `reasoning.effort=medium`. The provider requests typed structured outputs, sets `store=false`, and disables SDK retries. The bounded evaluation runner disables external LangSmith tracing before creating the provider. The interactive UI does not wrap model calls in a LangSmith tracer.

The candidate comparison reused the same synthetic tender and company fixtures, prompts, output schemas and validation rules as the GPT-5-mini development baseline. The baseline record did not explicitly store its reasoning-effort parameter; the candidate run records `medium`. This is not a fully isolated model-only benchmark.

The bounded comparison configuration reserved USD 0.05 and limited requests to four calls. Initial qualification could use at most two calls; one reassessment call was permitted only after a materially correct completed initial result. Automatic retries were disabled. The runner estimated standard-rate cost from returned token usage and preflighted each request against an upper bound that prices input bytes as tokens, reserves configured maximum output tokens, and includes a 10% regional-price buffer.

The official model page lists standard rates of USD 0.10 per million input tokens, USD 0.01 per million cached input tokens, and USD 0.50 per million output tokens. Reasoning tokens are included in output-token usage. EU regional processing may add 10%; the preflight budget accounts for this. Prices were checked on 2026-12-02. These are estimates, not account invoices. [Official GPT-6 Luna model reference](https://developers.openai.com/api/docs/models/gpt-6-luna).

## Synthetic development comparison

A three-call run completed initial extraction and semantic assessment in two calls, followed by one semantic reassessment call. The returned model was `gpt-6-luna` for all calls. Extraction used 1,592 input / 1,051 output tokens (8.48 s); semantic assessment used 6,065 input / 856 output tokens (6.26 s); reassessment used 6,315 input / 1,426 output tokens (11.24 s). Reasoning usage was 568, 478 and 1,058 tokens, already included in output tokens. Estimated standard-rate usage cost was USD 0.00306370; the conservative preflight reservation was USD 0.01806046 against the USD 0.05 cap. Calls used `store=false`, no retries and tracing disabled.

The five initial findings were service scope `insufficient_evidence`, reference count/date `unclear_requirement`, reference details `unclear_requirement`, insurance `insufficient_evidence`, and ISO 27001 `confirmed_gap`. Source excerpts matched the extracted requirements. Two reference records met count and date checks, while comparability, lot applicability and intended submission remained unresolved. The documented EUR 1.5 million insurance amount passed the EUR 1 million threshold; policy scope and current validity remained unproven. A documented negative ISO register supported a confirmed gap. The service-scope assessment did not add unstated staffing, concurrency, SLA or on-call requirements.

Generated questions included a company capacity question, an authority lot-applicability clarification and a company question about reference-submission intent. The latter omitted the separately extracted reference-detail requirement from its links. This was a question-linkage limitation.

A synthetic response said that two maintenance teams could be allocated but supplied no capacity document. It remained self-reported and partial; service scope stayed `insufficient_evidence`. However, reassessment removed documented and verified evidence links from an unrelated reference finding while leaving its status `unclear_requirement`. This material continuity defect means the run does not establish semantic reliability or MVP acceptance. The comparison used one synthetic development scenario, not held-out evaluation. Its raw captures are not part of the publication set.

## Dependency-aware reassessment evidence

A later three-call development run used a synthetic Lot A tender: two calls for qualification and one for reassessment. Per-call use was:

| Stage | Latency | Input tokens (cached) | Output tokens | Reasoning tokens |
| --- | ---: | ---: | ---: | ---: |
| Requirement extraction | 7.53 s | 1,592 (1,589) | 880 | 401 |
| Initial semantic assessment | 14.33 s | 6,058 (0) | 2,046 | 1,680 |
| Semantic reassessment | 3.73 s | 2,156 (0) | 331 | 235 |

Reasoning usage is included in output tokens. Estimated standard-rate cost was USD 0.00208499 for the initial run and USD 0.00038110 for reassessment, USD 0.00246609 total. The conservative preflight reservation was USD 0.01607793 against the USD 0.03 limit. These are estimates, not account invoices.

Initial statuses were service scope `insufficient_evidence`, reference count/date `unclear_requirement`, reference metadata `unclear_requirement`, insurance `insufficient_evidence`, and ISO 27001 `confirmed_gap`. No unsupported positive reference match was produced. A synthetic capacity response added a self-reported evidence link while the status remained insufficient; written capacity evidence was still absent. The other four findings preserved their statuses, rationales, evidence and source links exactly. Two revisions were retained and four questions remained open. This is one development case, not independent or held-out validation.

The insurance follow-up was narrowed to missing policy scope and current validity; it did not request the already-present coverage amount again. A reference-question template was also shortened to remove repeated requests for missing metadata; the recorded execution retained its original wording. These changes did not alter the recorded model outputs.

The synthetic company fixture changed between development comparisons. The original run recorded SHA-256 `8a856ed25c88d261ab72f59e066df8e38d4b46d2113a88079ac252cfd10e7b8b`; the later profile recorded `431d7b7465eb4f042f01b1fc474e197b6526b61f0afdc580f28af6ea84b7635c`. Its seven references had complete, partial and unknown metadata, plus explicit gaps and negative information. The earlier fixture contents were not retained for item-by-item comparison. Results from those runs therefore do not share identical company inputs.

The latest authored Company Knowledge V2 is a further synthetic enrichment; its contents and identity are described in [company knowledge documentation](fixtures/company_knowledge_documentation.md). Historical evaluation labels and results were not changed. Raw execution captures and private replay data are excluded from the public package.
