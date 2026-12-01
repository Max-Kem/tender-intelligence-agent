# Tender Qualification Evaluation Summary

**Status:** completed

- Model component: `gpt-5-mini`
- Completed cases: 10 / 10; non-completed cases: 0
- Expected finding-status accuracy: 72.7%
- Mean elapsed time per completed case: 28.79 s
- Estimated API cost: $0.05946815
- Scope: model-component evaluation, not an end-to-end n8n evaluation.
- Semantic quality beyond status agreement requires manual review.

## Error interpretation

Six of 11 findings were classified as `insufficient_evidence`; zero `supported_match` labels contradicted the original expected labels. TC02/R1 and TC08/R1 were conservative mismatches (`supported_match` expected, `insufficient_evidence` returned). TC09/R1 expected `unclear_requirement` but returned `insufficient_evidence`. Such unknown-oriented results can preserve uncertainty instead of inventing eligibility facts. However, TC10/R1 matched its expected `supported_match` status while the model still asked for two reference projects absent from the tender requirements. Status agreement alone therefore does not establish semantic correctness or prevent unsupported questions. These observations describe this small synthetic test set only.
