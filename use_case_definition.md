# Use Case Definition — AI Tender Qualification

**Project:** AI Tender & Opportunity Intelligence Agent  
**Client scenario:** Teuto Business Systems GmbH (fictional)  
**Scope:** Round 2 MVP and proposed supervised pilot  
**Date:** 2026-12-04 (implementation-status update; original scope defined 2026-12-01)

## 1. Client profile and discovery hypothesis

Teuto Business Systems GmbH is a fictional German software house founded in 2008, with 85 employees and EUR 9.2 million in annual revenue. Its assumed core services are custom software development, web and mobile applications, database-backed applications, interfaces, system integration and software maintenance. Its customer base is predominantly private-sector B2B, with some public-sector references and an assumed objective of growing public-sector business. It is not a specialist AI consultancy. Chleo, the CEO, is concerned about the transparency and reliability of AI.

The consulting engagement starts with incomplete information, not a commissioned solution. The working hypothesis is that searching for public contracts, interpreting requirements and repeatedly collecting internal evidence may consume scarce capacity and delay bid decisions. Actual workload, procurement success, AI maturity and customer demand have not been independently established. All Teuto attributes, processes and company evidence used in the demonstration are synthetic. The [sector research](research/sector_research.md) and [dashboard documentation](dashboard/dashboard_documentation.md) provide external market context, not measurements of Teuto's performance.

## 2. Problem and proposed solution

**UC-02 — AI Tender Qualification (primary).** Help bid management assess a selected tender against known company capabilities, explicit requirements and available reference projects. Make supporting information, gaps, ambiguous requirements and next actions visible before a human decides how to proceed.

**UC-01 — Intelligent Tender Discovery (supporting).** Enable targeted TED search, result selection and a labelled reviewed snapshot fallback. **UC-03 — Intelligent Reference Project Matching (supporting).** Compare relevant reference projects with explicit tender criteria. These are supporting capabilities of a single qualification workflow, not separate products.

The system is hybrid AI-enabled decision support: an LLM interprets language, extracts requirements, compares service and reference scope and proposes targeted questions; deterministic Python logic handles dates, counts and explicit numeric thresholds. An authorized employee reviews findings and retains final decision authority. The system does not certify eligibility or submit bids.

### Stakeholders

| Stakeholder (assumed role) | Interest and responsibility |
|---|---|
| Chleo / executive management | Value, transparency, investment decision and risk tolerance |
| Business development / bid management | Search, qualification, evidence review and escalation |
| Technical leads | Service feasibility, skills, capacity and project references |
| Finance / legal / compliance | Financial and formal evidence, interpretation and review of critical requirements |
| IT / data protection | Data security, processor oversight, access and reliable operation |

## 3. AS-IS and TO-BE workload hypothesis

Compare the same preliminary qualification task: search allocation, review of available notice content, company and reference evidence, and a human decision on next steps. Full procurement-document review, legal certification and offer preparation are excluded from both sides.

| Task | Manual active staff time (min) | Assisted active staff time (min) |
|---|---:|---:|
| Search and select (allocated per qualification) | 15 | 5 |
| Interpret service description | 10 | 0 |
| Extract and structure requirements | 25 | 0 |
| Retrieve and compare company information | 20 | 0 |
| Retrieve and compare references | 25 | 0 |
| Identify information gaps | 10 | 0 |
| Human review and decision | 15 | 15 |
| **Standard qualification** | **120** | **20** |
| Conditional: formulate questions | 10 | 0 |
| Conditional: obtain missing information, including entering responses | 30 | 30 |
| Conditional: update assessment | 15 | 0 |
| Conditional: additional review | 5 | 10 |
| **Total if clarification is required** | **180** | **60** |

These are bottom-up planning estimates, not measured savings. Zero means no active staff work during the automated step, not zero system runtime. Review, interaction and response entry are included in the allocated staff time. Record active staff minutes across all participants, elapsed time (including waiting) and technical execution time separately. An initial illustrative system runtime of 1–3 minutes is not a benchmark. Staff need not wait actively while the system runs; if they do, count that time. The earlier 45/25-minute model in [Round 1 cost analysis](cost_estimation/cost_analysis.md) remains historical. It is not the Round 2 time assumption.

External context: [Evaluierung des Thüringer Vergabegesetzes, pp. 92–93, Fig. 2.66](https://wirtschaft.thueringen.de/fileadmin/content/tmwta/wirtschaft/wirtschaftsverwaltung/oeffentlichesauftragswesen/Gutachten_Vergabegesetz_final.pdf#page=118) reports company-side medians of 2 hours for market search and 2.5 hours for obtaining and evaluating procurement documents (24 and 22 responses respectively). Its regional, cross-sector sample and broader process boundary do not validate the proposed estimates or AI time savings.

The business case must account for quick rejections, different case complexity and clarification frequency, actual monthly volume, review effort, knowledge setup and maintenance, and adoption. No assumption of payroll reduction, increased bid success or new revenue is made. Validate the workload through comparable manual/assisted tasks and a pilot.

## 4. Functional scope and boundaries

| Capability | MVP scope | Outside MVP scope |
|---|---|---|
| Discovery and availability | Live TED search with simple filters, selection, reviewed snapshot fallback with date and reason | Continuous alerts, broad portfolio ranking, additional sources |
| Source processing | Minimized notice fields, source references, language, retrieval date, explicit deadline and lot uncertainty | Linked-document ingestion, full eForms parser, complex multi-lot reconstruction |
| Company knowledge | Small structured synthetic profile, evidence records and reference inventory | Enterprise database, CRM integration, RAG/vector store, real company data |
| Service relevance and requirements | Direct context matching; explicit requirement extraction and source-linked assessment | Full legal interpretation, binding qualification or aggregate eligibility score |
| Reference matching | Semantic comparison of scope; rules for explicit counts, dates, values and recipient constraints | Enterprise reference search or invented selection criteria |
| Clarifications | Separate company and tender-side questions; session answers with provenance; conditional reassessment | Automatic external messaging, uncontrolled persistent knowledge enrichment |
| Human review | Inspect findings, evidence, changes and remaining unknowns; proceed, defer or stop as a human decision; export a local revision-bound HTML decision report | Autonomous bidding, offer writing, automatic approval |
| Delivery and reliability | Local LangGraph workflow with slim Streamlit UI; validation, labelled fallback and safe failure handling; controlled observability (Round 2 hosted tracing not yet confirmed) | Production hosting, multi-tenancy, enterprise SLA or full access-control platform |

TED is a discovery source, not a complete tender dossier. Prefer unambiguous single-lot notices. When source content or lot applicability is incomplete, expose the limitation rather than infer a requirement or absence of one. Use only reviewed, minimized public notice content and clearly labelled synthetic company data. No real personal or client-internal data.

## 5. Assessment and evidence principles

Separate service relevance, delivery capability and formal requirement readiness. Each material finding must identify its source and company evidence, or explicitly state why a conclusion cannot be established.

| Status | Meaning |
|---|---|
| `supported_match` | Available evidence supports the specific statement at an appropriate evidence level; not certification |
| `confirmed_gap` | Affirmative, applicable evidence establishes non-fulfilment, rather than merely missing information |
| `insufficient_evidence` | Necessary company information is missing, inadequate or contradictory |
| `unclear_requirement` | Tender wording, applicability or source coverage prevents a reliable interpretation |

Unresolved requirement meaning/applicability takes precedence; preserve any concurrent company gap separately. Otherwise a confirmed gap requires affirmative evidence; absent or contradictory evidence remains unresolved. Do not treat unknowns as failure or pass. No overall score may override a material blocker.

| Evidence level | Definition |
|---|---|
| `not_provided` | No adequate supporting information supplied |
| `self_reported` | Company or staff assertion, whether in an existing profile or a later response |
| `documented` | Linked supporting record supplied; authenticity, validity and applicability are not necessarily verified |
| `verified` | Specific fact checked against appropriate evidence by an authorized reviewer or process, with verification provenance |

Information source and evidence level are separate. A new answer remains self-reported unless genuinely supported by a separate evidence record. The MVP represents documented and verified evidence only through explicitly synthetic records; it does not independently verify documents. Contradictions remain visible. Explicit declarations may be sufficient for certain tender statements, but a claim of possessing a required document is not the document itself. Never imply legal sufficiency on the basis of an LLM judgment.

### User workflow

1. Search/select a tender from live TED, or use the labelled reviewed snapshot after a retrieval failure. Review and authorise the specific retained source content before model processing.
2. Load structured company knowledge and extract explicit requirements.
3. Compare service relevance, references and evidence; apply deterministic checks.
4. Display findings, source limitations, evidence levels and material gaps.
5. If clarification is useful, generate separate company questions and tender clarification questions. Record answers and their provenance; reassess when new information is supplied. Preserve earlier findings and unresolved questions.
6. Human reviews results and records a decision and rationale for the current assessment revision. Export the local HTML Opportunity Decision Report. Direct review without questions and early termination are valid paths. Unresolved questions need not be answered to end the session.

## 6. Success criteria and validation

The following engineering acceptance targets remain unchanged and are not production guarantees. They were frozen before the final independent synthetic evaluation; the measured result is reported in section 8.

| Metric | Target / measurement |
|---|---|
| Structural validity | 100% of normal test cases produce schema-valid, usable outputs |
| Requirement status correctness | At least 90% of pre-labelled findings, counting missed required findings as errors |
| Critical errors | Zero observed false assurance, invented mandatory criteria or missed critical requirements in the reviewed test source |
| Grounding | 100% of material findings have valid source/evidence references or explicit unknowns; human review checks semantic fidelity |
| Question routing | At least 90% of necessary questions routed correctly; inspect omissions, redundancy and invented prerequisites separately |
| Reliability | All defined deterministic tests and critical end-to-end paths pass, including no-question path, reassessment, fallback and failure handling |
| Efficiency | Measure actual model and workflow latency, token usage, estimated API cost and comparable active staff time including review |

Retain the original ten synthetic cases as regression/development evidence. Use fresh independent cases with expected findings and evidence boundaries defined before execution; target 20 cases, with 12 as a provisional planning minimum pending confirmation and coverage. Evaluate against human-defined labels and rules, not model self-confidence. Report denominators, failures, uncertainty and severity; retain earlier results separately after fixes.

Proposed pilot outcomes: at least 30% reduction in comparable active staff time including review, no degradation in critical qualification quality against the manual baseline, and 100% human review before a participation decision. No unresolved critical AI error may be acted on. Define adoption, economic and stop/go gates in the strategic plan. These are targets to validate, not benefits already demonstrated.

## 7. Evolution from Round 1

The use case, fictional client and primary data source are retained. The [original n8n POC](n8n/workflow.json) and [short POC documentation](poc/poc_documentation.md) remain the historical demonstration of a single static qualification. The new MVP extends the concept through live data selection, structured evidence, reference matching, targeted questions and conditional reassessment.

The historical development fixture achieved 5/5 agreed status labels after iteration. The separate [Round 1 model evaluation](langsmith/evaluation_summary.md) reported 10/10 structurally valid cases and 8/11 status matches (72.7%), with mean model-call latency 28.79 s and estimated API cost about USD 0.006 per call. These results do not establish end-to-end correctness, staff savings or production safety. Observed ambiguity and question-quality errors motivate the new assessment design. The recorded POC used an earlier fixture version; preserve the historical evidence and distinguish it from the editorially cleaned fixture, which was not rerun.

## 8. Implementation evidence and remaining validation

A manual end-to-end live TED demonstration was completed on 4 December 2026, using a real notice and synthetic Company Knowledge V2. The operator searched, reviewed and authorised selected source excerpts, completed qualification, recorded a partial personnel-declaration response, reassessed the affected finding, recorded a human decision to defer pending clarification, and exported the current revision as a local HTML Opportunity Decision Report. This demonstrates the scoped workflow, not production readiness, eligibility or client outcomes.

The final frozen evaluation used 12 fresh synthetic cases against the frozen implementation and pre-execution labels; all 25 recorded implementation-file hashes matched the repository. It completed 12/12 cases structurally, with 9/13 status matches and 5/7 expected question links, below the unchanged 90% targets. The original grounding score was 0/13 because of a scorer defect; a separate audit confirmed 13/13 source citations and exact quotes, not semantic correctness. There were zero critical false supported matches, critical omissions, or invented mandatory clauses. The scoped reassessment checks passed. The frozen overall verdict remains **FAIL**. Two synthetic LangSmith traces were recorded as submitted and flushed; remote availability was not independently verified. The 12 cases meet the provisional planning minimum but not the stated target of 20, and they do not establish performance on real tenders. See [MVP documentation](mvp_documentation.md) and the [final evaluation review](mvp/evaluation/final/evaluation_documentation.md). These evaluation results do not alter the proposed pilot targets or establish business outcomes.

**Decision sought:** whether to proceed with bounded discovery and remediation now, and release the proposed supervised pilot only after the unchanged engineering acceptance criteria and operational readiness gates pass. No production deployment or compliance certification is claimed.
