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
