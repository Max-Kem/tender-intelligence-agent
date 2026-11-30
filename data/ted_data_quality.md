# TED Snapshot Data Quality and Preparation

**Status: Prepared locally; the minimized 825498-2026 excerpt and its identified derivatives were approved for limited publication by the user on 2026-11-30. The complete original notice and referenced documents were not independently reviewed; deeper TED data and reuse review is planned before Round 2 live API integration.**

## Snapshot and sources

- Snapshot date: **2026-11-27**; query window start: **2026-10-28**.
- Inputs: `raw/summary.json`, `raw/TED_review_sample.json`, and `raw/TED_IT_sector_overview.json`.
- The summary records 7,715 upstream German active-standard query matches and 378 upstream CPV 72 IT matches. These are query observations, not unique procedures, verified open tenders, addressable market, or company-fit counts.
- The two local notice extracts contain 25 IT overview records and 9 review records (3 in each review group). Three notice identifiers overlap, yielding **31 unique notices from 34 input records**.
- The preparation script uses only Python's standard library and local files. Reproduce with `python scripts/prepare_ted.py` from the repository root.

## Outputs and normalization

- `processed/ted_snapshot.json` normalizes notice IDs, titles, procedure descriptions, lot descriptions, CPV codes, deadlines, and available selection criteria. Every retained value carries source-file and source-field provenance.
- Duplicate notice IDs are merged. Distinct sanitized titles/descriptions/lot descriptions remain separate variants; **3 cross-source conflicts** were reported and preserved rather than overwritten.
- CPV codes are deduplicated as a set while retaining each source occurrence and provenance. No CPV code is treated as proof of service fit.
- Multiple deadlines and repeated same-date occurrences are preserved. Dates are classified relative to **2026-11-27**; no claim about current procedure availability is made.
- Publication dates are unavailable in the local notice extracts, although the upstream summary reports coverage. No publication date is inferred.
- A field present as `null`, empty, or unparseable is marked `unknown`; a field omitted from the local projection is marked `unavailable_in_local_extract`. Source-level missing observations are retained separately.
- `processed/ted_snapshot_metrics.csv` distinguishes the upstream query/sample observations, the 25-notice local IT sample, the 9-notice detailed review sample, and the deduplicated 31-notice dataset.
- `processed/ted_poc_candidates.json` records the screen and near-matches. No AI qualification was run.

## Measured validation results

- Normalized notice count: **31**, with **31 unique notice IDs**.
- Titles and CPV codes are available for all 31. Descriptions are available for 31 notices, with one cross-source conflict retained. Lot descriptions are available for 31, with two cross-source conflicts retained.
- Selection criteria are available in the combined extract for **9/31** notices, all from the detailed review sample. The IT overview projection retains **0/25** selection-criteria fields.
- Deadlines are parseable for **24/31** combined notices; **7/31** remain unknown. No deadline strings in the included local fields were unparseable. All 27 retained combined deadline occurrences are after the snapshot date. Within the separate 25-notice IT overview, 18 notices have 20 deadline values; 18 have deadlines after the snapshot and 10 have at least one date after 2026-12-04.
- The upstream IT summary reports selection-criteria coverage **22/25**, document-URL coverage **24/25**, and publication-date coverage **25/25**. The local IT overview has none of those fields. This is a projection mismatch: the flattened extract omitted fields reported by the upstream sample summary. It does not show that the API lacked those values. The review extract supplies criteria for its three detailed IT notices.
- The summary says 7/25 IT sample notices had no parseable deadline; the local IT extract represents these as seven null deadline fields. No invalid non-null deadline was observed in that extract.
- `ted_snapshot_metrics.csv` records query counts, source populations, sample sizes, completeness counts, and limitations; it contains no eligibility labels, market shares, or model-performance measures.

## Privacy and data minimization

The output uses an explicit allowlist: notice identifiers, title and description text, CPV codes, deadline values, and available criterion text. It excludes buyer/contact metadata, general API request metadata, dedicated document URLs, and publication dates not retained in the extracts. URLs embedded in allowed text are removed. Automated pattern checks redacted **3 URLs, 6 phone-pattern matches, and 1 named-contact pattern** in the listed free-text fields; these matches may include false positives and require manual review. No email pattern was detected in retained TED text. The email-pattern candidate in the summary error field is excluded because error text is not copied to any output.

The normalized files contain no detected email, phone, or URL patterns after filtering. Pattern checks cannot reliably identify every person's name, sensitive detail, or rights restriction. Review all free text and redactions before model calls, traces, dashboards, or publication. Raw API content and candidate descriptions remain subject to human review.

## POC candidate screen

The initial automated screen did not select a candidate because the local extracts do not include explicit lot identifiers, so a single-lot scope or criterion-to-lot association cannot be confirmed. Array order is not used to infer a relationship. Candidate-specific source documents and URLs are not retained, so external-document dependencies cannot be checked.

Near-matches retained for human review, not qualification:

| Notice ID | Observed evidence | Reason not selected |
|---|---|---|
| `825498-2026` | CPV 72267000; 9 criterion text items; 3 lot-description items; three deadline occurrences after 2026-12-04. | Apparent multi-lot scope with no lot IDs; criterion mapping is ambiguous. |
| `824956-2026` | Software-related CPV codes; 4 criterion text items; 1 lot-description item; deadline 2026-12-04. | One listed lot description does not confirm a single-lot procedure; no lot IDs, and its deadline is not later than the preferred date. |
| `825167-2026` | IT-related CPV code(s); 13 criterion text items; 1 lot-description item. | No parseable deadline in the supplied extracts and no explicit lot IDs. |

These records are not an eligibility assessment. The CPV and text indicators are discovery cues only. Human inspection of an authorized, complete notice/eForms record is needed before selecting a POC input.

For the limited Round 1 demonstration, the user reviewed and approved the minimized excerpt for `825498-2026`. The original fixture excluded the raw selection-criteria field because the extract contains multiple lot-description items but no explicit lot identifiers; source-array positions could not safely establish criterion-to-lot associations.

The raw record `TED_review_sample.json.TED_IT.json[2]` was subsequently inspected. Its German `selection-criterion-description-lot.deu` array contains **9 entries and 3 exact unique texts**, each repeated three times at original item indices 0/3/6, 1/4/7, and 2/5/8. The reproducible fixture deduplicates these as R3 comparable references, R4 personnel qualification self-declaration, and R5 liability insurance self-declaration. Each retains all three original item indices, the source file and field path, and a note that indices are provenance only. R1 and R2 remain the notice-level service-scope statements about maintenance/support and three database-based web applications. R3-R5 are typed as selection criteria, not service scope.

The R3 text accepts a public or private recipient, requests one to three comparable references for services performed or at least begun within the preceding three years, and specifies contract value, delivery date/period, and recipient. This does not establish a public-sector-only experience rule or require one reference to cover all three applications. R4 and R5 require complete and unambiguous self-declarations with the offer; no personnel details, insurance amounts, or certification requirements are inferred. Although the source wording refers to the applicable lot, the local extracts do not identify exact lot associations; none are asserted. No full tender package, lot mapping, or eligibility conclusion is included. The user approved publication of the reviewed minimized fixture and its derivatives on 2026-11-30; the complete original notice and referenced documents were not independently reviewed.

Reproduce only this fixture with `python scripts/prepare_ted.py --tender-demo-only`. Automated privacy-pattern checks run on the retained criteria; they do not themselves constitute privacy or reuse clearance. The user-approved publication scope is limited to this minimized fixture and its derivatives.

## Limitations, reuse, and publication

- The 25-notice IT extract is a convenience sample, not a representative sample of the 378 IT query matches or the procurement market.
- Lot descriptions, requirements, and deadlines can vary by lot. The supplied projection does not reliably establish lot relationships.
- The flattened extract may truncate or omit source information. Upstream field coverage must not be presented as retained local data.
- A deadline after the snapshot is not proof that a procedure remains available now.
- Free text may still contain personal, commercially sensitive, or otherwise restricted content after automated filtering.

### Focused review of notice 825498-2026

The official [TED legal notice](https://ted.europa.eu/en/legal-notice) states that procurement notices published in the Supplement to the Official Journal of the EU may generally be reused for commercial or non-commercial purposes unless otherwise noted. It separately licenses SIMAP editorial website content under CC BY 4.0, requiring source credit and an indication of changes. It warns that identifiable people or third-party works may require additional rights, and excludes intellectual-property-protected material such as logos and trademarks from the reuse policy.

The retained source is TED notice [825498-2026](https://ted.europa.eu/en/notice/-/detail/825498-2026). The fixture keeps selected service-scope and selection-criterion content, deduplicates repeated criteria while preserving source-item provenance, translates/paraphrases selected German content into English, normalizes the deadline to a date-only value, and omits contact fields, external document links, and unrelated metadata. The same minimized fixture is embedded in `n8n/workflow.json`; `n8n/execution_output.json` contains the resulting assessment. Local field checks found no contact details, email addresses, identifiable natural persons, logos, or third-party works in these retained excerpts. No notice-specific reuse restriction appears in the retained local fields. The complete original notice and referenced procurement documents were not independently reviewed for additional rights notices or third-party content. The user approved publication of the reviewed minimized fixture and these derivative artifacts on **2026-11-30**. A deeper TED data and reuse review is planned before Round 2 live API integration.
