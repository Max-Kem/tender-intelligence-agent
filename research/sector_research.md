# Sector Research — Public Procurement and Software Services

**Project:** AI Tender & Opportunity Intelligence Agent  
**Research date:** 2026-11-27  
**Status:** Consolidated research draft following supplementary source review; operational dataset suitability and publication clearance pending R1-03.

## 1. Sector and client context

Teuto Business Systems GmbH is a fictional German software services SME, founded in 2008, with 85 employees and EUR 9.2 million annual revenue. Its assumed services include custom software, web and mobile applications, database-backed applications, systems integration and software maintenance. Hardware development, telecom infrastructure, data-centre operations, SAP hosting and specialist cybersecurity audits are outside its assumed core portfolio.

Teuto Business Systems primarily serves private-sector businesses and is assumed to have some public-sector references and an ambition to expand public-sector sales. CEO Chleo is skeptical of AI, as established by the consulting scenario; a commercial background and low AI maturity are assumed. The company attributes and operating context are synthetic scenario assumptions, not findings from a client interview. A medium-sized software house may benefit from a narrowly scoped tool that complements existing workflows rather than an enterprise-wide transformation. Its actual staffing, systems, tender volume and budget remain unknown.

## 2. Market relevance

| Indicator | Value | Evidence type / source |
|---|---:|---|
| German public procurement, reported awards and concessions, 2024 | 199,334 | Official reported statistic [S1, S2] |
| Reported procurement value, 2024 | EUR 135.2bn | Official reported statistic [S1] |
| Reported service-contract value, 2024 | EUR 44.5bn | Official reported statistic [S1] |
| Reported awards to SMEs, 2024 | 163,215 (82.09% of the applicable award population) | Official statistic [S1, Table 5.1] |
| Reported value of awards to SMEs, 2024 | EUR 56.3bn | Official statistic [S1, Table 5.1] |
| Service awards to SMEs, 2024 | 47,934; EUR 20.3bn | Includes service concessions [S1, Table 5.2] |
| German IT market, 2026 | EUR 170.8bn (+5.4% year on year) | Industry forecast, July 2026 [S3] |
| German software market, 2026 | EUR 58.1bn (+9.9% year on year) | Industry forecast, July 2026 [S3] |

These figures establish economic context, not Teuto Business Systems's addressable market. Procurement figures cover reported awards across sectors, not current tender opportunities. The IT and software forecasts include private and public demand and categories beyond Teuto Business Systems's services. They must not be added to procurement statistics or used to estimate Teuto Business Systems's potential revenue.

The SME figures exclude defence/security awards reported under Annex 7 of the procurement statistics regulation. The 2024 methodology newly classifies winners as SMEs when all submitted bids are from SMEs; 26,419 awards were reclassified, limiting comparisons with earlier years. The award count is not a count of unique SME suppliers or a bid success rate. The official statistics do not cover all German awards; reporting completeness varies [S1, pp. 8–12, 38–45].

### Sector-specific historical data

The supplied GENESIS flat CSV (table 79994-0011 [S10]) contains 720 aggregate observations for Germany in 2024 (four quarters, four buyer levels, 45 CPV divisions), 26 columns and no duplicate keys at that grain. The 32 observations in CPV 48 and 72 are numeric. Across the full export, 20 cells contain `.` and seven contain `-`; these markers must not be blindly treated as zero. The quality flag `e` appears on numeric rows; confirm its official meaning before publication.

| Quarter | CPV 72: IT services | CPV 48: software packages and information systems |
|---|---:|---:|
| Q1 | 1,386 | 1,239 |
| Q2 | 1,500 | 1,507 |
| Q3 | 1,695 | 1,649 |
| Q4 | 2,197 | 2,500 |
| 2024 total | 6,778 | 6,895 |

Own aggregation across buyer levels, independently reconciled to both figures in the published BMWE table 9.1.1 (p. 65). The two publications share the same underlying official statistics, so this is a consistency check, not independent corroboration. CPV counts are mentions in awarded contracts and concessions; up to three CPV codes may be recorded per award. Do not sum them as distinct awards or equate them with active opportunities, company-level demand or addressable revenue. One year cannot establish a multi-year trend or recurring seasonality. CPV 72 is closer to the proposed service portfolio; CPV 48 is adjacent market context, not an expansion of the operational TED scope.

## 3. Evidence of supplier-side friction

The KOINNO 2025 survey included 62 participants (individuals or companies), 55 reporting procurement experience [S4, p. 5, Fig. 1]. Only 8% belonged to the 51–250 employee category, while 87% reported no more than 50 employees. It supplies cross-sector, self-reported evidence rather than a representative estimate for German software houses or companies of Teuto Business Systems’ size. Question-specific respondent groups may differ; the overall sample size must not be assumed to be the denominator of every percentage.

| Observation | Source | Interpretation for the consulting hypothesis |
|---|---|---|
| 51% cited excessive search effort relative to other customer-acquisition routes; 49% cited insufficient staff for more searching | S4, Fig. 17, pp. 22–23 (multiple responses) | Investigate whether screening consumes scarce business-development capacity. |
| 55% rated obtaining references or comparable project descriptions high or very high effort | S4, Fig. 21, p. 28 | Investigate reusable evidence and semantic reference matching. |
| 32% estimated 16–30 hours per public tender application; 9% estimated over 50 hours | S4, Fig. 29, p. 39 | The broader bidding process can consume substantial effort. |
| 37% estimated their chances of award below 20% | S4, Fig. 30, p. 40 | Investigate the value of earlier informed qualification, not win-rate prediction. |

These figures are respondent perceptions, not measured Teuto Business Systems outcomes. The application-time question includes offer preparation and possible negotiations, which the proposed solution does not cover. Award probability is perceived, not an observed success rate. Percentages from separate questions cannot be combined.

### Additional primary evidence: European Commission, 2026

The SME panel consultation in the impact assessment for the proposed Public Procurement Act received 108 responses between December 2025 and February 2026 [S11, Annex 6, PDF pp. 130–137]. Only 14 responses came from medium-sized enterprises; the sample spans sectors and countries and is not representative of German software SMEs. The document is a policy impact assessment, not evidence that the proposed regulation is already in force.

| Aspect rated at least moderately burdensome | Responses | Share |
|---|---:|---:|
| Time to prepare bids | 80/108 | 74.0% |
| Documentation requirements | 75/108 | 69.4% |
| Short deadlines | 73/108 | 67.6% |
| Financial guarantees | 72/108 | 66.7% |
| Selection criteria | 70/108 | 64.9% |
| Use of digital procurement platforms | 49/108 | 45.4% |

Additionally, 84/108 (77.8%) rated reuse of submitted documentation under a once-only principle at least moderately beneficial (PDF p. 137). These are perceptions of procurement burdens and proposed administrative reforms, not measured savings or a validation of our AI system. They corroborate the relevance of documentation and qualification, while also indicating that platform usage is not the largest reported barrier.

### Additional primary evidence: SME Needs Analysis, 2021

The Commission-commissioned study [S12] used a quiz of 371 enterprises in Italy, the Netherlands, Poland, Romania and Sweden, practical training with 55 SMEs, stakeholder sessions and 16 case stories. The quiz includes 56 medium-sized firms and 40 high knowledge-intensive service firms (NACE J, information and communication). These are separate subgroups, not their intersection; Germany was not included. The sample is exploratory, not representative, and the historical TED interface may differ from today's.

| Finding | Source / denominator | Relevance |
|---|---|---|
| 69.6% of medium-sized firms had participated in procurement | 39/56, Annex A Table 14, p. 146 | Context for an established medium-sized firm; not annual participation. |
| 60% of high knowledge-intensive service firms had participated | 24/40, Table 18, p. 150 | More sector-relevant context, but not software-only. |
| 22.5% of high knowledge-intensive service firms answered the exclusion-criteria question incorrectly | 9/40, Table 18 | Knowledge gap, not a measured exclusion rate. |
| 27.5% of high knowledge-intensive service firms believed they could not bid in another EU country | 11/40, Table 18 | Illustrates information barriers; cross-border expansion is outside the current core. |
| In the practical TED exercise, 26% found no interesting opportunity and 21% found too many | Figure 16, p. 39; training exercise | Supports investigation of relevance screening. |
| 16% reported difficulty understanding whether they met the tender requirements; 23% reported difficulty understanding how to provide evidence | Figures 18–19, pp. 46–47; training exercise | Supports qualification and evidence matching; not measured mistake rates. |

The study also reports that 58.2% of previously non-participating quiz respondents who expressed no future interest cited complexity as the reason (Annex A, Table 14). This is a conditional subgroup, not 58.2% of all SMEs. Reported prior success is at enterprise level, not the fraction of bids won. Some narrative passages are internally inconsistent; subgroup figures above use the annex tables rather than conflicting prose. The 2026 assessment cites the 2021 study elsewhere; its new SME panel is a distinct evidence collection, not wholly independent of the earlier report as a publication.

Together with KOINNO, these sources support a credible discovery hypothesis across different samples and methods. They do not establish annual participation rates or actual exclusion rates for established German software firms, nor Teuto's actual pain or AI savings.

Independent of the survey, the German Procurement Ordinance (VgV) illustrates why qualification requires both numerical and semantic assessment. Section 45 permits financial-capacity criteria such as turnover and insurance; section 46 permits technical-capacity evidence such as comparable past work and staff qualifications [S5, S6]. Actual requirements vary by procedure, documents and lot. This is process context, not a legal eligibility opinion.

## 4. Consultant-led discovery hypothesis

Teuto Business Systems may spend recurring effort finding opportunities, interpreting selection criteria and gathering evidence across teams, even when no bid or award ultimately results. Late discovery and incomplete information may reduce decision quality. These effects are plausible in light of the sector evidence but have not been verified at Teuto Business Systems.

### Proposed current workflow (synthetic)

| Stage | Assumed activity / owner | Potential friction to validate |
|---|---|---|
| Discovery | Business development searches portals and alerts | Irregular screening; broad or irrelevant results |
| Initial screening | Business development checks service scope and dates | Manual reading; opportunity relevance not apparent from keywords alone |
| Qualification | Bid management interprets criteria and tender documents | Ambiguity, complex requirements and missing information |
| Evidence collection | Technical leads, finance and sales identify references and supporting evidence | Repeated requests, uncertain comparability or validity |
| Bid/no-bid | Management reviews the case and decides | Late discovery of blockers, incomplete evidence |
| Proposal and submission | Bid team prepares and submits the offer | Outside the proposed core capability |

The commercial question for Chleo is whether AI can help staff allocate limited business-development capacity to more promising opportunities, reduce avoidable early-stage review effort and improve the evidence available for bid/no-bid decisions without hiding uncertainty or weakening human review. The primary focus is AI Tender Qualification (UC-02); discovery and reference matching address adjacent tasks, not separate mandatory applications. It cannot change contracting authorities' requirements or guarantee awards.

## 5. Existing alternatives and incremental AI value

| Alternative | Established or advertised capability | Implication |
|---|---|---|
| TED search, CPV filters, saved searches and alerts [S7] | Existing discovery and notification functions | Use these as a non-AI baseline, rather than rebuilding ordinary search. |
| Internal CRM, spreadsheets, document storage and checklists | Assumed existing workflow at Teuto Business Systems; structured evidence and repeatable checks | Improve these first where deterministic processes suffice. |
| Tender Republic [S8] | Vendor advertises semantic discovery, exclusion checks and source-linked analysis | Direct commercial overlap; assess buy versus build before a real pilot. |
| validait [S9] | Vendor advertises criteria extraction, company-profile comparison and reusable evidence | Further evidence of overlap; no claim of a unique market gap. |

Commercial product features are vendor descriptions, not independently benchmarked results. No vendor trial or purchase decision has been made. A future client recommendation should compare total cost, integration, data protection, evidence quality, and usability against existing products.

For Teuto Business Systems, semantic interpretation of service fit, extraction of textual requirements and comparison to reference-project descriptions are plausible AI tasks. Dates and explicit numeric thresholds should instead be handled deterministically. Missing evidence must be marked unknown, not treated as a verified failure or success. The AI should support a person who reviews source evidence and makes the final decision. Automated bidding, offer writing and binding eligibility certification are outside the core.

## 6. Candidate data and provenance

The primary candidate is Tenders Electronic Daily (TED), the EU procurement notices service [S7]. It offers structured metadata and text for discovery and qualification. Coverage is not the whole German procurement market, especially below EU publication thresholds.

The existing local API spike dated 2026-11-27 reported the following results in its summary (provided via project handover; raw results not independently inspected in this research step):

- Seven successful TED requests; 7,715 active-standard notice matches from German buyers and 378 CPV 72 matches for publication dates 2026-10-28 to 2026-11-27.
- In the 25-record IT sample: descriptions present in 25, selection-criteria field present in 22, future parseable deadlines in 18 and unknown/unparseable dates in 7.
- A separate nine-notice detailed review identified heterogeneous criteria and potential multi-lot ambiguity.

The counts represent query matches, not unique procedures or confirmed open opportunities. CPV 72 is broader than Teuto Business Systems's service portfolio. The convenience sample is not representative; a criteria field does not establish complete requirements or correct lot mapping. Earlier manual service-fit labels are illustrative, not measured model accuracy or ground truth.

The GENESIS export is a separate candidate for descriptive market context, not a POC input. It contains quarter, buyer level, CPV classification and count, but no tender text, individual eligibility requirements, deadlines, bidder identities or contract-level values. The verified CPV subset supports descriptive analysis; it cannot demonstrate individual qualification accuracy. A small source-attributed table of aggregate study findings is another candidate for the dashboard's problem-evidence layer. Keep those aggregates separate from TED notice records; no row-level join or pooled survey rate is justified. The 2021 report explicitly permits reuse under CC BY 4.0 unless otherwise specified, with attribution and indication of changes; third-party elements may need separate permission. Check GENESIS terms, the 2026 report's reuse conditions and other sources before redistribution. Do not commit source PDFs merely for documentation.

Dataset approval remains pending. R1-03 must verify source terms, field provenance, sampling and deduplication, deadline interpretation, privacy redaction, lot mapping, and safe use in the dashboard, model calls, traces and repository. Public availability is not automatic permission to redistribute every field. A clearly labeled synthetic company profile will provide the comparison context; no real internal or personal data will be used.

## 7. Evidence gaps and validation plan

| Unknown | Proposed validation |
|---|---|
| Teuto Business Systems's actual screening volume, frequency and staffing | Client discovery in a future pilot; use transparent scenario assumptions for the course project. |
| Manual qualification time per case | Time a small set of comparable manual reviews; separate search and evidence review from offer preparation. |
| Assisted review time and correctness | Compare on held-out cases, including human verification time, missed requirements and unsupported claims. |
| Missed opportunities and bid success rates | Require actual historical customer evidence; do not infer from TED counts or survey perceptions. |
| Cost and value | Measure model usage and latency, source labor and tool costs, and expose assumptions in scenarios. |

## 8. Research conclusion

The public evidence supports investigating early-stage tender qualification as a credible opportunity for a mid-sized software house. It does not prove that Teuto Business Systems has this problem, that a bespoke AI tool is better than an existing product, or that implementation will deliver a particular return. The Round 1 research and POC should establish whether evidence-grounded AI can make a narrowly defined review task more useful and transparent, not promise production readiness.

## Sources

All web sources consulted on 2026-11-27. Links point to public sources; no private training materials are reproduced.

- **S1:** German Federal Ministry for Economic Affairs and Energy (BMWE), *Vergabestatistik – Gesamtjahr 2024*. [Publication](https://www.bundeswirtschaftsministerium.de/Redaktion/DE/Publikationen/Wirtschaft/vergabestatistik-gesamtjahr-2024.html). Full report supplied and inspected (August 2026), pp. 8–12, 13, 16, 38–45 and 64–65; the previous landing-page access limitation no longer prevents verification of these figures.
- **S2:** Destatis, *Vergabestatistik*. [Official statistics overview](https://www.destatis.de/DE/Themen/Staat/Oeffentliche-Finanzen/Vergabestatistik/_inhalt.html). Indexed official extract corroborates the award count; direct access returned HTTP 403.
- **S3:** Bitkom, *Digitalbranche zeigt sich weiterhin stabil*, 7 July 2026. [Press release](https://www.bitkom.org/Presse/Presseinformation/Digitalbranche-weiterhin-stabil). Full relevant text inspected; industry forecast, not final annual results.
- **S4:** KOINNO, *Vergabereport – Startups und KMU 2025*. [Report PDF](https://www.koinno-bmwk.de/fileadmin/user_upload/publikationen/Vergabereport_Startups_KMU_05_2025.pdf), pp. 5, 22–23, 28, 39–40. Relevant text inspected; figures 1, 21, 29 and 30 visually checked. Cross-sector survey with limited representation of medium-sized firms; no software-specific inference.
- **S5:** German Procurement Ordinance (VgV), [section 45](https://www.gesetze-im-internet.de/vgv_2016/__45.html).
- **S6:** German Procurement Ordinance (VgV), [section 46](https://www.gesetze-im-internet.de/vgv_2016/__46.html).
- **S7:** Publications Office of the European Union, TED, [website features](https://ted.europa.eu/en/help/about-ted) and [search guidance](https://ted.europa.eu/en/help/search-browse).
- **S8:** Tender Republic, [product website](https://www.tenderrepublic.de/). Vendor claims only.
- **S9:** validait, [product website](https://www.validait.de/produkt). Indexed product extract; direct product-page fetch unavailable. Vendor claims only.

- **S10:** Destatis, GENESIS-Online, [table 79994-0011](https://genesis.destatis.de/datenbank/online/table/79994-0011), supplied export `79994-0011_de_flat.csv`, reporting year 2024. Own aggregation of CPV 48/72; compared with S1. Export date not established; review date 2026-11-27. Reuse terms and quality-marker definitions pending.
- **S11:** European Commission, *Impact Assessment Report — Public Procurement Act*, SWD(2026) 591 final, 9 September 2026. [Official PDF](https://single-market-economy.ec.europa.eu/document/download/a7bd4700-7601-4c63-b5ab-21f6a532e6b8_en?filename=Impact+assessment+-+Public+Procurement+Act.pdf). Supplied PDF, Annex 6, PDF pages 130–137 (physical PDF page numbers). SME panel counts and percentages checked against the report.
- **S12:** Celotti, P. et al. (2021), *SME Needs Analysis in Public Procurement: Final Report*, prepared for the European Commission, February 2021. [DOI: 10.2873/86199](https://doi.org/10.2873/86199). Supplied PDF, Table 1, pp. 16–18, Figs. 16, 18–19, Annex A Tables 14 and 18. CC BY 4.0 subject to exceptions (copyright page); statistics paraphrased and selected.
