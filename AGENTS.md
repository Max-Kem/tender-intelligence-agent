# Repository instructions

## Approved baseline

When available in the local workspace, `governance/CAPSTONE_PROJECT_CHARTER.md` and `governance/DECISION_LOG.md` are the authoritative approved v1.1 baseline. Keep them unchanged unless explicitly instructed. These private files are excluded from publication; a fresh GitHub clone must remain usable without them and follow the scope and safety rules in this file.

## Scope and evidence

- The project concerns transparent tender and bid intelligence for the fictional Teuto Business Systems GmbH (Teuto Business Systems). Client attributes are synthetic; business pain, savings, and outcomes are hypotheses until supported by evidence.
- Use reviewed public or synthetic data only. Keep raw files local until reuse rights, privacy, and publication safety are reviewed. Do not expose secrets, personal data, or private course materials.
- Clearly separate measured results, cited external evidence, and assumptions. Never fabricate feedback, test results, sources, screenshots, or deliverables.
- Keep the Round 1 n8n proof of concept, Tableau communication dashboard, and Round 2 MVP distinct. A human makes the final bid/no-bid decision; the system does not certify eligibility or submit bids.
- Do not add speculative dependencies, fetch raw API data, or make API calls without an explicit task.

## Working conventions

- Mark unfinished work as **Pending** and document what evidence is needed.
- Keep documentation concise, in English, and trace claims to sources.
- Never put credentials in Git. `.env.example` contains blank credential placeholders and non-secret configuration; actual secrets belong in an ignored local `.env`.
- Before claiming completion, inspect the changed files and report actual verification results and blockers.
