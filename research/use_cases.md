# Use Cases

## Client context and evidence

Teuto Business Systems GmbH (short name: Teuto Business Systems) is a fictional German software services company with 85 employees and EUR 9.2 million annual revenue. Its assumed work includes custom software, web and mobile applications, database-backed systems, integration, and software maintenance. These company details and the proposed workflow are synthetic planning assumptions, not findings from client interviews (governance v1.1, §4; DEC-026).

The business problem is a discovery hypothesis: finding tenders, understanding requirements, and collecting comparable evidence may consume capacity and leave decision-makers with incomplete information. External studies support investigating these frictions, but do not establish that Teuto experiences them. KOINNO respondents reported search effort and difficulty finding references [S4]; an EU SME consultation reported burdens around bid preparation and documentation [S11]; a separate SME study reported difficulty understanding requirements and evidence [S12]. The samples are cross-sector or outside Germany and are not representative of this fictional company. See `sector_research.md` for methods and limitations.

Evidence labels in this document: **external evidence** refers to cited research; **local observation** refers to the dated TED extracts; **synthetic assumption** refers to the fictional client and workflow; **proposed benefit** is a hypothesis to test, not a measured result.

### Shared fit for a medium-sized company

All three use cases could begin as bounded aids around existing public notices, company records and staff review, potentially requiring modest initial investment and little new infrastructure compared with a new procurement platform. That is a planning estimate, not a costed or validated finding. Actual implementation effort, integration, infrastructure and staff time for review must be estimated and validated before a pilot; human oversight remains part of the workflow.

## UC-01 — Intelligent Tender Discovery

- **Business problem hypothesis — synthetic assumption:** Broad searches and keyword filters may return notices that do not fit a software services portfolio, requiring staff to scan irrelevant opportunities. In the cross-sector KOINNO survey, 51% cited search effort and 49% insufficient staff for more searching; an SME training exercise found 26% no interesting opportunity and 21% too many [S4, Fig. 17; S12, Fig. 16]. Teuto’s actual search volume and screening effort are unknown; these findings are not estimates for Teuto.
- **Proposed AI capability:** Interpret notice descriptions against a short, approved service profile and order notices by likely service relevance. Use deterministic filters for dates and explicit CPV values; show the text supporting each relevance signal.
- **Inputs and outputs:** Public notice title, description, CPV codes and available deadline, plus a clearly labeled company service profile. Output a prioritized notice list with evidence excerpts, unknowns and reasons for review.
- **Intended business benefit — proposed:** Help business development focus its initial review on potentially relevant opportunities and make the basis of prioritization visible.
- **Fit:** A focused screening aid could be proportionate for a medium-sized services company with varied software capabilities. Teuto’s staffing model and current tools have not been validated.
- **Human oversight and limits:** Staff verify the source notice, deadline and service fit. CPV codes and semantic similarity do not establish eligibility or current availability. Existing TED search, alerts and deterministic filters remain a baseline [S7].

## UC-02 — AI Tender Qualification

- **Business problem hypothesis — synthetic assumption:** Bid and technical staff may need to interpret tender language, compare it with documented capabilities, and assemble evidence before management can make an informed bid/no-bid decision. The time and frequency of this work at Teuto are unknown. In a 108-response EU SME panel, 74% rated bid-preparation time and 69% documentation requirements at least moderately burdensome [S11, Annex 6]; in a separate SME training exercise, 16% reported difficulty understanding requirements and 23% providing evidence [S12, Figs. 18–19]. These are not Teuto measurements.
- **Proposed AI capability:** Extract clear requirements from a reviewed notice excerpt, link each finding to its source, compare requirements with documented company capabilities, and identify questions or evidence gaps. Use rules—not an LLM—for dates, numeric thresholds and explicit conditions.
- **Inputs and outputs:** A privacy-reviewed notice excerpt and a short, clearly labeled company profile or verified evidence. Output source-linked service-scope statements, supported matches, confirmed gaps, insufficient evidence, unclear requirements, and questions for a human reviewer.
- **Gap-status discipline:** A **supported match** has current source-backed company evidence; a **confirmed gap** is supported by verified information showing a requirement is unmet; **insufficient evidence** means the available company record cannot establish a match or gap; **unclear requirement** means the tender wording, source, or scope is ambiguous. Missing evidence alone is not a confirmed gap.
- **Intended business benefit — proposed:** Make early qualification more structured and show what is known, what is missing, and what must be checked before a human decision. No time saving, accuracy, win-rate or ROI has been measured.
- **Fit:** The work concerns software scope, prior projects, technical capability and supporting evidence—information a software services firm may already document across teams. Teuto’s actual evidence base is unknown.
- **Human oversight and limits:** Bid staff verify extracted statements and evidence; management retains the bid/no-bid decision. The tool cannot certify compliance, infer absent facts, or replace complete tender documents and legal review.

### Why UC-02 is selected for the minimal Round 1 POC

UC-02 is the approved POC focus because it demonstrates the central consulting question: can AI make a bounded tender excerpt easier to interpret while showing evidence and unknowns? It connects notice language to a concise human-reviewed assessment, rather than treating AI as a black box. It is also supported by external evidence on qualification and evidence-gathering friction [S4, S11, S12].

The approved fixture, notice **825498-2026**, is only a minimized excerpt stating that maintenance and support covers three database-based web applications. Its R1 and R2 entries are notice-level service-scope statements, **not formal eligibility requirements**. The excerpt is not a complete tender or eligibility criteria set; lot IDs and detailed documents are unavailable, and current procedure availability is unknown. Its date-only deadline is 2027-01-12 in the 2026-11-27 snapshot. The fixture has been approved for limited POC use, not public release (`data/processed/tender_demo.json`; `data/ted_data_quality.md`).

The planned Round 1 demonstration is deliberately small: one sanitized notice excerpt and a short synthetic profile, followed by a brief, source-grounded interpretation with explicit unknowns and example questions. The fixture itself is data, not a working AI assessment. No implemented model result or measured qualification performance is claimed.

## UC-03 — Intelligent Reference Project Matching

- **Business problem hypothesis — synthetic assumption:** Staff may repeatedly search for prior projects and decide whether their scope, technologies, role, dates or value are comparable to a tender. Teuto’s reference records and search effort are unknown. In KOINNO’s cross-sector survey, 55% rated obtaining references or comparable project descriptions high or very high effort [S4, Fig. 21].
- **Proposed AI capability:** Compare tender scope with approved project descriptions semantically, then use structured facts and deterministic checks for dates, values and roles. Return candidate references with the matching source passages and unresolved evidence.
- **Inputs and outputs:** Tender requirements and a reviewed, documented reference-project set. Output a short list of potentially comparable projects, comparison dimensions and missing evidence—not an assertion that a reference qualifies.
- **Intended business benefit — proposed:** Reduce repetitive reference discovery and make comparability easier for technical leads and bid managers to review.
- **Fit:** Software services firms often deliver varied projects whose relevance may not be captured by identical keywords. Whether Teuto has reusable, sufficiently documented references is unknown.
- **Human oversight and limits:** Project owners confirm accuracy, role, dates and permission to use each reference. Similarity is not proof of equivalence or tender compliance.

## Round 1 and Round 2 boundary

Round 1 proposes only a minimal UC-02 proof of concept; UC-01 and UC-03 remain distinct use cases, not implemented components. The proposed Round 2 MVP is a broader end-to-end qualification workflow using a selected tender, a structured synthetic company profile and a small reference set, with source-linked findings, targeted questions and human reassessment. Neither workflow is claimed as implemented here. The Round 2 scope does not include autonomous bidding, binding certification, or a full tender platform (governance v1.1, §§6.1–6.2; DEC-017–DEC-018).

## Sources

- **[S4]** KOINNO, *Vergabereport – Startups und KMU 2025*, especially Figs. 17, 21, 29–30. Cross-sector self-reported survey; not representative of Teuto.
- **[S7]** Publications Office of the European Union, TED, website features and search guidance.
- **[S11]** European Commission, *Impact Assessment Report — Public Procurement Act* (2026), SME panel consultation; not evidence that proposed policy is in force.
- **[S12]** Celotti et al., *SME Needs Analysis in Public Procurement: Final Report* (2021); exploratory non-German samples and training exercises.

Full citations, denominators and limitations are recorded in `sector_research.md`.
