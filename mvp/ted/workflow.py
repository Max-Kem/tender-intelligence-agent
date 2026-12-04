"""Content-bound offline bridge from one reviewed TED XML lot into LangGraph."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
import hashlib
import json
from pathlib import Path
from typing import Any

from ..engine.graph import run_qualification
from ..engine.prompts import tender_extraction_payload
from ..engine.provider import QualificationProvider
from ..engine.schemas import QualificationResult
from ..models import MVPWorkspace, Tender, TenderSourceExcerpt
from ..session_service import start_assessment_session
from .xml_normalize import (
    TEDXMLNormalizationError,
    normalize_ted_xml,
    project_selected_lot,
    verify_selected_lot_projection_source,
)


class TEDXMLAuthorizationError(ValueError):
    """Safe failure for absent, invalid, or out-of-scope local XML approval."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class TEDXMLQualificationRun:
    result: QualificationResult
    workspace: MVPWorkspace


def _read_json(path: str | Path, error_code: str) -> dict[str, Any]:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise TEDXMLAuthorizationError(error_code) from None
    if not isinstance(value, dict):
        raise TEDXMLAuthorizationError(error_code)
    return value


def _canonical_sha256(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _baseline_excerpt_view(excerpt: dict[str, Any]) -> dict[str, Any]:
    provenance = excerpt.get("provenance")
    if not isinstance(provenance, dict):
        return {}
    return {
        "excerpt_id": excerpt.get("excerpt_id"),
        "text": excerpt.get("text"),
        "language": excerpt.get("language"),
        "source_kind": provenance.get("source_kind"),
        "source_id": provenance.get("source_id"),
        "locator": provenance.get("locator"),
        "coverage": excerpt.get("coverage"),
        "requirement_lot_applicability": excerpt.get("requirement_lot_applicability"),
        "screening_flags": excerpt.get("screening_flags", []),
    }


def _current_excerpt_view(excerpt: TenderSourceExcerpt) -> dict[str, Any]:
    return {
        "excerpt_id": excerpt.excerpt_id,
        "text": excerpt.text,
        "language": excerpt.language,
        "source_kind": excerpt.provenance.source_kind.value,
        "source_id": excerpt.provenance.source_id,
        "locator": excerpt.provenance.locator,
        "coverage": excerpt.coverage.model_dump(mode="json"),
        "requirement_lot_applicability": (
            excerpt.requirement_lot_applicability.model_dump(mode="json")
            if excerpt.requirement_lot_applicability else None
        ),
        "screening_flags": excerpt.screening_flags,
    }


def _reviewed_projection_hash(path: str | Path) -> tuple[dict[str, Any], str]:
    try:
        packet_bytes = Path(path).read_bytes()
    except OSError:
        raise TEDXMLAuthorizationError("reviewed_projection_unavailable") from None
    try:
        packet = json.loads(packet_bytes.decode("utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError):
        raise TEDXMLAuthorizationError("reviewed_projection_invalid") from None
    if not isinstance(packet, dict) or not isinstance(packet.get("projection"), dict):
        raise TEDXMLAuthorizationError("reviewed_projection_invalid")
    return packet, hashlib.sha256(packet_bytes).hexdigest()


def _match_reviewed_projection(
    projection: Any,
    packet: dict[str, Any],
) -> None:
    reviewed = packet["projection"]
    source = packet.get("source_retrieval")
    if not isinstance(source, dict):
        raise TEDXMLAuthorizationError("reviewed_projection_invalid")
    tender_data = reviewed.get("tender")
    if not isinstance(tender_data, dict):
        raise TEDXMLAuthorizationError("reviewed_projection_invalid")

    identity = projection.tender.source_identity
    expected_top_level = {
        "notice_id": projection.notice_id,
        "publication_version": projection.publication_version,
        "source_id": projection.source_id,
        "source_url": projection.source_url,
        "source_fingerprint_sha256": projection.source_fingerprint_sha256,
    }
    if any(reviewed.get(key) != value for key, value in expected_top_level.items()):
        raise TEDXMLAuthorizationError("reviewed_source_identity_mismatch")
    if any(source.get(key) != value for key, value in {
        "notice_id": projection.notice_id,
        "publication_version": projection.publication_version,
        "url": projection.source_url,
        "source_fingerprint_sha256": projection.source_fingerprint_sha256,
        "raw_xml_included": False,
    }.items()):
        raise TEDXMLAuthorizationError("reviewed_source_identity_mismatch")
    if identity is None or identity.retrieved_at is None:
        raise TEDXMLAuthorizationError("source_retrieval_timestamp_missing")
    if projection.transmission_review_status != "pending_separate_review":
        raise TEDXMLAuthorizationError("review_packet_status_invalid")

    selected_lot = reviewed.get("selected_lot")
    if not isinstance(selected_lot, dict) or selected_lot != projection.selected_lot.model_dump(mode="json"):
        raise TEDXMLAuthorizationError("reviewed_selected_lot_mismatch")
    if (
        tender_data.get("tender_id") != projection.tender.tender_id
        or tender_data.get("notice_id") != projection.tender.notice_id
        or tender_data.get("title") != projection.tender.title
        or tender_data.get("source_excerpts") != [item.model_dump(mode="json") for item in projection.tender.source_excerpts]
        or tender_data.get("source_coverage") != projection.tender.source_coverage.model_dump(mode="json")
        or tender_data.get("lot_applicability") != projection.tender.lot_applicability.model_dump(mode="json")
        or tender_data.get("submission_deadline") != projection.tender.submission_deadline.model_dump(mode="json")
    ):
        raise TEDXMLAuthorizationError("reviewed_content_mismatch")
    if not projection.tender.source_excerpts or any(
        item.transmission_status != "not_reviewed" or item.screening_flags
        for item in projection.tender.source_excerpts
    ):
        raise TEDXMLAuthorizationError("source_status_or_screening_mismatch")
    # This explicit projection confirms the reviewed excerpt content while the
    # current Tender carries additional retrieval, fingerprint, and deadline-path
    # provenance absent from the original 4e serialization.
    if [_current_excerpt_view(item) for item in projection.tender.source_excerpts] != [
        _baseline_excerpt_view(item)
        for item in tender_data.get("source_excerpts", [])
        if isinstance(item, dict)
    ]:
        raise TEDXMLAuthorizationError("reviewed_excerpt_provenance_mismatch")
    if (
        projection.tender.submission_deadline_source_paths
        != projection.selected_lot.submission_deadline.source_paths
    ):
        raise TEDXMLAuthorizationError("reviewed_deadline_provenance_mismatch")


def _authorization_material(
    projection: Any,
    company_workspace: MVPWorkspace,
    reviewed_projection_sha256: str,
) -> dict[str, Any]:
    identity = projection.tender.source_identity
    if identity is None or company_workspace.company_knowledge_identity is None:
        raise TEDXMLAuthorizationError("required_source_identity_missing")
    tender_payload = tender_extraction_payload(projection.tender)
    return {
        "reviewed_projection_sha256": reviewed_projection_sha256,
        "source_identity": identity.model_dump(mode="json"),
        "retrieval_metadata": (
            projection.tender.retrieval.model_dump(mode="json")
            if projection.tender.retrieval else None
        ),
        "deadline_source_paths": projection.tender.submission_deadline_source_paths,
        "model_bound_tender_payload": tender_payload,
        "company_knowledge_identity": company_workspace.company_knowledge_identity.model_dump(mode="json"),
    }


def _authorization_scope(
    projection: Any,
    company_workspace: MVPWorkspace,
    reviewed_projection_sha256: str,
) -> dict[str, Any]:
    identity = projection.tender.source_identity
    knowledge = company_workspace.company_knowledge_identity
    if identity is None or knowledge is None:
        raise TEDXMLAuthorizationError("required_source_identity_missing")
    return {
        "notice_id": projection.notice_id,
        "publication_version": projection.publication_version,
        "selected_lot_id": projection.selected_lot.lot_id,
        "source_id": projection.source_id,
        "source_url": projection.source_url,
        "source_fingerprint_sha256": projection.source_fingerprint_sha256,
        "retrieved_at": identity.retrieved_at.isoformat() if identity.retrieved_at else None,
        "reviewed_projection_sha256": reviewed_projection_sha256,
        "model_bound_content_sha256": _canonical_sha256(
            _authorization_material(projection, company_workspace, reviewed_projection_sha256)
        ),
        "company_knowledge_version": knowledge.version,
        "company_knowledge_sha256": knowledge.fingerprint_sha256,
        "excerpt_ids": [item.excerpt_id for item in projection.tender.source_excerpts],
    }


def _authorize_projection(
    projection: Any,
    company_workspace: MVPWorkspace,
    *,
    reviewed_projection_path: str | Path,
    authorization_path: str | Path,
) -> list[TenderSourceExcerpt]:
    packet, packet_hash = _reviewed_projection_hash(reviewed_projection_path)
    _match_reviewed_projection(projection, packet)
    authorization = _read_json(authorization_path, "authorization_record_missing_or_invalid")
    if (
        authorization.get("authorization_status") != "active_for_bounded_development"
        or authorization.get("store") is not False
        or authorization.get("external_tracing") is not False
        or authorization.get("linked_documents") is not False
        or authorization.get("public_redistribution") is not False
    ):
        raise TEDXMLAuthorizationError("authorization_scope_invalid")
    expected_scope = _authorization_scope(projection, company_workspace, packet_hash)
    if authorization.get("scope") != expected_scope:
        raise TEDXMLAuthorizationError("authorization_content_or_scope_mismatch")
    return [item.model_copy(update={"transmission_status": "approved"}) for item in projection.tender.source_excerpts]


def prepare_reviewed_xml_workspace(
    xml_data: bytes | str,
    company_workspace: MVPWorkspace,
    *,
    selected_lot_id: str,
    retrieved_at: datetime,
    assessment_reference_date: date | None = None,
    reviewed_projection_path: str | Path,
    authorization_path: str | Path,
) -> MVPWorkspace:
    """Verify source, review packet, and local scoped approval before graph use."""

    if assessment_reference_date is not None and (
        not isinstance(assessment_reference_date, date)
        or isinstance(assessment_reference_date, datetime)
    ):
        raise ValueError("assessment_reference_date_must_be_date_only")

    if (
        company_workspace.data_classification != "synthetic"
        or not company_workspace.company.synthetic
        or company_workspace.company_knowledge_identity is None
        or company_workspace.company_knowledge_identity.version != "v2"
    ):
        raise TEDXMLAuthorizationError("company_knowledge_must_be_synthetic_v2")
    if company_workspace.sessions:
        raise TEDXMLAuthorizationError("company_workspace_contains_assessment_session_state")
    try:
        notice = normalize_ted_xml(xml_data)
        projection = project_selected_lot(notice, selected_lot_id, retrieved_at=retrieved_at)
        verify_selected_lot_projection_source(xml_data, projection)
    except TEDXMLNormalizationError as exc:
        raise TEDXMLAuthorizationError(f"source_validation_failed:{exc.code}") from None

    authorized_excerpts = _authorize_projection(
        projection,
        company_workspace,
        reviewed_projection_path=reviewed_projection_path,
        authorization_path=authorization_path,
    )
    tender = projection.tender.model_copy(update={"source_excerpts": authorized_excerpts})
    raw = company_workspace.model_dump(mode="python")
    raw.update({
        "dataset_label": f"Reviewed TED XML {projection.notice_id} {selected_lot_id} + synthetic company knowledge V2",
        "data_classification": "mixed",
        "tender": tender.model_dump(mode="python"),
        "requirements": [],
        "constraints": [],
        "sessions": [],
        # Keep the assessment clock distinct from publication, source retrieval,
        # and the tender's timezone-aware submission deadline.
        "assessment_reference_date": assessment_reference_date,
    })
    try:
        return MVPWorkspace.model_validate(raw)
    except Exception:
        raise TEDXMLAuthorizationError("authorized_workspace_validation_failed") from None


def run_reviewed_xml_qualification(
    xml_data: bytes | str,
    company_workspace: MVPWorkspace,
    provider: QualificationProvider,
    *,
    selected_lot_id: str,
    retrieved_at: datetime,
    assessment_reference_date: date | None = None,
    reviewed_projection_path: str | Path,
    authorization_path: str | Path,
    session_created_at: datetime | None = None,
) -> TEDXMLQualificationRun:
    """Run the existing graph only after the exact XML lot scope is authorized."""

    workspace = prepare_reviewed_xml_workspace(
        xml_data,
        company_workspace,
        selected_lot_id=selected_lot_id,
        retrieved_at=retrieved_at,
        assessment_reference_date=assessment_reference_date,
        reviewed_projection_path=reviewed_projection_path,
        authorization_path=authorization_path,
    )
    result = run_qualification(workspace, provider)
    if result.execution_status == "completed":
        workspace = start_assessment_session(
            workspace,
            result,
            created_at=session_created_at,
        )
    return TEDXMLQualificationRun(result=result, workspace=workspace)
