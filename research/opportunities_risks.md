# Opportunities and Risks

## Opportunity and risk register

Benefits below are proposed hypotheses, not measured client outcomes. Teuto Business Systems GmbH is a fictional German software services company (85 employees; EUR 9.2 million annual revenue); its workflow, internal evidence and pain points are synthetic assumptions (governance v1.1, §4; DEC-026).

| Area | Opportunity and evidence | Material risk | Mitigation / decision rule |
|---|---|---|---|
| Market context | Germany reported 199,334 public procurement awards and concessions worth EUR 135.2bn in 2024 [S1, S2]. The 199,334 figure is the reported award/concession count; it is distinct from CPV mention counts. This shows broad market activity, not Teuto’s addressable market. | CPV counts can include multiple code mentions per award, so cross-division aggregation can double-count CPV mentions. This does not mean the 199,334 headline award count is automatically double-counted. Reporting is incomplete, and the figures are not counts of current tenders or software opportunities. | Use only as sourced context. Do not derive Teuto revenue, market share, win rate or ROI from these totals. |
| UC-01 discovery | More focused semantic screening may help staff prioritize relevant notices. In KOINNO, 51% cited search effort and 49% insufficient search capacity [S4, Fig. 17]; an SME TED exercise found 26% no interesting and 21% too many opportunities [S12, Fig. 16]. | The studies are not representative of Teuto; irrelevant or missed results could still occur. Existing search, alerts and commercial tools may be sufficient. | Compare with TED search, deterministic filters and current tools [S7–S9]. Show source text and reasons; have staff review prioritized and excluded notices. |
| UC-02 qualification and AI-assisted gap analysis | Source-linked extraction and comparison with documented capabilities may make supported matches, confirmed gaps, insufficient evidence and unclear requirements easier to distinguish. In a 108-response EU SME panel, 74% rated bid-preparation time and 69% documentation at least moderately burdensome [S11, Annex 6]; a separate SME training exercise reported difficulty understanding requirements (16%) and evidence (23%) [S12, Figs. 18–19]. | A model may misread requirements or present missing company evidence as a capability gap. A single excerpt cannot support a complete qualification. | Ground every finding in source passages and current company evidence. Treat missing evidence as insufficient evidence, not a confirmed gap. Keep explicit unknowns and require bid-team verification. |
| UC-03 reference matching | AI-assisted comparison may help staff find potentially comparable projects. In the cross-sector KOINNO survey, 55% rated obtaining references or comparable project descriptions high or very high effort [S4, Fig. 21]. | Surface similarity can create false comparability; reference records may lack evidence of project role, scope, dates, value or permission to reuse. | Compare documented dimensions and show source passages and missing evidence. Project owners verify each reference and its permitted use; similarity alone is not proof of comparability or eligibility. |
| Long-term capability planning | Across many human-reviewed cases, recurring **confirmed** gaps could help Teuto decide where capability development, certifications or reference-project planning merit attention. This is a proposed strategic use of accumulated evidence. | One tender or noisy classifications could drive unnecessary investment; patterns may reflect changing tender samples rather than company-wide needs. | Keep this outside the Round 1 fixture. Consider only after repeated cases, validated statuses, representative review and management assessment. Do not claim a gap trend has been measured. |
| Data and technical quality | The 2026-11-27 local TED observation reports 7,715 all-query matches and 378 CPV 72 matches; the IT convenience sample has 25 notices [data/ted_data_quality.md]. This is enough to inspect input variation, not to establish model performance. | The flattened IT extract omits fields reported upstream (22/25 selection-criteria fields and 24/25 document-URL fields). Criteria are retained for only 9/31 combined notices; explicit lot IDs and full tender documents are unavailable. Seven IT sample deadlines are unknown. LLM extraction may also invent or flatten conditions. | Distinguish upstream observations from retained fields. Preserve field provenance and conflicts; do not join arrays by order. Use deterministic date and numeric checks, mark missing/unknown/ambiguous values, and restrict conclusions to the reviewed excerpt. |
| Privacy, reuse and publication | A minimized public-notice excerpt can support a bounded demonstration. The approved fixture `825498-2026` contains notice-level service-scope statements only [data/processed/tender_demo.json]. | Public availability does not establish unrestricted reuse. Free text may contain personal or sensitive details; lot-level criteria and external documents remain unreviewed. | Minimize fields, redact recognizable identifiers and remove embedded links. Confirm TED reuse conditions and perform human privacy/publication review before public release or model use. POC approval is not publication approval. |
| Human oversight and trust | Evidence links, explicit uncertainty and rule-based checks can make outputs easier for Chleo to inspect. | Confident wording, automation bias or hidden assumptions could make AI look authoritative or obscure what it cannot establish. | Separate external evidence, measured local observations, synthetic assumptions and proposed benefits. Let reviewers correct outputs; show source and unknowns; keep the final decision with a person. Observability supports review but does not reveal or guarantee model reasoning. |

## Deliberately excluded applications

- **Autonomous bid/no-bid decisions:** the tool may organize evidence, but management decides whether to bid.
- **Binding eligibility or compliance certification:** any status is decision support, not a legal or contractual determination.
- **Automated bid submission:** no offer is submitted by the system; proposal preparation and submission remain outside scope.

These exclusions are approved scope boundaries (governance v1.1, §6.2; DEC-014, DEC-017–DEC-018, DEC-025). This document is not a legal compliance audit or production-readiness claim.

## Transparency approach for Chleo

For every material UC-02 finding, show the tender source passage, the company evidence used (or its absence), the status and any unresolved question. Apply deterministic checks to dates, numeric thresholds and explicit conditions; do not ask an LLM to decide arithmetic or silently resolve missing data. A person verifies the evidence, corrects the assessment and makes the bid/no-bid decision. Explain that an AI-generated interpretation can be wrong and that traces or citations support review rather than expose the model’s full internal reasoning.

## Round 1 boundary and evidence gaps

The approved Round 1 fixture is only a minimized excerpt stating that maintenance and support covers three database-based web applications. Its R1 and R2 entries are service-scope statements, not formal eligibility criteria. No complete criteria set, lot mapping, qualification result, model accuracy, savings or client validation is claimed. The proposed minimal POC may illustrate interpretation of that bounded excerpt and explicit unknowns; it has not been represented here as an implemented capability.

The proposed Round 2 MVP would add structured company evidence, a small reference set, source-linked requirement comparison, targeted questions and human reassessment. Repeated gap analysis for strategic planning is a longer-term possibility, not a feature of the limited Round 1 demonstration (governance v1.1, §§6.1–6.2).

## Evidence sources

- **[S1, S2]** Official 2024 German procurement statistics and Destatis statistics overview; reporting and CPV-count limitations are described in `sector_research.md`.
- **[S4]** KOINNO, *Vergabereport – Startups und KMU 2025*; cross-sector self-reported survey.
- **[S7–S9]** TED search information and vendor descriptions for Tender Republic and validait. Vendor claims are not independent benchmarks.
- **[S11]** European Commission 2026 impact assessment SME panel; limited, non-representative respondent base.
- **[S12]** European Commission-commissioned SME needs analysis (2021); exploratory and not Germany-specific.
- **Local observation:** `data/ted_data_quality.md` and `data/processed/tender_demo.json`; snapshot date and completeness limits are documented there.

Full citations, methods and denominators are in `sector_research.md`. No new external research or client validation was conducted for this document.
