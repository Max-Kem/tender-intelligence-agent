# Final Synthetic Evaluation Review

## Scope and verdict

This is an offline review of the frozen 12-case synthetic evaluation in this directory. The frozen inputs, expected labels, criteria, execution results and original scorer output were preserved. The run used GPT-6 Luna with medium reasoning and completed all 12 cases; the scoped reassessment checks also passed. This is a small synthetic development evaluation, not held-out evidence of performance on real tenders.

**Final verdict: FAIL against the frozen acceptance gates.** Structural validity passed (12/12), but the original status and question-routing gates failed. The original source-grounding score is invalid because of a scorer defect described below. Corrected citation integrity does not establish that the model assessed every source meaning correctly.

## Original recorded scores

| Measure | Frozen result |
|---|---:|
| Completed cases / structurally valid outputs | 12/12 |
| Finding status agreement | 9/13 (69.23%) |
| Expected question links matched | 5/7 (71.43%) |
| Scorer-reported source grounding | 0/13 (0%) |
| Extra question-target links | 3 |
| Critical false supported matches | 0 |
| Critical requirement omissions | 0 |
| Invented mandatory clauses | 0 |
| Deadline checks | 1/1 |
| Scoped reassessment checks | Passed |

These are the original values in `evaluation_scoring.json`; none has been overwritten.

## Grounding score audit

The 0/13 grounding score is a **scoring defect**, not evidence that all findings lacked source grounding. In `scripts/run_mvp_evaluation.py`, the scorer builds `unit_text` with tuple keys `(excerpt_id, source_unit_id)`, but checks whether the bare `source_unit_id` string is a key before comparing the quote against the tuple lookup. That membership check is always false for valid entries.

An independent offline check against the frozen inputs and persisted findings found:

- 13/13 findings cite a source excerpt and source unit that exist in the corresponding frozen case.
- 13/13 persisted quotations exactly match the cited source unit.
- All persisted linked evidence identifiers resolve to the synthetic company evidence; supporting evidence is a subset of linked evidence in all findings.

**Separate corrected citation-integrity diagnostic: 13/13 (100%).** This corrects only the broken citation-ID and exact-quote check. It does not validate semantic completeness, whether evidence is substantively sufficient, or whether every relevant clause was extracted. The scorer was not changed.

## Independent status review

The four mismatched findings were reviewed against the frozen source excerpts, company records, persisted extracted requirements, model outputs and normalization diagnostics.

| Case / finding | Frozen expected → actual | Independent review |
|---|---|---|
| SYN-F12-02 | `supported_match` → `insufficient_evidence` | Conservative and defensible. Company records support service relevance for web-application/database maintenance, while the assessment separates delivery readiness. The tender excerpt states no staffing, capacity or support threshold, so the question about general ability to undertake the work is broader than a formal tender requirement. The frozen expected status appears to conflate service fit with proven delivery readiness; the case is label-ambiguous, not a demonstrated false negative. |
| SYN-F12-06 | `insufficient_evidence` → `unclear_requirement` | Actual status is better aligned with the frozen input: lot applicability is unknown. The company question about submission intent is relevant, and the additional contracting-authority question about applicable lot scope is justified. The frozen expected status does not represent the source-scope uncertainty. |
| SYN-F12-07 | `insufficient_evidence` → `unclear_requirement` | Genuine extraction/normalization failure. The source says, in German, that for Lot A a named project manager with a valid PMP certificate “is to be evidenced” (`nachzuweisen`). The extracted requirement retained the quote and confirmed LOT-A, but normalized the proposed mandatory value `true` to `null` with `EXTRACTION_MANDATORY_STATUS_UNRESOLVED`. The resulting authority question asking whether the condition is mandatory or optional is unwarranted. The absent company evidence supports a conditional insufficient-evidence assessment, not uncertainty about whether the source states an obligation. |
| SYN-F12-09-A | `supported_match` → `insufficient_evidence` | The actual conservative result is defensible. The synthetic record describes a consistency check for an invented registration assertion, explicitly not a real registry lookup. That is weak support for a verified active-registration claim. The frozen expected positive label overstates what the record establishes. The separate current-register-extract finding correctly remains `insufficient_evidence`. |

As a separate label-sensitivity note only, changing the two clearest frozen label mismatches (F12-06 to `unclear_requirement`, F12-09-A to `insufficient_evidence`) would raise status agreement to **11/13 (84.62%)**. This is not a replacement score and does not change the frozen labels. F12-02 remains ambiguous; F12-07 remains a genuine system defect.

## Question links

The scorer records two expected company-question links as missing: SYN-F12-09-B (a current commercial-register extract) and SYN-F12-11 (insurance policy validity/scope evidence). Both findings remain insufficient-evidence findings, but no targeted follow-up question was generated.

The three links counted as extra against the frozen labels were manually reviewed:

1. **SYN-F12-02 company readiness question:** asks whether the company can undertake the stated service after reviewing detailed specifications. It does not invent a formal capacity threshold, but is broad and not required by the clause; its necessity is debatable.
2. **SYN-F12-06 authority lot-scope question:** justified because the frozen input leaves the reference condition’s lot applicability unknown, although the expected links omitted it.
3. **SYN-F12-07 authority mandatory-status question:** not justified; the quoted German wording states an evidence obligation and the lot is confirmed. This follows from the mandatory-status normalization defect.

Thus one “extra” link is substantively justified, one is broad but nonbinding, and one is an avoidable question caused by an extraction defect. The frozen 5/7 question score remains unchanged.

## Execution, cost and tracing

- **Model:** `gpt-6-luna`, medium reasoning; 24 calls; no automatic retries; `store=false`.
- **Mean call latency:** 2,644.91 ms. **Whole run:** approximately 64.83 seconds.
- **Usage:** 44,299 input tokens, 6,597 output tokens (including 3,952 reasoning tokens), and 12,034 cached input tokens.
- **Recorded estimated usage cost:** USD 0.00850124 (EU-buffered estimate). **Reserved ceiling:** USD 0.10910262. These are estimates recorded by the runner, not an invoice.
- **LangSmith:** the persisted execution record marks the two first-case traces `submitted_and_flushed`, with run IDs, and overall status `submitted` to the EU endpoint. This confirms the client’s submission/flush result as recorded locally; no external read-back was performed.

## Limitations

Expected labels were authored before execution and were not supplied to the model; no LLM judge was used. Independent review found label ambiguity in at least one case and likely label problems in two others. The evaluation is synthetic and small, question quality and semantic completeness need broader human review, and structural/citation checks do not establish correctness, eligibility, compliance, or business value. The successful scoped reassessment is one synthetic scenario only. The full acceptance verdict remains **FAIL** under the frozen status and question-routing gates.
