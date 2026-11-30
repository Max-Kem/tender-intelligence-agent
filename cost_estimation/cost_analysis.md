# Cost Analysis

**Status: illustrative planning assessment.** This is a scenario model for the fictional Teuto Business Systems GmbH, not a client budget or validated business case. No workload, time saving, cash saving, win-rate improvement or ROI has been measured.

## Evidence and benchmarks

| Item | Observed value | Classification and use |
|---|---:|---|
| GPT-5-mini evaluation | 10 completed model calls; estimated token-based API cost USD 0.05946815 total; mean model-call latency 28.79 seconds | Measured usage from `langsmith/evaluation_results.json`; the cost is an estimate from token counts and published rates, not an invoice. Actual model version: `gpt-5-mini-2025-08-07`. |
| IT freelancer rate | EUR 95/hour median, DACH | External benchmark, accessed 2026-11-30. Used as a proxy for the one-time prototype/development estimate, not a quoted project rate. [Freelancermap IT freelancer rate](https://www.freelancermap.de/blog/stundensatz-it-freelancer/) |
| Bid Manager salary | EUR 54,600 gross/year | External German salary benchmark, accessed 2026-11-30. [StepStone Bid Manager salary](https://www.stepstone.de/gehalt/Bid-Manager-in.html) |
| n8n Community Edition | EUR 0 software subscription for self-hosted use | External product benchmark, accessed 2026-11-30; hosting, operation and support are separate. [n8n pricing](https://n8n.io/pricing/) |
| LangSmith Developer | USD 0 for one seat; 5,000 base traces/month included | External plan benchmark, accessed 2026-11-30. Team seats and usage beyond the included allowance may cost extra. [LangSmith pricing](https://www.langchain.com/pricing) |
| Tableau Public | Free for public data | External product benchmark, accessed 2026-11-30. It is not suitable for private tender/client data. [Tableau Public](https://www.tableau.com/products/public) |

OpenAI standard GPT-5-mini pricing checked 2026-11-30 is USD 0.25 per million uncached input tokens, USD 0.025 per million cached input tokens, and USD 2.00 per million output tokens. Reasoning tokens are included in output-token usage and were not counted twice. [OpenAI GPT-5-mini model pricing](https://developers.openai.com/api/docs/models/gpt-5-mini)

## Explicit planning assumptions

| Assumption | Value | Unit / period | Basis | Status and sensitivity |
|---|---:|---|---|---|
| Development effort | 20 person-days × 8 hours | 160 hours, one-off | Provisional planning input | Estimate; actual scope and team mix unvalidated. |
| Development rate | EUR 95 | per hour | DACH IT freelancer median benchmark | Proxy, not a vendor quote; role mix, VAT and procurement terms may differ. |
| Tender volume | 20 / 40 / 80 | assessments per month | Scenario inputs | Illustrative only; no actual client workload data. |
| Model calls | 2 | per assessment | Includes one initial assessment and a possible reassessment | Usage may vary; based on evaluation average cost per call. |
| Manual qualification time | 45 | minutes per assessment | Provisional baseline | Not measured in a client process. |
| Assisted qualification plus human review | 25 | minutes per assessment | Provisional target assumption | Not measured; includes the assumption of retained human review. |
| Productive working time | 1,600 | hours per employee-year | Planning denominator | Estimate; local employment assumptions may differ. |
| Employer cost multiplier | 1.25 | multiplier on gross hourly salary | Planning assumption | Estimate; excludes company-specific benefit and overhead detail. |
| Hosting budget | EUR 30 | per month | Illustrative allowance | Not a supplier quotation; hosting needs and security controls may raise it. |

## One-time development estimate

`20 person-days × 8 hours × EUR 95/hour = EUR 15,200` indicative upfront development cost. This applies the freelancer median to every development hour as a simple proxy. It excludes discovery beyond the assumed effort, VAT, internal opportunity cost, procurement, production security, support, integrations and contingency.

## Monthly operating and capacity scenarios

The evaluation used ten model calls with estimated total API cost USD 0.05946815, or **USD 0.005946815 per call**. The projection applies that evaluation average to two calls per assessment. It is a usage-based estimate; real prompts, caching, model version, output length and reassessment rates can change it.

The indicative employee cost rate is `EUR 54,600 ÷ 1,600 productive hours × 1.25 = EUR 42.65625/hour`. The assumed time difference is 20 minutes per assessment, equal to a potential **EUR 14.21875 capacity value per assessment**. This is the value of assumed time made available for other work, not a realized cash saving.

| Assessments / month | Assumed calls / month | Estimated AI API cost (USD) | Assumed capacity released (hours / month) | Potential staff-time value (EUR / month) | Illustrative hosting (EUR / month) |
|---:|---:|---:|---:|---:|---:|
| 20 | 40 | 0.23787260 | 6.67 | 284.38 | 30 |
| 40 | 80 | 0.47574520 | 13.33 | 568.75 | 30 |
| 80 | 160 | 0.95149040 | 26.67 | 1,137.50 | 30 |

The staff-time values use the provisional 45-minute manual and 25-minute assisted estimates. The current measured 28.79-second model latency is a model-call response time, not the complete assisted qualification time. It excludes reading tender documents, preparing evidence, human review, clarification, waiting, rework and workflow operations. The 25-minute assisted duration is a planning assumption, not an observed result.

Tool subscription benchmarks are separate from the cost table above: self-hosted n8n Community Edition has no software subscription fee; LangSmith Developer lists one seat and 5,000 base traces/month at USD 0, with possible charges for team seats or additional usage; Tableau Public is free but public-only. These do not make hosting, secure data handling or production infrastructure free or suitable by default. The trace count may also differ from API-call count due to nested runs.

## Cost uncertainties and limitations

No single ROI estimate is warranted. Production security and access control, secrets management, data retention, backups, monitoring, incident response, maintenance, model/prompt regression testing, tender-source integration, identity management, deployment, legal review, staff training and ongoing human qualification effort are not priced here. Support requirements, availability targets, infrastructure sizing and LangSmith overage costs need discovery and quotations. Private tender material must not be sent to Tableau Public.

The scenarios do not establish actual workload, validated time savings, redeployed capacity, realized cash savings, better bids, higher win rates or guaranteed ROI. Compare a measured client baseline and a controlled pilot before making an investment decision. USD model charges and EUR labor/hosting estimates are kept separate; no currency conversion is applied.
