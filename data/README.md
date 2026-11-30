# Data

## Processed Destatis dataset

`processed/destatis_it_2024.csv` is a filtered, translated, and reformatted derivative of the source below.

- **Source:** Statistisches Bundesamt (Destatis), GENESIS-Online table 79994-0011, reporting year 2024.
- **Dataset:** [GENESIS-Online table 79994-0011](https://genesis.destatis.de/datenbank/online/table/79994-0011)
- **Licence:** Data licence Germany – attribution – Version 2.0 (dl-de/by-2-0), [licence text](https://www.govdata.de/dl-de/by-2-0).
- **Official reuse policy:** [GENESIS API and web-service information](https://www.destatis.de/DE/Service/OpenData/genesis-api-webservice-oberflaeche.html).

The derivative retains CPV divisions 48 and 72, translates buyer-level and CPV labels into English, and changes the source from a semicolon-delimited UTF-8 BOM CSV to a comma-delimited UTF-8 CSV. Source buyer-level codes and quality flags are preserved. Attribute the source to Destatis and indicate that it has been filtered, translated, and reformatted under the stated licence.

## Schema

| Column | Description |
|---|---|
| `year` | Reporting year (2024). |
| `quarter` | Calendar quarter (`Q1`–`Q4`). |
| `buyer_level_code` | Original Destatis buyer-level code. |
| `buyer_level` | English translation of the buyer level. |
| `cpv_division` | Retained CPV division (`48` or `72`). |
| `cpv_label` | English label for the CPV division. |
| `cpv_mentions` | Integer count in the source value field. |
| `quality_flag` | Original Destatis quality flag. |

## Transformation and reproduction

Run from the repository root with Python; the script uses only the standard library:

```powershell
python scripts/prepare_destatis.py
```

The script reads `raw/79994-0011_de_flat.csv`, validates selected dimensions, labels, numeric values, non-empty quality flags, and duplicate keys, then writes the processed CSV in a stable order. It fails instead of imputing missing or invalid selected values. It also checks the audited quarter and annual totals before writing.

## Validation results

The prepared output contains exactly 32 rows: 2024 × four quarters × four buyer levels × two CPV divisions. Dimension combinations are unique. Quarterly totals by CPV division are:

| CPV division | Q1 | Q2 | Q3 | Q4 | Annual |
|---|---:|---:|---:|---:|---:|
| 48 | 1,239 | 1,507 | 1,649 | 2,500 | 6,895 |
| 72 | 1,386 | 1,500 | 1,695 | 2,197 | 6,778 |

All 32 selected source rows have quality flag `e`. Official statistical conventions indicate final values; the exact GENESIS export legend for this flag remains unverified.

## Interpretation and limitations

- Values are CPV mentions in awarded public contracts and concessions, not counts of unique tenders.
- An award can be associated with multiple CPV divisions. Aggregating across divisions may double-count awards.
- The dataset covers one reporting year only; it does not establish a trend or seasonality.
- The output is an aggregate market-context dataset. It contains no individual notice text, bidder-level information, or evidence of a specific company's addressable market.

## TED snapshot derivatives

The local TED snapshot is dated **2026-11-27** and uses the query window beginning **2026-10-28**. `scripts/prepare_ted.py` reads only the local `raw/summary.json`, `raw/TED_review_sample.json`, and `raw/TED_IT_sector_overview.json` files. It makes no network requests. The full snapshot and automated candidate dataset remain ignored by Git. Only the aggregate metrics CSV and the reviewed limited-scope fixture are explicitly allowlisted.

- `processed/ted_snapshot.json` — normalized, deduplicated notices with field-level source paths, status distinctions, retained conflicts, and deadline dates classified relative to the snapshot date.
- `processed/ted_snapshot_metrics.csv` — query counts and field-completeness counts with populations, sample sizes, sources, and limitations.
- `processed/ted_poc_candidates.json` — candidate-screening result and rejected near-matches; it contains no AI qualification.
- `processed/tender_demo.json` — the minimized `825498-2026` excerpt approved for limited Round 1 POC and publication use on 2026-11-30; see the stated limitation on review of the complete original notice and referenced documents.

Reproduce the full snapshot derivatives from the repository root with:

```powershell
python scripts/prepare_ted.py
```

Rebuild only the minimized and reviewed UC-02 demonstration fixture (without rewriting the other processed snapshot outputs) with:

```powershell
python scripts/prepare_ted.py --tender-demo-only
```

The two notice extracts contain 34 records and 31 unique notice IDs after deduplication (three IDs overlap). Upstream summary coverage and fields retained in the flattened IT extract are reported separately. In particular, the summary reports selection criteria for 22/25 upstream IT sample records, while the IT overview file does not contain that field; the detailed review extract contributes criteria for three IT notices. Missing, null/unknown, and not-retained fields remain distinguishable. No publication dates are inferred.

Contact fields and unneeded metadata are excluded. Links embedded in retained free text are removed; recognizable email, phone, tax/financial identifier, and contact-name patterns are redacted. Automated redaction is not privacy clearance. Raw TED inputs, the full normalized snapshot, and candidate dataset remain outside the approved publication scope. The reviewed minimized fixture and its identified derivatives were approved for publication by the user on 2026-11-30; the complete original notice and referenced documents were not independently reviewed. A deeper TED data and reuse review is planned before Round 2 live API integration. See [`ted_data_quality.md`](ted_data_quality.md) for measured checks, discrepancies, candidate limitations, and the official [TED legal notice and reuse policy](https://ted.europa.eu/en/legal-notice).

The minimized `processed/tender_demo.json` excerpt for [TED notice 825498-2026](https://ted.europa.eu/en/notice/-/detail/825498-2026) is approved for limited Round 1 POC and publication use. R1 and R2 are notice-level service-scope statements. The detailed review record has nine criterion entries: three exact criteria repeated three times each. The fixture deduplicates them as R3 (comparable references), R4 (personnel qualification self-declaration), and R5 (liability insurance self-declaration), preserving every original source item index. These are selection criteria. Their exact lot associations remain unverified; array positions are not lot mappings. The reference criterion accepts public or private recipients and does not require public-sector experience or one reference covering all three applications. The fixture adds no certification requirement, insurance amount, personnel qualification detail, or detailed company reference evidence. The TED legal notice generally permits reuse of published procurement notices unless otherwise noted; this excerpt is translated/paraphrased, deduplicated and reformatted, with provenance retained. The user approved publication of this minimized fixture and its identified derivatives on **2026-11-30**. The complete original notice and referenced documents were not independently reviewed; deeper TED data and reuse review is planned before Round 2 live API integration. See [`ted_data_quality.md`](ted_data_quality.md) for the focused rights and privacy review.
