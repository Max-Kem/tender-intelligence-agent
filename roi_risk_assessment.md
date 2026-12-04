# ROI & Risk Assessment — AI Tender Qualification

**Client scenario:** Teuto Business Systems GmbH (fictional)  
**Decision:** Whether to fund a bounded supervised pilot, not production rollout  
**Date:** 2026-12-04 (technical-evidence update; planning model dated 2026-12-02)  
**Status:** Reviewed planning model; scoped live demonstration accepted; final frozen synthetic evaluation failed its acceptance gates; no client pilot results

## Executive recommendation

AI-assisted preliminary tender qualification may release bid-management capacity and make evidence gaps visible earlier. A central illustrative scenario yields 34.1 released staff hours per month at steady state, valued at EUR 1,456/month. Against an assumed EUR 17,930 implementation and adoption investment and EUR 601/month operating costs, including a three-month setup and pilot period with no credited benefits, the modeled capacity-value ROI is **−47.9% at 12 months and +21.4% at 36 months**, with break-even in month 27. The conservative case never pays back; the upside case pays back in month 11. These are conditional scenarios, not measured savings or investment guarantees.

Proceed only with bounded discovery and remediation at this stage. Defer operational use in the proposed eight-week supervised pilot until the unchanged engineering acceptance gates are met on a reviewed rerun and data/security readiness checks pass. Then measure task-level savings, volume, source-grounded quality and human review before revising the commercial case. The failed synthetic evaluation does not change any ROI assumptions or establish client performance; Chleo retains the investment decision.

## 1. Scope and evidence status

Teuto is an assumed 85-employee German software house with EUR 9.2m revenue. The consulting hypothesis is that selected public tender opportunities require repeated interpretation, internal evidence gathering and reference checks. No client interviews, actual work logs, salary records, procurement performance or realized savings are available. See [use case definition](use_case_definition.md), [sector research](research/sector_research.md) and [Round 1 cost analysis](cost_estimation/cost_analysis.md).

The comparison covers preliminary qualification of available notice content, not complete procurement-document review, binding eligibility, bid writing or submission. Live TED, reviewed fallback, structured company knowledge and human oversight are within scope. The local prototype uses synthetic company data. The manual live TED workflow has completed qualification, clarification, selective reassessment, human review and report export. The final independent 12-case synthetic evaluation completed against the frozen implementation but failed status-accuracy and question-routing thresholds; see the case-level review in `mvp/evaluation/final/evaluation_documentation.md`. The financial case is conditional on technical quality and actual pilot validation. No real client deployment or legal clearance is implied.

### Evidence versus assumption

| Item | Basis |
|---|---|
| Staff rate EUR 42.65625/h | Carried forward from Round 1 cost model: EUR 54,600 annual salary × 1.25 employer cost factor / 1,600 productive hours. Illustrative, not Teuto payroll. |
| Consultant rate EUR 95/h and 20 days | Carried forward Round 1 planning estimate, redistributed into implementation work packages. Not a vendor quote or actual Capstone hours. |
| Detailed task time | Bottom-up estimates in use case definition; not observed workload. |
| Opportunity volume, quick rejects, clarification mix and adoption | Illustrative scenario assumptions; not measured from TED counts or Teuto. |
| MVP model cost and latency | Earlier development runs and the accepted live demonstration retain their separately stated limitations. The final synthetic evaluation used 24 GPT-6 Luna calls at medium reasoning, mean 2.645 s per call, and recorded estimated usage cost of USD 0.00850124 (EU-buffered), with USD 0.10910262 reserved. This is one bounded synthetic evaluation, not a cost-per-tender benchmark, invoice, total user elapsed time, or evidence of general reliability. The live demonstration has no independently captured latency or cost metrics. See `mvp/evaluation/final/evaluation_documentation.md`. |
| Production-adjacent infrastructure, maintenance and onboarding | Planning allowances, not current supplier quotes; subject to IT, procurement and legal review. |

## 2. Workload and value model

### Comparable task boundary

| Active staff task | Manual minutes | Assisted minutes |
|---|---:|---:|
| Search and select (allocated per qualification) | 15 | 5 |
| Interpret service description | 10 | 0 |
| Extract and structure requirements | 25 | 0 |
| Retrieve and compare company information | 20 | 0 |
| Retrieve and compare references | 25 | 0 |
| Identify information gaps | 10 | 0 |
| Human review and decision | 15 | 15 |
| **Standard detailed qualification** | **120** | **20** |
| Additional clarification: formulate questions | 10 | 0 |
| Obtain missing information, including response entry | 30 | 30 |
| Update assessment | 15 | 0 |
| Additional review | 5 | 10 |
| **Detailed qualification with clarification** | **180** | **60** |

Zero represents assumed automated active staff work, not zero execution time. Count all active participants' time, failed attempts, duplicate manual review, interaction, response entry and waiting when staff cannot do other work. External waiting and technical latency are separately measured. Exclude full document review and bid writing on both sides. No assumed benefit for quick manual rejects; do not apply detailed-case savings to every search result.

### Case segmentation and adoption

The model applies three separate filters. First, a proportion of screened opportunities is rejected quickly by staff without detailed qualification; no AI benefit is credited to those cases. Second, only a share of the remaining detailed qualifications is assumed to use the AI system, reflecting incomplete adoption. Third, assisted detailed cases are divided into standard cases and cases requiring clarifications. The quick-reject share and adoption rate are not proxies for the clarification share. In the central scenario, 40 screened opportunities × 65% requiring detailed qualification × 75% adoption = 19.5 assisted detailed qualifications per month, of which 75% are standard and 25% require clarification (expected averages). All three proportions must be measured independently during the pilot.

### Scenarios (steady-state monthly)

| Assumption | Conservative | Central | Upside |
|---|---:|---:|---:|
| Opportunities selected for preliminary screening / month (N) | 20 | 40 | 60 |
| Share rapidly rejected manually (q) | 50% | 35% | 20% |
| Assisted use among remaining detailed cases (a) | 50% | 75% | 90% |
| Clarification share among detailed cases (c) | 15% | 25% | 35% |
| Net active minutes saved, standard (s) | 50 | 100 | 100 |
| Net active minutes saved, clarification (t) | 60 | 120 | 120 |
| Net active minutes saved, quick rejection | 0 | 0 | 0 |
| Loaded hourly value (w) | EUR 42.65625 | EUR 42.65625 | EUR 42.65625 |
| Detailed cases assisted / month (expected average) | 5.0 | 19.5 | 43.2 |
| **Released hours / month** | **4.29** | **34.13** | **77.04** |
| **Gross capacity value / month** | **EUR 183** | **EUR 1,456** | **EUR 3,286** |

Formula: `H = N × (1 − q) × a × ((1 − c) × s + c × t) / 60`; `B = H × w`. Scenario fractions represent averages rather than fractional individual cases. Savings are effective net estimates conditional on reliable usage; the conservative scenario halves the detailed-case saving assumptions to reflect additional review, failures and lower efficiency. Non-adopters and quick rejects receive no credit. Central: 40 × 0.65 × 0.75 × 105 / 60 = 34.125 hours; 34.125 × EUR 42.65625 = EUR 1,455.64 monthly gross capacity value.

This is released capacity, not guaranteed cash savings. Realize value by redeploying staff to qualified opportunities and evidence maintenance; verify actual redeployment during pilot. No modeled revenue uplift, higher win rate, headcount reduction or avoided legal penalty. Better transparency and fewer avoidable qualification errors are qualitative potential benefits, not monetized here.

## 3. Cost model (EUR, excluding VAT)

### One-time investment

Assume reuse of the prototype concepts and a limited single-company implementation. The 20 consultant days are a planning envelope, not a fully hardened enterprise delivery estimate. Work packages include readiness for a supervised pilot and limited deployment after go/no-go. Scope increases, integrations, legal counsel and enterprise hosting may require additional investment.

| Work package | Days / hours | Basis | Cost |
|---|---:|---|---:|
| Discovery, process mapping, knowledge setup | 3 days | 8h/day × EUR 95/h | 2,280 |
| Workflow and interface adaptation | 5 days | 8h/day × EUR 95/h | 3,800 |
| Validation, security testing, error handling | 4 days | 8h/day × EUR 95/h | 3,040 |
| Privacy/security/compliance design and review support | 4 days | 8h/day × EUR 95/h | 3,040 |
| Pilot support, training and deployment preparation | 4 days | 8h/day × EUR 95/h | 3,040 |
| **Consultant effort** | **20 days / 160h** | **EUR 95/h** | **15,200** |
| Internal knowledge preparation and adoption | 40h | EUR 42.65625/h | 1,706.25 |
| Additional internal pilot evaluation and training time | 24h | EUR 42.65625/h | 1,023.75 |
| **Total one-time investment (I)** | | | **17,930.00** |

Internal staff time is an opportunity cost, not necessarily incremental payroll. Pilot-specific additional staff time excludes routine qualification activity already in the baseline. The staff rate is a proxy for mixed roles; specialist rates and independent legal advice may raise cost. Release funding in tranches; do not commit all 20 days before readiness and discovery checks.

### Recurring monthly cost

| Cost | Basis | EUR/month |
|---|---|---:|
| Company knowledge stewardship, periodic quality checks | 8h × EUR 42.65625 | 341.25 |
| Technical support / maintenance | 2h × EUR 95 | 190.00 |
| Hosting, monitoring and security overhead allowance | Planning allowance; not a current cloud quote | 60.00 |
| Model API allowance | Budget reserve, including reassessment and test usage; not a price quote | 10.00 |
| **Total monthly cost (R)** | | **601.25** |

Per-case human review and clarification are already counted in assisted task times, not charged again as recurring stewardship. The EUR 10 model budget is deliberately separate from the observed USD test costs, so the model requires no FX conversion. Validate provider pricing, retry overhead, model choice, actual usage and security/hosting requirements before rollout. The current local MVP does not incur the assumed production hosting overhead; trace subscriptions, extra legal review, enterprise access controls or procurement fees are not priced separately and could raise costs.

## 4. ROI, break-even and sensitivity

Nominal undiscounted capacity-value analysis, no VAT, inflation, financing, tax or residual value. Month 1 covers implementation/readiness and months 2–3 represent an illustrative eight-week supervised pilot. Credit zero benefit in the first three months, even if some pilot work is productive; charge operating costs from month 1. Assume steady-state adoption and volume thereafter, subject to go/no-go. The modeled horizons are measured from investment start, not from rollout. If delivery takes longer, revise the ramp and delay benefits.

`Total cost(T) = I + T × R`  
`Gross value(T) = max(T − 3, 0) × B`  
`Net benefit(T) = Gross value(T) − Total cost(T)`  
`ROI(T) = Net benefit(T) / Total cost(T) × 100`  
`Break-even month (continuous) = (I + 3 × B) / (B − R)` when `B > R`; otherwise no payback. Whole-month payback is rounded up. Values calculated on unrounded inputs; monetary outputs rounded to nearest euro.

| Scenario | Horizon | Total cost | Gross value | Net benefit | ROI |
|---|---:|---:|---:|---:|---:|
| Conservative | 12 months | 25,145 | 1,648 | −23,497 | −93.4% |
| Conservative | 36 months | 39,575 | 6,041 | −33,534 | −84.7% |
| Central | 12 months | 25,145 | 13,101 | −12,044 | −47.9% |
| Central | 36 months | 39,575 | 48,036 | 8,461 | +21.4% |
| Upside | 12 months | 25,145 | 29,576 | 4,431 | +17.6% |
| Upside | 36 months | 39,575 | 108,446 | 68,871 | +174.0% |

| Scenario | Monthly steady-state net capacity value | Payback from investment start |
|---|---:|---|
| Conservative | −EUR 418 | No payback under stated assumptions |
| Central | +EUR 854 | 26.10 months; month 27 |
| Upside | +EUR 2,685 | 10.35 months; month 11 |

### Decision sensitivity

At central adoption, case mix, saving and cost assumptions, each screened opportunity contributes EUR 36.39 gross capacity value on average. The approximate thresholds are 17 screened opportunities/month for steady-state operating cost coverage, 33/month for nonnegative 36-month ROI and 77/month for nonnegative 12-month ROI, rounding up to whole opportunities. These are conditional thresholds, not a demand forecast. At 40 screened opportunities/month and the central adoption and mix, the 36-month cost-recovery threshold is approximately 86.5 net minutes saved per assisted detailed case, versus 105 modeled minutes. The use-case pilot target of at least 30% active time reduction is a minimum usefulness gate, not sufficient on its own to establish a positive business case.

If central savings were only half the modeled 105 minutes, gross value falls to EUR 727.82/month; 36-month net benefit becomes approximately −EUR 15,557 (ROI −39.3%). A further EUR 300/month in security or support cost at the central value would reduce 36-month net benefit by EUR 10,800 to approximately −EUR 2,339 (ROI −4.6%). The result is much more sensitive to operational effort and realized time savings than to the observed small inference cost. If the pilot fails, stop rather than accumulating hypothetical 36-month operating losses; the conservative scenario shows the consequence of continuing without a gate.

### Longer-term productisation potential (not included in Teuto ROI)

The current model assumes a single-company implementation. A possible future commercial path is to reuse the qualification engine, TED adapter, assessment schema, validation tests and interface across customers, while configuring company-specific knowledge, reference inventories, policies and sector requirements. Standardised onboarding and shared development and maintenance may reduce marginal integration cost per additional customer; recurring subscription or managed-service revenue could support a reusable software product or SaaS platform. These are hypotheses, not demonstrated economies of scale, validated willingness to pay or commitments to new sectors. Multi-tenant isolation, access controls, configurable evidence rules, sector-specific evaluation, contractual arrangements and support costs would require additional investment and legal review. Do not credit any future platform savings, shared revenue or economies of scale to the standalone Teuto business case. Develop the commercial hypothesis and validation milestones separately in the strategic plan.

## 5. Product and deployment risk register

Qualitative planning estimates, not measured incident probabilities. Likelihood (L) for the contemplated supervised use/transition: 1 rare, 2 unlikely, 3 possible, 4 likely, 5 very likely. Impact (I): 1 minor, 2 limited rework, 3 material operational disruption, 4 serious financial/legal/reputational harm, 5 severe harm or unacceptable legal/security consequence. Score = L × I: 1–4 low, 5–9 moderate, 10–16 high, 17–25 critical. A low score does not override a safety or legal stop condition. Initial ratings are before listed controls; residual estimates assume controls are implemented and demonstrated, not verified outcomes. A risk may remain material despite lower likelihood. Owners are proposed client roles.

| ID / Category | Risk and consequence | Initial L/I/score | Mitigation and verification | Target residual L/I/score | Proposed owner |
|---|---|---|---|---|---|
| R01 Regulatory | Personal, confidential or restricted content transmitted to a model, trace or public repo; privacy/rights breach | 4/5/20 | Minimize fields; reviewed content-bound authorization; default deny, no raw docs or personal data in prototype; verify processor terms, data transfer and retention before real data; test changed-input denial; publication review | 2/5/10 | DPO / IT security |
| R02 Regulatory | Intended use changes or legal classification/obligations misunderstood; inappropriate compliance or eligibility claims | 3/5/15 | Document intended use and role; legal review before pilot/rollout and material changes; maintain technical docs, literacy and human authority; no certification or autonomous legal decisions | 2/5/10 | Legal / compliance |
| R03 Technical | Omitted, invented or misinterpreted requirement, including obligation or clause relationships; false assurance or inappropriate exclusion | 4/5/20 | Source-linked findings, explicit unknowns, targeted validation, independent held-out critical-error review; verify material source coverage; stop on untreated critical defects; human comparison with authoritative documents | 3/5/15 | Bid lead / technical lead |
| R04 Technical | Wrong reference comparability, count/date/metadata or applicable deadline/lot; unsupported qualification | 4/4/16 | Semantic comparison plus explicit supported deterministic checks, preserve common reference conditions, don't infer lot mapping or missing evidence; verify complete dossier and dates manually; regression/holdout tests | 3/4/12 | Bid lead |
| R05 Technical/security | Prompt injection in tender or user text changes behavior or exposes information | 3/5/15 | Treat source text as data, constrain model output and tools, least-necessary context, screening plus review, no autonomous messaging/bidding; adversarial test cases; reject unauthorized inputs | 2/5/10 | IT security |
| R06 Technical | Provider/TED outage, validator false positive, malformed response or runner failure prevents usable result | 4/3/12 | Structured error handling, checkpoints, reviewed dated fallback, explicit source mode, manual route; demonstrate outage and error tests, monitor latency and failure rate | 3/3/9 | Technical lead |
| R07 Ethical | Automation bias: staff treat a finding or missing information as binding eligibility/rejection | 4/4/16 | Four evidence-based statuses and separate relevance/capability, source/evidence inspection, mandatory reviewer sign-off and training; no aggregated eligibility score; sample decision audits | 2/4/8 | Bid lead / Chleo |
| R08 Ethical | Unjustified inference about individuals, affiliation, nationality or protected traits from formal tender declarations | 3/5/15 | Do not assess personal characteristics; refer sensitive/formal declarations to legal review, use only relevant company evidence; targeted semantic review; stop on discriminatory inference | 2/5/10 | Legal / DPO |
| R09 Operational | Outdated or contradictory company knowledge and reference records; self-reported claims mistaken for verified facts | 4/4/16 | Named knowledge steward, version/provenance/evidence levels, contradiction handling, periodic reviews and dependency-aware revision tests; no unreviewed knowledge promotion | 3/4/12 | Knowledge steward / bid lead |
| R10 Operational | Low volume/adoption, excessive review, or weak time savings; poor economics and wasted effort | 4/4/16 | Establish manual baseline and comparable assisted work; track volume, adoption, failure overhead and maintenance; update ROI; timebox pilot and stop if economic gates fail | 2/4/8 | Chleo / finance |
| R11 Operational/security | Unauthorized access, credential exposure or unreviewed trace/publication contents | 3/5/15 | Local demo with synthetic data; secrets ignored, review staged diffs and artifacts, restricted traces; production access controls and secret management required before real deployment; security acceptance tests | 2/5/10 | IT security |
| R12 Operational | Scope creep or reliance on a single model/service undermines reliability, maintainability and delivery budget | 3/4/12 | Freeze core scope, configurable model and regression suite, versioned dependencies, measured cost and latency, at most one validated semantic ID-mismatch correction, no uncontrolled retry or autonomous actions; assess provider changes before adoption | 2/4/8 | Technical lead / finance |

Critical-error exposure is particularly salient for this prototype: real development attempts have encountered semantic-output rejection, source-coverage and mandatory-language validator false positives, and incomplete execution evidence. The final synthetic evaluation completed 12/12 cases structurally but achieved only 9/13 status matches and 5/7 expected question links, below the frozen thresholds. Its original 0/13 grounding score is a scorer defect; the separate 13/13 citation audit does not establish semantic correctness. A successful live development demonstration establishes the scoped functional path, not general reliability on real notices. A failed semantic response was not retained; exact ID-mismatch validation and a bounded corrective call now address the reproduced missing/duplicate/unexpected ID failure modes. Source review gates and conservative failure handling are observed development controls, not evidence that every risk is mitigated. No risk score is revised or reduced solely because the demonstration or citation audit completed. Proposed residual high risks require explicit ownership and acceptance before any real-data pilot; do not roll out where legal/security review or critical reliability gates remain unmet. Compliance specifics are documented separately in the EU AI Act and GDPR deliverables.

## 6. Pilot validation and investment decision

Proposed eight-week supervised pilot, following readiness and discovery. Participants: bid-management lead, representative technical lead, finance/legal and IT/DPO roles, with executive sponsor Chleo. Start with synthetic/approved minimized inputs; only use real internal data after authorization, lawful basis and processor/security checks. Establish the manual baseline with comparable notice content and case complexity before comparing assisted runs. Use independently reviewed expected requirements and evidence, not the system output as ground truth. Counterbalance order or match equivalent cases to reduce learning bias; log staff time across all roles and include failures and review overhead. Record case counts and uncertainty, not only averages.

| Metric | Proposed go/no-go criterion |
|---|---|
| Active staff time | At least 30% reduction versus comparable manual detailed qualification, including review/rework; recalculate economics with actual savings and mix |
| Quality | No degradation in critical requirement coverage/accuracy versus reviewed manual baseline; no untreated critical errors; independently inspect source/evidence and ambiguous cases |
| Oversight | 100% human review before participation decision; no autonomous bids or external messages |
| Security and data | Zero unauthorized transmissions or material privacy/security breaches; test gates and resolve legal/processor requirements before real-data use |
| Usage and economics | Measure actual monthly opportunity volume, eligible case mix, adoption, stewardship and technical support; target positive revised 36-month capacity-value ROI within sponsor-approved budget, with explicit redeployment plan |
| Reliability and experience | Track completion/error rates, model latency and inference cost separately from staff time; verify safe manual fallback; agree operational reliability and usability thresholds before pilot starts |

Stop or suspend on any unauthorized data transmission, untreated critical false assurance, discriminatory inference or inability to review authoritative requirements. Investigate and revalidate before resuming. If business or adoption gates fail, redesign or decline rollout rather than treating sunk cost as justification. Scale only after sponsor, bid lead, technical and legal/privacy review accept the evidence and remaining risks.

## 7. Assumptions to validate before presentation and pilot

- Obtain fresh held-out evidence and current-version latency/cost measurements; reconcile with the MVP documentation. The completed manual live demonstration is distinct from historical synthetic development and frozen independent evaluations. No financial assumption has been replaced by an observed client metric.
- Confirm actual work volumes, quick-reject share, clarification rate, loaded rates, realistic review effort, knowledge maintenance, deployment/security requirements and consultant quote with the prospective client.
- Confirm pilot timing, funding tranche, participants, ownership and legal/data safeguards in the strategic plan and compliance documentation.
- Recalculate scenario results if the above assumptions change. No financial or operational benefit has been measured at Teuto.
