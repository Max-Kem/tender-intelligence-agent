"""Local JSON loading for the MVP workspace and synthetic starter dataset."""

from __future__ import annotations

import json
import hashlib
from pathlib import Path
from typing import Literal

from .models import CompanyKnowledgeIdentity, MVPWorkspace


SYNTHETIC_FIXTURE = Path(__file__).parent / "fixtures" / "synthetic_company_knowledge.json"
SYNTHETIC_FIXTURE_V2 = Path(__file__).parent / "fixtures" / "synthetic_company_knowledge_v2.json"
DEVELOPMENT_TENDER_FIXTURE = Path(__file__).parent / "fixtures" / "development_tender.json"


def load_workspace(path: str | Path) -> MVPWorkspace:
    """Load and validate a workspace from a local UTF-8 JSON file."""
    source = Path(path)
    raw = json.loads(source.read_text(encoding="utf-8-sig"))
    return MVPWorkspace.model_validate(raw)


def load_synthetic_knowledge(
    path: str | Path | None = None,
    *,
    version: Literal["v1", "v2"] | None = None,
) -> MVPWorkspace:
    """Load one explicit synthetic knowledge version and attach its content identity.

    V1 remains the historical default. A V2 filename is inferred when a path is
    supplied directly; callers can also select it with ``version="v2"``.
    """
    if path is None:
        selected_version = version or "v1"
        source = SYNTHETIC_FIXTURE_V2 if selected_version == "v2" else SYNTHETIC_FIXTURE
    else:
        source = Path(path)
        inferred = "v2" if "_v2" in source.stem.casefold() else "v1"
        selected_version = version or inferred
        if selected_version != inferred:
            raise ValueError("selected company knowledge version does not match the fixture filename")
    raw = json.loads(source.read_text(encoding="utf-8-sig"))
    canonical = json.dumps(raw, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    fingerprint = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    raw["company_knowledge_identity"] = CompanyKnowledgeIdentity(
        version=selected_version,
        source_filename=source.name,
        fingerprint_sha256=fingerprint,
    ).model_dump(mode="json")
    workspace = MVPWorkspace.model_validate(raw)
    if workspace.data_classification != "synthetic":
        raise ValueError("synthetic knowledge fixture must declare data_classification='synthetic'")
    if not workspace.company.synthetic:
        raise ValueError("synthetic knowledge fixture cannot contain a real company profile")
    if not all(item.synthetic for item in workspace.evidence_records):
        raise ValueError("synthetic knowledge fixture contains non-synthetic evidence")
    if not all(item.synthetic for item in workspace.reference_inventory.projects):
        raise ValueError("synthetic knowledge fixture contains a non-synthetic reference project")
    if not all(item.provenance.source_kind.value == "synthetic_fixture" for item in workspace.tender.source_excerpts):
        raise ValueError("synthetic tender excerpts must be clearly labeled synthetic")
    return workspace


def load_development_workspace(
    tender_path: str | Path = DEVELOPMENT_TENDER_FIXTURE,
    company_path: str | Path | None = None,
    *,
    company_version: Literal["v1", "v2"] | None = None,
) -> MVPWorkspace:
    """Combine the dedicated synthetic tender excerpt with synthetic company knowledge."""
    company = load_synthetic_knowledge(company_path, version=company_version)
    tender_fixture = json.loads(Path(tender_path).read_text(encoding="utf-8-sig"))
    if tender_fixture.get("data_classification") != "synthetic":
        raise ValueError("development tender must declare data_classification='synthetic'")

    raw = company.model_dump(mode="json")
    raw["dataset_label"] = tender_fixture["dataset_label"]
    raw["tender"] = tender_fixture["tender"]
    raw["assessment_reference_date"] = tender_fixture.get("assessment_reference_date")
    raw["requirements"] = []
    raw["constraints"] = []
    raw["sessions"] = []
    workspace = MVPWorkspace.model_validate(raw)
    if any(item.provenance.source_kind.value != "synthetic_fixture" for item in workspace.tender.source_excerpts):
        raise ValueError("development tender excerpts must use synthetic provenance")
    return workspace
