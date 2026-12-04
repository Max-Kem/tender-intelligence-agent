# Tender Intelligence MVP Documentation

## Purpose and status

The local MVP explores procurement discovery, source-grounded tender qualification, clarification questions, reassessment, and human review for the fictional Teuto Business Systems GmbH. It is a development prototype. It does not make bid/no-bid decisions, provide binding eligibility or compliance certification, or submit bids. No production readiness or client business outcome has been established.

**Current status (4 December 2026):** A manual end-to-end live TED demonstration was completed on 4 December 2026, using a real notice and synthetic Company Knowledge V2. The operator searched, reviewed and authorised selected source excerpts, completed qualification, recorded a partial personnel-declaration response, reassessed the affected finding, recorded a human decision to defer pending clarification, and exported the current revision as a local HTML Opportunity Decision Report. A separate 12-case fresh synthetic evaluation of the frozen implementation completed and failed its acceptance gates. This demonstrates workflow execution, not general semantic reliability, production readiness, eligibility or client outcomes. The final evaluation's two synthetic LangSmith traces are recorded as submitted and flushed; remote availability was not independently checked.

## Run locally

Use the project virtual environment. From the repository root, create it if it does not already exist, copy `.env.example` to `.env` if needed, and set the OpenAI API credential locally (`OPENAI_API_KEY`). Do not overwrite an existing credential file. Then install the repository dependencies and launch the app:

```powershell
# First-time setup only (skip existing environment / configuration):
python -m venv .venv
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# Set the required credential in .env before model calls.
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run mvp\streamlit_app.py --server.address 127.0.0.1
```

The local UI exposes the supported discovery, qualification, response/reassessment, and human-review services. Model requests require a locally configured `.env`; the file is ignored by Git. Never put credentials in fixtures, screenshots, traces, or source control.

## Architecture

- `mvp/models/` defines validated tender, source, company evidence, assessment, session, and revision records.
- `mvp/engine/` builds source-unit extraction inputs, validates model output, applies deterministic checks, constructs semantic context, assembles findings, and enforces source coverage.
- `mvp/ted/` contains the bounded TED Search API adapter, normalization, and content review/transmission gate.
- `mvp/session_service.py` manages questions, self-reported responses, dependency-aware reassessment, revision history, and human review.
- `mvp/report.py` creates a deterministic, self-contained HTML decision report from the current assessment revision and explicit human decision.
- `mvp/streamlit_app.py` presents the local workflow while delegating decisions and validation to the services.
- `mvp/fixtures/synthetic_company_knowledge_v2.json` is the fixed active synthetic company profile; V1 remains for historical tests. `mvp/evaluation/` contains development and historical evaluation data.

The OpenAI provider uses the Responses API with `gpt-6-luna`, medium reasoning, structured outputs and `store=false`. Provider automatic retries remain disabled. The semantic stage now permits at most one explicit corrective call for a requirement-ID mismatch; it uses the same canonical requirement set and must pass full validation. Other validation errors do not trigger this recovery, and extraction is not repeated. Current configured behavior and observed development runs are documented in [`mvp/model_configuration.md`](mvp/model_configuration.md). LangSmith automatic tracing is disabled in the MVP runners.

## Data handling and review boundaries

The live TED adapter is bounded to an overview search and selected-notice retrieval; it does not bulk-ingest notices or download linked documents. Normalization uses an allowlist and retains provenance, field coverage, date precision, and uncertain lot applicability. Missing selection criteria do not establish that no requirements exist. See [`mvp/data_sources.md`](mvp/data_sources.md).

Live tender text is denied model transmission by default. On the Qualification page, the local operator can inspect the selected notice identity and source link, every retained excerpt and its provenance, the proposed model-bound payload, screening results, coverage limits, deadline observations, and lot applicability. The operator must separately confirm review of the content and notice-specific processing terms; unresolved restrictions or screening flags keep the source blocked. Confirmation creates a private, content-bound record under the local temporary directory, limited to the exact notice and retained content for qualification. The UI then requires a separate **Start qualification assessment** action. Authorization is rechecked before assessment and reassessment, and changed or unreviewed content remains blocked. The record does not authorize publication, linked documents, other notices, future retrievals, or external tracing. This single-user local prototype has no authentication or role-based access control; it assumes the operator is authorized to perform the review. Source-specific privacy, third-party-rights, confidentiality, and reuse questions still require human judgment. The reviewed Round 1 snapshot is historical; its deadline is not represented as currently verified.

Ordinary answers submitted through the session service are self-reported; they are not automatically promoted to documented or verified evidence. Conflicting and partial responses remain visible. Findings distinguish service relevance, delivery capability, evidence sufficiency, confirmed gaps, and unclear requirements. Human review remains necessary.

## Employee workflow and decision report

The normal UI starts at live TED search with the active Teuto Business Systems GmbH V2 profile fixed. It does not expose synthetic tender scenarios, the V1 profile, or reviewed XML as employee source selections. Injected-provider regression tests retain those technical paths. A reviewed historical snapshot is offered as a labelled recovery option only after live retrieval fails; a valid empty search does not trigger fallback. Filter changes preserve the current assessment until the employee explicitly runs a new search, which warns that it will clear the selected notice and related session state. Selecting another notice likewise warns before retrieval replaces the loaded assessment.

For a live notice, the operator reviews the exact retained source excerpts, screening results, provenance, source coverage, deadline observations, lot applicability, and proposed model-bound content. This notice-specific content review and processing authorization remain separate from the Start qualification action. Changed, blocked, or unreviewed content remains denied. Search results show publication date and observed deadlines; an ACTIVE TED status does not establish that the submission period remains open. Qualification distinguishes an observed source deadline from a normalized applicable deadline.

Qualification findings separate what the source asks, service relevance, delivery readiness, supporting evidence, linked-but-not-supporting records, and remaining unknowns. Distinct service descriptions retain their own scoped readiness questions. Deadline observations with identical values are displayed once while their source locations remain available; an observation is not labelled a confirmed applicable deadline without source mapping. Company questions, partially answered company questions, open authority clarifications, and clarifications deferred for source review are shown separately. Deferred clarifications are not authority requests.

The Human Review page derives a non-binding next-step suggestion from source coverage, findings, and open questions. A human must select one of three business decisions and enter a rationale; no choice is preselected. Synthetic demonstration provenance is derived from the loaded company/source metadata. The record is bound to the exact assessment revision. A later reassessment makes earlier review historical and requires a new current review. Once the current revision has an explicit decision, the employee can download a self-contained, print-friendly HTML Opportunity Decision Report. It includes the tender source, observed versus confirmed deadline status, findings and evidence, references listed once by project with evidence shown separately, outstanding company actions and deferred authority clarifications (not a ranked priority list), self-reported answers beside affected findings, reassessment changes, next-step reasoning, and the reviewer decision. A technical audit appendix retains record identifiers; some evidence descriptions and history entries also display technical identifiers. The report is escaped, contains no scripts or remote assets, makes no provider request, and is offered for authorized internal use. It does not authorize redistribution of source content or a bid.

The normal interface uses live TED as the primary path; the reviewed snapshot is a recovery option after a live retrieval failure. Search or qualification is never run during ordinary navigation. Source authorization remains enforced by the backend, independently of Streamlit widget state. The HTML report is generated from the current result and revision and is unavailable after failure, stale review, or absent human decision. Synthetic-data disclosure remains in the secondary **About this prototype** area and in underlying provenance.

## Demonstration and evaluation status (4 December 2026)

### Live demonstration

A manual live demonstration used TED notice 825498-2026 with synthetic Company Knowledge V2. The source was retrieved at 23:04 UTC on 3 December 2026 (00:04 CET on 4 December). The observed submission deadline is 12 January 2027 at 12:00 UTC+01:00; its applicable lot and current validity are not established by retained fields. The complete tender documents and attachments were not reviewed. This is a development example, not an unseen evaluation case.

| Workflow step | Recorded result |
|---|---|
| Discovery and source review | Live TED search, selected notice, and explicit source review before model processing |
| Initial qualification | Four service-scope descriptions, including procedure context, and three formal requirements; the requirements remained unclear with insufficient conditional company evidence |
| Reference matching | Two potential formal candidates and three unique related project records; none was represented as a submitted or certified comparable reference |
| Clarifications | Seven company questions and three potential authority clarifications deferred pending source review |
| Reassessment | One partial self-reported answer about personnel-declaration preparation; revision 2; one finding affected and six preserved according to the interface; no status changes |
| Human review and report | A bid manager recorded a decision to defer pending clarification; the current revision was exported as a local HTML Opportunity Decision Report |

The partial answer does not establish that the personnel declaration is complete. No confirmed mandatory gap was recorded, but this does not establish eligibility. The recorded demonstration does not establish current deadline validity, semantic reliability across notices, staff-time savings, or client outcomes. The report is intended for local internal review and is not an automatically publishable artifact.

### Application and safety behaviour

The interface presents live TED search as the primary path and offers the historical snapshot only after a live retrieval failure. A valid empty search does not trigger fallback. Search, retrieval, qualification and reassessment require explicit user actions; ordinary navigation does not call providers. Changing a selected notice warns that the current assessment will be replaced. The employee workflow uses Company Knowledge V2; synthetic tender and reviewed XML options are limited to development/test paths.

Before model processing, a live source must pass the local content-review and transmission gate. The operator can inspect the exact proposed payload, provenance, screening results, coverage, deadline observations and lot applicability. Source authorization is bound to content and is rechecked before qualification and reassessment. It does not authorize linked documents, other notices, future retrievals, hosted tracing, or publication. Pattern screening is not comprehensive privacy or rights clearance. The single-user prototype has no authentication or role-based access control.

Qualification separates service relevance, delivery capability, formal requirements, supporting evidence, linked-but-not-supporting records and unknowns. The source text and lot applicability remain explicit. Missing fields do not establish absence of requirements. User responses remain self-reported; conflicting or partial responses are preserved. Reassessment reuses normalized requirements and preserves unaffected findings. Company questions and authority clarifications have separate recipients. There is no autonomous bid/no-bid decision, binding eligibility or compliance certification, or bid submission.

Human review requires a human-selected decision and rationale tied to the current assessment revision. A later reassessment makes a previous decision historical. The local HTML report includes the selected source, findings, evidence, reference inventory, open actions, responses, revision changes and human decision. It is self-contained, escaped, has no scripts or remote assets, and makes no model call. Report output does not authorize redistribution of source material.

### Technical controls and limitations

The OpenAI provider uses the Responses API, `gpt-6-luna`, medium reasoning, structured outputs, `store=false`, and disabled automatic retries. External LangSmith tracing is disabled by default. The semantic stage permits at most one corrective call for a requirement-ID mismatch, using the same canonical requirement set; all structural and evidence validation still applies. Other validation failures do not trigger a retry, and extraction is not repeated. See [model configuration](mvp/model_configuration.md).

Constraint matching keeps revenue, insurance, headcount, service capacity and project value separate. Insurance amount, policy scope and validity remain distinct. Reference count, recency, semantic comparability, metadata and submission intent are separate checks; candidate inventory does not establish intended submission. Explicit nonrequirements remain nonblocking, while omitted material obligations, invalid provenance and unknown lot applicability remain guarded. General procedure context and estimated volumes do not become formal criteria without source support.

The ordinary UI uses live TED; a historical snapshot is a recovery option after live retrieval failure. The expanded local snapshot fixture is not included in the proposed public file set pending notice-specific publication review, so snapshot fallback will be unavailable in a release copy until that fixture is cleared. Snapshot dates are historical observations, not currently verified deadlines or procedure availability. The complete source notice and referenced documents were not independently reviewed. See [data sources and limitations](mvp/data_sources.md).

An optional local technical adapter can process a previously retrieved TED eForms XML file for regression and selected-lot projection. It is not exposed as a normal employee source choice and does not perform a new retrieval. XML, projection, retrieval timestamp and content-bound authorization remain local. New XML-derived content is not automatically cleared for transmission or publication.

### Recorded verification

The last recorded full local offline suite result is **273 passing tests** (4 December 2026); it was not rerun for this release review. Some regression modules depend on private captured outputs and are not included in the proposed public set, so that full count cannot be reproduced from a clean public clone. The published evaluation package has its own offline runner test. Injected-provider tests do not establish fresh model correctness, live TED availability, browser-rendered visual acceptance, or production readiness. No independent real-notice evaluation has passed the frozen acceptance thresholds.

The user-facing clarifications use stable question IDs, concise English titles and readable question text while preserving the original source requirement and provenance in details. Report revisions compare the actual structured finding and evidence fields. UI tests cover question attribution and the white-card styling. These are implementation characteristics, not evidence that all generated questions are semantically complete.

### Synthetic evaluation history

The frozen synthetic evaluations are separate datasets with separate expected labels. Their original scores and failed gates are retained:

| Evaluation | Structural completion | Status agreement | Expected question links | Additional finding and verdict |
|---|---:|---:|---:|---|
| Initial 12-case set | 11/12 | 2/13 | 4/7 | One critical omission; frozen gate **FAIL**. A separate date-only check later passed 1/1; the original result was not overwritten. |
| Independent 12-case set A | 12/12 | 10/13 | 6/7 | Zero false supported matches and zero critical omissions; two extra links; **FAIL**. |
| Independent 12-case set B | 11/12 | 13/13 after separate offline scoring correction | 7/7 after separate offline scoring correction | One optional ISO clause omitted and completion target missed; corrected date-only check 1/1; **FAIL**. Labels and execution results were preserved. |
| Final frozen 12-case set | 12/12 | 9/13 (69.23%) | 5/7 (71.43%) | Original grounding 0/13 is an invalid scorer result; separate citation audit 13/13. Zero critical false supports, critical omissions or invented mandatory clauses; deadline 1/1 and scoped reassessment checks passed. Overall **FAIL**. |

The final run used 24 GPT-6 Luna calls at medium reasoning. Mean model-call latency was 2,644.91 ms; recorded estimated usage cost was USD 0.00850124 (EU-buffered), with USD 0.10910262 reserved. Usage was 44,299 input tokens, 6,597 output tokens including 3,952 reasoning tokens, and 12,034 cached input tokens. The evaluation contained 12 synthetic cases, below the stated 20-case target, and is not evidence of real-tender performance or business value.

The original final-evaluation grounding score is invalid because the scorer tests a source-unit string against a mapping keyed by `(excerpt_id, source_unit_id)` tuples. A separate audit verified 13/13 valid source/unit IDs and exact quotations. That checks citation integrity only, not whether all source meaning was assessed. Independent review identified four status mismatches, two missing expected question links and three extra target links; the frozen labels and scores remain unchanged. The case-level review is in [the final evaluation documentation](mvp/evaluation/final/evaluation_documentation.md).

The final local record marks two synthetic LangSmith traces as submitted and flushed to the EU endpoint. There was no remote read-back, so hosted availability was not independently verified. Earlier EU tracing attempts failed TLS verification; verification was not bypassed.

For the first independent evaluation set, 24 model calls completed 12/12 cases with 10/13 status matches and 6/7 links. Its estimated buffered evaluation cost was USD 0.00877712; a separate two-call live qualification estimate was USD 0.00579513. An optional synthetic-only trace attempt failed certificate verification. The second set recorded 26 GPT-6 Luna calls across three source-acceptance calls and 23 synthetic evaluation calls; estimated buffered usage was USD 0.01492755 with USD 0.12571229 reserved against a USD 0.40 limit. Its LangSmith TLS check failed and no trace was submitted.

An earlier synthetic development comparison used one tender/company scenario and three GPT-6 Luna calls: two for initial qualification and one for reassessment. Its source quotations matched the synthetic tender. Initial statuses were service scope `insufficient_evidence`, reference count/date `unclear_requirement`, reference details `unclear_requirement`, insurance `insufficient_evidence`, and ISO 27001 `confirmed_gap`. The EUR 1.5 million amount passed a EUR 1 million insurance threshold check; policy scope and validity remained unproven. A self-reported capacity response did not supply documentary evidence. Reassessment removed documented/verified evidence links from an unrelated finding while leaving its status unchanged, a material continuity defect. Later offline replay corrections preserve unaffected findings, but this single scenario is not independent validation.

A separate four-call development batch recorded 20/20 automated checks for an XML-derived selected-lot path, four requirements, five verbatim quotes and two potential reference candidates. Its source-identity check was null and semantic review remained pending; the checks alone do not establish correctness. Recorded total latency was 24.601 seconds, with 17,826 input and 2,758 output tokens; estimated usage cost was USD 0.0031616. It used `store=false`, no retries, no hosted tracing and verified TLS.

Earlier source-path tests also exposed failure boundaries: one snapshot attempt stopped before semantic assessment because the service-context coverage guard failed; a separate live notice returned findings with unresolved lot applicability and was not considered a useful qualification. Persisted quote/unit checks passed in some later runs, but that does not retroactively validate earlier records or establish semantic completeness. Fresh live qualification, fallback behavior, source coverage and model quality remain distinct acceptance dimensions.

### Data and reuse limits

The reviewed snapshot is dated 2026-11-27, and its observed deadline is historical. The expanded MVP fallback contains additional notice fields beyond the Round 1 minimized fixture; notice-specific restrictions and third-party rights were not independently resolved. The complete original notice and linked procurement documents were not reviewed. Publication suitability of the expanded fallback therefore requires separate review. General reuse descriptions do not resolve personal-data, confidentiality, third-party-rights or notice-specific restrictions.

The demonstration used synthetic company records. A real deployment would require authorized company data, retention rules, provider and transfer review, access controls, security operations, user training, and a supervised pilot. Compliance assessments are preliminary and do not constitute legal clearance. The prototype is not production-ready.

## Streamlit workflow and optional reviewed XML

The local interface entry point is `mvp/streamlit_app.py`. Launch it from the repository root with:

```powershell
.\.venv\Scripts\python.exe -m streamlit run mvp\streamlit_app.py --server.address 127.0.0.1
```

The light theme uses a slate workspace (`#E2E8F0`), white surfaces, navy text/sidebar (`#142C42`), teal primary actions (`#087F8C`), and slate body text (`#334155`). Theme tokens are configured in `.streamlit/config.toml`; the app applies minimal sidebar and heading styling.

The dark-navy sidebar displays **Tender Intelligence**, its subtitle, and four workflow stages. The ordinary app shows live TED search only; the reviewed snapshot recovery appears after a live retrieval failure. Synthetic tender and reviewed XML choices are not displayed to employees. Company Knowledge V2 is fixed, and the secondary **About this prototype** text identifies the profile and evidence as synthetic. Startup and navigation make no external requests. Search, retrieval, qualification and reassessment require explicit actions. Reassessment reuses extracted requirements; a response that does not change model inputs is recorded without claiming an AI reassessment. A failed reassessment retains the previous completed findings and reports the failure.

Human review requires an explicit decision and rationale tied to the current revision. A current-revision decision enables the downloadable HTML report; a stale review, failed assessment or missing decision does not. Report creation is local and does not call the model provider.

Reviewed XML is optional. Configure `TEUTO_REVIEWED_XML_PATH`, `TEUTO_REVIEWED_XML_PROJECTION_PATH`, `TEUTO_REVIEWED_XML_AUTHORIZATION_PATH`, `TEUTO_REVIEWED_XML_LOT_ID`, and `TEUTO_REVIEWED_XML_RETRIEVED_AT` in the ignored local `.env` file. The retrieval timestamp must be timezone-aware ISO-8601. The optional local technical path prepares the reviewed XML workspace and invokes the reviewed XML qualification service; it is not exposed as a normal employee source selection. Both use the existing content-bound review record and synthetic Company Knowledge V2. A missing or mismatched asset, timestamp, or authorization prevents provider calls; there is no global approval switch. This source is locally reprocessed from an earlier retrieval, not freshly retrieved. Do not add XML, projection or authorization records to the repository.

The qualification workspace presents selected opportunity and lot context, deadline precision, source coverage, service relevance, delivery capability, status counts and unique reference candidates. Status labels distinguish supported matches, confirmed gaps, insufficient evidence and unclear requirements. Requirement cards separate overall status from conditional company-side position and place original quotes, provenance, assertions, evidence support, reference-candidate records and deterministic checks in expandable details. The clarification page separates company requests from authority-directed questions, displays answer-state counts and can defer potential authority questions while identified procurement documents remain unreviewed. Typed answers remain self-reported; authority interpretations are not treated as authoritative responses. After a response, the interface reports the revision, whether reassessment ran, affected and preserved findings, remaining information gaps and open questions. Human review summarizes the current result, shows revision comparisons and response history, and records reviewer role, rationale, revision identity and unresolved question IDs. It does not make a bid/no-bid decision or certify eligibility. A zero-requirement result is not presented as evidence of eligibility. Automated interface tests use injected providers and temporary synthetic XML authorization assets; they do not establish fresh model qualification, live TED connectivity, browser-rendered visual acceptance or production readiness.
