# Tender Intelligence — Round 1 n8n POC

**Status: one development case has a successful recorded execution.** The record documents an earlier fixture version; the current fixture has not been executed in n8n or included in a model evaluation. This is a bounded proof of concept for UC-02, not a production qualification service or an independent model benchmark. The complete original notice and referenced documents were not independently reviewed; check their contents and reuse terms before broader data use or live TED integration.

## Business objective and UC-02 scope

The workflow demonstrates AI-assisted review of a tender excerpt against a synthetic company profile. It separates service relevance from formal selection criteria, summarizes evidence and unknowns, and prepares findings and questions for human review. It does not decide whether to bid, certify eligibility, or provide legal or compliance advice.

Teuto Business Systems GmbH is a fictional German software services company. The profile's company size, revenue, capabilities, references and business ambitions are synthetic scenario inputs, not verified client facts.

## Inputs and source provenance

The workflow embeds the minimized fixture for TED notice `825498-2026` and the fictional Teuto profile. The fixture is synchronized with `data/processed/tender_demo.json`. It contains:

- R1 and R2: notice-level service-scope statements about maintenance and support for three database-based web applications.
- R3: a reference-project selection criterion, including one to three comparable contracts performed or begun within the preceding three years, with stated reference details.
- R4 and R5: personnel-qualification and liability-insurance self-declarations required with the offer.
- A date-only submission deadline and snapshot-relative status, source pointers, criterion-level provenance, and explicit limitations.

The detailed-review source contained nine criterion entries: three unique texts, each repeated three times. The fixture deduplicates these into three criteria while preserving source-position provenance. Positions do not establish criterion-to-lot mappings. Lot applicability remains unverified, and the referenced tender documents are not included. The fixture does not claim the three applications must be delivered concurrently.

## Four-node workflow

1. **Manual Trigger** — starts a run on demand.
2. **Prepare Qualification Input** — supplies the embedded tender fixture and explicitly synthetic company profile to the model node; it performs no external data retrieval.
3. **AI Tender Qualification** — sends separate system and user messages to the native n8n OpenAI Responses API node. It requests one JSON-object response and has no tools enabled.
4. **Qualification Output** — extracts parsed JSON objects or JSON strings from nested response content; checks required fields and verifies exactly one finding per fixture statement with the correct ID, type and allowed status. It attaches source provenance, fixture limitations, deadline information, deterministic checks and available model metadata. Invalid or absent model output is returned with an explicit error status.

## Model configuration and reproduction

The final export specifies **GPT-5-mini** (`gpt-5-mini`) in the OpenAI node, type version 2.1. It requests JSON Object output, sets `store: false`, and enables no built-in tools. The export contains no account credential binding. Assign an authorized OpenAI credential locally after importing; never add credentials to the export.

To reproduce the run:

1. Import `n8n/workflow.json` into a compatible n8n instance.
2. Assign an existing OpenAI credential to **AI Tender Qualification** and save the workflow.
3. Execute the manual trigger and inspect **Qualification Output** against the fixture and source pointers.

The fixture can be rebuilt from local TED extracts with `python scripts/prepare_ted.py --tender-demo-only`; the workflow's embedded copy should then be checked against the generated fixture. Runtime behavior depends on the target n8n version and credential configuration. No LangSmith instrumentation is implemented.

## Assessment statuses and oversight

Each finding uses one of four labels: `supported_match` (relevant supplied information, not verified eligibility), `confirmed_gap` (supplied information explicitly establishes non-fulfilment), `insufficient_evidence` (available company evidence establishes neither a match nor a gap), or `unclear_requirement` (the tender wording or scope is ambiguous or incomplete). Missing evidence alone never means non-fulfilment. The output requires human review; people must verify the source tender, evidence, deadline and lot applicability and retain all bid and eligibility decisions.

## Validation layers and observed results

Three types of information must be kept separate:

- **Structural validation:** the Code node checks JSON shape, required fields, IDs, types, status values, finding cardinality and question count. Passing these checks does not establish that an assessment is factually or semantically correct.
- **Precomputed deterministic information:** the fixture and preparation process supply source provenance, the date-only deadline and its relation to the 2026-11-27 snapshot, and unresolved reference-threshold checks. These are not model judgments.
- **Semantic model assessment:** the model compares the supplied text and profile. Its judgments remain unverified suggestions for a human.

The retained execution output records status `assessment_ready_for_human_review` and findings for R1-R5. In that run, R1 was `supported_match`; R2-R5 were `insufficient_evidence`. The output requires human review. Model metadata is empty and no token usage or cost was captured, so execution cost cannot be reported. See the [execution output](execution_output.json) and [execution screenshot](execution_screenshot.png). The screenshot shows a generic Personal workspace label; no credentials are visible.

During development, the original fixture omitted selection criteria because lot mapping was uncertain. The revised fixture retains three deduplicated criteria with provenance while explicitly leaving lot mapping unverified. In the single development case, GPT-4o-mini matched 3 of 5 expected status classifications and GPT-5-mini matched 5 of 5; GPT-5-mini was selected for this Round 1 POC. These results describe one case, not an independent benchmark, do not establish general model accuracy, and are distinct from the actual output classifications recorded above.

## Known Limitations and Future Improvements

- The initial specification did not define who should receive follow-up questions. This was a specification gap, not a demonstrated model instruction-following failure. A complete product should distinguish `company_questions` from `tender_clarification_questions`.
- Link each question to the relevant requirement and identified information gap. Allow company answers to be added as evidence and support a subsequent reassessment.
- Lot mapping remains unverified. The excerpt also does not establish whether the three applications require concurrent delivery; the workflow must not assume that they do.
- Missing evidence must never automatically imply non-fulfilment. Keep unknowns and evidence gaps explicit for human review.
- Structural JSON validation does not establish semantic correctness. A fuller implementation should add semantic consistency checks, such as checking that conclusions and questions are supported by cited requirements and identified gaps.
- Improve model metadata and token-usage capture so the model identifier, available usage data and execution cost can be reviewed. The supplied execution output contains no usage or cost values; none are estimated here.

## Privacy and source limitations

The fixture omits contact fields, external document links, and unrelated metadata. Pattern checks cannot establish that every free-text risk has been removed. The complete original notice and referenced documents were not independently reviewed; their requirements and reuse conditions must be checked before broader data use or live TED integration.
