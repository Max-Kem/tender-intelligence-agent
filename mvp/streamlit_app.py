"""Local Streamlit interface for tender discovery and human-reviewed qualification."""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import streamlit as st
from dotenv import load_dotenv

from mvp.engine.graph import run_qualification
from mvp.engine.provider import OpenAIResponsesProvider, QualificationProvider
from mvp.loader import load_development_workspace, load_synthetic_knowledge
from mvp.models import CompanyQuestion, MVPWorkspace, RequirementKind, TenderClarificationQuestion
from mvp.report import (
    build_opportunity_decision_report,
    deadline_presentation,
    opportunity_decision_summary,
)
from mvp.session_service import record_human_review, record_response_and_reassess, start_assessment_session
from mvp.ted import TEDAPIError, TEDDiscoveryService, TEDSourceRecord
from mvp.ted.search_filters import SERVICE_AREA_CPVS, build_ted_query
from mvp.ted.review import (
    TEDReviewAuthorizationError,
    TEDReviewPacketExportError,
    authorize_reviewed_source_record,
    build_live_source_review_packet,
    create_live_source_authorization,
    export_live_source_review_packet,
)
from mvp.ted.workflow import TEDXMLAuthorizationError, prepare_reviewed_xml_workspace, run_reviewed_xml_qualification


@dataclass(frozen=True)
class ReviewedXMLSettings:
    """Optional local paths for the already-reviewed XML workflow."""

    xml_path: Path | None
    projection_path: Path | None
    authorization_path: Path | None
    selected_lot_id: str | None
    retrieved_at: datetime | None
    missing_settings: tuple[str, ...] = ()
    invalid_timestamp: bool = False

    @classmethod
    def from_environment(cls) -> "ReviewedXMLSettings":
        names = {
            "xml_path": "TEUTO_REVIEWED_XML_PATH",
            "projection_path": "TEUTO_REVIEWED_XML_PROJECTION_PATH",
            "authorization_path": "TEUTO_REVIEWED_XML_AUTHORIZATION_PATH",
            "selected_lot_id": "TEUTO_REVIEWED_XML_LOT_ID",
            "retrieved_at": "TEUTO_REVIEWED_XML_RETRIEVED_AT",
        }
        values = {key: os.getenv(env_name, "").strip() for key, env_name in names.items()}
        missing = tuple(names[key] for key, value in values.items() if not value)
        timestamp = None
        invalid_timestamp = False
        if values["retrieved_at"]:
            try:
                timestamp = datetime.fromisoformat(values["retrieved_at"].replace("Z", "+00:00"))
                invalid_timestamp = timestamp.tzinfo is None or timestamp.utcoffset() is None
            except ValueError:
                invalid_timestamp = True
        return cls(
            xml_path=Path(values["xml_path"]) if values["xml_path"] else None,
            projection_path=Path(values["projection_path"]) if values["projection_path"] else None,
            authorization_path=Path(values["authorization_path"]) if values["authorization_path"] else None,
            selected_lot_id=values["selected_lot_id"] or None,
            retrieved_at=timestamp,
            missing_settings=missing,
            invalid_timestamp=invalid_timestamp,
        )

    @property
    def ready(self) -> bool:
        return (
            not self.missing_settings
            and not self.invalid_timestamp
            and self.xml_path is not None
            and self.projection_path is not None
            and self.authorization_path is not None
            and self.selected_lot_id is not None
            and self.retrieved_at is not None
            and self.retrieved_at.tzinfo is not None
            and self.retrieved_at.utcoffset() is not None
            and all(path.is_file() for path in (self.xml_path, self.projection_path, self.authorization_path))
        )


class ProviderConfigurationError(RuntimeError):
    """Safe, user-facing provider setup failure without credential details."""


def _generate_decision_report_safely(workspace, result, session, review, *, source_record=None):
    """Return report HTML or a user-safe error without exposing exception details."""
    try:
        return build_opportunity_decision_report(
            workspace, result, session, review, source_record=source_record,
        ), None
    except ValueError:
        return None, (
            "The decision is recorded, but the report could not be validated for this assessment revision. "
            "The assessment and decision remain saved. You can retry report generation from this page."
        )
    except Exception:
        return None, (
            "The decision is recorded, but the report could not be generated. "
            "The assessment and decision remain saved. You can retry report generation from this page."
        )


@dataclass
class AppServices:
    """Injectable services; the normal app uses the real TED and OpenAI adapters."""

    discovery: Any
    provider: QualificationProvider
    authorize_source: Any | None = None
    reviewed_xml: ReviewedXMLSettings | None = None
    review_exporter: Any | None = None
    review_output_dir: Path | None = None
    # Enabled only by tests that inject synthetic providers and source records.
    development_source_controls: bool = False


def _default_services() -> AppServices:
    root = Path(__file__).resolve().parents[1]
    packet_path = root / "mvp" / "private_replay" / "ted_r2-08b1_836104_review_packet.json"
    authorization_path = root / "mvp" / "private_replay" / "ted_r2-08b2_authorization.json"
    return AppServices(
        TEDDiscoveryService(),
        OpenAIResponsesProvider(model="gpt-6-luna", reasoning_effort="medium"),
        authorize_source=lambda record: authorize_reviewed_source_record(
            record, packet_path=packet_path, authorization_path=authorization_path
        ),
        reviewed_xml=ReviewedXMLSettings.from_environment(),
    )


def _services() -> AppServices:
    # Tests may inject services through Streamlit session state. No test provider
    # is exposed as a production UI option or selected by the normal launch path.
    if "_tender_app_services" not in st.session_state:
        st.session_state["_tender_app_services"] = _default_services()
    return st.session_state["_tender_app_services"]


def _reset_selection() -> None:
    for key in (
        "workspace", "source_record", "qualification_result", "session_workspace",
        "assessment_key", "app_failure", "reassessment_comparison", "human_decision",
        "response_action_keys", "source_authorization_error", "reassessment_failure",
        "source_mode_label", "human_review_error", "response_notice",
        "source_review_export", "source_authorization_ref",
    ):
        st.session_state.pop(key, None)
    st.session_state["_source_review_nonce"] = int(st.session_state.get("_source_review_nonce", 0)) + 1


def _on_source_mode_change() -> None:
    _reset_selection()
    st.session_state.pop("ted_search_result", None)
    st.session_state["_last_source_mode"] = st.session_state.get("source_mode")


def _on_company_version_change() -> None:
    _reset_selection()


def _clear_search_selection() -> None:
    """Drop search results and any assessment when discovery scope changes."""
    st.session_state.pop("ted_search_result", None)
    st.session_state.pop("search_error", None)
    st.session_state["_live_search_unavailable"] = False
    _reset_selection()


def _set_workspace(workspace: MVPWorkspace, *, source_record: TEDSourceRecord | None = None) -> None:
    _reset_selection()
    st.session_state["workspace"] = workspace
    st.session_state["source_record"] = source_record
    st.session_state["source_mode_label"] = (
        "Synthetic development scenario"
        if workspace.data_classification == "synthetic" and source_record is None
        else None
    )
    st.session_state["_loaded_notice_id"] = workspace.tender.notice_id


def _safe_error_message(exc: Exception) -> str:
    if isinstance(exc, ProviderConfigurationError):
        return "OPENAI_API_KEY is not configured in the ignored local .env file. No provider request was made."
    if isinstance(exc, TEDAPIError):
        return f"{exc.code} during {exc.stage} ({exc.error_type}). Check connectivity or the selected notice and try again."
    if isinstance(exc, TEDXMLAuthorizationError):
        return f"Reviewed XML verification failed ({exc.code}). Check the local content-bound review files; no model result was accepted."
    if isinstance(exc, TEDReviewAuthorizationError):
        return f"Local source authorization could not be verified ({exc.code}). No model request was made."
    if isinstance(exc, TEDReviewPacketExportError):
        return f"Source review packet could not be prepared ({exc.code}). No model request was made."
    return f"The requested action could not be completed ({type(exc).__name__}). No successful result was recorded."


def _ensure_provider_configured(services: AppServices) -> None:
    if isinstance(services.provider, OpenAIResponsesProvider) and not os.getenv("OPENAI_API_KEY", "").strip():
        raise ProviderConfigurationError("openai_api_key_missing")


def _source_label(
    workspace: MVPWorkspace,
    record: TEDSourceRecord | None,
    source_mode_label: str | None = None,
) -> str:
    if source_mode_label:
        if source_mode_label == "Reviewed TED XML · local reprocessing":
            return "Reviewed local tender · XML reprocessing"
        return source_mode_label
    if record is not None and record.source_mode == "snapshot":
        return "Reviewed snapshot · historical fallback"
    if record is not None:
        return "Live TED retrieval"
    return "Synthetic development scenario"


def _source_review_blockers(workspace: MVPWorkspace) -> list[str]:
    return [
        excerpt.excerpt_id
        for excerpt in workspace.tender.source_excerpts
        if excerpt.provenance.source_kind.value == "tender_source"
        and excerpt.transmission_status != "approved"
    ]


def _has_public_tender_text(workspace: MVPWorkspace) -> bool:
    return any(
        excerpt.provenance.source_kind.value == "tender_source"
        for excerpt in workspace.tender.source_excerpts
    )


def _revalidate_source_authorization(
    workspace: MVPWorkspace,
    services: AppServices,
    *,
    record: TEDSourceRecord | None = None,
) -> TEDSourceRecord:
    """Recheck local notice-scoped authorization immediately before model use."""
    record = record if record is not None else st.session_state.get("source_record")
    if not isinstance(record, TEDSourceRecord):
        raise TEDReviewAuthorizationError("selected_source_record_unavailable")
    if record.tender.notice_id != workspace.tender.notice_id:
        raise TEDReviewAuthorizationError("selected_notice_mismatch")
    reference = st.session_state.get("source_authorization_ref")
    if isinstance(reference, dict):
        if reference.get("notice_id") != record.tender.notice_id:
            raise TEDReviewAuthorizationError("authorization_notice_mismatch")
        approved_record = authorize_reviewed_source_record(
            record,
            packet_path=reference.get("packet_path", ""),
            authorization_path=reference.get("authorization_path", ""),
        )
    elif services.authorize_source is not None:
        # Compatibility for already reviewed notice-specific authorizations.
        approved_record = services.authorize_source(record)
    else:
        raise TEDReviewAuthorizationError("notice_specific_authorization_unavailable")
    if approved_record.tender.model_dump(mode="json") != workspace.tender.model_dump(mode="json"):
        raise TEDReviewAuthorizationError("authorized_source_differs_from_loaded_workspace")
    return approved_record


def _revalidate_xml_authorization(workspace: MVPWorkspace, services: AppServices) -> None:
    """Re-run local XML source, projection, lot, and authorization checks only."""
    settings = services.reviewed_xml or ReviewedXMLSettings.from_environment()
    if not settings.ready:
        raise TEDXMLAuthorizationError("reviewed_xml_configuration_unavailable")
    current = prepare_reviewed_xml_workspace(
        settings.xml_path.read_bytes(),
        load_synthetic_knowledge(version="v2"),
        selected_lot_id=settings.selected_lot_id,
        retrieved_at=settings.retrieved_at,
        assessment_reference_date=workspace.assessment_reference_date,
        reviewed_projection_path=settings.projection_path,
        authorization_path=settings.authorization_path,
    )
    if current.tender.model_dump(mode="json") != workspace.tender.model_dump(mode="json"):
        raise TEDXMLAuthorizationError("authorized_xml_differs_from_session_tender")


def _pending_live_record(record: TEDSourceRecord) -> TEDSourceRecord:
    """Reset only gate metadata after an earlier authorization becomes stale."""
    excerpts = [
        item.model_copy(update={"transmission_status": "not_reviewed"})
        if item.transmission_status == "approved" else item
        for item in record.tender.source_excerpts
    ]
    return record.model_copy(update={
        "tender": record.tender.model_copy(update={"source_excerpts": excerpts})
    })


def _same_tender_content(left: Any, right: Any) -> bool:
    left_tender = (left.tender if isinstance(left, MVPWorkspace) else left).model_dump(mode="json")
    right_tender = (right.tender if isinstance(right, MVPWorkspace) else right).model_dump(mode="json")
    for tender in (left_tender, right_tender):
        for excerpt in tender.get("source_excerpts", []):
            if excerpt.get("transmission_status") == "approved":
                excerpt["transmission_status"] = "not_reviewed"
    return left_tender == right_tender


def _render_live_source_review(
    record: TEDSourceRecord,
    services: AppServices,
    *,
    source_workspace_matches: bool,
) -> None:
    """Display the exact retained content and require explicit bounded review."""
    st.subheader("Review source for limited processing")
    st.caption("Review the retained notice content and limitations before any external AI processing. This action does not start qualification.")
    candidate = _pending_live_record(record)
    try:
        packet = build_live_source_review_packet(candidate)
    except TEDReviewPacketExportError:
        st.error("This source cannot be prepared for review in its current form. Keep it blocked and retrieve or normalize the notice through the standard workflow.")
        return

    with st.container(border=True, key="teuto-card-live-source-review"):
        notice = packet["notice"]
        st.markdown(f"**{notice['title']}**")
        st.text(f"Notice {notice['notice_id']} · Retrieved {notice['retrieved_at'] or 'time unavailable'}")
        st.link_button("Open official TED notice", notice["source_url"])
        screening = packet["screening_summary"]
        flagged = screening["excerpts_with_flags"]
        if flagged:
            st.error(f"Automated pattern screening flagged {flagged} of {screening['excerpt_count']} excerpts. This source remains blocked until the flagged content is reviewed.")
        else:
            st.info("Automated pattern screening found no listed flags. This is not privacy, confidentiality, reuse, or rights clearance.")
        st.markdown("**Please check before limited processing**")
        st.markdown(
            "- Unexpected personal information\n"
            "- Confidential or restricted content\n"
            "- Notice-specific processing or reuse restrictions\n"
            "- Whether the displayed source coverage is sufficient for this assessment"
        )
        st.caption("Review every retained excerpt below. Pattern screening is limited and cannot replace human review.")
        with st.expander(f"Inspect all {len(candidate.tender.source_excerpts)} retained source excerpts"):
            screening_by_id = {item["excerpt_id"]: item for item in packet["source_excerpt_review"]}
            for index, excerpt in enumerate(candidate.tender.source_excerpts, start=1):
                item = screening_by_id[excerpt.excerpt_id]
                flags = sorted(set([*item["existing_screening_flags"], *item["additional_screening_flags"]]))
                st.markdown(f"**Excerpt {index} · {excerpt.language}**")
                st.text(excerpt.text)
                st.caption(f"Source: {excerpt.provenance.locator}")
                st.caption(
                    f"Available information: {', '.join(excerpt.coverage.available_fields) or 'not recorded'} · "
                    f"Lot applicability: {excerpt.requirement_lot_applicability.status.value if excerpt.requirement_lot_applicability else 'unknown'}"
                )
                if flags:
                    st.error("Screening flags: " + ", ".join(flags) + ". Operator confirmation cannot override blocking flags.")
        coverage = notice["source_coverage"]
        st.markdown("**Source coverage**")
        st.caption(
            f"Available: {', '.join(coverage.get('available_fields', [])) or 'not recorded'} · "
            f"Missing: {', '.join(coverage.get('missing_fields', [])) or 'none recorded'} · "
            f"Unreviewed: {', '.join(coverage.get('not_reviewed_sections', [])) or 'none recorded'}"
        )
        lot = notice["lot_applicability"]
        st.caption(f"Lot applicability: {lot.get('status', 'unknown')} · {lot.get('lot_id') or 'not confirmed'}")
        deadline = notice["deadline"]
        if deadline.get("precision") == "date_only" and deadline.get("date_value"):
            deadline_text = deadline["date_value"] + " (date only)"
        elif deadline.get("precision") == "date_time" and deadline.get("datetime_value"):
            deadline_text = deadline["datetime_value"]
        else:
            deadline_text = "No usable deadline was retained"
        st.caption("Deadline observed in source: " + deadline_text + ". Applicability to the selected lot is not confirmed unless the source record establishes it.")
        st.warning("Linked procurement documents and attachments are not included. The retained excerpts may not contain every tender obligation.")
        with st.expander("Source fields, deadline observations and technical diagnostics"):
            st.json({
                "deadline": notice["deadline"],
                "deadline_observations": notice["deadline_observations"],
                "unassociated_deadline_times": notice["unassociated_deadline_times"],
                "source_warnings": notice["source_warnings"],
            })
            st.json(packet["proposed_model_bound_payload"])
            st.caption("Fingerprint values identify this exact local record; they are not approval tokens.")
            st.json(packet["fingerprints"])

        nonce = int(st.session_state.get("_source_review_nonce", 0))
        rights_choice = st.selectbox(
            "Notice-specific processing review",
            [
                "Not reviewed",
                "Reviewed for limited processing; no restriction identified",
                "Restriction or uncertainty remains",
            ],
            key=f"source_rights_review_{nonce}",
        )
        content_reviewed = st.checkbox(
            "I reviewed every displayed excerpt, source field, screening result, coverage limit, and deadline/lot uncertainty for this notice.",
            key=f"source_content_reviewed_{nonce}",
        )
        st.caption("If you confirm, processing is limited to these exact excerpts for this local workflow. It does not authorize publication, linked documents, other notices, or future retrievals.")
        screening_blocked = any(
            item.screening_flags or item.transmission_status == "blocked"
            for item in candidate.tender.source_excerpts
        ) or packet["screening_summary"]["excerpts_with_flags"] > 0
        if not source_workspace_matches:
            st.warning("The selected source record differs from the loaded assessment workspace. Reviewing it will replace the stale workspace and any prior assessment.")
        if screening_blocked:
            st.error("Blocking screening results remain. Operator confirmation cannot override them.")
        review_ready = (
            not screening_blocked
            and rights_choice == "Reviewed for limited processing; no restriction identified"
            and content_reviewed
        )
        if st.button(
            "Confirm review and authorize this notice for qualification",
            key="confirm_live_source_review",
            disabled=not review_ready,
            type="primary",
        ):
            try:
                authorization = create_live_source_authorization(
                    candidate,
                    content_reviewed=content_reviewed,
                    rights_reviewed=rights_choice == "Reviewed for limited processing; no restriction identified",
                    output_dir=services.review_output_dir,
                )
                authorized_workspace = _load_ted_workspace(services, authorization.approved_record)
                _set_workspace(authorized_workspace, source_record=candidate)
                st.session_state["source_authorization_ref"] = {
                    "notice_id": candidate.tender.notice_id,
                    "packet_path": str(authorization.packet_path),
                    "authorization_path": str(authorization.authorization_path),
                    "source_fingerprint_sha256": authorization.source_fingerprint_sha256,
                }
                st.session_state.pop("source_authorization_error", None)
                st.rerun()
            except Exception as exc:
                st.session_state["source_authorization_error"] = _safe_error_message(exc)

        with st.expander("Optional technical export for review diagnostics"):
            st.caption("This writes the pending-review packet outside the repository. It does not authorize processing.")
            if st.button("Prepare source review packet", key="prepare_source_review"):
                current_record = st.session_state.get("source_record")
                if (
                    not isinstance(current_record, TEDSourceRecord)
                    or current_record.source_mode != "live"
                    or current_record.tender.notice_id != candidate.tender.notice_id
                    or not source_workspace_matches
                    or current_record.tender.model_dump(mode="json") != candidate.tender.model_dump(mode="json")
                ):
                    st.session_state["source_review_export"] = {
                        "error": "The selected live source record is unavailable or differs from the loaded workspace. Retrieve the notice again before exporting."
                    }
                else:
                    try:
                        exporter = services.review_exporter or export_live_source_review_packet
                        path = exporter(candidate)
                        st.session_state["source_review_export"] = {
                            "notice_id": candidate.tender.notice_id,
                            "path": str(path),
                        }
                    except Exception as exc:
                        st.session_state["source_review_export"] = {"error": _safe_error_message(exc)}
            export_state = st.session_state.get("source_review_export")
            if export_state:
                if export_state.get("notice_id") == candidate.tender.notice_id and export_state.get("path"):
                    st.success(f"Private pending-review packet: {export_state['path']}")
                elif export_state.get("error"):
                    st.error(export_state["error"])


def _render_source_coverage(
    workspace: MVPWorkspace,
    record: TEDSourceRecord | None,
    source_mode_label: str | None = None,
) -> None:
    st.markdown("**Data source**")
    st.text(_source_label(workspace, record, source_mode_label))
    identity = workspace.company_knowledge_identity
    if identity is not None:
        with st.expander("Company knowledge provenance"):
            st.text(f"Version: {identity.version.upper()}")
            st.text(f"Source file: {identity.source_filename}")
            st.text(f"SHA-256: {identity.fingerprint_sha256}")
    st.text(f"Notice {workspace.tender.notice_id} · {workspace.tender.title}")
    if record is not None:
        st.link_button("Open official TED notice", record.source_url)
        if record.source_mode == "live" and workspace.tender.retrieval and workspace.tender.retrieval.retrieved_at:
            st.caption(f"Retrieved: {workspace.tender.retrieval.retrieved_at.isoformat()}")
            st.text(f"CPV codes: {', '.join(record.cpv_codes) or 'not retained'}")
    elif workspace.tender.source_identity is not None:
        identity = workspace.tender.source_identity
        st.link_button("Open official TED notice", identity.source_url)
        st.caption(
            f"Selected lot: {identity.selected_lot_id} · source retrieved "
            f"{identity.retrieved_at.isoformat() if identity.retrieved_at else 'time unavailable'}"
        )
    if record is not None and record.source_mode == "snapshot":
        retrieved = workspace.tender.retrieval
        snapshot_date = retrieved.snapshot_date.isoformat() if retrieved and retrieved.snapshot_date else "unknown"
        st.warning(
            f"Snapshot date: {snapshot_date}. This is historical data; deadline and procedure availability have not been rechecked. "
            f"Fallback reason: {retrieved.fallback_reason if retrieved else 'not recorded'}."
        )
    deadline_view = deadline_presentation(workspace, record)
    st.markdown(f"**{deadline_view['label']}**: {deadline_view['value']}")
    st.caption(
        f"Precision: {deadline_view['normalized_precision']}. "
        + ("Source mapping confirms applicability." if deadline_view["confirmed_applicable"]
           else "Observed information; selected-lot applicability is not confirmed.")
    )
    if deadline_view["observations"] or deadline_view["unassociated_times"]:
        with st.expander("Deadline observations and source locations"):
            for observation_index, observation in enumerate(deadline_view["observations"], start=1):
                st.write(
                    f"{observation_index}. {observation['display']} · precision: {observation['precision']} · "
                    f"lot applicability: {observation['applicability']}"
                )
                source_fields = ", ".join(dict.fromkeys(
                    str(source.get("field") or "source field unavailable")
                    for source in observation["sources"]
                ))
                st.caption(
                    f"Source field(s): {source_fields}; {len(observation['sources'])} retained provenance location(s). "
                    "These dates are observations; lot applicability is not confirmed unless source structure establishes it."
                )
                for source in observation["sources"]:
                    if source.get("locator"):
                        st.caption(f"Source locator: {source['locator']}")
            if deadline_view["unassociated_times"]:
                st.markdown("**Unassociated time values**")
                for value_index, value in enumerate(deadline_view["unassociated_times"], start=1):
                    st.write(f"{value_index}. {value}")
                st.caption("These values are not paired with dates or lots by position.")
    coverage = workspace.tender.source_coverage
    left, right = st.columns(2)
    with left:
        st.write("**Source coverage**")
        st.write(f"Status: {coverage.status.value.replace('_', ' ').title()}")
        st.write(f"Available fields: {', '.join(coverage.available_fields) or 'Not recorded'}")
        st.write(f"Missing fields: {', '.join(coverage.missing_fields) or 'None listed'}")
    with right:
        st.write("**Review scope**")
        not_reviewed = sorted({
            item for excerpt in workspace.tender.source_excerpts
            for item in excerpt.coverage.not_reviewed_sections
        })
        st.write(", ".join(not_reviewed) or "No additional sections listed")
        st.write(f"Retained source excerpts: {len(workspace.tender.source_excerpts)}")
        st.write(f"Lot applicability: {workspace.tender.lot_applicability.status.value.replace('_', ' ')}")
    if record is not None and record.warnings:
        with st.expander("Source limitations and reuse notes"):
            for warning in record.warnings:
                st.write(f"- {warning}")
    if record is not None:
        statuses = sorted({item.transmission_status for item in workspace.tender.source_excerpts})
        st.text(f"Model transmission status: {', '.join(statuses)}")


def _company_overview() -> MVPWorkspace:
    """Load the public-facing synthetic profile and derive its overview metrics."""
    return load_synthetic_knowledge(version="v2")


def _content_card(card_key: str):
    """Return a uniquely keyed, themeable white content-card container."""
    return st.container(border=True, key=f"teuto-card-{card_key}")


def _load_ted_workspace(services: AppServices, record: TEDSourceRecord) -> MVPWorkspace:
    """Load a TED source with the active V2 profile, allowing older test adapters."""
    loader = services.discovery.load_workspace
    try:
        return loader(record, company_version="v2")
    except TypeError as exc:
        if "company_version" not in str(exc):
            raise
        return loader(record)


def _render_discovery(services: AppServices) -> None:
    st.caption("Search TED first. Retrieval, source review and model assessment are separate explicit actions.")

    profile = _company_overview()
    headcount = next((
        assertion.fact.value for assertion in profile.assertions
        if assertion.subject_key == "company.employee_count"
        and assertion.fact.state.value == "present"
        and isinstance(assertion.fact.value, (int, float))
    ), None)
    with _content_card("company-profile"):
        st.subheader(profile.company.name)
        overview_cols = st.columns(3)
        overview_cols[0].metric("Employees", f"{headcount:g}" if headcount is not None else "Not recorded")
        overview_cols[1].metric("Service areas", len(profile.company.services))
        overview_cols[2].metric("Reference inventory", len(profile.reference_inventory.projects))

    # The normal employee workflow starts with live TED. Snapshot and local XML
    # regression controls are exposed only to explicitly injected test services.
    mode = st.session_state.get("source_mode", "Live TED search")
    if services.development_source_controls:
        mode = st.radio(
            "Technical source for injected-provider testing",
            ["Live TED search", "Reviewed snapshot", "Reviewed XML (local reprocessing)"],
            key="source_mode",
            on_change=_on_source_mode_change,
        )
    elif mode == "Reviewed snapshot" and not st.session_state.get("_live_search_unavailable"):
        st.session_state["source_mode"] = "Live TED search"
        mode = "Live TED search"
        st.info("The reviewed snapshot is offered only after live retrieval is unavailable.")
    elif mode == "Reviewed XML (local reprocessing)":
        st.session_state["source_mode"] = "Live TED search"
        mode = "Live TED search"

    if mode == "Live TED search":
        with _content_card("search-scope"):
            st.markdown("### Search public opportunities")
            st.caption("Search scope is fixed; these descriptions are not editable filters.")
            scope_cols = st.columns(3)
            scope_cols[0].markdown("**Market**  \nGermany")
            scope_cols[1].markdown("**Service category**  \nSoftware and IT services")
            scope_cols[2].markdown("**Opportunity status**  \nActive public procurement opportunities")
            service_area = st.selectbox(
                "Service area",
                options=list(SERVICE_AREA_CPVS),
                key="ted_service_area",
                help="CPV-based search filter. The mobile-app option uses the broader application-software category.",
            )
            publication_period = st.selectbox(
                "Publication period",
                ["Any publication date", "Past 30 days", "Past 90 days", "Custom range"],
                key="ted_publication_period",
            )
            today = date.today()
            publication_start: date | None = None
            publication_end: date | None = None
            if publication_period == "Past 30 days":
                publication_start, publication_end = today - timedelta(days=29), today
            elif publication_period == "Past 90 days":
                publication_start, publication_end = today - timedelta(days=89), today
            elif publication_period == "Custom range":
                range_cols = st.columns(2)
                publication_start = range_cols[0].date_input(
                    "Published on or after", value=today - timedelta(days=29), max_value=today,
                    key="ted_publication_start",
                )
                publication_end = range_cols[1].date_input(
                    "Published on or before", value=today, max_value=today,
                    key="ted_publication_end",
                )
            query_error = None
            try:
                query = build_ted_query(
                    service_area,
                    publication_start=publication_start,
                    publication_end=publication_end,
                )
            except (TypeError, ValueError):
                query = ""
                query_error = "The publication date range is invalid. Choose an end date on or after the start date."
            filter_signature = (
                service_area,
                publication_period,
                publication_start.isoformat() if publication_start else None,
                publication_end.isoformat() if publication_end else None,
            )
            prior_signature = st.session_state.get("_ted_filter_signature")
            searched_signature = st.session_state.get("_ted_search_signature")
            filters_changed = searched_signature is not None and searched_signature != filter_signature
            st.session_state["_ted_filter_signature"] = filter_signature
            with st.expander("Search and technical details"):
                st.caption("TED filters are applied at search time before the result limit. Results are ordered by publication date, not AI relevance.")
                if service_area == "Mobile applications":
                    st.caption("CPV 72212000 covers application software broadly; TED has no dedicated mobile-app CPV code.")
                st.caption("CPV mapping: " + ", ".join(SERVICE_AREA_CPVS[service_area]))
                if query:
                    st.code(query, language=None)
            limit = st.slider("Maximum notices to retrieve", min_value=1, max_value=20, value=10, key="ted_limit")
            replacing_current = st.session_state.get("qualification_result") is not None or st.session_state.get("source_record") is not None
            search_label = "Search TED and replace current selection" if replacing_current else "Search TED"
            if replacing_current:
                st.warning("Running a new search will clear the selected notice, assessment, responses, and source authorization reference.")
            search_requested = st.button(
                search_label, key="search_ted", type="primary", disabled=bool(query_error)
            )
            if query_error:
                st.error(query_error)
        if filters_changed and not search_requested:
            st.warning("Search filters changed. Previous results remain visible until you run the new search. Doing so will replace the current selected notice and assessment.")
        if search_requested:
            st.session_state.pop("ted_search_result", None)
            _reset_selection()
            try:
                with st.spinner("Searching TED…"):
                    st.session_state["ted_search_result"] = services.discovery.discover(limit=limit, query=query)
                st.session_state["_ted_search_signature"] = filter_signature
                st.session_state.pop("search_error", None)
                st.session_state["_live_search_unavailable"] = False
            except Exception as exc:
                st.session_state.pop("ted_search_result", None)
                st.session_state["search_error"] = _safe_error_message(exc)
                st.session_state["_live_search_unavailable"] = True
        if st.session_state.get("search_error"):
            st.error(st.session_state["search_error"])
            if not services.development_source_controls and mode == "Live TED search":
                st.info("Live TED retrieval is unavailable. You may explicitly use the reviewed historical snapshot as a recovery option.")
                fallback_reason = st.text_input("Reason for using the reviewed snapshot", key="snapshot_reason")
                if st.button("Use reviewed snapshot recovery", key="load_snapshot_recovery", disabled=not fallback_reason.strip(), type="secondary"):
                    st.session_state["source_mode"] = "Reviewed snapshot"
                    st.session_state.pop("search_error", None)
                    st.rerun()
        search = st.session_state.get("ted_search_result")
        if search is not None:
            with _content_card("search-results"):
                st.markdown("### Search results")
                st.caption(
                    f"{search.total_count} notices reported in scope · {len(search.notices)} shown · "
                    f"retrieved {search.retrieved_at.isoformat()} · sorted by publication date, not AI relevance"
                )
                if not search.notices:
                    st.info("TED returned a valid empty result. No fallback source was substituted; review the search scope or retry when appropriate.")
                else:
                    by_id = {item.publication_number: item for item in search.notices}
                    for index, item in enumerate(search.notices, start=1):
                        with st.container(border=True, key=f"ted-search-result-{item.publication_number}"):
                            st.markdown(f"#### {index}. {item.title}")
                            row_cols = st.columns([1, 1, 2])
                            row_cols[0].write(f"**Notice**\n\n{item.publication_number}")
                            row_cols[1].write(f"**Publication date**\n\n{item.publication_date.isoformat() if item.publication_date else 'Not available'}")
                            row_cols[2].write(f"**CPV codes**\n\n{', '.join(item.cpv_codes) or 'Not available in search fields'}")
                            st.caption(
                                "Observed deadline values: "
                                + (", ".join(item.deadline_values) if item.deadline_values else "not returned in search fields")
                                + ". Applicability to a selected lot is not confirmed by this overview."
                            )
                            st.caption("TED's active notice status does not confirm that the submission period is still open.")
                            st.link_button("Open notice on TED", item.source_url, key=f"open_notice_{item.publication_number}")
                    chosen_id = st.selectbox(
                        "Select a notice to retrieve",
                        list(by_id),
                        format_func=lambda notice_id: f"{notice_id} — {by_id[notice_id].title}",
                        key="notice_select",
                    )
                    summary = by_id[chosen_id]
                    st.caption("Select and retrieve one notice at a time. Detail retrieval is a separate action.")
                    loaded = st.session_state.get("source_record")
                    replacing_selection = bool(
                        loaded is not None
                        and loaded.source_mode == "live"
                        and loaded.tender.notice_id != chosen_id
                    )
                    replacing_assessment = replacing_selection and (
                        st.session_state.get("qualification_result") is not None
                        or st.session_state.get("session_workspace") is not None
                    )
                    if replacing_selection:
                        st.warning(
                            "Retrieving this notice will replace the selected source and its review state."
                            + (" The current assessment and session responses will also be cleared." if replacing_assessment else "")
                        )
                    retrieve_label = "Replace current assessment with this notice" if replacing_assessment else "Replace selected notice" if replacing_selection else "Retrieve selected notice"
                    if st.button(retrieve_label, key="retrieve_notice"):
                        try:
                            with st.spinner("Retrieving selected notice fields…"):
                                record = services.discovery.select_live_notice(chosen_id)
                                if record is None:
                                    raise ValueError("TED returned no detail record for the selected publication number")
                                workspace = _load_ted_workspace(services, record)
                            _set_workspace(workspace, source_record=record)
                            st.rerun()
                        except Exception as exc:
                            st.session_state["search_error"] = _safe_error_message(exc)
                            st.session_state["_live_search_unavailable"] = True
                            st.rerun()
    elif mode == "Reviewed snapshot":
        if not services.development_source_controls and not st.session_state.get("_live_search_unavailable"):
            st.error("Snapshot recovery is available only after live TED retrieval fails.")
            return
        st.info("This is an explicitly selected historical fallback. Its deadline and current procedure availability are not reverified.")
        fallback_reason = st.text_input("Reason for using the reviewed snapshot", key="snapshot_reason")
        if st.button("Load reviewed opportunity", key="load_snapshot", disabled=not fallback_reason.strip(), type="primary"):
            try:
                with st.spinner("Loading the reviewed snapshot…"):
                    record = services.discovery.select_snapshot(fallback_reason=fallback_reason)
                    workspace = _load_ted_workspace(services, record)
                _set_workspace(workspace, source_record=record)
                st.rerun()
            except Exception as exc:
                st.error(_safe_error_message(exc))
        if not services.development_source_controls and st.button("Return to live TED search", key="return_to_live_search"):
            st.session_state["source_mode"] = "Live TED search"
            st.rerun()
    else:
        settings = services.reviewed_xml or ReviewedXMLSettings.from_environment()
        if settings.missing_settings:
            st.info("Reviewed XML is optional and uses local files only. Selecting this source does not retrieve data or call a provider.")
            st.text("Missing settings: " + ", ".join(settings.missing_settings))
        elif settings.invalid_timestamp:
            st.error("TEUTO_REVIEWED_XML_RETRIEVED_AT must be a timezone-aware ISO-8601 timestamp.")
        elif not settings.ready:
            st.error("One or more configured reviewed XML files are unavailable. Model transmission is blocked.")
        else:
            st.info("This is local reprocessing of an earlier, reviewed XML source, not a fresh TED retrieval. The content-bound authorization is checked before any model transmission.")
            if st.button("Load reviewed local tender", key="load_reviewed_xml", type="primary"):
                try:
                    company = load_synthetic_knowledge(version="v2")
                    workspace = prepare_reviewed_xml_workspace(
                        settings.xml_path.read_bytes(), company,
                        selected_lot_id=settings.selected_lot_id,
                        retrieved_at=settings.retrieved_at,
                        assessment_reference_date=date.today(),
                        reviewed_projection_path=settings.projection_path,
                        authorization_path=settings.authorization_path,
                    )
                    _set_workspace(workspace)
                    st.session_state["source_mode_label"] = "Reviewed TED XML · local reprocessing"
                    st.rerun()
                except Exception as exc:
                    st.session_state["source_authorization_error"] = _safe_error_message(exc)
                    st.error(st.session_state["source_authorization_error"])

    if services.development_source_controls:
        with st.expander("Synthetic development demonstration (test-only)"):
            st.caption("Fictional tender and company data for injected-provider regression tests. This is not part of the employee workflow.")
            if st.button("Load synthetic scenario", key="load_synthetic"):
                try:
                    _set_workspace(load_development_workspace(company_version="v2"))
                    st.rerun()
                except Exception as exc:
                    st.error(_safe_error_message(exc))

    workspace = st.session_state.get("workspace")
    if workspace is not None:
        st.divider()
        st.subheader("Selected opportunity")
        with _content_card("selected-opportunity"):
            _render_source_coverage(workspace, st.session_state.get("source_record"), st.session_state.get("source_mode_label"))
def _status_counts(result: Any, *, include_service_scope: bool = False) -> None:
    from mvp.models.base import AssessmentStatus
    from mvp.models.base import RequirementKind

    kinds = {item.requirement_id: item.kind for item in result.extracted_requirements}
    counts = {status: 0 for status in AssessmentStatus}
    for finding in result.findings:
        is_scope = kinds.get(finding.requirement_id) == RequirementKind.SERVICE_SCOPE
        if is_scope != include_service_scope:
            continue
        counts[finding.status] += 1
    cols = st.columns(4)
    for column, status in zip(cols, AssessmentStatus):
        column.metric(status.value.replace("_", " ").title(), counts[status])


def _status_label(value: Any) -> str:
    raw = getattr(value, "value", value)
    return str(raw).replace("_", " ").title()


def _e_decision(value: str) -> str:
    return {
        "proceed_with_tender_preparation": "Proceed with further tender preparation",
        "defer_pending_clarification": "Defer pending clarification",
        "do_not_pursue_opportunity": "Do not pursue this opportunity",
    }.get(value, "Human decision recorded")


def _render_finding(
    finding: Any,
    workspace: MVPWorkspace,
    mandatory: bool | None = None,
    *,
    index: int = 1,
    is_service_scope: bool = False,
    session: Any | None = None,
) -> None:
    excerpts = {item.excerpt_id: item for item in workspace.tender.source_excerpts}
    assertions = {item.assertion_id: item for item in workspace.assertions}
    evidence = {item.evidence_id: item for item in workspace.evidence_records}
    references = {item.project_id: item for item in workspace.reference_inventory.projects}
    card_key = f"qualification-service-scope-{index}" if is_service_scope else f"qualification-finding-{index}"
    with _content_card(card_key):
        heading = "Service description" if is_service_scope else "Tender requirement"
        st.markdown(f"#### {heading} {index}")
        status_text = (
            f"Service-scope assessment: {_status_label(finding.status)}"
            if is_service_scope else f"Assessment status: {_status_label(finding.status)}"
        )
        if finding.status.value == "supported_match":
            st.success(status_text)
        elif finding.status.value == "confirmed_gap":
            st.error(status_text)
        elif finding.status.value == "insufficient_evidence":
            st.warning(status_text)
        else:
            st.info(status_text)
        st.markdown("**Service description**" if is_service_scope else "**What the tender asks**")
        st.write(finding.requirement)
        if not is_service_scope:
            source_status = "Not established" if mandatory is None else "Mandatory" if mandatory else "Optional"
            st.caption(f"Source obligation status: {source_status}")
        else:
            st.caption("Service scope is shown separately from formal eligibility criteria.")
        if finding.lot_applicability is not None:
            scope = finding.lot_applicability
            st.caption(
                f"Requirement scope: {scope.status.value.replace('_', ' ')}"
                + (f" · {scope.note}" if scope.note else "")
            )
        signal_cols = st.columns(2)
        signal_cols[0].markdown("**Service relevance**")
        signal_cols[0].write(_status_label(finding.service_relevance))
        signal_cols[1].markdown("**Tender-specific delivery readiness**")
        signal_cols[1].write(_status_label(finding.delivery_capability))
        if finding.conditional_company_status is not None:
            st.caption(
                "Company-side position if this requirement applies: "
                f"{_status_label(finding.conditional_company_status)}. This does not resolve tender or lot applicability."
            )

        present_assertions = []
        unconfirmed = list(finding.unresolved_items)
        for assertion_id in finding.company_assertion_ids:
            assertion = assertions.get(assertion_id)
            if assertion is None:
                continue
            if assertion.fact.state.value in {"missing", "unknown"} or assertion.evidence_level.value == "not_provided":
                unconfirmed.append(assertion.statement)
            else:
                present_assertions.append(
                    f"{assertion.statement} ({assertion.evidence_level.value.replace('_', ' ')}; "
                    f"{assertion.fact.state.value.replace('_', ' ')})"
                )
        if present_assertions:
            st.markdown("**Relevant company information**")
            for item in dict.fromkeys(present_assertions):
                st.write(f"- {item}")

        supporting_records = []
        linked_records = []
        for evidence_id in finding.linked_evidence_ids:
            record = evidence.get(evidence_id)
            if record is None:
                continue
            rendered = f"{record.label} · {record.summary} · {record.evidence_level.value.replace('_', ' ')}"
            (supporting_records if evidence_id in finding.supporting_evidence_ids else linked_records).append(rendered)
        st.markdown("**What the available evidence establishes**")
        if supporting_records:
            for item in dict.fromkeys(supporting_records):
                st.write(f"- {item}")
        else:
            st.write("No evidence is marked as supporting this finding.")
        if linked_records:
            st.caption("Other linked records whose support is not established: " + "; ".join(dict.fromkeys(linked_records)))

        if session is not None:
            linked_responses = []
            question_map = {item.question_id: item for item in session.questions}
            for response in session.responses:
                question = question_map.get(response.question_id)
                if question is not None and finding.requirement_id in question.requirement_ids:
                    linked_responses.append(response)
            if linked_responses:
                st.markdown("**Recorded response(s) relevant to this finding**")
                for response in linked_responses:
                    st.info(
                        f"{response.response_text}\n\nEvidence level: self-reported; not independently verified. "
                        f"Recorded {response.recorded_at.strftime('%d %B %Y %H:%M UTC')}"
                    )

        st.markdown("**Still unconfirmed**")
        if unconfirmed:
            for item_index, item in enumerate(dict.fromkeys(unconfirmed), start=1):
                st.write(f"{item_index}. {item}")
        else:
            st.write("No specific information gap was recorded; human review is still required.")
        if not unconfirmed:
            st.caption("Assessment summary: " + finding.rationale[:360])

        roles: dict[str, set[str]] = {}
        for project_id in finding.reference_project_ids:
            roles.setdefault(project_id, set()).add("Potential formal reference candidate")
        for project_id in finding.service_reference_candidate_ids:
            roles.setdefault(project_id, set()).add("Related portfolio example")
        if roles:
            st.markdown("**Relevant project experience**")
            for project_id, project_roles in roles.items():
                project = references.get(project_id)
                if project is None:
                    continue
                st.write(f"- **{project.label}** · {project.description}")
                st.caption(
                    "Role: " + "; ".join(sorted(project_roles)) + ". "
                    "Inventory evidence does not establish tender comparability, submission intent, or acceptance."
                )

        with st.expander("Source & technical details"):
            st.markdown("**Assessment rationale**")
            st.text(finding.rationale)
            if finding.source_quotes:
                st.markdown("**Original source excerpts and provenance**")
                for quote in finding.source_quotes:
                    source = excerpts.get(quote.source_excerpt_id)
                    st.text(quote.quote)
                    st.caption(
                        f"Excerpt ID: {quote.source_excerpt_id} · "
                        f"Locator: {source.provenance.locator if source else 'unavailable'}"
                    )
            st.markdown(
                f"Evidence records: {len(finding.linked_evidence_ids)} linked; "
                f"{len(finding.supporting_evidence_ids)} marked as supporting."
            )
            if finding.deterministic_checks:
                st.markdown("**Deterministic checks**")
                for check in finding.deterministic_checks:
                    st.text(f"{_status_label(check.outcome)} · {check.rationale}")
            st.text(
                "Technical IDs · finding " + finding.finding_id + " · requirement " + finding.requirement_id
                + " · sources " + ", ".join(finding.source_excerpt_ids)
                + " · assertions " + ", ".join(finding.company_assertion_ids)
                + " · evidence " + ", ".join(finding.linked_evidence_ids)
            )

def _render_assessment(workspace: MVPWorkspace, services: AppServices) -> None:
    st.caption("Evidence-based working assessment · not a bid recommendation, eligibility certificate, or compliance decision.")
    result = st.session_state.get("qualification_result")
    assessment_key = f"{workspace.assessment_identity or 'legacy'}:{workspace.tender.tender_id}:{workspace.tender.notice_id}"
    blockers = _source_review_blockers(workspace)
    source_mode_label = st.session_state.get("source_mode_label")
    is_xml_reprocessing = source_mode_label == "Reviewed TED XML · local reprocessing"
    if not blockers and _has_public_tender_text(workspace) and not is_xml_reprocessing:
        try:
            _revalidate_source_authorization(workspace, services)
            st.session_state.pop("source_authorization_error", None)
        except Exception as exc:
            blockers.append("notice-specific source authorization could not be revalidated")
            st.session_state["source_authorization_error"] = _safe_error_message(exc)
    lot = workspace.tender.lot_applicability
    identity = workspace.company_knowledge_identity
    st.text(f"Opportunity: {workspace.tender.title}")
    st.caption(
        f"Notice {workspace.tender.notice_id} · lot {lot.lot_id or 'not selected'} "
        f"({lot.status.value.replace('_', ' ')}) · company knowledge {identity.version.upper() if identity else 'unspecified'} · "
        f"source {_source_label(workspace, st.session_state.get('source_record'), st.session_state.get('source_mode_label'))}"
    )
    if is_xml_reprocessing:
        st.info("This is local reprocessing of a previously retrieved, reviewed TED XML notice; it is not a fresh retrieval.")
    source_record = st.session_state.get("source_record")
    deadline_view = deadline_presentation(workspace, source_record)
    st.markdown(f"**{deadline_view['label']}**: {deadline_view['value']}")
    st.caption(
        f"Precision: {deadline_view['normalized_precision']}. "
        + ("Source mapping confirms applicability." if deadline_view["confirmed_applicable"]
           else "Observed information; selected-lot applicability is not confirmed.")
    )
    if deadline_view["observations"]:
        with st.expander("Deadline observations and source locations"):
            for observation_index, observation in enumerate(deadline_view["observations"], start=1):
                source_fields = ", ".join(dict.fromkeys(
                    str(source.get("field") or "source field unavailable")
                    for source in observation["sources"]
                ))
                st.write(
                    f"{observation_index}. {observation['display']} · precision: {observation['precision']} · "
                    f"lot applicability: {observation['applicability']}"
                )
                st.caption(f"Source field(s): {source_fields}; {len(observation['sources'])} retained provenance location(s).")
                for source in observation["sources"]:
                    if source.get("locator"):
                        st.caption(f"Source locator: {source['locator']}")
    if lot.status.value in {"unknown", "unmapped"}:
        st.warning("Lot applicability is unresolved. Findings remain conditional where the source does not confirm the selected lot.")

    if blockers:
        st.info("Review this notice before processing. Qualification remains blocked until the exact retained content is authorized.")
        with st.expander("Why processing is blocked"):
            st.caption("The following source sections are not approved for external model transmission: " + ", ".join(blockers))
        record = st.session_state.get("source_record")
        retrieval = workspace.tender.retrieval
        is_live_source = retrieval is not None and retrieval.source_mode == "live"
        if is_live_source:
            if isinstance(record, TEDSourceRecord) and record.source_mode == "live":
                _render_live_source_review(
                    record, services, source_workspace_matches=(
                        record.tender.notice_id == workspace.tender.notice_id
                        and _same_tender_content(workspace.tender, _pending_live_record(record).tender)
                    ),
                )
            else:
                st.error("The live source record is unavailable in this session. Return to discovery and retrieve the notice again before reviewing it.")
        if record is not None and services.authorize_source is not None:
            with st.expander("Verify an existing notice-specific review record"):
                st.caption("This checks an already-created local authorization. It does not approve changed content or create a new review record.")
                if st.button("Verify reviewed content for this notice", key="verify_source_authorization"):
                    try:
                        approved_record = services.authorize_source(record)
                        workspace = _load_ted_workspace(services, approved_record)
                        _set_workspace(workspace, source_record=record)
                        st.session_state.pop("source_authorization_error", None)
                        st.rerun()
                    except Exception as exc:
                        st.session_state["source_authorization_error"] = _safe_error_message(exc)
        if st.session_state.get("source_authorization_error"):
            st.error(st.session_state["source_authorization_error"])
    elif result is None:
        st.info("The configured provider is GPT-6 Luna with medium reasoning. Select the action below to start qualification; provider calls are not made during navigation.")

    if st.button(
        "Start qualification assessment",
        key="run_qualification",
        type="primary",
        disabled=bool(blockers) or result is not None,
    ):
        try:
            with st.spinner("Extracting source requirements and assessing company evidence…"):
                if _has_public_tender_text(workspace) and not is_xml_reprocessing:
                    _revalidate_source_authorization(workspace, services)
                _ensure_provider_configured(services)
                if is_xml_reprocessing:
                    settings = services.reviewed_xml or ReviewedXMLSettings.from_environment()
                    if not settings.ready:
                        raise TEDXMLAuthorizationError("reviewed_xml_configuration_unavailable")
                    run = run_reviewed_xml_qualification(
                        settings.xml_path.read_bytes(), load_synthetic_knowledge(version="v2"), services.provider,
                        selected_lot_id=settings.selected_lot_id,
                        retrieved_at=settings.retrieved_at,
                        assessment_reference_date=workspace.assessment_reference_date or date.today(),
                        reviewed_projection_path=settings.projection_path,
                        authorization_path=settings.authorization_path,
                    )
                    result, workspace = run.result, run.workspace
                    st.session_state["workspace"] = workspace
                    st.session_state["session_workspace"] = workspace if result.execution_status == "completed" else None
                else:
                    result = run_qualification(workspace, services.provider)
                    if result.execution_status == "completed":
                        st.session_state["session_workspace"] = start_assessment_session(workspace, result)
                st.session_state["qualification_result"] = result
                st.session_state["assessment_key"] = (
                    f"{workspace.assessment_identity or 'legacy'}:{workspace.tender.tender_id}:{workspace.tender.notice_id}"
                )
        except Exception as exc:
            st.session_state["app_failure"] = _safe_error_message(exc)
        result = st.session_state.get("qualification_result")

    if st.session_state.get("app_failure"):
        st.error(st.session_state["app_failure"])
    if result is None:
        return
    if st.session_state.get("assessment_key") != assessment_key:
        st.warning("This assessment belongs to a previous tender selection. Select the current opportunity and run a new assessment.")
        return
    if result.execution_status != "completed":
        error = result.error
        st.error("Qualification failed. No findings were accepted.")
        if error is not None:
            st.caption(f"{error.code} · stage {error.stage} · {error.error_type}")
            st.text(error.detail)
            for issue in error.validation_issues:
                st.text(f"{issue.invariant_id} · {issue.field_path} · {issue.error_type}: {issue.detail}")
        return

    st.success("Assessment run completed. Human review is required; this does not indicate eligibility or a decision to bid.")
    if not result.findings:
        st.warning("No assessable requirements were identified in the supplied source material. This is not evidence of tender eligibility; review source coverage and the original notice.")
    session_workspace = st.session_state.get("session_workspace")
    result_snapshot_matches = bool(
        session_workspace is not None
        and session_workspace.assessment_identity == result.assessment_identity
        and session_workspace.sessions
        and session_workspace.sessions[0].current_revision.result_snapshot == result.model_dump(mode="json")
    )
    assessment_workspace = session_workspace if result_snapshot_matches else workspace
    if session_workspace is not None and not result_snapshot_matches:
        st.warning("The current session evidence does not match this assessment snapshot; linked company records are not displayed as current evidence.")
    requirement_kinds = {item.requirement_id: item.kind for item in result.extracted_requirements}
    service_findings = [
        item for item in result.findings
        if requirement_kinds.get(item.requirement_id) == RequirementKind.SERVICE_SCOPE
    ]
    formal_findings = [
        item for item in result.findings
        if requirement_kinds.get(item.requirement_id) != RequirementKind.SERVICE_SCOPE
    ]
    with _content_card("assessment-status-summary"):
        _status_counts(result)
    relevance_labels = ("direct", "partial", "none", "not_applicable", "unclear")
    delivery_labels = ("supported", "insufficient_evidence", "documented_mismatch", "contradictory", "not_applicable", "unclear")
    with st.expander("Service relevance and delivery capability summary"):
        st.write("Portfolio relevance across service descriptions")
        st.text(" · ".join(f"{label.replace('_', ' ')}: {sum(item.service_relevance == label for item in service_findings)}" for label in relevance_labels))
        st.write("Delivery capability against formal tender requirements")
        st.text(" · ".join(f"{label.replace('_', ' ')}: {sum(item.delivery_capability == label for item in formal_findings)}" for label in delivery_labels))
        formal_candidate_ids = {project_id for item in formal_findings for project_id in item.reference_project_ids}
        service_example_ids = {project_id for item in service_findings for project_id in item.service_reference_candidate_ids}
        st.text(f"Formal reference-comparability candidates: {len(formal_candidate_ids)} · related service examples: {len(service_example_ids)}")
        st.caption("Procedure-wide context and service descriptions are separate from formal qualification requirements. Service examples do not establish reference comparability or submission intent.")

    mandatory_by_id = {
        item.requirement_id: item.mandatory for item in assessment_workspace.requirements
    }
    procedure_context = [
        item for item in assessment_workspace.tender.source_excerpts
        if "description-proc" in item.coverage.available_fields
    ]
    if procedure_context:
        with st.expander("Procedure-wide opportunity context"):
            st.caption("This general scope provides opportunity context; it is not counted as a separate formal requirement when more specific service descriptions are available.")
            for context_index, excerpt in enumerate(procedure_context, start=1):
                st.write(f"{context_index}. {excerpt.text}")
                st.caption(excerpt.provenance.locator or excerpt.excerpt_id)
    for index, finding in enumerate(service_findings, start=1):
        _render_finding(
            finding, assessment_workspace, mandatory_by_id.get(finding.requirement_id),
            index=index,
            is_service_scope=True,
            session=assessment_workspace.sessions[0] if assessment_workspace.sessions else None,
        )
    for index, finding in enumerate(formal_findings, start=1):
        _render_finding(
            finding, assessment_workspace, mandatory_by_id.get(finding.requirement_id),
            index=index,
            session=assessment_workspace.sessions[0] if assessment_workspace.sessions else None,
        )
    if result.limitations:
        with st.expander("Overall source and assessment limitations"):
            for limitation in result.limitations:
                st.text(limitation)
def _document_review_items(workspace: MVPWorkspace) -> list[str]:
    coverage = workspace.tender.source_coverage
    values = [*coverage.not_reviewed_sections, *coverage.missing_fields]
    values.extend(
        item
        for excerpt in workspace.tender.source_excerpts
        for item in [*excerpt.coverage.not_reviewed_sections, *excerpt.coverage.missing_fields]
    )
    relevant = []
    for value in dict.fromkeys(values):
        folded = value.casefold()
        if any(term in folded for term in ("document", "dossier", "annex", "attachment", "specification", "procurement_file")):
            relevant.append(value.replace("_", " "))
    return relevant


def _requirement_statement(requirement: Any) -> str:
    return requirement.statement if hasattr(requirement, "statement") else str(requirement)


def _linked_question_requirements(question: Any, requirements_by_id: dict[str, Any]) -> list[Any]:
    return [
        requirements_by_id[requirement_id]
        for requirement_id in question.requirement_ids
        if requirement_id in requirements_by_id
    ]


def _contains_source_wording(value: str, requirements: list[Any]) -> bool:
    normalized = " ".join(value.split()).casefold()
    for requirement in requirements:
        for quote in getattr(requirement, "source_quotes", []):
            source_text = " ".join(quote.quote.split()).casefold()
            if source_text and source_text in normalized:
                return True
    return False


_GERMAN_TEXT_MARKERS = {
    "aber", "angebot", "anhand", "anwendung", "auftrags", "bieter", "bestaetigen", "berufliche",
    "der", "des", "die", "diesem", "eignung", "einreichung", "einzureichen", "erforderlich",
    "erklaerung", "fachkraefte", "fuer", "gefordert", "haftpflicht", "ist", "mindestens", "muss",
    "muessen", "nachweis", "nachweise", "nachzuweisen", "nicht", "personal", "referenz", "referenzen",
    "sind", "unterlagen", "versicherung", "vorgesehen", "welche", "welcher", "welches", "wird",
    "zudem", "zumindest", "aktuell", "falls", "vorhanden",
}

_GERMAN_STRONG_MARKERS = {
    "aktuell", "bestaetigen", "einzureichen", "erforderlich", "falls", "fachkraefte", "fuer",
    "gefordert", "haftpflicht", "mindestens", "muessen", "nachweis", "nachweise", "nachzuweisen",
    "referenz", "referenzen", "versicherung", "vorgesehen", "vorhanden", "wartung", "welche",
    "welcher", "welches", "leistungsumfang", "qualifikation",
}


def _fold_text(value: str) -> str:
    return (
        value.casefold()
        .replace("\u00e4", "ae")
        .replace("\u00f6", "oe")
        .replace("\u00fc", "ue")
        .replace("\u00df", "ss")
    )


def _looks_like_german(value: str) -> bool:
    if any(character in value.casefold() for character in ("ä", "ö", "ü", "ß")):
        return True
    folded = _fold_text(value)
    words = set(re.findall(r"[a-z]+", folded))
    return bool(words.intersection(_GERMAN_STRONG_MARKERS)) or len(words.intersection(_GERMAN_TEXT_MARKERS)) >= 2


def _question_topic(question: Any, requirements_by_id: dict[str, Any]) -> tuple[str, str, str | None, str | None]:
    requirements = _linked_question_requirements(question, requirements_by_id)
    statements = [_requirement_statement(item) for item in requirements]
    context = " ".join([
        *statements,
        question.text,
        getattr(question, "requested_information", ""),
        " ".join(getattr(question, "requested_evidence", [])),
    ])
    folded = _fold_text(context)
    requirement_kinds = {
        str(getattr(getattr(item, "kind", None), "value", getattr(item, "kind", ""))).casefold()
        for item in requirements
    }

    if any(term in folded for term in ("reference", "referenz", "vergleichbar", "comparable project")):
        return "references", "Reference project selection", None, None
    if any(term in folded for term in ("liability insurance", "professional indemnity", "versicherung", "haftpflicht")):
        return "insurance", "Liability insurance declaration", None, None
    if any(term in folded for term in ("personnel qualification", "staff qualification", "fachkraefte", "qualifikation", "personnel declaration")):
        return "personnel", "Personnel qualification declaration", None, None

    service_terms = ("application", "web app", "software", "maintenance", "support", "wartung", "anwendung", "applikation")
    has_service_scope = "service_scope" in requirement_kinds or any(
        term in folded for term in (*service_terms, "service scope", "leistungsumfang")
    )
    if has_service_scope and any(term in folded for term in service_terms):
        excluded = {"API", "CPV", "DIN", "EU", "GMBH", "ISO", "IT", "SLA", "TED"}
        candidates: list[str] = []
        for statement in statements:
            for match in re.finditer(r"\b(?:[A-Z]{2,10}(?:-[A-Za-z0-9]+)*|[A-Z][A-Za-z0-9]+-[A-Za-z0-9]+)\b", statement):
                name = match.group(0)
                parts = name.split("-")
                if len(parts) > 1 and parts[-1].casefold() in {"anwendung", "applikation", "application", "app"}:
                    name = "-".join(parts[:-1])
                if name.upper() in excluded:
                    continue
                left, right = max(0, match.start() - 55), min(len(statement), match.end() + 55)
                nearby = statement[left:right].casefold()
                if any(term in nearby for term in service_terms) and name not in candidates:
                    candidates.append(name)
        if len(candidates) == 1:
            application_name = candidates[0]
            if any(term in folded for term in ("maintenance", "wartung", "instandhaltung")):
                service_action = "maintenance"
            elif any(term in folded for term in ("support", "unterstuetzung", "betreuung")):
                service_action = "support"
            elif any(term in folded for term in ("development", "entwicklung", "develop")):
                service_action = "development"
            else:
                service_action = "services"
            return "application", f"{application_name} application {service_action}", application_name, service_action
    if has_service_scope:
        return "service_scope", "Overall service scope", None, None
    return "general", "Company information", None, None


def _question_public_id(question: Any, number: int) -> str:
    return f"{'T' if isinstance(question, TenderClarificationQuestion) else 'C'}{number:02d}"


def _fallback_question_text(
    question: Any,
    topic_kind: str,
    topic: str,
    application_name: str | None,
    service_action: str | None,
) -> str:
    if isinstance(question, TenderClarificationQuestion):
        return f"Can the contracting authority clarify how {topic.lower()} applies to this tender?"
    if topic_kind == "service_scope":
        return "What information can the company provide about its readiness to deliver the overall service scope?"
    if topic_kind == "application" and application_name:
        verb = {"maintenance": "maintain", "support": "support", "development": "develop"}.get(
            service_action, "provide services for",
        )
        return f"What information is available about the company's readiness to {verb} the {application_name} application?"
    if topic_kind == "personnel":
        return "Is the tender-specific personnel qualification declaration complete and ready for submission?"
    if topic_kind == "insurance":
        return "What information and supporting documents are available for the liability insurance declaration?"
    if topic_kind == "references":
        return "Which reference projects, if any, are intended for consideration, and what supporting records are available?"
    return f"What company information or evidence is available for {topic.lower()}?"


def _fallback_requested_information(
    topic_kind: str,
    topic: str,
    application_name: str | None,
    service_action: str | None,
) -> str:
    if topic_kind == "service_scope":
        return "Describe the company's readiness to deliver the service scope and identify any known constraints."
    if topic_kind == "application" and application_name:
        action = service_action or "services"
        return f"Describe the company's readiness and any known constraints for {application_name} application {action}."
    if topic_kind == "personnel":
        return "Confirm whether the tender-specific personnel qualification declaration is available and ready for submission."
    if topic_kind == "insurance":
        return "Describe the information and supporting documentation available for the liability insurance declaration."
    if topic_kind == "references":
        return "Identify any reference projects intended for consideration and the supporting information available for human review."
    return f"Provide the company information requested for {topic.lower()}. The complete original request is available in the linked details."


def _fallback_requested_evidence(raw_evidence: list[str], topic: str) -> list[str]:
    folded = _fold_text(" ".join(raw_evidence))
    if "aktuell" in folded and "nachweis" in folded and ("falls" in folded or "vorhanden" in folded):
        return ["Current supporting evidence, if available."]
    if "falls" in folded and "vorhanden" in folded:
        return [f"Supporting records relevant to {topic.lower()}, if available."]
    return [
        f"Supporting records relevant to {topic.lower()}. "
        "The complete original evidence request is available in linked details."
    ]


def _question_presentation(
    question: Any,
    requirements_by_id: dict[str, Any],
    *,
    number: int,
) -> dict[str, Any]:
    requirements = _linked_question_requirements(question, requirements_by_id)
    topic_kind, topic, application_name, service_action = _question_topic(question, requirements_by_id)
    public_id = _question_public_id(question, number)
    title = f"{public_id} - {topic}"
    raw_question = " ".join(question.text.split())
    if _contains_source_wording(raw_question, requirements) or _looks_like_german(raw_question):
        display_question = _fallback_question_text(question, topic_kind, topic, application_name, service_action)
    else:
        display_question = raw_question

    raw_information = " ".join(getattr(question, "requested_information", "").split())
    if not raw_information or _contains_source_wording(raw_information, requirements) or _looks_like_german(raw_information):
        requested_information = _fallback_requested_information(topic_kind, topic, application_name, service_action)
    else:
        requested_information = raw_information

    raw_evidence = [" ".join(item.split()) for item in getattr(question, "requested_evidence", [])]
    if any(_contains_source_wording(item, requirements) or _looks_like_german(item) for item in raw_evidence):
        requested_evidence = _fallback_requested_evidence(raw_evidence, topic)
    else:
        requested_evidence = raw_evidence
    return {
        "public_id": public_id,
        "title": title,
        "question": display_question,
        "requested_information": requested_information,
        "requested_evidence": requested_evidence,
        "topic": topic,
    }


def _question_option_label(question: Any, requirements_by_id: dict[str, Any], *, number: int) -> str:
    """Return a concise public title; the selector's underlying value remains its stable question ID."""
    return _question_presentation(question, requirements_by_id, number=number)["title"]


def _numbered_question_presentations(
    questions: list[Any], requirements_by_id: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    return {
        question.question_id: _question_presentation(question, requirements_by_id, number=index)
        for index, question in enumerate(questions, start=1)
    }


def _numbered_question_labels(
    questions: list[Any], requirements_by_id: dict[str, Any]
) -> dict[str, str]:
    return {
        question_id: presentation["title"]
        for question_id, presentation in _numbered_question_presentations(questions, requirements_by_id).items()
    }


def _question_details(
    question: Any,
    requirements_by_id: dict[str, Any],
    source_excerpts_by_id: dict[str, Any],
) -> None:
    with st.expander("Linked requirements and source details"):
        for index, requirement_id in enumerate(question.requirement_ids, start=1):
            requirement = requirements_by_id.get(requirement_id)
            st.markdown(f"**Linked requirement {index}**")
            if requirement is None:
                st.text("Requirement text unavailable.")
                continue
            st.text(_requirement_statement(requirement))
            for quote in getattr(requirement, "source_quotes", []):
                excerpt = source_excerpts_by_id.get(quote.source_excerpt_id)
                locator = excerpt.provenance.locator if excerpt else None
                language = excerpt.language if excerpt else "language not recorded"
                source_id = excerpt.provenance.source_id if excerpt else "source ID unavailable"
                st.caption(
                    f"Source {source_id}, excerpt {quote.source_excerpt_id} - "
                    f"{language} - {locator or 'locator unavailable'}"
                )
                st.text(quote.quote)
        with st.expander("Original wording and technical reasoning"):
            st.markdown("**Original question**")
            st.text(question.text)
            st.markdown("**Original requested information**")
            st.text(question.requested_information)
            if question.requested_evidence:
                st.markdown("**Original requested evidence**")
                for item in question.requested_evidence:
                    st.text(item)
            st.markdown("**Technical reasoning**")
            st.text(question.reason)
            st.text("Intended recipient: " + question.recipient.replace("_", " "))
            with st.expander("Technical identifiers"):
                st.text("Question ID: " + question.question_id)
                st.text("Requirement IDs: " + ", ".join(question.requirement_ids))
                company_assertion_ids = getattr(question, "company_assertion_ids", [])
                if company_assertion_ids:
                    st.text("Company assertion IDs: " + ", ".join(company_assertion_ids))
                if question.evidence_gap_assertion_ids:
                    st.text("Evidence gap IDs: " + ", ".join(question.evidence_gap_assertion_ids))


def _question_status_label(question: Any, *, deferred: bool = False) -> str:
    if deferred:
        if question.answer_status == "open":
            return "Deferred pending source review"
        return f"{_question_status_label(question)}; authority contact deferred pending source review"
    return {
        "open": "Awaiting information",
        "partially_answered": "Partial answer recorded; follow-up remains",
        "answered": "Response recorded; remains open for review",
        "pending_authority_verification": "Interpretation recorded; authority verification pending",
        "closed": "Closed",
    }.get(question.answer_status, question.answer_status.replace("_", " ").title())


def _record_response_action(
    session_workspace: MVPWorkspace,
    question: CompanyQuestion | TenderClarificationQuestion,
    response_text: str,
    partial: bool,
    *,
    services: AppServices,
) -> None:
    response_key = hashlib.sha256(
        f"{session_workspace.sessions[0].session_id}|{question.question_id}|{response_text.strip()}|{partial}".encode("utf-8")
    ).hexdigest()
    action_keys = set(st.session_state.get("response_action_keys", set()))
    if response_key in action_keys:
        st.session_state["response_notice"] = {"kind": "duplicate"}
        return
    session = session_workspace.sessions[0]
    try:
        with st.spinner("Recording the response and updating affected requirements…"):
            if _has_public_tender_text(session_workspace):
                source_mode_label = st.session_state.get("source_mode_label")
                if source_mode_label == "Reviewed TED XML · local reprocessing":
                    _revalidate_xml_authorization(session_workspace, services)
                else:
                    _revalidate_source_authorization(session_workspace, services)
            if isinstance(question, CompanyQuestion) and len(question.company_assertion_ids) == 1:
                _ensure_provider_configured(services)
            outcome = record_response_and_reassess(
                session_workspace,
                session_id=session.session_id,
                question_id=question.question_id,
                response_text=response_text.strip(),
                responder_role=("company_representative" if isinstance(question, CompanyQuestion) else "internal_reviewer"),
                provider=services.provider,
                partial=partial,
            )
        action_keys.add(response_key)
        st.session_state["response_action_keys"] = action_keys
        st.session_state["session_workspace"] = outcome.workspace
        comparison = outcome.comparison
        if outcome.result.execution_status == "completed":
            st.session_state["qualification_result"] = outcome.result
            st.session_state["assessment_key"] = (
                f"{outcome.workspace.assessment_identity or 'legacy'}:"
                f"{outcome.workspace.tender.tender_id}:{outcome.workspace.tender.notice_id}"
            )
            st.session_state["reassessment_comparison"] = comparison
            st.session_state.pop("reassessment_failure", None)
            kind = "reassessed" if comparison.get("status") == "completed" else "recorded_only"
        else:
            st.session_state["reassessment_failure"] = outcome.result
            kind = "failed"
        changed = [item for item in comparison.get("findings", [])
                   if item.get("affected_by_response") and item.get("status_before") != item.get("status_after")]
        affected = [item for item in comparison.get("findings", []) if item.get("affected_by_response")]
        preserved = sum(not item.get("affected_by_response") for item in comparison.get("findings", []))
        updated_session = outcome.workspace.sessions[0]
        st.session_state["response_notice"] = {
            "kind": kind,
            "revision": updated_session.current_revision.revision_number,
            "affected_count": len(affected),
            "changed_statuses": len(changed),
            "preserved_count": preserved,
            "open_questions": sum(item.answer_status != "closed" for item in updated_session.questions),
            "remaining_gaps": sum(len(item.unresolved_items) for item in outcome.result.findings),
            "limitation": comparison.get("limitation"),
        }
        st.rerun()
    except Exception as exc:
        st.session_state["response_notice"] = {"kind": "error", "message": _safe_error_message(exc)}


def _show_response_notice() -> None:
    notice = st.session_state.pop("response_notice", None)
    if not notice:
        return
    kind = notice.get("kind")
    if kind == "reassessed":
        st.success(f"Response recorded · revision {notice['revision']} · AI reassessment completed")
        st.text(
            f"Affected requirements: {notice['affected_count']} · status changes: {notice['changed_statuses']} · "
            f"unaffected findings preserved: {notice['preserved_count']} · remaining information gaps: "
            f"{notice['remaining_gaps']} · open questions: {notice['open_questions']}"
        )
    elif kind == "recorded_only":
        st.info(f"Response recorded · revision {notice['revision']} · no AI reassessment ran because assessment inputs did not change")
        if notice.get("limitation"):
            st.text(notice["limitation"])
        st.text(
            f"Remaining information gaps: {notice['remaining_gaps']} · "
            f"open questions remaining: {notice['open_questions']}"
        )
    elif kind == "failed":
        st.error("Reassessment failed. The previous completed findings remain active and the response is retained in session history.")
    elif kind == "duplicate":
        st.warning("This exact response was already processed in this session. No additional response or model call was made.")
    elif kind == "error":
        st.error(notice.get("message", "The response could not be recorded."))


def _render_questions(session_workspace: MVPWorkspace, services: AppServices) -> None:
    session = session_workspace.sessions[0]
    requirements_by_id = {item.requirement_id: item for item in session_workspace.requirements}
    source_excerpts_by_id = {item.excerpt_id: item for item in session_workspace.tender.source_excerpts}
    open_questions = [item for item in session.questions if item.answer_status != "closed"]
    company_questions = [item for item in open_questions if isinstance(item, CompanyQuestion)]
    authority_questions = [item for item in open_questions if isinstance(item, TenderClarificationQuestion)]
    all_company_questions = [item for item in session.questions if isinstance(item, CompanyQuestion)]
    all_authority_questions = [item for item in session.questions if isinstance(item, TenderClarificationQuestion)]
    company_presentations = _numbered_question_presentations(all_company_questions, requirements_by_id)
    authority_presentations = _numbered_question_presentations(all_authority_questions, requirements_by_id)
    company_labels = {key: item["title"] for key, item in company_presentations.items()}
    authority_labels = {key: item["title"] for key, item in authority_presentations.items()}
    company_numbers = {item.question_id: index for index, item in enumerate(all_company_questions, start=1)}
    authority_numbers = {item.question_id: index for index, item in enumerate(all_authority_questions, start=1)}
    review_items = _document_review_items(session_workspace)
    deferred_authority = authority_questions if review_items else []
    visible_authority = [] if review_items else authority_questions
    status_counts = {
        "Open company questions": sum(item.answer_status == "open" for item in company_questions),
        "Partially answered company questions": sum(item.answer_status == "partially_answered" for item in company_questions),
        "Company answers to review": sum(item.answer_status == "answered" for item in company_questions),
        "Authority clarifications awaiting response": sum(item.answer_status == "open" for item in visible_authority),
        "Partial authority interpretations": sum(item.answer_status == "partially_answered" for item in visible_authority),
        "Authority responses to review": sum(item.answer_status == "answered" for item in visible_authority),
        "Authority clarifications deferred": len(deferred_authority),
        "Authority interpretations awaiting verification": sum(
            item.answer_status == "pending_authority_verification" for item in authority_questions
        ),
        "Closed": sum(item.answer_status == "closed" for item in session.questions),
    }
    if session.questions:
        with st.expander("Question overview", expanded=True):
            st.table([
                {
                    "#": (
                        company_numbers[item.question_id]
                        if isinstance(item, CompanyQuestion)
                        else authority_numbers[item.question_id]
                    ),
                    "Type": "Company question" if isinstance(item, CompanyQuestion) else "Tender clarification",
                    "Question": (
                        f"{company_presentations[item.question_id]['public_id']} - "
                        f"{company_presentations[item.question_id]['question']}"
                        if isinstance(item, CompanyQuestion)
                        else f"{authority_presentations[item.question_id]['public_id']} - "
                        f"{authority_presentations[item.question_id]['question']}"
                    ),
                    "Recipient": "Company representative" if isinstance(item, CompanyQuestion) else "Contracting authority",
                    "Status": _question_status_label(item, deferred=item.question_id in {
                        question.question_id for question in deferred_authority
                    }),
                    "Linked requirement": "; ".join(
                        _requirement_statement(requirements_by_id[requirement_id])
                        if requirement_id in requirements_by_id else "Requirement unavailable"
                        for requirement_id in item.requirement_ids
                    ),
                }
                for index, item in enumerate(session.questions, start=1)
            ])
    with _content_card("clarification-summary"):
        summary_items = list(status_counts.items())
        for start in range(0, len(summary_items), 3):
            cols = st.columns(min(3, len(summary_items) - start))
            for column, (label, value) in zip(cols, summary_items[start:start + 3]):
                column.metric(label, value)
    _show_response_notice()
    failed_result = st.session_state.get("reassessment_failure")
    if failed_result is not None:
        st.error("The latest reassessment failed. The prior completed assessment revision remains active.")
        if failed_result.error:
            st.caption(f"{failed_result.error.code} · {failed_result.error.stage} · {failed_result.error.error_type}")

    st.markdown("### Company Questions")
    st.caption("Internal company information requests. Free-text responses remain self-reported, even when complete.")
    if company_questions:
        selected_id = st.selectbox(
            "Select a company question",
            [item.question_id for item in company_questions],
            format_func=lambda qid: company_labels[qid],
            key="selected_company_question",
        )
        questions_by_id = {item.question_id: item for item in company_questions}
        question = questions_by_id[selected_id]
        presentation = company_presentations[question.question_id]
        with _content_card(f"company-question-{question.question_id}"):
            st.markdown(f"#### {presentation['title']}")
            st.markdown("**Question**")
            st.write(presentation["question"])
            st.caption("Answer status: " + _question_status_label(question))
            if question.answer_status == "answered":
                st.info("A response is recorded, but this question remains open because the current assessment still has an unresolved item. Add another response only if new information is available.")
            st.markdown("**Requested information**")
            st.write(presentation["requested_information"])
            if presentation["requested_evidence"]:
                st.markdown("**Requested evidence**")
                for evidence_item in presentation["requested_evidence"]:
                    st.write(evidence_item)
            _question_details(question, requirements_by_id, source_excerpts_by_id)
            with st.form(key=f"response_form_{question.question_id}"):
                response_text = st.text_area("Internal response (self-reported)", key=f"response_text_{question.question_id}", max_chars=3000)
                partial = st.checkbox("This response is partial", key=f"partial_{question.question_id}")
                submitted = st.form_submit_button("Record response", type="primary", key=f"submit_response_{question.question_id}")
            if submitted:
                if not response_text.strip():
                    st.warning("Enter a response before submitting.")
                else:
                    _record_response_action(session_workspace, question, response_text, partial, services=services)
    else:
        st.success("No open company information requests.")

    st.markdown("### Tender Clarifications")
    st.caption("Authority-directed questions are prepared for human review only; this application does not contact a contracting authority.")
    if deferred_authority:
        st.warning("Review the available procurement documents before deciding whether an authority clarification is still needed.")
        st.text("Source sections pending review: " + ", ".join(review_items))
        st.caption(f"{len(deferred_authority)} potential clarification(s) are deferred until source review is complete.")
        with st.expander("View affected requirement links"):
            for question in deferred_authority:
                presentation = authority_presentations[question.question_id]
                st.markdown(f"#### {presentation['title']}")
                st.markdown("**Question**")
                st.write(presentation["question"])
                st.caption("Status: Deferred pending source review · no authority request has been made.")
                st.markdown("**Requested information**")
                st.write(presentation["requested_information"])
                if presentation["requested_evidence"]:
                    st.markdown("**Requested evidence**")
                    for evidence_item in presentation["requested_evidence"]:
                        st.write(evidence_item)
                _question_details(question, requirements_by_id, source_excerpts_by_id)
    elif visible_authority:
        for question in visible_authority:
            presentation = authority_presentations[question.question_id]
            with _content_card(f"authority-question-{question.question_id}"):
                st.markdown(f"#### {presentation['title']}")
                st.markdown("**Question**")
                st.write(presentation["question"])
                st.caption("Recipient: contracting authority · status: " + _question_status_label(question, deferred=question in deferred_authority))
                st.markdown("**Requested information**")
                st.write(presentation["requested_information"])
                if presentation["requested_evidence"]:
                    st.markdown("**Requested evidence**")
                    for evidence_item in presentation["requested_evidence"]:
                        st.write(evidence_item)
                _question_details(question, requirements_by_id, source_excerpts_by_id)
                with st.form(key=f"response_form_{question.question_id}"):
                    interpretation = st.text_area("Internal interpretation (not an authoritative answer)", key=f"response_text_{question.question_id}", max_chars=3000)
                    submitted = st.form_submit_button("Record interpretation for review", key=f"submit_response_{question.question_id}")
                if submitted:
                    if not interpretation.strip():
                        st.warning("Enter an interpretation before submitting.")
                    else:
                        _record_response_action(session_workspace, question, interpretation, False, services=services)
    else:
        st.success("No unresolved tender clarification is currently listed.")

    with st.expander("Recorded responses"):
        if not session.responses:
            st.text("No responses have been recorded.")
        else:
            questions_by_id = {item.question_id: item for item in session.questions}
            for response_index, response in enumerate(session.responses, start=1):
                question = questions_by_id.get(response.question_id)
                category = question.category.replace("_", " ").title() if question else "Response"
                st.text(f"{response_index}. {category} · {response.recorded_at.isoformat()} · {response.evidence_level.value.replace('_', ' ')}")
                st.text(response.response_text)
                st.caption("Not independently verified.")


def _render_reassessment(session_workspace: MVPWorkspace, services: AppServices) -> None:
    session = session_workspace.sessions[0]
    st.caption(f"Assessment revision {session.current_revision.revision_number} · review path: {session.review_path.replace('_', ' ')}")
    if not session.questions:
        st.success("No clarification is needed on this assessment path. Proceed directly to human review.")
    else:
        _render_questions(session_workspace, services)


def _render_human_review(workspace: MVPWorkspace, result: Any | None, session_workspace: MVPWorkspace | None) -> None:
    st.caption("A person records the review outcome. This interface does not make bid/no-bid decisions or certify legal eligibility or compliance.")
    if result is None:
        st.info("Complete a qualification assessment before reviewing findings.")
        return
    if result.execution_status != "completed":
        st.error("No completed assessment is available for a human decision. Review the execution error first.")
        return
    synthetic_demo = workspace.company.synthetic or workspace.data_classification == "synthetic"
    session = session_workspace.sessions[0] if session_workspace and session_workspace.sessions else None
    session_matches_result = bool(
        session is not None
        and session.assessment_identity == result.assessment_identity
        and session.current_revision.result_snapshot == result.model_dump(mode="json")
        and session_workspace is not None
        and session_workspace.assessment_identity == result.assessment_identity
    )
    if session is not None and not session_matches_result:
        st.warning("The saved session does not match the displayed result revision. Report generation is unavailable until the matching assessment session is restored.")
        session = None
    report_workspace = session_workspace if session_matches_result else workspace
    current_review = next((
        item for item in reversed(session.human_reviews)
        if item.reviewed_revision_id == session.current_revision.revision_id
    ), None) if session is not None else None
    summary = opportunity_decision_summary(report_workspace, result, session, current_review)
    with _content_card("opportunity-decision-summary"):
        st.markdown("### Opportunity Decision Summary")
        if current_review is None:
            st.caption("System-generated assessment insights · human business decision pending")
        else:
            st.success("Human business decision recorded for the current revision")
            st.markdown(f"**{_e_decision(current_review.business_decision)}**")
            st.write(current_review.note)
        st.markdown(f"**Opportunity:** {report_workspace.tender.title} · notice {report_workspace.tender.notice_id}")
        retrieval = report_workspace.tender.retrieval
        source_mode = retrieval.source_mode.replace("_", " ").title() if retrieval else "Source mode not recorded"
        st.caption(f"Source: {source_mode} · {_source_label(report_workspace, st.session_state.get('source_record'), st.session_state.get('source_mode_label'))}")
        st.markdown(f"**Portfolio relevance:** {summary['portfolio_relevance']}")
        st.markdown(f"**Tender-specific delivery readiness:** {summary['delivery_readiness']}")
        if summary["potential_reference_candidates"]:
            st.markdown("**Potential formal reference candidates**")
            for index, label in enumerate(summary["potential_reference_candidates"], start=1):
                st.write(f"{index}. {label}")
        else:
            st.write("No formal reference candidates were identified in the current assessment.")
        st.markdown(f"**Confirmed mandatory gaps:** {len(summary['confirmed_mandatory_gaps'])}")
        for index, gap in enumerate(summary["confirmed_mandatory_gaps"], start=1):
            st.write(f"{index}. {gap}")
        st.caption(
            f"Other confirmed gaps requiring applicability review: {len(summary['other_confirmed_gaps'])}. "
            "They are not treated as mandatory blockers unless the source establishes that status."
        )
        st.markdown(
            f"**Unresolved conditions:** {summary['unresolved_count']} · "
            f"responses recorded: {summary['responses_received']} (self-reported) · "
            f"questions not closed: {summary['open_questions']}"
        )
        if summary["response_summaries"]:
            st.markdown("**Information added since the first assessment**")
            for response_index, response in enumerate(summary["response_summaries"], start=1):
                st.write(f"{response_index}. {response['category']}: {response['text'][:320]}")
                st.caption("Self-reported; not independently verified.")
        st.markdown(f"**Suggested next action:** {summary['next_action']['action']}")
        for action_reason in summary["next_action"]["reasons"]:
            st.write(f"- {action_reason}")
        st.caption(summary["next_action"]["boundary"])
    findings = result.findings
    requirement_kinds = {item.requirement_id: item.kind for item in result.extracted_requirements}
    formal_findings = [
        item for item in findings
        if requirement_kinds.get(item.requirement_id) != RequirementKind.SERVICE_SCOPE
    ]
    service_findings = [
        item for item in findings
        if requirement_kinds.get(item.requirement_id) == RequirementKind.SERVICE_SCOPE
    ]
    counts = [
        ("Tender requirements assessed", len(formal_findings)),
        ("Confirmed gaps", sum(item.status.value == "confirmed_gap" for item in formal_findings)),
        ("Unclear requirements", sum(item.status.value == "unclear_requirement" for item in formal_findings)),
        ("Insufficient evidence", sum(item.status.value == "insufficient_evidence" for item in formal_findings)),
        ("Supported matches", sum(item.status.value == "supported_match" for item in formal_findings)),
    ]
    with _content_card("human-review-summary"):
        relevance_count = sum(item.service_relevance in {"direct", "partial"} for item in service_findings)
        st.markdown("**Opportunity relevance**")
        st.write(
            f"Direct or partial service relevance is recorded for {relevance_count} of {len(service_findings)} distinct service descriptions. "
            "This describes portfolio fit in the supplied information, not tender eligibility."
        )
        for start in range(0, len(counts), 3):
            cols = st.columns(min(3, len(counts) - start))
            for col, (label, value) in zip(cols, counts[start:start + 3]):
                col.metric(label, value)

        open_questions = [item for item in session.questions if item.answer_status != "closed"] if session else []
        st.metric("Outstanding questions and reviews", len(open_questions))
        if st.session_state.get("reassessment_failure") is not None:
            st.warning("A later reassessment attempt failed; the previously completed revision remains active.")
        if session is not None:
            company_open = sum(
                item.answer_status != "closed" and isinstance(item, CompanyQuestion)
                for item in session.questions
            )
            authority_open = sum(
                item.answer_status != "closed" and isinstance(item, TenderClarificationQuestion)
                for item in session.questions
            )
            st.caption(
                f"Outstanding actions: {company_open} company question(s); "
                f"{authority_open} potential tender clarification(s), deferred when source review is incomplete."
            )
        for index, finding in enumerate(formal_findings, start=1):
            if finding.status.value in {"confirmed_gap", "unclear_requirement", "insufficient_evidence"}:
                with _content_card(f"human-review-finding-{index}"):
                    st.text(f"{index}. {_status_label(finding.status)} · {finding.requirement}")
                    st.text(finding.unresolved_items[0] if finding.unresolved_items else finding.rationale[:320])
        st.markdown("**Source limitations**")
        coverage = workspace.tender.source_coverage
        st.text(coverage.note)
        if coverage.not_reviewed_sections or coverage.missing_fields:
            st.text("Not reviewed: " + ", ".join(coverage.not_reviewed_sections or coverage.missing_fields))
    if session is not None:
        with st.expander("Assessment history, responses and evidence"):
            st.caption(f"Current review path: {session.review_path.replace('_', ' ')} · revision {session.current_revision.revision_number}")
            for revision in session.revisions:
                st.text(f"Revision {revision.revision_number} · {revision.created_at.isoformat()} · {revision.reason}")
            if len(session.revisions) > 1:
                old = {item.requirement_id: item for item in session.revisions[-2].findings}
                current = {item.requirement_id: item for item in session.current_revision.findings}
                comparison = st.session_state.get("reassessment_comparison") or {}
                effects = {item.get("requirement_id"): item for item in comparison.get("findings", [])}
                st.markdown("**Latest before / after comparison**")
                for requirement_id in current:
                    before, after = old.get(requirement_id), current[requirement_id]
                    change = effects.get(requirement_id, {})
                    impact = "affected and reassessed" if change.get("affected_by_response") else "unaffected; prior finding preserved"
                    st.text(f"{requirement_id}: {_status_label(before.status) if before else 'not assessed'} → {_status_label(after.status)} · {impact}")
            st.markdown("**Recorded responses**")
            if session.responses:
                questions_by_id = {item.question_id: item for item in session.questions}
                for response in session.responses:
                    question = questions_by_id.get(response.question_id)
                    category = question.category.replace("_", " ").title() if question else "Response"
                    st.text(f"{category} · {response.recorded_at.isoformat()} · {response.evidence_level.value.replace('_', ' ')}")
                    st.text(response.response_text)
            else:
                st.text("No responses recorded.")
            st.markdown("**Human review records**")
            if not session.human_reviews:
                st.text("No review has been recorded for this session.")
            for review in session.human_reviews:
                st.text(f"{review.outcome.replace('_', ' ')} · revision {review.reviewed_revision_id} · {review.reviewer_role}")
                st.text(review.note)
                st.caption(f"Recorded {review.recorded_at.isoformat()} · unresolved questions: {len(review.unresolved_question_ids)}")

        current_reviews = [
            review for review in session.human_reviews
            if review.reviewed_revision_id == session.current_revision.revision_id
        ]
        already_reviewed = any(review.business_decision for review in current_reviews)
        if any(review.reviewed_revision_id != session.current_revision.revision_id for review in session.human_reviews):
            st.caption("A prior human decision belongs to an earlier revision and is historical for this assessment.")
        if already_reviewed:
            review = next(review for review in reversed(current_reviews) if review.business_decision)
            st.success("The current assessment revision has an explicit human decision.")
            with _content_card("decision-completion"):
                st.markdown(f"### {_e_decision(review.business_decision)}")
                st.write(review.note)
                st.caption(f"Revision {session.current_revision.revision_number} · reviewer role: {review.reviewer_role}")
            report_html, report_error = _generate_decision_report_safely(
                report_workspace, result, session, review,
                source_record=st.session_state.get("source_record"),
            )
            if report_error:
                st.error(report_error)
            else:
                st.download_button(
                    "Download Opportunity Decision Report",
                    data=report_html,
                    file_name=f"opportunity-decision-{workspace.tender.notice_id}.html",
                    mime="text/html",
                    key=f"download_decision_report_{session.current_revision.revision_id}",
                    help="Generated locally from the current assessment and human decision. No provider request is made.",
                )
                st.caption("Available for authorized internal use. This application does not send the report to any recipient.")
        else:
            with _content_card("human-review-action"):
                with st.form(key=f"human_review_form_{session.session_id}"):
                    reviewer_role = st.selectbox(
                        "Reviewer role",
                        ["Bid manager", "Technical lead", "Legal reviewer", "Executive reviewer", "Other reviewer"],
                        key=f"reviewer_role_{session.session_id}",
                    )
                    decision_labels = {
                        "Proceed with further tender preparation": "proceed_with_tender_preparation",
                        "Defer pending clarification": "defer_pending_clarification",
                        "Do not pursue this opportunity": "do_not_pursue_opportunity",
                    }
                    decision_label = st.selectbox(
                        "Human business decision (required)",
                        list(decision_labels),
                        index=None,
                        placeholder="Select a decision",
                        key=f"business_decision_{session.session_id}",
                    )
                    review_note = st.text_area("Decision rationale and unresolved items", key=f"review_note_{session.session_id}", max_chars=1200)
                    save_review = st.form_submit_button("Record human review", type="primary", key=f"record_human_review_{session.session_id}")
            if save_review:
                if decision_label is None:
                    st.warning("Select an explicit human decision before recording the review.")
                elif len(review_note.strip()) < 3:
                    st.warning("Enter a brief decision rationale before recording the review.")
                else:
                    try:
                        updated, review = record_human_review(
                            session_workspace, session_id=session.session_id,
                            reviewer_role=reviewer_role, note=review_note.strip(),
                            business_decision=decision_labels[decision_label],
                            synthetic_demonstration=synthetic_demo,
                        )
                        st.session_state["session_workspace"] = updated
                        st.session_state["human_review_notice"] = {"outcome": review.outcome.replace("_", " "), "revision": updated.sessions[0].current_revision.revision_number}
                        st.rerun()
                    except Exception as exc:
                        st.session_state["human_review_error"] = _safe_error_message(exc)
            if st.session_state.get("human_review_error"):
                st.error(st.session_state["human_review_error"])
        notice = st.session_state.pop("human_review_notice", None)
        if notice:
            st.success(f"Review recorded for revision {notice['revision']} · {notice['outcome']}")
        st.caption("Review records completion and unresolved questions; it is not eligibility certification or bid authorization.")
    else:
        st.info("A saved assessment session is required to record a human review.")


def _inject_styles() -> None:
    st.markdown(
        """<style>
        .block-container { max-width: 1480px; padding-top: 1.6rem; padding-bottom: 3rem; }
        .stApp h1, .stApp h2, .stApp h3 { color: #142C42; }
        section[data-testid="stSidebar"] { background: #142C42; }
        section[data-testid="stSidebar"] .block-container { padding-top: 2rem; }
        section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
        section[data-testid="stSidebar"] [data-testid="stWidgetLabel"],
        section[data-testid="stSidebar"] label,
        section[data-testid="stSidebar"] p,
        section[data-testid="stSidebar"] small { color: #F8FAFC; }
        section[data-testid="stSidebar"] h1 {
            color: #F8FAFC !important;
            font-size: 1.55rem;
            line-height: 1.2;
            margin-bottom: 0.45rem;
            white-space: normal;
            overflow-wrap: anywhere;
        }
        section[data-testid="stSidebar"] input { accent-color: #087F8C; }
        .st-key-teuto-card-company-profile,
        .st-key-teuto-card-search-scope,
        .st-key-teuto-card-search-results,
        .st-key-teuto-card-live-source-review,
        .st-key-teuto-card-selected-opportunity,
        .st-key-teuto-card-assessment-status-summary,
        .st-key-teuto-card-clarification-summary,
        .st-key-teuto-card-human-review-summary,
        .st-key-teuto-card-human-review-action,
        .st-key-teuto-card-suggested-next-action,
        .st-key-teuto-card-decision-completion,
        [class*="st-key-teuto-card-qualification-service-scope-"],
        [class*="st-key-teuto-card-qualification-finding-"],
        [class*="st-key-teuto-card-company-question-"],
        [class*="st-key-teuto-card-authority-question-"],
        [class*="st-key-teuto-card-human-review-finding-"] {
            background-color: #FFFFFF !important;
            border: 1px solid #CBD5E1 !important;
            border-radius: 0.75rem;
            padding: 1rem 1.25rem;
            box-shadow: none;
        }
        </style>""",
        unsafe_allow_html=True,
    )


def main() -> None:
    load_dotenv()
    st.set_page_config(page_title="Tender Intelligence", page_icon="◆", layout="wide", initial_sidebar_state="expanded")
    _inject_styles()
    st.session_state.setdefault("active_stage", "Discover opportunities")
    st.session_state.setdefault("_source_review_nonce", 0)
    if st.session_state.get("source_mode") not in {"Live TED search", "Reviewed snapshot", "Reviewed XML (local reprocessing)"}:
        st.session_state["source_mode"] = "Live TED search"
    st.session_state.setdefault("company_knowledge_version", "v2")
    services = _services()

    with st.sidebar:
        st.title("Tender Intelligence")
        st.caption("From public opportunities to informed decisions.")
        st.markdown("**Teuto Business Systems GmbH**")
        st.radio("Workflow", ["Discover opportunities", "Qualification", "Clarifications", "Human review"], key="active_stage")
        with st.expander("About this prototype"):
            st.caption(
                "This capstone uses a fictional Teuto Business Systems company profile and synthetic examples. "
                "They support the demonstration and are not independently verified real client records."
            )

    st.title(st.session_state["active_stage"])
    st.caption("Opportunity discovery, source-grounded assessment, targeted questions and human review.")
    stage = st.session_state["active_stage"]
    if stage == "Discover opportunities":
        _render_discovery(services)
    elif stage == "Qualification":
        workspace = st.session_state.get("workspace")
        if workspace is None:
            st.info("Select or load an opportunity in Discover opportunities first.")
        else:
            _render_assessment(workspace, services)
    elif stage == "Clarifications":
        session_workspace = st.session_state.get("session_workspace")
        if session_workspace is None:
            st.info("A completed assessment creates questions and revision history here.")
        else:
            _render_reassessment(session_workspace, services)
    else:
        workspace = st.session_state.get("workspace")
        session_workspace = st.session_state.get("session_workspace")
        if workspace is None:
            st.info("Select an opportunity and complete an assessment before human review.")
        else:
            _render_human_review(workspace, st.session_state.get("qualification_result"), session_workspace)

if __name__ == "__main__":
    main()
