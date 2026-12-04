# GDPR Documentation — AI Tender Qualification

**Client scenario:** Teuto Business Systems GmbH (fictional)  
**Legal assessment date:** 2026-12-02  
**Technical evidence update:** 2026-12-04  
**Status:** Operational-use privacy assessment with updated demonstration evidence; proposed controls, not a certification of GDPR compliance.

**Assessment basis:** Assume a genuine internal deployment at Teuto, with actual company records, customer reference projects, bid-team users and human decisions. Synthetic test data substitutes for real confidential and personal information solely for the capstone. The processing register, legal-basis analysis, DPIA and safeguards assess the intended real operation; they are not reduced because the development data is fictional. No actual client processing, legal approval or implementation of proposed controls is asserted.

## Executive conclusion

The assessed bidder-side assistant evaluates business opportunities and corporate evidence, not natural persons. Its core purpose can be achieved predominantly with non-personal corporate facts, but a real operation will process identifiable employee/user information and may encounter personal data in reference evidence, tender notices and responses. GDPR therefore applies to the personal-data processing of the assessed operation. Real corporate data can also be commercially confidential even where GDPR does not apply. Public availability does not remove GDPR obligations and screening is not proof of anonymisation. The local MVP uses synthetic company knowledge and reviewed, minimized public TED notice excerpts; this is a development constraint, not an exemption assumed for the operational analysis.

A supervised pilot is recommended only after the actual controller has approved the processing purposes, lawful bases, processor arrangements, retention schedule and access controls. Real employee profiles, named reference contacts, CVs, special-category data, raw tender attachments and client-confidential records must not be uploaded to the current prototype. No operational customer deployment or completed legal review is claimed.

## 1. Scope, data subjects and responsibilities

The intended workflow supports Teuto's bid-management and technical/commercial reviewers. It retrieves tender notices, compares requirements with corporate information and reference projects, generates questions and reassesses selected findings after a response. An authorised human makes the final participation decision. No autonomous tender submission, external clarification messages, employee assessment, public-authority award decision or individual profiling is intended.

| Data category | Intended real business operation and data subjects | Current prototype evidence |
|---|---|---|
| Tender metadata and excerpts | Actual public notice fields; incidental buyer representatives, individual contractors or names embedded in free text. Exclude unnecessary contact data before transmission. | Selected TED fields, content-bound review, explicit snapshot fallback |
| Company profile and evidence | Actual service portfolio, organisational capabilities, financial/insurance and certification records; identifiable staff responsibilities, signatories and professional qualifications may appear in underlying records. Use corporate-level summaries and role labels, not full personnel files. | Fictional company and synthetic records |
| Reference projects | Actual project scope, dates, values, recipient type and evidence links; customer contacts and project personnel may be identifiable. Restrict underlying contracts and minimise customer-identifying information. | Synthetic project inventory |
| Clarifications and human review | Actual bid-team users, identities/roles, response authors, free-text responses, reviewer decisions and audit records. | Synthetic responses; session-based review, revisions and a locally exported decision report |
| Technical records | Actual user/account identifiers, IP addresses, timestamps and usage; diagnostics could reproduce inputs or outputs. | Model identifiers, usage and latency, local execution records |

Assume that personal data is present at least in user administration, review accountability and source screening, even if the LLM receives only minimised corporate facts. For the real deployment, authenticated accounts and approved internal knowledge access are required; these are not claimed as current prototype features. Corporate information is not inherently personal data, but sole-trader details and information that identifies a person can be. Pseudonymised data remains personal data where re-identification is possible. Procurement declarations relating to religion, nationality or ownership must not be used to infer personal beliefs or characteristics. Article 9 and Article 10 data are excluded from the permitted pilot input; accidental detection triggers quarantine and privacy review rather than inference.

### Roles (assessed operational arrangement; subject to contracting verification)

| Actor | GDPR role / responsibility |
|---|---|
| Teuto | Controller for its own tender qualification, internal records and staff use; defines purposes, access, retention and rights handling |
| Implementation consultant / future platform provider | Processor if acting solely under Teuto's documented instructions; separate controller for any independently determined purposes, subject to separate assessment |
| TED / Publications Office | Independent source operator for published notices; not Teuto's processor merely because Teuto retrieves data |
| OpenAI API | Intended processor for customer content under applicable service terms and Article 28 arrangements; independently determined account/security processing must be assessed separately |
| LangSmith (if enabled) | Potential processor for hosted observability data; separately assess account/service processing, terms and subprocessors |
| IT/security and privacy lead | Operational control owners; involve the DPO where appointed or legally required |

Roles depend on actual contracts and processing, not product labels. No contract, DPA, account entitlement or DPO appointment has been established for the fictional company. Confirm the actual API customer and contracting entity before a real pilot. The prototype developer remains responsible for any actual personal data processed during development, including account and diagnostic information.

## 2. Data flow and trust boundaries

```text
Public TED Search API                 Local reviewed snapshot
  | selected notice fields               | explicit fallback reason/date
  +-------------------+------------------+
                      v
       Local Streamlit / TED adapter
       allowlist -> normalize -> screen -> content-bound review
                      |
       unreviewed/changed content: STOP before model call
                      |
                      v
       Local LangGraph workflow <--- Approved real company knowledge
                      |               and reference inventory
                      | approved source + scoped evidence
                      v
       OpenAI Responses API (external processing boundary)
       extraction / semantic assessment; store=False
                      |
                      v
       Local validation, numeric/date checks, evidence mapping
                      |
                      v
       Findings -> separate questions -> human response
                      |                     |
                      |        scoped reassessment (external API)
                      v                     |
       Human review and session revision <--+
                       |
                       v
        Local HTML decision report (human-reviewed revision)

       Optional evaluation boundary: LangSmith hosted traces
       Automatic tracing off; one controlled synthetic run recorded two
       EU traces submitted/flushed; remote availability not read back.
       No traces from reported real-TED acceptance runs.

       Operational access, review and audit records (proposed)
       -> restricted retention, rights and deletion controls

       Local execution evidence / private diagnostic captures
       -> separate content and security review before publication
```

**Operational data path:** The above diagram models actual corporate inputs and staff responses. At ingestion, identify data categories, purpose, source and access rights; restrict original evidence to authorised staff. Before each external call, minimise and approve the exact outbound information, including clarification responses, not just public TED excerpts. Store only necessary reviewed findings and decision records with a controlled lifecycle. Treat confidential business data separately from GDPR personal data, and protect both. The current implementation does not yet evidence all of these controls.

**Prototype evidence:** The current application runs locally with session state, not an evidenced production database or multi-tenant hosting system. Local processing does not make the external model call local. The model receives reviewed tender material and the company information necessary for the relevant assessment cases; the extraction phase does not require the entire company inventory. Responses, findings, revision history and downloaded HTML reports may contain copies or derivatives of inputs. Report export is local, makes no model call and does not send the file to a recipient. Downloaded copies require the same access, retention, deletion and sharing controls as other bid records; a session reset does not delete them, separately persisted evidence or vendor-side records.

The reported TED adapter excludes contact fields and document links, flags selected patterns, preserves source provenance and requires explicit review before external transmission. A bounded content review was performed for two specific notice projections; changed and unreviewed content was blocked in reported offline checks. The complete notices and referenced documents were not reviewed. A scoped live TED demonstration subsequently completed the normal path through source review, qualification, partial response, reassessment, human review and report export with synthetic company evidence. A separate final evaluation used synthetic inputs only; local execution evidence records two LangSmith EU traces submitted and flushed, but no remote read-back was performed. Its frozen acceptance gates failed, and it does not establish that every notice or real client payload is safe. The gate is a data-handling safeguard, not a lawful basis, a guarantee of anonymisation or blanket permission for future notices.

## 3. Processing register and lawful bases

The following is an Article 30-style assessment of the intended real operational processing, including an initial supervised pilot. The purposes, personal-data categories, recipients and candidate bases are evaluated as if the company records and users were real. The stated retention periods are bounded pilot planning assumptions; an ongoing service needs an approved operational schedule for each purpose rather than indefinite retention. Actual controller details, legal bases, recipients, locations, retention and owner approvals must be completed before personal data is permitted. Where no personal data is involved, GDPR lawful-basis requirements do not apply to that content; the remaining contractual and security duties still matter. Article 6(1)(f) is a candidate basis, not an automatic authorisation: document purpose, necessity and balancing, including reasonable expectations, less intrusive alternatives and objection handling. Consent is not the default for employees. Article 6(1)(b) does not generally justify processing a representative's data merely because the employer has a contract.

| Processing / purpose | Real operational data / data subjects | Proposed legal basis if personal data is necessary | Recipients | Proposed retention / disposal |
|---|---|---|---|---|
| Retrieve and screen notices for business opportunities | Public notice fields; incidental buyer contacts or sole traders | Art. 6(1)(f), subject to balancing; exclude identities not needed | Authorised local bid staff; TED receives request/network metadata | Unreviewed material not retained routinely; quarantine only for review, proposed maximum 7 days unless incident/legal hold |
| Maintain corporate knowledge and reference inventory | Actual corporate service facts, reference project attributes and internal evidence; professional staff/customer contacts and signatories where necessary | Art. 6(1)(f), subject to balancing; prefer corporate-level facts and role labels | Authorised knowledge owner and reviewers | Review quarterly; delete obsolete or unnecessary identifiable details; remove pilot-only copies within 30 days after pilot close |
| Extract and qualify tender requirements | Reviewed notice, scoped evidence, model output; incidental personal data if expressly approved | Same documented qualification purpose under Art. 6(1)(f); processor disclosure separately authorised and safeguarded | Authorised reviewers; contracted API processor and approved subprocessors | Local working data for session; pilot evaluation copies up to 30 days after pilot close, unless justified separately; provider retention subject to contract |
| Record clarification responses and reassess | User responses, roles, evidence links and revision history | Art. 6(1)(f), subject to balancing and employment-law review; no performance monitoring | Authorised reviewers; API processor receives only necessary approved inputs | Working session; necessary pilot review record up to 90 days after pilot close; delete unnecessary free text earlier |
| Record human participation decision | Actual reviewer identity/role, decision, evidence and rationale | Art. 6(1)(f) for internal governance; specific legal obligation only if identified | Bid owner, management and legal as needed | 90 days after pilot close for pilot-only records; operational bid-file retention separately set under applicable legal/contractual requirements |
| Security and controlled evaluation | Minimal run metrics, errors, account/user identifiers and access records; exclude real personal prompt content from hosted evaluation | Art. 6(1)(f) for security and quality assurance; Art. 6(1)(c) where a specific statutory duty applies | Restricted IT/security team; approved observability processor if used | Proposed 30 days for routine logs; incident records retained only as justified; vendor expiry separately confirmed |
| Handle rights requests and privacy incidents | Requester identity, correspondence, incident details | Art. 6(1)(c) for applicable GDPR obligations | Privacy lead, security, processor support, supervisory authority where required | Proposed 12 months after closure for accountability, subject to legal review and justified holds; delete verification documents promptly |

**Access and accountability:** For actual user account provisioning and access administration, process only work identity, role, access rights and necessary authentication/security metadata. Restrict access to IT and authorised administrators; document the applicable employment-related or security basis with German legal review, disable accounts promptly when access is no longer needed, and retain necessary audit records according to the security schedule. This operational processing is required independently of whether model inputs have been de-identified. For genuine employee response and review records, establish the applicable employment-data legal framework and staff transparency; do not rely on blanket employee consent or use the audit trail for performance scoring.

The proposed periods are planning assumptions, not implemented automatic deletion controls or legal minimums. Teuto must establish a retention owner, documented deletion process, backup expiry and periodic checks. Archive a bid record only under an independently established business or legal retention purpose; do not retain all model inputs indefinitely. Despite the assumed 85 employees, recurring processing may fall outside the limited Article 30(5) small-organisation exception; maintain a register regardless.

## 4. Third parties, transfers and retention

**OpenAI.** The current model configuration is GPT-6 Luna with medium reasoning via Responses API. Reported runs use `store=False`, with provider automatic retries and external tracing disabled. The current implementation permits at most one explicit semantic correction on a requirement-ID mismatch using the same authorised payload; no unrestricted whole-workflow retry is introduced. This is an additional potential external processing event and must remain within the approved data scope. The API data controls documentation describes default non-use of API content for model training absent opt-in, and ordinary abuse-monitoring retention of up to 30 days with exceptions [2]. `store=False` limits application-state persistence; it does not establish zero retention, EU-only processing or deletion of all logs. Confirm effective project settings and applicable terms. OpenAI publishes a DPA with international-transfer provisions [3]; the actual contractual coverage, subprocessors, model/endpoint residency eligibility and approved retention controls remain unverified. Do not assume Zero Data Retention or regional processing based on availability of an option.

**LangSmith.** LangGraph can execute locally without hosted tracing. Hosted traces can duplicate prompt text, outputs and metadata and represent an additional disclosure, not simply a local debug log. For this capstone, restrict any external trace to synthetic evaluation content following review of the exact payload. Keep TED and actual client/user data out of hosted traces until separately authorised. LangChain publishes standard and enterprise DPAs [4, 5]. Verify the actual plan, effective terms, processing locations, retention/deletion controls and any product-improvement use before real-data tracing. An announced self-serve terms/privacy/DPA update effective 15 December 2026 is relevant to future deployment and requires review [6]. No hosted region, retention setting or executed DPA is claimed.

**TED and publication.** The source query should contain only necessary public search criteria, not internal company data. Public notice reuse and processing of personal data are separate questions. Do not publish unreviewed raw notices, client information, secrets, private diagnostic payloads or approval records. A public Git repository, dashboard, screenshot, video or shared trace may expose information beyond the original audience and is a distinct disclosure. The current bounded test review is not publication permission.

**Chapter V transfer gate.** Before transmitting personal data, identify each recipient, processing and remote-access location, onward transfer and applicable legal mechanism. Use a valid adequacy decision (including verified recipient coverage where relevant) or appropriate Article 46 safeguards such as the applicable SCCs, with a transfer assessment and supplementary measures where necessary. An EU region or a DPA alone does not establish compliance. Article 49 derogations are not a routine outsourcing strategy. If lawful processing, contractual coverage or transfers cannot be demonstrated, do not enable real personal data transmission. Keep secrets in local environment configuration, never in prompts, traces or repository files.

## 5. Short DPIA — highest-risk processing

**Process assessed:** A real Teuto bid team sends approved excerpts and scoped actual company/reference evidence to the external model for assessment and reassessment, including free-text employee responses; human reviewers retain findings and decision records. Incidental identifiable professional information and diagnostic copies may exist. Hosted observability is optional and restricted to reviewed synthetic evaluation by default. This is the intended operational data flow, not a DPIA of synthetic records. This is the highest privacy-risk path because data can cross a service boundary, be reproduced in generated findings and persist in additional records.

**Necessity and proportionality:** Preliminary bidder qualification needs service descriptions, corporate capabilities, project attributes and evidence status, not identities, CVs, beliefs or staff performance scores. Use role labels, project IDs, minimised evidence summaries and local review. Do not send full tender dossiers or entire employee/customer files. Compare alternatives including manual review, local preprocessing and no external tracing. No individual evaluation or solely automated decision with legal or similarly significant effects on an individual is intended (Article 22).

**Screening:** Article 35 concerns likely high risk to individuals, not the AI Act system category. For the assessed real operation, innovative technology combined with internal and external data sources, employee inputs, accidental sensitive content and external processing warrants a precautionary DPIA before real-data use. The intended purpose excludes individual profiling, systematic employee monitoring and routine special-category processing; the available facts do not conclusively establish a mandatory statutory DPIA under Article 35. Confirm the obligation against actual scale, categories, monitoring, purposes and competent German supervisory authority lists. Synthetic-only development tests provide no evidence that these real-data risks have been eliminated. Consult privacy lead/DPO where applicable and affected staff or representatives where appropriate. This short assessment is preparatory, not an approved statutory DPIA.

Scores are illustrative privacy-risk estimates (likelihood L and impact I, each 1–5; score L×I). Residual scores assume the proposed mitigations are effective and have not been independently measured. Focus is harm to people, not commercial ROI.

| Risk to individuals | Initial L/I (score) | Proposed mitigation / owner | Target residual L/I (score) |
|---|---:|---|---:|
| Accidental disclosure of named contacts or employee data to model | 3/4 (12) | Allowlist, human source review, safe role labels, free-text screening, stop/quarantine; privacy lead + IT | 1/4 (4) |
| Sensitive inferences from declarations or personnel material cause discrimination or reputational harm | 2/5 (10) | Prohibit personal profiling and Art. 9/10 inputs; manual legal review; do not infer beliefs; bid owner/legal | 1/5 (5) |
| Incorrect attribution of a person's qualifications or actions | 3/4 (12) | Source links, explicit unknowns, evidence levels, correction process, human review; knowledge owner | 1/4 (4) |
| Unauthorised access or uncontrolled onward transfer of prompts and traces | 3/5 (15) | DPA, transfer assessment, least privilege, restricted retention, synthetic-only traces, no public sharing; IT/privacy lead | 1/5 (5) |
| Copies survive deletion or rights request | 3/3 (9) | Data inventory, deletion across session/logs/vendors/backups, retention checks; IT/privacy lead | 1/3 (3) |
| Staff use evolves into employee monitoring or performance scoring | 2/4 (8) | Explicit prohibited purpose, aggregated quality metrics, staff notice, no individual productivity ranking; management/privacy lead | 1/4 (4) |

**Decision for the assessed real operation: conditional / not ready for personal-data processing.** The proposed residual scores are target estimates, not measured risk reductions; assess current residual risk again using actual controls before approval. Real-data pilot release remains conditional on verified mitigations and accountable controller approval. The existing capstone remains restricted to synthetic and specifically reviewed public inputs; it is not authorised to ingest real employee or client records. Any unresolved high residual risk requires redesign or, if Article 36 applies, prior consultation with the supervisory authority before processing. Review the DPIA after changes to data categories, provider, tracing, storage, scale, intended use or architecture.

## 6. Rights and transparency

Before a real pilot, provide a plain-language employee/user notice (Art. 13) and assess Art. 14 duties for indirectly obtained personal data from public sources or company records. Explain controller/contact, purposes, bases and legitimate interests, source, recipients, transfers, retention, rights and human decision authority. Public sourcing is not itself an Art. 14 exemption; document any applicable exception individually. Offer a designated privacy contact through existing company channels; no fictional contact address is asserted.

| Rights | Operational handling |
|---|---|
| Access (Art. 15) | Locate relevant personal data, sources, recipients and associated findings; provide intelligible copies subject to others' rights |
| Rectification (Art. 16) | Correct the authoritative record, flag invalid findings, reassess affected requirements and restrict outdated copies as appropriate |
| Erasure (Art. 17) and restriction (Art. 18) | Evaluate statutory grounds/exceptions; stop reuse, delete or restrict active data, diagnostics and copies, request processor deletion where required |
| Recipient notification (Art. 19) | Notify recipients of correction, erasure or restriction as required, subject to statutory exceptions |
| Portability (Art. 20) | Assess applicability (automated processing based on consent or contract); not automatically applicable to proposed legitimate-interest processing |
| Objection (Art. 21) | Evaluate objection to legitimate-interest processing and cease unless lawful overriding grounds apply |
| Automated decisions (Art. 22) | No such individual decision intended; investigate and prevent misuse or rubber-stamping |

**Example rights workflow:** Receive request → proportionate identity verification → log deadline → identify relevant source, assertion, response, finding and derivative records → restrict reuse during investigation where appropriate → correct/delete as required, including vendor requests and backup lifecycle handling → communicate outcome and exceptions. Respond within one month under Art. 12(3); where a permitted extension is necessary, inform the requester within that month with reasons. Rights are not absolute; explain any lawful refusal and complaint route. Do not send extra identity documents to the LLM to resolve the request. The MVP's session revisions and exported reports are not a production rights-management system. A real pilot must demonstrate these workflows with test data, including deletion and re-assessment, before personal data is admitted.

## 7. Technical and organisational measures / readiness checklist

| Control | Current position | Pilot gate / owner |
|---|---|---|
| Purpose limitation and minimisation | Synthetic knowledge; selected TED fields; reported content-bound review | Establish approved actual company/reference data categories, review exact outbound payloads including user responses, protect confidential information and exclude unnecessary personal data; privacy lead/IT |
| Accuracy and human oversight | Source links, four finding states, evidence levels and selective revision preservation demonstrated in a bounded live TED case with synthetic company data; final 12-case synthetic evaluation failed its status and question-routing gates | Remediate and pass the unchanged engineering gates on reviewed cases; establish and exercise human-review procedure; bid owner |
| Access security (Art. 32) | Local loopback application; secrets excluded from Git per reported checks | Managed accounts, least privilege, MFA, approved hosting, encryption in transit/at rest, access review and confidentiality controls for actual internal evidence; IT |
| Retention and deletion | No evidenced production persistence/deletion policy; local diagnostics may remain | Enforce schedule, backup expiry, deletion tests, vendor retention verification; IT/privacy lead |
| Processor and transfer controls | Public vendor documentation available; actual account arrangements unconfirmed | Article 28 contracts, subprocessors, Chapter V review and documented settings; legal/privacy lead |
| Observability | Automatic tracing is off by default and was disabled in reported real-source tests; one synthetic evaluation's local record marks two EU traces submitted/flushed, with no remote read-back | Verify actual plan, retention, deletion and forwarding behavior; use synthetic-only traces until separately approved; IT |
| Incident response | Data gate and safe failure handling; no operational incident response exercised | Test escalation, containment, assessment and notifications; IT/privacy lead |
| Public release | Separate review required | Inspect actual code, fixtures, logs, images, videos, history and shared links before publication; release owner |

In a suspected personal-data breach, stop affected processing, contain access, preserve necessary restricted evidence and notify the controller/privacy lead immediately. Assess affected people, categories, recipients and risks. Processors notify the controller without undue delay; the controller notifies the competent supervisory authority without undue delay and, where feasible, within 72 hours of awareness unless unlikely to present a risk (Art. 33). Notify affected individuals without undue delay where Art. 34 requires it. Document the incident and decision even when external notification is not required. Exercise this procedure before real-data operation.

**Go/no-go:** Approve only a bounded supervised pilot with verified data inventory, basis/balancing assessment, transparency, contracts/transfers, access, deletion, incident procedure and DPIA disposition. No real personal data if any relevant gate is unresolved. No confidential company or customer records may be sent to a provider without appropriate contractual and security approval, even when those records contain no personal data. The current local demonstration is not proof of compliance. Scaling to a multi-client platform would additionally require tenant isolation, separate controller instructions, segregated evidence/logs, contractual subprocessor management and per-customer deletion/export controls. These are future requirements, not implemented MVP features.

## 8. Sources and related deliverables

Legal and vendor sources reviewed 2026-12-02:

1. [Regulation (EU) 2016/679 — GDPR, EUR-Lex](https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng), especially Arts. 4–6, 9–10, 12–22, 24–25, 28, 30, 32–36 and 44–49.
2. [OpenAI API data controls](https://developers.openai.com/api/docs/guides/your-data).
3. [OpenAI Data Processing Addendum](https://openai.com/policies/data-processing-addendum/).
4. [LangChain standard DPA](https://www.langchain.com/standard-dpa).
5. [LangChain enterprise DPA](https://www.langchain.com/enterprise-data-processing-addendum).
6. [LangChain announced terms/privacy/DPA update FAQ](https://kb.langchain.com/articles/1355426865-faqs-tos-privacy-policy-dpa-update-effective-december-1-2026).
7. [EDPB — DPIA guidance](https://www.edpb.europa.eu/topics/accountability-and-compliance-tools/data-protection-impact-assessment_en) and [small business accountability guidance](https://www.edpb.europa.eu/sme/be-compliant/be-compliant_en).

Project alignment: `use_case_definition.md`, `mvp/data_sources.md`, `mvp/model_configuration.md`, `mvp_documentation.md`, `roi_risk_assessment.md`, `compliance/eu_ai_act_compliance.md` and `strategic_plan.md` are reconciled to the available technical evidence through 4 December 2026. Legal and vendor sources retain their 2 December review date; this update does not independently reverify the law or vendor terms. Final technical and legal readiness must be rechecked. The general TED reuse assessment is not repeated here.
