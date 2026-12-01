# Round 1 Decision

## Decision

**KEEP UC-02 — AI Tender Qualification** as the primary use case. UC-01 Intelligent Tender Discovery and UC-03 Intelligent Reference Project Matching remain supporting capabilities for the German B2B software and IT services context, with public procurement as the target market.

## Rationale

Sector research identifies supplier burdens in finding tenders, understanding qualification requirements, and assembling evidence, but does not establish that Teuto experiences them. The existing n8n POC demonstrates a bounded, human-reviewed workflow on one excerpt. The separate LangSmith evaluation completed 10 synthetic cases with valid output structures and matched 8/11 expected statuses (72.7%). Manual review found conservative classifications and an unsupported follow-up question. This supports further development, not claims of general semantic reliability, end-to-end performance, production readiness, or business value.

## Planned MVP and Round 2 direction

Build one end-to-end MVP in n8n or LangGraph, optionally with a Streamlit or similar interface. Preserve source-grounded findings and explicit unknowns; distinguish service relevance, company assertions, and supporting evidence; improve handling of ambiguous requirements; and separate company questions from tender clarifications. Add simplified reference-project matching, requirement-linked information gaps, and reassessment when new information is supplied. Use TED selection with a snapshot fallback and retain human review for all qualification and bid decisions. Strengthen workflow-level and qualitative testing, especially for false assurance, unsupported requirements, and follow-up questions. Validate planning and ROI assumptions through a supervised pilot before making business-impact claims.
