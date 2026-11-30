# Proposed Client Implementation Timeline

**Status: planning estimate only.** The proposal is a two-week prototype followed by an eight-week controlled pilot. Rollout is conditional on pilot evidence and approvals; no production launch date is estimated.

## Roadmap

| Phase / duration | Milestones and work | Human review and exit gate |
|---|---|---|
| **Prototype — 2 weeks** | **Week 1:** confirm UC-02 scope, roles, tender workflow and success measures; map approved inputs and data handling; agree a small synthetic or explicitly authorized sample. **Week 2:** configure a limited prototype, implement agreed structural checks, run scenario and failure-path tests, review usability and estimate operating needs. | Bid/procurement staff review every output against source requirements. Prototype exit requires agreed scope, visible unknowns, acceptable structural behavior and documented issues; it does not establish eligibility accuracy or production readiness. |
| **Controlled pilot — 8 weeks** | **Weeks 1–2:** security and privacy review, access/retention settings, threat and integration review, baseline time study, pilot cohort and case-selection plan. **Weeks 3–4:** prepare approved test data, verify workflow and logging, train users on evidence checks and escalation, begin a limited supervised pilot. **Weeks 5–6:** continue controlled use with human review of every assessment; review errors, unsupported findings, missing information, latency, usage and observed task time. **Weeks 7–8:** address prioritized issues, rerun agreed tests, complete user feedback and support/training materials, assess readiness and costs. | Named reviewers approve every case during the pilot. Hold a midpoint review before continuing. Final gate reviews semantic quality, false-positive/false-negative risks, privacy/security, costs, maintenance and user readiness. Record unresolved issues and a go/no-go recommendation. |
| **Rollout — conditional, duration to be estimated** | If the pilot passes its agreed gates, plan phased user and workflow expansion, production hosting and monitoring, identity/access integration, support ownership, maintenance releases and additional training. Estimate rollout scope only after pilot findings and vendor/infrastructure requirements are known. | Management, security/privacy, procurement and service owners approve production use. Keep human approval for qualification and bid decisions unless a separate, approved change explicitly alters that policy. |

## Measurement and controls

Before the pilot, agree a baseline and acceptance criteria with the client. Testing should cover representative and ambiguous requirements, missing evidence, invalid or missing model responses, structural validation and failure recovery. Track structural validity separately from expert-reviewed semantic quality; assess source-grounding, requirement coverage, unsupported assumptions, missing information and question relevance. Measure elapsed model time separately from end-to-end staff time. Log actual API usage and costs, user review time, corrections and failures; do not treat model latency as time saved. Keep all tender findings and bid/no-bid decisions under human control.

The pilot must not start until data authorization, privacy review, access controls, retention, credential handling, incident ownership and approved LangSmith trace configuration are agreed. Test representative edge cases and failure handling before supervised use. Train users to verify cited source material, distinguish unknowns from confirmed gaps, and escalate ambiguous or lot-specific requirements.

## Dependencies and schedule boundaries

The roadmap assumes timely access to process owners, reviewers, approved data, security/privacy support, and a decision-maker. Procurement of hosting, integrations, legal review, system access, model availability, or remediation may extend the schedule. These are relative durations, not dated commitments.

This is a **proposed client implementation roadmap**, separate from the Ironhack capstone submission schedule. Academic milestones and submission dates are governed by the course calendar and are not inferred from this plan.
