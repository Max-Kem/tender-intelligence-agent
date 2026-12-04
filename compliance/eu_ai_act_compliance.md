# EU AI Act Compliance Assessment — AI Tender Qualification

**Client scenario:** Teuto Business Systems GmbH (fictional)  
**Legal assessment date:** 2026-12-02  
**Technical evidence update:** 2026-12-04  
**Status:** Operational-use assessment with updated demonstration evidence; preliminary intended-use classification and conformity readiness assessment, not legal certification or a declaration of conformity.

**Assessment basis:** A hypothetical genuine deployment at Teuto as a German software supplier, using real corporate knowledge, real reference projects and actual employee inputs. The fictional client and synthetic test records are methodological substitutes for confidential or personal information, not grounds for reducing the compliance standard. All proposed operational facts remain scenario assumptions. Current implementation evidence and unimplemented deployment controls are identified separately.

## Executive conclusion

For the stated bidder-side use, the AI Tender & Opportunity Intelligence Agent is provisionally classified as an AI system outside the high-risk categories of Regulation (EU) 2024/1689, as amended by Regulation (EU) 2026/1744. It supports employees of a software supplier in assessing business opportunities, not a public authority awarding contracts or deciding access to public services. No prohibited use is intended. For the assessed operational scenario, relevant transparency and AI literacy obligations are treated as applicable, subject to the specific statutory conditions and exceptions described below. The term “limited risk” is used only as explanatory shorthand for a non-high-risk system with transparency obligations, not as a separate formal statutory classification. Business and information-security risks remain material.

The recommended next step is bounded discovery and remediation; an operational supervised pilot remains conditional, not an immediate release. The scoped live TED demonstration covers source review, qualification, clarification, selective reassessment, a human decision and local report export. The final frozen 12-case synthetic evaluation completed but failed its status and question-routing gates; its original grounding score is a scorer defect, and the separate 13/13 citation audit does not establish semantic correctness. Local evidence records two synthetic LangSmith traces submitted and flushed, without remote read-back. The provider-side output-marking obligation requires particular attention before any in-scope operational release. Legal and privacy review, verified technical controls and documented human responsibility remain readiness gates.

## 1. System boundary and intended purpose

| Element | Description |
|---|---|
| Intended users | Authorised bid-management staff and technical/commercial reviewers at a German IT supplier; legal review for formal or sensitive declarations |
| Intended purpose | Retrieve and select public TED notices, assess supplied source excerpts against structured company knowledge and reference projects, identify gaps and questions, reassess after responses, support a human participation decision |
| Supporting use cases | Opportunity discovery and simplified reference matching; primary use case is preliminary tender qualification |
| System components | Local Streamlit interface; LangGraph orchestration; GPT-6 Luna (medium reasoning) via OpenAI Responses API; typed records; deterministic validation, checks and question routing; session-based revisions; TED adapter and explicitly selected reviewed snapshot fallback |
| Inputs (assessed operation) | Minimized public notice excerpts and metadata; actual internal service/capability information, reference records and evidence summaries; necessary professional information, employee clarification responses and reviewer decisions. The prototype substitutes synthetic records for real company and employee data. |
| Outputs | Source-linked requirements, separate service relevance and evidence-based capability assessments, four finding states, questions, revision history, a local revision-bound HTML decision report and limitations; no binding qualification verdict or autonomous bid/no-bid decision |
| Excluded uses | Public-authority award/ranking decisions, personal profiling, recruitment or employee evaluation, eligibility for public assistance, safety-critical control, autonomous bidding or communication, legal certification, full procurement dossier review |

The assessed operation may involve real confidential corporate information and incidental personal data (e.g. authorised reviewer identities, professional contact details or signatories). Confidentiality, access control, data minimisation and processor arrangements therefore apply as operational readiness requirements. The system must not rank employees or determine their individual suitability; corporate personnel-capability evidence must be aggregated or role-based wherever possible. Human users must review the applicable authoritative tender documents, evidence, lot mapping and deadlines. The system must not invent or infer personal characteristics (including beliefs) from formal declarations. A missing record is not proof of failure; a self-reported response is not verified evidence. The intended purpose is the boundary for classification, configuration, training, marketing and future change control.

## 2. Legal basis, scope and classification

### Step 1 — Is it an AI system?

Yes. Model-driven extraction and semantic comparison infer assessments and generated content from inputs. Deterministic Python components do not remove the AI character of the combined system. See Article 3(1), (12) and (13) [1, 3].

### Step 2 — Is the activity in scope?

**Operational scenario: in scope.** Assume a system supplied to, or developed and put into service by, an EU business for internal professional tender qualification. The classification and obligations below are assessed on that basis, without relying on a research, testing or educational exemption. Whether the system is sold, licensed or used internally does not by itself determine the provider/deployer roles. [1, 3, 4]

**Separate prototype status:** The educational prototype is developed and tested locally and is not evidenced as commercially supplied or operationally put into service. Article 2(8) excludes qualifying pre-market research, testing and development, but not real-world testing within the meaning of the Act. Article 2(12) has exceptions for certain open-source systems, including systems within Articles 5 or 50. The actual legal status of the prototype, public distribution and any real-world pilot must be reviewed on the facts. These boundaries do not reduce the operational assessment standard.

### Step 3 — Article 5 prohibited practices

No intended function involves manipulation/exploitation of people, social scoring, individual criminal-risk prediction, facial recognition databases, sensitive biometric categorisation, workplace emotion recognition, remote biometric identification or the new prohibited synthetic intimate/child sexual abuse content uses. The tool assesses tender requirements and corporate evidence, not people. Foreseeable misuse includes entering sensitive personal information, using results to assess individuals, or attempting to repurpose the model through malicious instructions. These are outside scope and must be prevented or escalated through bounded inputs, access controls, screening, testing and staff instructions. Recheck Article 5 if capabilities or permitted inputs change. [1, 5]

### Step 4 — Article 6(1) and Annex I (product route)

Not applicable to the intended purpose. The workflow is business decision support, not a regulated product or a safety component requiring third-party assessment under the listed harmonisation laws. The nature of products or services described in a tender does not change the intended function of this bidder-side tool. [1, 6]

### Step 5 — Article 6(2) and Annex III (use-case route)

| Annex III area | Assessment of intended use |
|---|---|
| Biometrics | No biometric recognition, categorisation or emotion inference |
| Critical infrastructure | No operation, safety control or management of critical infrastructure |
| Education and vocational training | No admission, assessment or educational allocation |
| Employment / worker management | Real staff may author responses or provide aggregate capability information. No recruitment, individual personnel selection, staff ranking, performance monitoring or individual task allocation is intended. If personal qualifications are later used to evaluate or select employees, reassess the purpose under Annex III and applicable employment/privacy law. |
| Essential services and benefits | No individual access decisions, credit scoring, life/health insurance pricing or emergency dispatch. Assessing a bidder's corporate liability insurance documentation is not assessing a person's insurance risk. |
| Law enforcement | No policing or criminal-risk assessment |
| Migration, asylum and border control | No such decisions or identity assessment |
| Justice and democratic processes | No judicial assistance or electoral influence |

Public procurement as a source of commercial opportunities does not itself constitute an Annex III category. The buyer's sector and the subject of a notice (e.g. a chatbot service) are not the system's intended purpose. If a later customer proposes an Annex III function, reassess under Article 6, including the conditions of Article 6(3) and any applicable documentation/registration duties under Article 6(4) and Article 49(2). This classification does not rely on the narrow-task derogation, human review alone or the synthetic nature of test records. Substituting genuine corporate evidence and employee inputs does not by itself alter the Annex I/III conclusion while the purpose remains bounded. A real tender containing personnel or exclusion requirements must be handled at corporate level, with sensitive or individual assessments excluded and routed to human legal review. [1, 6, 7]

### Step 6 — Transparency and role allocation

The tool is non-high-risk for the above purpose but generates assessment text and interacts with staff through a UI. Plan for Article 50(1), (2) and (5); evaluate paragraph (4) if text is later published to inform the public on matters of public interest. Article 4 applies to in-scope providers and deployers. Separate GDPR and procurement rules remain relevant. [1, 8, 9]

| Actor | Prospective AI Act role and responsibility |
|---|---|
| Product company / consultant supplying the system under its own name | AI system provider: intended purpose, relevant transparency, documentation, safe release and literacy measures |
| Teuto using the system under its authority | Deployer: appropriate use, literacy, review, operational controls and feedback |
| Teuto developing/having it developed and putting it into service under its own name | May also be provider; allocate responsibility on actual supply and use, not merely contract labels |
| OpenAI | Upstream model provider; separate general-purpose AI model obligations where applicable. Integration does not make the project a GPAI model developer; verify available downstream information and contractual/technical features |
| TED / Publications Office | Data source, not a provider of this qualification system |

There is no current evidence of an actual client-provider contract. Provider/deployer roles must be confirmed before operational use. Privacy roles are separate from AI Act roles. [1, 3, 10]

## 3. Obligations and control mapping

The consolidated legal framework includes the Digital Omnibus amendment. Article 4 and the original prohibited practices have applied since 2 February 2025; Article 4 was revised in July 2026; the new prohibited-content provisions of Article 5(1)(ba), (bb), (1a) and (1b) apply from 2 December 2026. Article 50 applies from 2 August 2026. The narrow transition for Article 50(2) for systems already marketed before that date ends 2 December 2026. The amended high-risk application dates are 2 December 2027 for Annex III and 2 August 2028 for the Article 6(1) product route. These later dates do not defer the relevant transparency requirements for this system. [1, 2, 8, 9, 11]

| Provision / control | Applicability and implementation evidence | Remaining action / owner |
|---|---|---|
| Art. 5 | Intended use excludes prohibited practices; model instructed to treat source text as data. Bounded access and output validation are partial preventive controls. | Test misuse, including sensitive declarations and personal scoring; restrict input/output and escalation procedures before release. Technical lead / legal. |
| Art. 4 | Literacy measures required for the assessed in-scope provider/deployer; no completed client training evidenced. | Deliver and record role-based training in section 5. Provider / bid lead. |
| Art. 50(1), (5) | Current UI identifies an AI-supported assessment concept and human review boundary, but exact first-interaction disclosure/accessibility has not been independently verified. | Add or verify prominent plain-language AI disclosure before the first assessment and accessible labels; test rendered UI. Product lead. |
| Art. 50(2) | Generated assessment content is more than routine editing. Conservatively treat marking/detection obligation as applicable to generated text; no verified machine-readable marking or detection mechanism. | Obtain upstream marking/detection information; assess an effective, interoperable, technically feasible approach for generated text and export paths, including controlled Python-assembled outputs. Test detectability and preservation, document limits and obtain legal review. Visible UI labels or JSON provenance alone do not establish compliance. Provider / technical lead. |
| Art. 50(3) | Not applicable: no biometric or emotion recognition. | Maintain scope boundary. |
| Art. 50(4) | No intended deepfake generation or publication of public-interest information. Internal assessments are distinct from public communications. | If publishing AI-generated public-interest text, assess disclosure duty and any applicable human editorial review/responsibility exception. Do not assume internal human review exempts all publication or Art. 50(2). Legal / communications. |
| Art. 9–15, 17, 26, 27, 43, 47–49, 72–73 | High-risk-specific obligations not triggered by the stated purpose; no claim that these are mandatory here. Selected risk, logging, oversight and testing practices voluntarily borrowed. | Reclassify on intended-purpose change and implement relevant obligations before regulated use. Legal / provider. |
| Art. 53–55 | Duties for applicable GPAI model providers are distinct from duties of the downstream system provider. | Confirm upstream documentation, integration terms and available features; no claim of upstream conformity. Procurement / technical lead. |
| Art. 95 | Voluntary risk management, data governance, oversight and accessibility controls support trustworthy deployment. | Adopt proportionate controls, evidence and periodic review. Provider / deployer. |

The Act does not replace privacy law or tender-specific legal review. See the accompanying GDPR documentation and ROI/risk register. No legal assurance is inferred from a source-linked finding, passed unit test, trace or model name.

## 4. Conformity assessment summary (management review)

**Assessment object:** Versioned local prototype for preliminary bidder-side tender qualification. **Assessment method:** intended-purpose classification, review of source/data boundaries and selected implementation evidence, risk-to-control mapping and readiness checklist. **Outcome:** provisionally non-high-risk; no mandatory high-risk conformity assessment route identified. This is a voluntary internal readiness review, not the formal Article 43 procedure, a CE marking assessment, third-party audit or EU declaration under Article 47.

| Readiness criterion | Evidence at assessment date | Verdict |
|---|---|---|
| Intended purpose and prohibited-use boundary | Bounded workflow, no autonomous bids, explicit human review | Defined; misuse tests and release instructions pending |
| Source/data control | Minimized TED excerpts; reported default-deny gate and content-bound review mechanism; synthetic company knowledge substitutes for actual internal records | Partial evidence; operational acceptance requires approval and protection of actual corporate inputs, employee responses and derivatives, full outbound payload checks, source-specific limitations, supplier/processor terms and trace settings |
| Correctness and reliability | Scoped live TED qualification and revision-2 report demonstrated. Final frozen synthetic evaluation: 12/12 structurally complete, 9/13 status matches and 5/7 expected question links; zero critical false supported matches, critical omissions, or invented mandatory clauses. Frozen gates failed. Separate citation audit: 13/13 source/unit IDs and exact quotes; this does not establish semantic correctness. | Partial; acceptance targets are unmet. Remediate observed status and question defects and repeat reviewed evaluation before operational pilot |
| Human review and fallback | Live source review, separate question audiences, one partial self-reported answer, selective reassessment, explicit human decision and current-revision report demonstrated; offline fallback and error checks reported | Partial: completed demonstration; current-version fallback/error acceptance and actual user training remain open |
| Transparency | AI-assisted assessment concept and provenance fields | Open: verify Article 50(1)/(5) notice and Article 50(2) marking/detection |
| Reproducibility and traceability | Versioned schemas, frozen inputs/results, recorded call usage and a manually inspected revision-bound report; one earlier failed live semantic response was not retained | Partial: execution record marks two synthetic LangSmith EU traces submitted and flushed, but remote availability was not independently verified; release review remains pending. Traces are not full explainability |
| AI literacy and ownership | Proposed roles and training plan | Open: no actual pilot or training completion |
| Privacy/security and monitoring | Local configuration, ignored secrets/private replay; risk register and planned safeguards | Open: contractual, operational, retention/access, incident and privacy checks before real client data |

**Operational readiness verdict: conditional / not yet ready for real-data deployment or operational pilot.** The final 12-case frozen synthetic evaluation failed its status and question-routing targets; the 0/13 original grounding score is a scorer defect, while the separate 13/13 citation audit is not semantic validation. The non-high-risk classification is not a compliance certificate. The completed educational live demo with synthetic company information and specifically reviewed public excerpts demonstrates functionality within its restricted context, but cannot establish performance, legal compliance or confidentiality controls for genuine client records. Before a genuine supervised pilot, remediate the observed defects and pass the unchanged engineering gates on reviewed cases; determine the legal status of the activity, close applicable legal/transparency and security gates, confirm safe fallback, approve source/data flows and appoint owners. Stop on unauthorized transmission, critical unsupported assurance, discriminatory inference or inability to review authoritative requirements. Require sponsor and legal/security acceptance of remaining risks. Before operational deployment, document technical marking/detection compliance or a supported legal determination of applicability, completed training, monitoring and revised investment case. No automatic release on the basis of test count or API cost.

**Proposed sign-off record (not executed):** system version and model configuration; assessed purpose and legal version; evidence references and sample sizes; outstanding issues and corrective actions; provider technical owner, Teuto bid lead, legal/privacy/security reviewers and executive sponsor; date, restricted-use conditions and decision. Reassess upon model/provider change, new data classes, expanded automation, new user population, sector or purpose, material incident or relevant legal change. A reusable multi-client platform remains a future proposal and requires a separate classification and release assessment.

## 5. AI literacy programme (Article 4)

The amended Article 4 still requires appropriate measures supporting staff literacy, tailored to their roles and contexts; it no longer mandates guaranteeing a particular individual literacy level. There is no prescribed certification for this programme. The following is a proposed pilot control, not completed training. [8, 12]

| Audience | Proposed training | Duration | Practical evidence |
|---|---|---:|---|
| Bid-management users | AI disclosure, purpose, source coverage, four statuses, evidence levels, ambiguous lots/deadlines, manual checks, questions and safe fallback | 60 min | Review one synthetic tender; identify unsupported assurance and distinguish missing vs negative evidence |
| Technical reviewers / knowledge stewards | Data provenance, reference comparison, self-report vs documented evidence, conflicts, selective reassessment and version control | 45 min | Resolve a synthetic evidence gap without promoting self-report to verified |
| IT / system operators | Model boundaries, prompt injection, default-deny transmission, secrets, logging/trace minimization, model changes, failure and incident response | 60 min | Demonstrate a blocked unreviewed source, simulated outage and safe recovery |
| Legal/privacy and management | Intended-use classification, transparency, GDPR/procurement boundaries, oversight, economic and quality gates | 30 min | Approve or stop a fictional case based on incomplete evidence; identify when reclassification is needed |

Provider supplies instructions and training materials; deployer bid lead schedules training before access, with IT/legal contributions. Maintain an internal record of date, role, version, materials and exercise completion; collect only necessary employee information. Provide targeted remedial instruction when unsafe use is observed, refresh on material changes and periodically during the pilot. Review training effectiveness through observed behaviour and incident feedback, not merely attendance. Proposed competency checks are internal safeguards rather than a legally mandated score. Include contractors operating the system on behalf of the organisation.

## 6. Technical documentation outline and evidence plan

Use an Annex IV-inspired proportional structure voluntarily; Annex IV is a high-risk documentation requirement and not mandatory for the current classification. Maintain the following dossier under version control with access separation for private records. [1, 13]

| Dossier component | Planned or existing evidence | Status |
|---|---|---|
| System description and intended purpose | `use_case_definition.md`, this assessment, README, documented excluded uses | Defined |
| Architecture, data and interfaces | `mvp/engine/`, `mvp/models/`, `mvp/ted/`, session service, UI, `mvp/model_configuration.md`, `mvp/data_sources.md` | Implemented; final architecture/configuration review pending |
| Data governance and provenance | Operational inventory of real corporate records and personal-data categories, source authorisations, access/retention rules, approved-input procedure and privacy documentation; synthetic fixtures as development evidence only | Partial; verify controls on representative permitted inputs before real-data use |
| Model design and human-machine interaction | Prompt/schema and rule version, selected model and reasoning, uncertainty/constraint checks, UI instructions | Partial; scoped manual UI/evidence review completed; final synthetic evaluation exposes unresolved semantic/question-quality issues |
| Validation and performance | Unit/regression tests, frozen held-out cases, actual E2E/error results, cost/latency and limitations in `mvp_documentation.md` | Final synthetic evaluation completed (12 cases, 24 calls) but failed its frozen acceptance gates; citation scorer defect and separate audit documented in `mvp/evaluation/final/evaluation_documentation.md` |
| Risk management and cybersecurity | `roi_risk_assessment.md`, default-deny gates, secure configuration, adversarial/failure tests, proposed monitoring | Partial; release controls and incident process pending |
| Transparency and oversight | First-interaction disclosure, output marking/detection design, question routing, human review and revision logs | Marking and final interaction verification open |
| Change control and operational monitoring | Versioned model/configuration, regression gates, failure/incident register, owner and periodic review | Proposed; no live monitoring or production deployment evidenced |

Document failures alongside successful runs. Do not publish private raw captures, internal approvals, credentials or sensitive traces. Monitoring should track source coverage, critical errors, completion rates, human corrections, evidence gaps and costs, with manual fallback and a release rollback process. A system trace describes observed execution; it does not prove that the model's internal reasoning is correct or fully explainable.

## 7. Legal sources and limitations

Legal assessment based on official legislation and European Commission AI Act Service Desk article texts/guidance as reviewed on 2026-12-02. The 2026-12-04 update reconciles technical evidence only; it does not constitute a new legal-source review or legal approval. The Service Desk reproduces the consolidated text dated 27 July 2026; direct EUR-Lex consolidated HTML retrieval encountered a verification challenge, so relevant amended provisions were inspected through the official Service Desk. Official legislation prevails over summaries. This document is a project-specific preliminary assessment, not professional legal advice. Verify current consolidated law, applicable guidance, German implementation and actual product/supply arrangements before an operational release.

1. Regulation (EU) 2024/1689, [consolidated text as at 27 July 2026](https://eur-lex.europa.eu/eli/reg/2024/1689/2026-07-27/eng); [original Official Journal text](https://eur-lex.europa.eu/eli/reg/2024/1689/oj/eng).
2. Regulation (EU) 2026/1744, [Digital Omnibus on AI](https://eur-lex.europa.eu/eli/reg/2026/1744/oj/eng); [Commission AI Act overview](https://digital-strategy.ec.europa.eu/en/policies/regulatory-framework-ai).
3. Commission AI Act Service Desk, [Article 3 — Definitions](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-3).
4. [Article 2 — Scope](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-2).
5. [Article 5 — Prohibited practices](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-5).
6. [Article 6 — High-risk classification](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-6).
7. [Annex III — High-risk use cases](https://ai-act-service-desk.ec.europa.eu/en/ai-act/annex-3).
8. [Article 4 — AI literacy](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-4).
9. [Article 50 — Transparency](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-50); [Commission transparency FAQ](https://digital-strategy.ec.europa.eu/en/faqs/transparency-obligations-under-article-50-ai-act).
10. [Article 53 — GPAI model provider obligations](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-53).
11. Commission, [Enforcement framework and implementation dates](https://digital-strategy.ec.europa.eu/en/policies/enforcement-ai-act); [Article 113](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-113).
12. Commission, [AI literacy Q&A](https://digital-strategy.ec.europa.eu/en/faqs/ai-literacy-questions-answers).
13. [Annex IV — Technical documentation](https://ai-act-service-desk.ec.europa.eu/en/ai-act/annex-4); see also Articles 43, 47–49 and 95 in [AI Act Explorer](https://ai-act-service-desk.ec.europa.eu/en/ai-act-explorer).
