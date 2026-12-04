# Synthetic Company Knowledge Versions

## V1 baseline

`synthetic_company_knowledge.json` is the original synthetic profile used by historical synthetic evaluation cases. It remains byte-for-byte unchanged and is still the loader default for backward compatibility.

## V2 authored enrichment

`synthetic_company_knowledge_v2.json` preserves V1's company identity, four service IDs, seven reference IDs, established facts, missing and unknown values, the explicit ISO 27001 negative, contradictory on-call observations, and partial reference inventory. V2 adds synthetic workforce, service, project-scope, finance, legal-form, support-hours and insurance detail using the existing typed models.

All V2 additions are fictional authored enrichment. They are not independently collected company records or evidence about a real business. New project details use project-scoped synthetic evidence. The existing REF-SYNTH-002 verification remains scoped to its original V1 record; its enriched aggregate is only documented. The REF-SYNTH-003 and REF-SYNTH-006 details remain self-reported. Historical experience does not establish current staffing or future delivery capacity.

The six workforce assumptions total 85. Function headcount is distinct from available FTE and tender-specific capacity. No capacity record is supplied. Maintenance FTE, available on-call teams, new-contract response commitments, annual aggregate insurance coverage and renewal remain unknown; tender-specific resource allocation, tax clearance and tender declarations remain missing. The 24-hour rota and business-hours-only observations remain contradictory. Standard weekday support hours do not resolve that contradiction.

The current V2 file also includes authored missing-information records for multi-year turnover and historical workforce by occupational group. They allow those source requests to remain distinct from current revenue and headcount. The planned subcontracting record remains separate and does not assert a subcontracting obligation.

The synthetic insurance facts describe EUR 1.5 million per insured event, a policy period from 2026-07-01 through 2027-06-30, and three stated activity areas. They do not establish annual aggregate coverage, policy renewal, or coverage at a future award or delivery date.

## Loading and identity

```python
from mvp.loader import load_synthetic_knowledge, load_development_workspace

v1 = load_synthetic_knowledge()                 # historical default
v2 = load_synthetic_knowledge(version="v2")    # explicit enrichment
scenario = load_development_workspace(company_version="v2")
```

Each loaded workspace carries `company_knowledge_identity` with its version, source filename and SHA-256 fingerprint of canonical JSON content. `assessment_identity` additionally binds the tender ID, notice ID and company ID to that fingerprint. Results and sessions retain these values, so changing knowledge versions creates a separate assessment identity. Live and snapshot workspace loading accept the same explicit `company_version` argument. The UI defaults to V1; selecting V2 is explicit.

The loader validates each file against the typed workspace schema and rejects non-synthetic profiles or evidence. Regenerate the V2 fixture from the unchanged V1 file with:

```powershell
.\.venv\Scripts\python.exe scripts\build_company_knowledge_v2.py
```

The generator asserts that the V1 fixture bytes remain unchanged.

## Integrity snapshot

An earlier V2 fixture snapshot contained V2 contained four services, 56 assertions, 26 evidence records, seven references, and no quantified capacity records. The six workforce-function counts sum to 85. The canonical V1 fingerprint is `e5fa56226eff105c5cd0540239a7869ce956e8bc3ae7733a106ed7dbe99f5748`; V2 is `ba4d4c92fa017e002885c3a1362e6a367a1b4934b6c3533f1ce0eec97285c85f`. The V1 file SHA-256 remained `431d7b7465eb4f042f01b1fc474e197b6526b61f0afdc580f28af6ea84b7635c`. These fingerprints identify the exact synthetic fixture contents; they do not attest to real-world accuracy or independent verification.

The current authored V2 fixture contains four services, 58 assertions, 26 evidence records, seven references, and no quantified capacity records. Its canonical identity fingerprint is `4d9995c7c9ab768d76c8c3282ddc2f6c9ab7da1cb47eb0fa781708bc7182b81c`. This is a later fixture revision than the earlier V2 snapshot above. The V1 fixture remains unchanged; new synthetic skills, project examples, and missing-information records mean V2 is not byte-for-byte comparable with earlier V2 evaluations. Historical model outputs and evaluation labels were not changed.
