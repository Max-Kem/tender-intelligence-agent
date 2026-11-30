# Unlocking Public Tender Opportunities

## Executive purpose and audience

This CEO-facing dashboard is for Chleo, CEO of the fictional Teuto Business Systems GmbH, a German software services company with 85 employees and EUR 9.2 million annual revenue. Those company details and its assumed procurement context are synthetic scenario assumptions, not client-interview findings. The dashboard presents public market context and reported supplier frictions to support a discussion about where a human-reviewed tender intelligence capability might help. It does not estimate Teuto's addressable market, demonstrate business impact, or make bid decisions.

## Dashboard sections

The dashboard presents a short narrative in three sections:

1. **Why This Market Matters** gives broad context from reported 2024 public service awards to SMEs (M01) and IT procurement mentions (M02).
2. **Where Suppliers Face Friction** summarizes four external survey observations: search effort (M03), selection criteria burden (M04), documentation burden (M05), and reference collection effort (M06).
3. **From Opportunity to Informed Decision** connects the evidence to the proposed use cases and human-reviewed decision support. These are proposed capabilities, not validated outcomes.

## Displayed metrics and evidence

The six displayed KPIs are sourced in `dashboard_metrics.csv`. Values and definitions below describe the source evidence, not Teuto-specific measurements.

### M01 — Public service contracts awarded to SMEs

- **Value:** EUR 20.2785 billion (displayed as **EUR 20.3bn**); 2024.
- **Source:** BMWE, *Procurement Statistics 2024*, Table 5.2, printed p. 41; report published August 2026. [Official report page](https://www.bundeswirtschaftsministerium.de/Redaktion/DE/Publikationen/Wirtschaft/vergabestatistik-gesamtjahr-2024.html).
- **Population/definition:** Reported 2024 public service awards to SMEs in Germany; includes service concessions. The table context records 47,934 SME service awards and concessions.
- **Limitations:** Defence/security-specific awards reported under Annex 7 are excluded from the SME classification statistics. The figure describes reported awards, not Teuto's addressable spend, current opportunities, revenue, or expected wins.
- **Business relevance:** Establishes broad procurement context only; it is not a forecast of available software tenders.

### M02 — IT services procurement mentions

- **Value:** 6,778 CPV division 72 mentions; 2024.
- **Source:** Destatis GENESIS table 79994-0011, prepared dataset `data/processed/destatis_it_2024.csv`. [Table 79994-0011](https://genesis.destatis.de/datenbank/online/table/79994-0011).
- **Population/definition:** Sum of CPV 72 values across four quarters and four buyer levels in the prepared Germany 2024 dataset.
- **Limitations:** These are CPV mentions in awarded contracts and concessions, not unique awards, unique tenders, or active opportunities. One award can carry multiple CPV codes; one year does not establish a trend or seasonality.
- **Business relevance:** Offers sector-specific historical context, but does not establish Teuto's market share or addressable market.

### M03 — Excessive search effort

- **Value:** 51%; 2025.
- **Source:** KOINNO, *Vergabereport — Startups und KMU 2025*, Fig. 17, pp. 22–23; multiple-response question. [Report PDF](https://www.koinno-bmwk.de/fileadmin/user_upload/publikationen/Vergabereport_Startups_KMU_05_2025.pdf).
- **Population/definition:** Share citing excessive search effort relative to other customer-acquisition routes. The report had 62 participants overall, 55 of whom reported procurement experience; the question-specific denominator is not documented in the local research.
- **Limitations:** Cross-sector, self-reported survey; multiple responses; not representative of Teuto or German software SMEs.
- **Business relevance:** Supports investigating whether focused discovery could help staff prioritize review; it does not measure Teuto's search burden.

### M04 — Selection criteria burden

- **Value:** 64.9%; December 2025–February 2026.
- **Source:** European Commission, *Impact Assessment Report — Public Procurement Act* (2026), Annex 6, PDF pp. 132–133; 70 responses. [Official PDF](https://single-market-economy.ec.europa.eu/document/download/a7bd4700-7601-4c63-b5ab-21f6a532e6b8_en?filename=Impact+assessment+-+Public+Procurement+Act.pdf).
- **Population/definition:** European Commission cross-country, cross-sector SME panel; share rating selection criteria at least moderately burdensome. The panel had 108 responses overall, including 14 from medium-sized enterprises.
- **Limitations:** The report publishes 64.9% for 70 responses; direct calculation of 70/108 rounds to 64.8% to one decimal. The panel is not representative of Teuto.
- **Business relevance:** Supports exploring structured interpretation of tender requirements; it is not a measured Teuto burden or evidence of AI benefit.

### M05 — Documentation burden

- **Value:** 69.4%; December 2025–February 2026.
- **Source:** European Commission, *Impact Assessment Report — Public Procurement Act* (2026), Annex 6, PDF pp. 132–133; 75 of 108 responses. [Official PDF](https://single-market-economy.ec.europa.eu/document/download/a7bd4700-7601-4c63-b5ab-21f6a532e6b8_en?filename=Impact+assessment+-+Public+Procurement+Act.pdf).
- **Population/definition:** Same cross-country, cross-sector SME panel; share rating documentation requirements at least moderately burdensome. Fourteen panel respondents were from medium-sized enterprises.
- **Limitations:** Not representative of Teuto. Percentages from the KOINNO and European Commission surveys are based on different questions, samples, and periods and are not directly comparable.
- **Business relevance:** Supports exploring evidence organization and gap visibility; no time saving or reduced burden has been measured.

### M06 — High reference collection effort

- **Value:** 55%; 2025.
- **Source:** KOINNO, *Vergabereport — Startups und KMU 2025*, Fig. 21, p. 28. [Report PDF](https://www.koinno-bmwk.de/fileadmin/user_upload/publikationen/Vergabereport_Startups_KMU_05_2025.pdf).
- **Population/definition:** Share rating the effort of obtaining references or comparable project descriptions as high or very high. The report had 62 participants overall, 55 reporting procurement experience; the question-specific denominator is not documented locally.
- **Limitations:** Cross-sector and self-reported; not representative of Teuto or German software SMEs.
- **Business relevance:** Supports investigating whether reference discovery and comparison are useful tasks; it does not establish Teuto's effort or prove that AI improves it.

The survey percentages above describe separate research observations. They must not be added, averaged, ranked as directly comparable measures, or interpreted as estimates for Teuto.

## Supplier challenges and use cases

| Supplier challenge shown | Proposed use case | Intended connection and boundary |
|---|---|---|
| Excessive search effort (M03) | **UC-01 — Intelligent Tender Discovery** | Screen and prioritize potentially relevant notices with source evidence; staff verify fit, deadline, and availability. |
| Selection criteria burden (M04) | **UC-02 — AI Tender Qualification** | Organize source-supported requirements and compare them with documented capabilities; distinguish supported matches, confirmed gaps, insufficient evidence, and unclear requirements. |
| Documentation burden (M05) | **UC-02 — AI Tender Qualification** | Make evidence needs and missing information visible; do not infer compliance from absent evidence. |
| Reference collection effort (M06) | **UC-03 — Intelligent Reference Project Matching** | Find potentially comparable projects and show source passages and missing dimensions; project owners confirm scope, role, dates, and permission. Similarity is not proof of comparability or eligibility. |

These relationships are hypotheses for consulting and product exploration. Survey findings do not prove that Teuto has these challenges or that the proposed capabilities will reduce them.

## Round 1 POC focus: UC-02

UC-02 is the Round 1 proof-of-concept focus because a bounded notice excerpt can demonstrate whether tender language can be summarized with source grounding and explicit unknowns, while keeping the assessment human-reviewed. The approved fixture, TED notice **825498-2026**, contains limited service-scope statements. Its R1 and R2 statements are not formal eligibility criteria, and the fixture is not a complete tender. The demonstration does not establish full eligibility, completeness, model accuracy, or business impact. Broader discovery and reference matching remain proposed use cases, not working features.

## Evidence, oversight, and information gaps

External evidence is reported survey or procurement-statistics evidence described above. Teuto's size, revenue, and assumed workflow are synthetic scenario assumptions. The use-case benefits are proposed capabilities and have not been validated with a client or measured in operation.

Any assessment based on tender text should retain links or citations to source passages, distinguish known facts from unknown or unavailable information, and flag ambiguity for review. Staff must verify original notices and complete tender documents; management retains bid/no-bid decisions. The dashboard does not certify eligibility, compliance, or procedure status. Source samples and survey denominators are incomplete for some questions, the TED sample is not representative, and no evidence here establishes savings, ROI, accuracy, or improved award outcomes.

### Why M07 is not displayed

M07, **Notices without usable deadline information** (28% in the retained 25-notice TED IT sample), is documented in the CSV for data-quality transparency but is deliberately excluded from the executive dashboard. Missing deadline information in that local extract has limited direct relevance to the AI business case and could distract from the market and supplier-friction narrative. It describes the retained extract, not necessarily the original notices, and does not mean that a procedure is open or closed.

## Navigation and access

Open the Tableau view and read the three labeled sections from market context, through supplier friction, to the proposed decision-support discussion. For each metric, use its ID to find the corresponding definition, source, population, and limitation in this document or `dashboard_metrics.csv`; follow the source link when checking the underlying evidence. Treat displayed percentages as separate survey findings, not a comparable scale.

- **Dashboard title:** Unlocking Public Tender Opportunities
- **Packaged workbook:** `dashboard/tender_opportunity_dashboard.twbx`
- **Metrics source:** `dashboard/dashboard_metrics.csv`
- **Tableau Public:** [Executive Opportunity Assessment](https://public.tableau.com:9443/views/UnlockingPublicTenderOpportunities/ExecutiveOpportunityAssessment?:language=de-DE&:sid=&:redirect=auth&:display_count=n&:origin=viz_share_link)

## Screenshots

The repository includes a static [dashboard screenshot](dashboard_screenshot.png) for reference. It is an illustrative snapshot and may not reflect the current live Tableau Public view; use the Tableau Public link above for the published dashboard.
