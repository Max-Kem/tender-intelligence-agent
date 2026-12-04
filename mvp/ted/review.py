"""Content-bound, local-only authorization for reviewed TED excerpt packets."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..engine.prompts import tender_extraction_payload
from .models import TEDSourceRecord
from .normalize import _screen_text
from .workflow import _canonical_sha256


class TEDReviewAuthorizationError(ValueError):
    """Safe failure for a missing, stale, or mismatched local review record."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class TEDReviewPacketExportError(ValueError):
    """Safe failure while preparing a local, pending-review packet."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class OperatorSourceAuthorization:
    """Private authorization artifacts created after explicit in-app review."""

    approved_record: TEDSourceRecord
    packet_path: Path
    authorization_path: Path
    source_fingerprint_sha256: str


def build_live_source_review_packet(record: TEDSourceRecord) -> dict[str, Any]:
    """Build a minimized packet for human review of the exact proposed payload.

    This function is local-only. It neither authorizes a source nor calls a
    provider. The proposed model payload is produced by the same builder used
    by extraction so reviewers can inspect the content that would be sent.
    """
    if record.source_mode != "live":
        raise TEDReviewPacketExportError("live_source_required")
    tender = record.tender
    if not tender.source_excerpts or any(
        excerpt.transmission_status == "approved" for excerpt in tender.source_excerpts
    ):
        raise TEDReviewPacketExportError("source_already_approved_or_unavailable")

    model_payload = tender_extraction_payload(tender)
    excerpt_review = []
    for excerpt in tender.source_excerpts:
        screened_text, detected_flags = _screen_text(excerpt.text)
        if screened_text != excerpt.text:
            # Never write a newly detected identifier or external link into a
            # review export. The normal TED path redacts these before storage;
            # a changed record must be reviewed through that normalizer first.
            raise TEDReviewPacketExportError("source_text_requires_redaction")
        excerpt_review.append({
            "excerpt_id": excerpt.excerpt_id,
            "source_locator": excerpt.provenance.locator,
            "source_kind": excerpt.provenance.source_kind.value,
            "source_id": excerpt.provenance.source_id,
            "content_sha256": hashlib.sha256(excerpt.text.encode("utf-8")).hexdigest(),
            "existing_screening_flags": list(excerpt.screening_flags),
            "additional_screening_flags": detected_flags,
            "screening_changed_text": screened_text != excerpt.text,
            "coverage": excerpt.coverage.model_dump(mode="json"),
            "requirement_lot_applicability": (
                excerpt.requirement_lot_applicability.model_dump(mode="json")
                if excerpt.requirement_lot_applicability else None
            ),
        })

    retrieval = tender.retrieval
    packet: dict[str, Any] = {
        "packet_type": "live_ted_source_review",
        "review_status": "pending_human_review",
        "authorization_status": "not_authorized_for_model_transmission_or_publication",
        "notice": {
            "notice_id": tender.notice_id,
            "source_mode": record.source_mode,
            "source_url": record.source_url,
            "title": tender.title,
            "publication_date": record.publication_date.isoformat() if record.publication_date else None,
            "notice_type": record.notice_type,
            "retrieved_at": retrieval.retrieved_at.isoformat() if retrieval and retrieval.retrieved_at else None,
            "retrieved_fields": list(record.retrieved_fields),
            "cpv_codes": list(record.cpv_codes),
            "source_coverage": tender.source_coverage.model_dump(mode="json"),
            "lot_applicability": tender.lot_applicability.model_dump(mode="json"),
            "deadline": tender.submission_deadline.model_dump(mode="json"),
            "deadline_observations": [item.model_dump(mode="json") for item in record.deadline_observations],
            "unassociated_deadline_times": list(record.unassociated_deadline_times),
            "source_warnings": list(record.warnings),
        },
        "source_excerpt_review": excerpt_review,
        "proposed_model_bound_payload": model_payload,
        "limitations": [
            "Export is for human review only and does not approve transmission or publication.",
            "TED source coverage is limited to the retained fields and excerpts shown here.",
            "Linked procurement documents and attachments have not been reviewed or retrieved.",
            "Lot applicability and deadline applicability remain as represented in the source record; no array-position inference is made.",
            "Automated screening is a limited deterministic check and is not final privacy or rights clearance.",
        ],
        "screening_summary": {
            "method": "Existing deterministic TED text screening applied to each retained excerpt; source text is not rewritten in this packet.",
            "excerpt_count": len(excerpt_review),
            "excerpts_with_flags": sum(bool(item["existing_screening_flags"] or item["additional_screening_flags"]) for item in excerpt_review),
            "human_review_required": True,
        },
    }
    packet["fingerprints"] = {
        "proposed_model_bound_payload_sha256": _canonical_sha256(model_payload),
        "source_record_sha256": _canonical_sha256(record.model_dump(mode="json")),
    }
    packet["fingerprints"]["packet_content_sha256"] = _canonical_sha256(packet)
    return packet


def export_live_source_review_packet(
    record: TEDSourceRecord,
    *,
    output_dir: str | Path | None = None,
) -> Path:
    """Write a content-addressed review packet outside the repository by default."""
    packet = build_live_source_review_packet(record)
    directory = Path(output_dir) if output_dir is not None else Path(tempfile.gettempdir()) / "teuto-tender-source-review"
    safe_notice_id = re.sub(r"[^A-Za-z0-9-]", "_", record.tender.notice_id)
    fingerprint = packet["fingerprints"]["packet_content_sha256"]
    target = directory / f"notice-{safe_notice_id}-{fingerprint[:16]}-review.json"
    content = (json.dumps(packet, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    try:
        directory.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            if target.read_bytes() == content:
                return target
            raise TEDReviewPacketExportError("existing_packet_differs") from None
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    except TEDReviewPacketExportError:
        raise
    except OSError:
        raise TEDReviewPacketExportError("packet_write_failed") from None
    return target


def create_live_source_authorization(
    record: TEDSourceRecord,
    *,
    content_reviewed: bool,
    rights_reviewed: bool,
    output_dir: str | Path | None = None,
) -> OperatorSourceAuthorization:
    """Create and verify narrow local authorization after explicit operator review.

    The operator's confirmations do not override screening flags. Files are
    private local records for one exact live source record and processing scope.
    """
    if record.source_mode != "live":
        raise TEDReviewAuthorizationError("live_source_required")
    if content_reviewed is not True or rights_reviewed is not True:
        raise TEDReviewAuthorizationError("explicit_content_and_rights_review_required")
    if not record.tender.source_excerpts or any(
        item.transmission_status != "not_reviewed" or item.screening_flags
        for item in record.tender.source_excerpts
    ):
        raise TEDReviewAuthorizationError("source_status_or_screening_mismatch")
    packet = build_live_source_review_packet(record)
    if any(
        not excerpt.provenance.source_id.strip()
        or not excerpt.provenance.locator.strip()
        or not excerpt.text.strip()
        for excerpt in record.tender.source_excerpts
    ):
        raise TEDReviewAuthorizationError("source_provenance_incomplete")

    source_fingerprint = packet["fingerprints"]["source_record_sha256"]
    payload_fingerprint = packet["fingerprints"]["proposed_model_bound_payload_sha256"]
    packet["review_status"] = "operator_confirmed_for_limited_processing"
    packet["authorization_status"] = "active_for_limited_local_assessment"
    packet["operator_review"] = {
        "content_reviewed": True,
        "notice_specific_terms_reviewed": True,
        "no_restriction_identified_for_limited_processing": True,
        "scope": "single_notice_exact_retained_excerpts_and_model_payload",
        "purpose": "tender_qualification_with_configured_external_ai_provider",
        "reviewed_at": datetime.now(timezone.utc).isoformat(),
        "publication_authorized": False,
        "linked_documents_reviewed": False,
    }
    packet["fingerprints"]["packet_content_sha256"] = ""
    packet["fingerprints"]["packet_content_sha256"] = _canonical_sha256(packet)
    packet_bytes = (json.dumps(packet, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")

    directory = Path(output_dir) if output_dir is not None else Path(tempfile.gettempdir()) / "teuto-tender-source-review"
    safe_notice_id = re.sub(r"[^A-Za-z0-9-]", "_", record.tender.notice_id)
    artifact_dir = directory / "authorizations" / f"notice-{safe_notice_id}-{source_fingerprint[:20]}"
    packet_path = artifact_dir / "review.json"
    authorization_path = artifact_dir / "authorization.json"
    try:
        if artifact_dir.exists():
            if not packet_path.is_file() or not authorization_path.is_file():
                raise TEDReviewAuthorizationError("review_artifacts_incomplete")
            approved = authorize_reviewed_source_record(
                record, packet_path=packet_path, authorization_path=authorization_path
            )
            return OperatorSourceAuthorization(approved, packet_path, authorization_path, source_fingerprint)
        artifact_dir.mkdir(parents=True, exist_ok=False)
        authorization = {
            "authorization_status": "active_for_limited_local_assessment",
            "review_packet_sha256": hashlib.sha256(packet_bytes).hexdigest(),
            "store": False,
            "external_tracing": False,
            "linked_documents": False,
            "public_redistribution": False,
            "authorization_scope": "single live TED notice; exact reviewed retained content; one local qualification workflow",
            "operator_review": packet["operator_review"],
            "allowed_notices": [{
                "notice_id": record.tender.notice_id,
                "source_mode": "live",
                "reviewed_excerpt_count": len(record.tender.source_excerpts),
                "source_record_sha256": source_fingerprint,
                "proposed_model_bound_payload_sha256": payload_fingerprint,
                "packet_content_sha256": packet["fingerprints"]["packet_content_sha256"],
            }],
        }
        authorization_bytes = (json.dumps(authorization, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
        with packet_path.open("xb") as stream:
            stream.write(packet_bytes)
            stream.flush()
            os.fsync(stream.fileno())
        with authorization_path.open("xb") as stream:
            stream.write(authorization_bytes)
            stream.flush()
            os.fsync(stream.fileno())
    except TEDReviewAuthorizationError:
        raise
    except OSError:
        raise TEDReviewAuthorizationError("authorization_artifact_write_failed") from None

    approved = authorize_reviewed_source_record(
        record, packet_path=packet_path, authorization_path=authorization_path
    )
    return OperatorSourceAuthorization(approved, packet_path, authorization_path, source_fingerprint)


def _load_json(path: str | Path) -> dict[str, Any]:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise TEDReviewAuthorizationError("review_record_missing_or_invalid") from None
    if not isinstance(value, dict):
        raise TEDReviewAuthorizationError("review_record_missing_or_invalid")
    return value


def _excerpt_projection(excerpts: list[Any]) -> list[dict[str, Any]]:
    return [
        {
            "excerpt_id": item.excerpt_id,
            "text": item.text,
            "language": item.language,
            "source_locator": item.provenance.locator,
            "available_fields": item.coverage.available_fields,
            "coverage_note": item.coverage.note,
            "not_reviewed_sections": item.coverage.not_reviewed_sections,
            "screening_flags": item.screening_flags,
        }
        for item in excerpts
    ]


def _packet_projection(excerpts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "excerpt_id": item.get("excerpt_id"),
            "text": item.get("text"),
            "language": item.get("language"),
            "source_locator": item.get("source_locator"),
            "available_fields": item.get("available_fields"),
            "coverage_note": item.get("coverage_note"),
            "not_reviewed_sections": item.get("not_reviewed_sections"),
            "screening_flags": item.get("screening_flags"),
        }
        for item in excerpts
    ]


def authorize_reviewed_source_record(
    record: TEDSourceRecord,
    *,
    packet_path: str | Path,
    authorization_path: str | Path,
) -> TEDSourceRecord:
    """Return an in-memory approved copy only when it matches the pinned packet.

    The ordinary TED ingestion and UI paths remain default-deny. This helper is
    intended for an explicitly invoked, bounded development acceptance run.
    """
    authorization = _load_json(authorization_path)
    try:
        packet_bytes = Path(packet_path).read_bytes()
    except OSError:
        raise TEDReviewAuthorizationError("review_packet_unavailable") from None
    actual_packet_hash = hashlib.sha256(packet_bytes).hexdigest()
    expected_packet_hash = authorization.get("review_packet_sha256")
    if not isinstance(expected_packet_hash, str) or actual_packet_hash != expected_packet_hash:
        raise TEDReviewAuthorizationError("review_packet_hash_mismatch")
    if (
        authorization.get("authorization_status") not in {
            "active_for_bounded_development",
            "active_for_limited_local_assessment",
        }
        or authorization.get("store") is not False
        or authorization.get("external_tracing") is not False
        or authorization.get("linked_documents") is not False
        or authorization.get("public_redistribution") is not False
    ):
        raise TEDReviewAuthorizationError("review_scope_invalid")

    try:
        packet = json.loads(packet_bytes.decode("utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError):
        raise TEDReviewAuthorizationError("review_packet_missing_or_invalid") from None
    if packet.get("packet_type") == "live_ted_source_review":
        return _authorize_operator_review_packet(record, packet, authorization)

    notice_id = record.tender.notice_id
    packet_notice = next(
        (
            item for item in (packet.get("live_notice"), packet.get("snapshot"))
            if isinstance(item, dict) and item.get("notice_id") == notice_id
        ),
        None,
    )
    allowed = next(
        (
            item for item in authorization.get("allowed_notices", [])
            if isinstance(item, dict)
            and item.get("notice_id") == notice_id
            and item.get("source_mode") == record.source_mode
        ),
        None,
    )
    if packet_notice is None or allowed is None:
        raise TEDReviewAuthorizationError("notice_not_in_scoped_review")
    packet_excerpts = packet_notice.get("excerpts", [])
    if (
        not isinstance(packet_excerpts, list)
        or allowed.get("reviewed_excerpt_count") != len(packet_excerpts)
        or len(record.tender.source_excerpts) != len(packet_excerpts)
    ):
        raise TEDReviewAuthorizationError("reviewed_excerpt_scope_mismatch")

    retrieval = record.tender.retrieval
    snapshot_date = retrieval.snapshot_date.isoformat() if retrieval and retrieval.snapshot_date else None
    packet_meta = {
        "notice_id": notice_id,
        "source_mode": record.source_mode,
        "source_url": record.source_url,
        "title": record.tender.title,
        "snapshot_date": snapshot_date,
        "cpv_codes": record.cpv_codes,
        "source_coverage": record.tender.source_coverage.model_dump(mode="json"),
        "lot_applicability": {
            "status": record.tender.lot_applicability.status.value,
            "lot_id": record.tender.lot_applicability.lot_id,
        },
        "deadline_observations": [item.model_dump(mode="json") for item in record.deadline_observations],
        "excerpts": _excerpt_projection(record.tender.source_excerpts),
    }
    packet_lot = packet_notice.get("lot_applicability")
    if isinstance(packet_lot, dict):
        expected_lot = {
            "status": packet_lot.get("status"),
            "lot_id": packet_lot.get("lot_id"),
        }
    else:
        expected_lot = {"status": packet_lot, "lot_id": None}
    expected_meta = {
        "notice_id": packet_notice.get("notice_id"),
        "source_mode": packet_notice.get("source_mode"),
        "source_url": packet_notice.get("source_url"),
        "title": packet_notice.get("title"),
        "snapshot_date": packet_notice.get("snapshot_date"),
        "cpv_codes": packet_notice.get("cpv_codes"),
        "source_coverage": packet_notice.get("source_coverage"),
        "lot_applicability": expected_lot,
        "deadline_observations": packet_notice.get("deadline_observations"),
        "excerpts": _packet_projection(packet_notice.get("excerpts", [])),
    }
    if packet_meta != expected_meta:
        mismatched_fields = sorted(key for key in packet_meta if packet_meta[key] != expected_meta.get(key))
        raise TEDReviewAuthorizationError(
            "model_bound_source_differs_from_reviewed_packet:" + ",".join(mismatched_fields)
        )
    if not record.tender.source_excerpts or any(
        item.transmission_status not in {"not_reviewed", "approved"} or item.screening_flags
        for item in record.tender.source_excerpts
    ):
        raise TEDReviewAuthorizationError("source_status_or_screening_mismatch")

    approved_excerpts = [
        item.model_copy(update={"transmission_status": "approved"})
        for item in record.tender.source_excerpts
    ]
    approved_tender = record.tender.model_copy(update={"source_excerpts": approved_excerpts})
    return record.model_copy(update={"tender": approved_tender})


def _authorize_operator_review_packet(
    record: TEDSourceRecord,
    packet: dict[str, Any],
    authorization: dict[str, Any],
) -> TEDSourceRecord:
    if record.source_mode != "live":
        raise TEDReviewAuthorizationError("source_mode_mismatch")
    operator_review = packet.get("operator_review")
    if (
        packet.get("review_status") != "operator_confirmed_for_limited_processing"
        or packet.get("authorization_status") != "active_for_limited_local_assessment"
        or not isinstance(operator_review, dict)
        or operator_review.get("content_reviewed") is not True
        or operator_review.get("notice_specific_terms_reviewed") is not True
        or operator_review.get("no_restriction_identified_for_limited_processing") is not True
        or operator_review.get("publication_authorized") is not False
        or operator_review.get("linked_documents_reviewed") is not False
        or authorization.get("operator_review") != operator_review
    ):
        raise TEDReviewAuthorizationError("operator_review_scope_invalid")

    fingerprints = packet.get("fingerprints")
    if not isinstance(fingerprints, dict):
        raise TEDReviewAuthorizationError("review_packet_fingerprint_missing")
    claimed_packet_content = fingerprints.get("packet_content_sha256")
    packet_for_hash = json.loads(json.dumps(packet, ensure_ascii=False))
    packet_for_hash["fingerprints"]["packet_content_sha256"] = ""
    if not isinstance(claimed_packet_content, str) or _canonical_sha256(packet_for_hash) != claimed_packet_content:
        raise TEDReviewAuthorizationError("review_packet_content_hash_mismatch")

    expected = build_live_source_review_packet(record)
    for field in ("notice", "source_excerpt_review", "proposed_model_bound_payload"):
        if packet.get(field) != expected.get(field):
            raise TEDReviewAuthorizationError(f"model_bound_source_mismatch:{field}")
    expected_fingerprints = expected["fingerprints"]
    for key in ("source_record_sha256", "proposed_model_bound_payload_sha256"):
        if fingerprints.get(key) != expected_fingerprints.get(key):
            raise TEDReviewAuthorizationError(f"model_bound_fingerprint_mismatch:{key}")

    allowed_records = authorization.get("allowed_notices")
    allowed = next((
        item for item in allowed_records if isinstance(item, dict)
        and item.get("notice_id") == record.tender.notice_id
        and item.get("source_mode") == "live"
    ), None) if isinstance(allowed_records, list) else None
    if allowed is None or (
        allowed.get("reviewed_excerpt_count") != len(record.tender.source_excerpts)
        or allowed.get("source_record_sha256") != expected_fingerprints["source_record_sha256"]
        or allowed.get("proposed_model_bound_payload_sha256") != expected_fingerprints["proposed_model_bound_payload_sha256"]
        or allowed.get("packet_content_sha256") != claimed_packet_content
    ):
        raise TEDReviewAuthorizationError("operator_authorization_scope_mismatch")
    if not record.tender.source_excerpts or any(
        item.transmission_status != "not_reviewed" or item.screening_flags
        for item in record.tender.source_excerpts
    ):
        raise TEDReviewAuthorizationError("source_status_or_screening_mismatch")

    approved_excerpts = [item.model_copy(update={"transmission_status": "approved"}) for item in record.tender.source_excerpts]
    approved_tender = record.tender.model_copy(update={"source_excerpts": approved_excerpts})
    return record.model_copy(update={"tender": approved_tender})
