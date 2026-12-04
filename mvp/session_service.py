"""Deterministic question routing and revision-preserving reassessment services."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import re
import unicodedata
from typing import Any, Callable

from .engine.graph import run_qualification
from .engine.rules import (
    _formal_assertion_support_is_adequate,
    _requires_documentary_evidence,
    has_explicit_insurance_policy_details,
    materialize_normalized_requirements,
    stable_id,
)
from .engine.schemas import QualificationResult, SemanticAssessmentOutput
from .engine.provider import QualificationProvider
from .engine.semantic_context import (
    declaration_gap_assertion_ids,
    has_documented_service_capacity,
    has_documented_service_readiness,
    historical_reporting_gap_assertion_ids,
    is_explicit_declaration_submission,
    is_historical_turnover_reporting,
    is_historical_workforce_reporting,
    is_subcontracting_information_requirement,
    is_reference_record_requirement,
    reference_required_metadata,
    requires_explicit_capacity_evidence,
    semantic_candidate_ids,
    service_readiness_assertion_ids,
)
from .models import (
    AssessmentFinding,
    AssessmentRevision,
    AssessmentSession,
    AssessmentStatus,
    CompanyAssertion,
    CompanyQuestion,
    EvidenceLevel,
    EvidenceRecord,
    HumanReviewRecord,
    InformationState,
    MVPWorkspace,
    Provenance,
    RequirementKind,
    SourceKind,
    TenderClarificationQuestion,
    UserResponse,
)
from .models.base import FactObservation


@dataclass(frozen=True)
class ReassessmentOutcome:
    workspace: MVPWorkspace
    result: QualificationResult
    comparison: dict[str, Any]


def _as_session_finding(finding: Any, revision_number: int) -> AssessmentFinding:
    return AssessmentFinding(
        finding_id=stable_id("SFIND", f"{revision_number}:{finding.requirement_id}"),
        requirement_id=finding.requirement_id,
        status=finding.status,
        lot_applicability=finding.lot_applicability,
        conditional_company_status=finding.conditional_company_status,
        rationale=finding.rationale,
        company_assertion_ids=finding.company_assertion_ids,
        linked_evidence_ids=finding.linked_evidence_ids,
        supporting_evidence_ids=finding.supporting_evidence_ids,
        evidence_ids=finding.linked_evidence_ids,
        source_excerpt_ids=finding.source_excerpt_ids,
        unresolved_items=finding.unresolved_items,
    )


def _is_reference_question_requirement(requirement: Any, workspace: MVPWorkspace) -> bool:
    return is_reference_record_requirement(requirement, workspace)


def _is_third_country_offer_condition(requirement: Any, workspace: MVPWorkspace) -> bool:
    """Identify source-grounded offer-composition conditions for a targeted company question."""
    excerpts = {item.excerpt_id: item.text for item in workspace.tender.source_excerpts}
    text_parts = [requirement.statement]
    text_parts.extend(item.quote for item in requirement.source_quotes)
    text_parts.extend(excerpts[item_id] for item_id in requirement.source_excerpt_ids if item_id in excerpts)
    text = " ".join(text_parts).casefold()
    text = text.replace("drittland", "drittstaat").replace("drittstaaten", "drittstaat")
    has_foreign_scope = "drittstaat" in text or "third country" in text or "third-country" in text
    has_offer_role = any(term in text for term in (
        "bieter", "bidder", "unterauftragnehmer", "subcontractor",
        "bietergemeinschaft", "consortium member", "consortium",
    ))
    has_agreement_basis = any(term in text for term in (
        "abkommen", "agreement", "gpa", "freihandelsabkommen", "trade agreement",
    ))
    return has_foreign_scope and has_offer_role and has_agreement_basis


_ASSERTION_LABELS = {
    "service.maintenance.available_fte": "available maintenance capacity",
    "service.tender_specific.delivery_capacity": "tender-specific delivery capacity",
    "service.quantified_scope_capacity": "documented service capacity",
    "delivery.tender_specific_resource_allocation": "tender-specific resource allocation",
    "company.employee_count": "company workforce information",
    "formal.professional_liability_coverage_eur": "professional liability coverage amount",
    "formal.professional_liability_covered_activities": "activities covered by the policy",
    "formal.professional_liability_valid_from": "policy start date",
    "formal.professional_liability_valid_to": "policy end date",
}


def _readable_assertion_label(subject_key: str) -> str:
    """Turn internal assertion keys into concise question wording."""
    key = subject_key.casefold()
    if key in _ASSERTION_LABELS:
        return _ASSERTION_LABELS[key]
    parts = [part for part in re.split(r"[._]+", key) if part]
    if parts and parts[0] in {"service", "delivery", "company", "formal"}:
        parts = parts[1:]
    return " ".join(parts).replace(" fte", " capacity") or "company information"


def _question_subject(statement: str, *, maximum: int = 230) -> str:
    """Return a short, source-grounded subject for employee-facing questions."""
    value = " ".join(statement.split()).strip()
    if len(value) > maximum:
        value = value[: maximum - 1].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
    return value


def _declaration_question_topic(requirement: Any) -> str | None:
    """Return a narrowly scoped declaration document topic from source wording."""
    if not is_explicit_declaration_submission(requirement):
        return None
    source = " ".join([
        requirement.statement,
        *(item.quote for item in requirement.source_quotes),
    ]).casefold()
    source = unicodedata.normalize("NFKD", source).encode("ascii", "ignore").decode("ascii")
    if re.search(r"\b(?:haftpflicht|liability|insurance|versicherung)\b", source):
        return "liability_insurance"
    if re.search(
        r"\b(?:personal|personnel|staff|employee|mitarbeiter)\w{0,24}qual\w*\b|"
        r"\b(?:personal|personnel|staff|employee|mitarbeiter)\w*.{0,36}\b(?:qual\w*|experience|erfahrung)\b|"
        r"\b(?:qual\w*|experience|erfahrung)\b.{0,36}\b(?:personal|personnel|staff|employee|mitarbeiter)\w*",
        source,
    ):
        return "personnel_qualification"
    return None


def _reference_groups(
    workspace: MVPWorkspace,
    result: QualificationResult,
) -> list[list[tuple[Any, Any]]]:
    requirements = {item.requirement_id: item for item in workspace.requirements}
    groups: list[list[tuple[Any, Any]]] = []
    for finding in result.findings:
        requirement = requirements.get(finding.requirement_id)
        if requirement is None or not _is_reference_question_requirement(requirement, workspace):
            continue
        source_ids = set(requirement.source_excerpt_ids)
        overlapping = [
            group for group in groups
            if any(source_ids.intersection(item_req.source_excerpt_ids) for _, item_req in group)
        ]
        if not overlapping:
            groups.append([(finding, requirement)])
            continue
        combined = [(finding, requirement)]
        for group in overlapping:
            combined.extend(group)
            groups.remove(group)
        groups.append(combined)
    return groups


def _reference_metadata_gaps(
    workspace: MVPWorkspace,
    requirements: list[Any],
    candidate_project_ids: set[str],
) -> list[str]:
    source = " ".join(item.statement for item in requirements).casefold().replace("\u00df", "ss")
    source = source.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")
    source = unicodedata.normalize("NFKD", source).encode("ascii", "ignore").decode("ascii")
    needs_period = any(term in source for term in (
        "delivery period", "project period", "leistungszeitraum", "projektlaufzeit", "ausfuehrungszeitraum",
    ))
    needs_value = any(term in source for term in ("contract value", "vertragswert", "auftragswert", "projektwert"))
    needs_recipient = any(term in source for term in ("recipient", "auftraggeber", "empfaenger")) and any(
        term in source for term in ("public", "private", "oeffentlich", "privat")
    )
    required_fields = [
        label for label, required in (
            ("delivery period", needs_period),
            ("contract value", needs_value),
            ("recipient type", needs_recipient),
        ) if required
    ]
    required_fields = set().union(*(reference_required_metadata(item) for item in requirements))
    needs_period = "delivery period" in required_fields
    needs_value = "contract value" in required_fields
    needs_public_recipient = "public-sector recipient type" in required_fields
    needs_private_recipient = "private-sector recipient type" in required_fields
    needs_recipient_type = "recipient type" in required_fields
    if not candidate_project_ids:
        return sorted(required_fields)

    projects = {item.project_id: item for item in workspace.reference_inventory.projects}
    gaps: list[str] = []
    for project_id in sorted(candidate_project_ids):
        project = projects.get(project_id)
        if project is None:
            gaps.append(f"{project_id}: reference record")
            continue
        missing: list[str] = []
        if needs_period and (
            project.date_completeness != "complete"
            or project.start_date is None
            or project.end_date is None
        ):
            missing.append("delivery period")
        if needs_value and project.contract_value_eur.state.value != "present":
            missing.append("contract value")
        if needs_public_recipient and project.recipient_type != "public_sector":
            pass  # A known incompatible recipient is a mismatch, not missing metadata.
        if needs_private_recipient and project.recipient_type != "private_sector":
            pass  # Do not ask the company to re-supply an already known value.
        if needs_recipient_type and project.recipient_type not in {"public_sector", "private_sector"}:
            missing.append("recipient type")
        if missing:
            gaps.append(f"{project_id}: {', '.join(missing)}")
    return gaps


def generate_questions(
    workspace: MVPWorkspace,
    result: QualificationResult,
    *,
    created_at: datetime | None = None,
) -> list[CompanyQuestion | TenderClarificationQuestion]:
    """Generate a small set of deterministic questions only for material gaps."""
    created_at = created_at or datetime.now(timezone.utc)
    requirements = {item.requirement_id: item for item in workspace.requirements}
    assertions = {item.assertion_id: item for item in workspace.assertions}
    questions: list[CompanyQuestion | TenderClarificationQuestion] = []
    targeted_reporting_question_keys: set[tuple[str, str]] = set()
    third_country_question_added = False
    third_country_requirement_ids = [
        finding.requirement_id
        for finding in result.findings
        if finding.status in {AssessmentStatus.INSUFFICIENT_EVIDENCE, AssessmentStatus.UNCLEAR_REQUIREMENT}
        and (requirement := requirements.get(finding.requirement_id)) is not None
        and _is_third_country_offer_condition(requirement, workspace)
    ]

    for finding in result.findings:
        requirement = requirements.get(finding.requirement_id)
        if requirement is None:
            continue
        wording = requirement.statement.casefold()
        source_subject = _question_subject(requirement.statement)
        lot_unknown = requirement.lot_applicability.status.value in {"unknown", "unmapped"}
        formal_applicability_relevant = requirement.kind in {
            RequirementKind.ELIGIBILITY,
            RequirementKind.SUBMISSION_CONDITION,
            RequirementKind.SELECTION_CRITERION,
        }
        mandatory_unknown = formal_applicability_relevant and requirement.mandatory is None
        if formal_applicability_relevant and (lot_unknown or mandatory_unknown):
            clarification_parts = []
            reason_parts = []
            requested_parts = []
            if mandatory_unknown:
                clarification_parts.append(
                    f'For “{source_subject}”, please confirm whether the condition is mandatory or optional for this offer.'
                )
                reason_parts.append("The source does not establish mandatory applicability for this stated condition.")
                requested_parts.append(f'Mandatory or optional status for “{source_subject}”.')
            if lot_unknown:
                clarification_parts.append(
                    f'Please identify which lot or lots, if any, include “{source_subject}”.'
                )
                reason_parts.append("The retained source does not map this stated condition to a lot.")
                requested_parts.append(f'Applicable lot scope for “{source_subject}”.')
            questions.append(TenderClarificationQuestion(
                question_id=stable_id("QTENDER", requirement.requirement_id),
                text=" ".join(clarification_parts),
                requirement_ids=[requirement.requirement_id],
                evidence_gap_assertion_ids=[],
                recipient="contracting_authority",
                reason=" ".join(reason_parts),
                requested_information=" ".join(requested_parts),
                requested_evidence=["Published clarification or other authoritative tender record"],
                answer_status="open",
                created_at=created_at,
                source_excerpt_ids=requirement.source_excerpt_ids,
            ))

        is_reference = _is_reference_question_requirement(requirement, workspace)
        is_third_country_condition = _is_third_country_offer_condition(requirement, workspace)
        folded_wording = wording.translate(str.maketrans({
            "ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss",
        }))
        folded_wording = "".join(
            character for character in unicodedata.normalize("NFKD", folded_wording)
            if not unicodedata.combining(character)
        )
        is_insurance = any(term in folded_wording for term in (
            "insurance", "liability", "versicherung", "haftpflicht", "deckungssumme",
        ))
        declaration_topic = _declaration_question_topic(requirement)
        unresolved_assertions = [
            assertions[item_id] for item_id in finding.concurrent_gap_assertion_ids
            if item_id in assertions
        ]
        specialized_reporting_ids: set[str] = set()
        if finding.status in {AssessmentStatus.INSUFFICIENT_EVIDENCE, AssessmentStatus.UNCLEAR_REQUIREMENT}:
            for assertion_id in historical_reporting_gap_assertion_ids(workspace, requirement):
                key = (requirement.requirement_id, assertion_id)
                if key in targeted_reporting_question_keys:
                    specialized_reporting_ids.add(assertion_id)
                    continue
                assertion = assertions.get(assertion_id)
                if assertion is None:
                    continue
                subject = assertion.subject_key.casefold()
                if subject == "company.multiyear_revenue_evidence":
                    text = (
                        "Please provide turnover for each financial year requested in the cited tender clause, "
                        "with supporting records if available. The current single-year figure does not establish a multi-year series."
                    )
                    evidence_request = []
                    reason = "The current annual revenue record covers one reporting year, while the tender asks for multiple years of information."
                elif subject == "company.historical_workforce_by_occupation":
                    text = (
                        "Please provide average employee figures by occupational group for the calendar years requested in the cited tender clause, "
                        "with supporting records if available. Current headcount is not a substitute for historical figures."
                    )
                    evidence_request = []
                    reason = "Current workforce totals do not establish the requested historical averages by occupational group."
                else:
                    text = (
                        "For this offer, what subcontractor participation is planned, if any, and what work scope would it cover? "
                        "This records offer composition; it does not create a subcontracting obligation."
                    )
                    evidence_request = []
                    reason = "The company profile does not record the proposed offer composition or subcontracting intention."
                questions.append(CompanyQuestion(
                    question_id=stable_id("QCOMP", f"{requirement.requirement_id}:{assertion_id}:targeted-reporting"),
                    text=text,
                    requirement_ids=[requirement.requirement_id],
                    evidence_gap_assertion_ids=[assertion_id],
                    recipient="company_representative",
                    reason=reason,
                    requested_information=text,
                    requested_evidence=evidence_request,
                    answer_status="open",
                    created_at=created_at,
                    company_assertion_ids=[assertion_id],
                ))
                targeted_reporting_question_keys.add(key)
                specialized_reporting_ids.add(assertion_id)
        if specialized_reporting_ids:
            unresolved_assertions = [
                item for item in unresolved_assertions
                if item.assertion_id not in specialized_reporting_ids
            ]
        if requirement.kind.value == "service_scope" and not requires_explicit_capacity_evidence(requirement):
            scoped_readiness_ids = set(service_readiness_assertion_ids(workspace, requirement))
            has_scoped_readiness_gap = bool(
                scoped_readiness_ids & set(finding.concurrent_gap_assertion_ids)
            )
            unresolved_assertions = [
                item for item in unresolved_assertions
                if not (
                    has_scoped_readiness_gap
                    and item.subject_key.casefold().startswith("service.")
                    and "capacity" in item.subject_key.casefold()
                    and item.subject_key.casefold() != "service.quantified_scope_capacity"
                )
                and not (
                    has_scoped_readiness_gap
                    and item.subject_key.casefold() == "service.quantified_scope_capacity"
                )
            ]
        if requires_explicit_capacity_evidence(requirement) and has_documented_service_capacity(workspace, requirement):
            unresolved_assertions = [
                item for item in unresolved_assertions
                if not (item.subject_key.casefold().startswith("service.") and "capacity" in item.subject_key.casefold())
            ]
        if (
            requires_explicit_capacity_evidence(requirement)
            and not has_documented_service_capacity(workspace, requirement)
        ):
            capacity_assertions = [
                assertion for assertion in workspace.assertions
                if assertion.assertion_id in assertions
                and assertion.subject_key.casefold().startswith("service.")
                and "capacity" in assertion.subject_key.casefold()
            ]
            tender_specific_capacity = next(
                (item for item in capacity_assertions
                 if item.subject_key.casefold() == "service.tender_specific.delivery_capacity"),
                None,
            )
            # A single specific capacity response can be typed and reassessed.
            # Keep the older generic missing assertion in the knowledge base,
            # but avoid linking one free-text answer to multiple separate facts.
            unresolved_assertions = [
                item for item in unresolved_assertions
                if "capacity" not in item.subject_key.casefold()
            ]
            if tender_specific_capacity is not None:
                unresolved_assertions.append(tender_specific_capacity)
            else:
                unresolved_assertions.extend(
                    item for item in capacity_assertions if item not in unresolved_assertions
                )
        if requirement.kind == RequirementKind.SERVICE_SCOPE:
            source_mentions_staffing = bool(re.search(
                r"\b(?:fte|staffing|team size|team count|number of staff|headcount|personnel allocation)\b",
                " ".join([wording, *(quote.quote.casefold() for quote in requirement.source_quotes)]),
            ))
            if not source_mentions_staffing:
                # A service description is not a staffing request. Keep the
                # general readiness question but suppress unrelated FTE/team gaps.
                unresolved_assertions = [
                    item for item in unresolved_assertions
                    if not (
                        item.subject_key.casefold().startswith(("service.", "delivery."))
                        and any(term in item.subject_key.casefold()
                                for term in ("fte", "staff", "team_count", "headcount"))
                    )
                ]
        if is_reference:
            # Reference requirements are checked against the structured
            # reference inventory. Do not turn unrelated company gaps (for
            # example staffing or on-call facts) into reference questions.
            unresolved_assertions = []
        if is_third_country_condition:
            # Offer composition is a company-level fact. Avoid generic profile
            # questions that could invite personal-attribute or ownership inferences.
            unresolved_assertions = []

        unresolved_status = finding.status in {
            AssessmentStatus.INSUFFICIENT_EVIDENCE,
            AssessmentStatus.UNCLEAR_REQUIREMENT,
        }
        if unresolved_status and declaration_topic:
            declaration_ids = [
                item.assertion_id for item in unresolved_assertions
                if item.assertion_id in declaration_gap_assertion_ids(workspace, requirement)
            ]
            if declaration_ids:
                if declaration_topic == "personnel_qualification":
                    declaration_name = "personnel qualification declaration"
                    question_text = (
                        "Is the tender-specific personnel qualification declaration available or can it be prepared for submission? "
                        "Please provide the completed declaration for human review."
                    )
                    evidence_request = "Completed tender-specific personnel qualification declaration"
                else:
                    declaration_name = "liability insurance declaration"
                    question_text = (
                        "Is the tender-specific liability insurance declaration available or can it be prepared for submission? "
                        "Please provide that declaration for human review. Existing policy records are background only."
                    )
                    evidence_request = "Completed tender-specific liability insurance declaration"
                questions.append(CompanyQuestion(
                    question_id=stable_id("QCOMP", f"{requirement.requirement_id}:tender-declaration"),
                    text=question_text,
                    requirement_ids=[requirement.requirement_id],
                    evidence_gap_assertion_ids=declaration_ids,
                    recipient="company_representative",
                    reason=(
                        f"The source explicitly requires submission of a {declaration_name}, while the company profile has no "
                        "tender-specific declaration record. This asks about the document only and does not establish the underlying substantive qualification."
                    ),
                    requested_information=f"Availability or preparation status of the {declaration_name} required for this tender.",
                    requested_evidence=[evidence_request],
                    answer_status="open",
                    created_at=created_at,
                    company_assertion_ids=declaration_ids,
                ))
                unresolved_assertions = [
                    item for item in unresolved_assertions
                    if item.assertion_id not in declaration_ids
                ]

        readiness_ids = [
            item_id for item_id in service_readiness_assertion_ids(workspace, requirement)
            if item_id in finding.concurrent_gap_assertion_ids
        ]
        if (
            requirement.kind == RequirementKind.SERVICE_SCOPE
            and unresolved_status
            and readiness_ids
            and not has_documented_service_readiness(workspace, requirement)
        ):
            quantified_capacity = requires_explicit_capacity_evidence(requirement)
            questions.append(CompanyQuestion(
                question_id=stable_id("QCOMP", f"{requirement.requirement_id}:tender-specific-readiness"),
                text=(
                    f'For the service scope “{source_subject}”, please provide documented tender-specific delivery capacity, '
                    "if available, for human review."
                    if quantified_capacity else
                    f'For the service scope “{source_subject}”, can Teuto Business Systems deliver the described work after reviewing '
                    "the detailed specifications? Please identify known constraints."
                ),
                requirement_ids=[requirement.requirement_id],
                evidence_gap_assertion_ids=readiness_ids,
                recipient="company_representative",
                reason=(
                    "The documented portfolio supports service relevance, but tender-specific readiness is unconfirmed. "
                    "The source does not impose an unstated staffing, FTE, concurrency, service-level, or on-call threshold."
                ),
                requested_information=(
                    f'Documented delivery capacity for “{source_subject}”, if available, and known constraints.'
                    if quantified_capacity else
                    f'Whether Teuto Business Systems can undertake “{source_subject}” after reviewing the detailed specifications, '
                    "and any known constraints."
                ),
                requested_evidence=(
                    ["Documented capacity plan or equivalent company record"]
                    if quantified_capacity else
                    ["Tender-specific resource allocation record, if already available"]
                ),
                answer_status="open",
                created_at=created_at,
                company_assertion_ids=readiness_ids,
            ))
            unresolved_assertions = [
                item for item in unresolved_assertions
                if item.assertion_id not in readiness_ids
            ]

        # One question per missing assertion keeps response routing explicit.
        for assertion in unresolved_assertions:
            if finding.status not in {
                AssessmentStatus.INSUFFICIENT_EVIDENCE,
                AssessmentStatus.UNCLEAR_REQUIREMENT,
            }:
                continue
            capacity_gap = (
                requirement.kind.value == "service_scope"
                and assertion.subject_key.casefold().startswith("service.")
                and "capacity" in assertion.subject_key.casefold()
                and requires_explicit_capacity_evidence(requirement)
                and not has_documented_service_capacity(workspace, requirement)
            )
            general_readiness_gap = (
                requirement.kind == RequirementKind.SERVICE_SCOPE
                and not requires_explicit_capacity_evidence(requirement)
                and (
                    assertion.subject_key.casefold() == "service.quantified_scope_capacity"
                    or assertion.subject_key.casefold() == "delivery.tender_specific_resource_allocation"
                )
                and not has_documented_service_readiness(workspace, requirement)
            )
            documentary_gap = (
                requirement.kind in {
                    RequirementKind.ELIGIBILITY,
                    RequirementKind.SELECTION_CRITERION,
                    RequirementKind.SUBMISSION_CONDITION,
                }
                and _requires_documentary_evidence(requirement)
                and not is_insurance
                and assertion.fact.state in {InformationState.PRESENT, InformationState.EXPLICIT_NEGATIVE}
                and not _formal_assertion_support_is_adequate(
                    workspace, requirement, assertion.assertion_id
                )
            )
            if (
                assertion.fact.state not in {InformationState.MISSING, InformationState.UNKNOWN, InformationState.CONTRADICTORY}
                and not capacity_gap
                and not general_readiness_gap
                and not documentary_gap
            ):
                continue
            if requirement.kind.value == "service_scope" and not capacity_gap:
                subject = assertion.subject_key.casefold().replace("_", "-")
                unsupported_detail_markers = ("oncall", "on-call", "staffing", "team-count", "support-hours", "after-hours", "24-7")
                if any(marker in subject for marker in unsupported_detail_markers) and not any(
                    marker in wording for marker in unsupported_detail_markers
                ):
                    continue
            capacity_gap = (
                requirement.kind.value == "service_scope"
                and assertion.subject_key.casefold().startswith("service.")
                and "capacity" in assertion.subject_key.casefold()
                and requires_explicit_capacity_evidence(requirement)
            )
            questions.append(CompanyQuestion(
                question_id=stable_id("QCOMP", f"{requirement.requirement_id}:{assertion.assertion_id}"),
                text=(
                    "Please provide documented delivery capacity for the explicitly stated tender requirement, together with any known "
                    "constraints, for human review."
                    if capacity_gap
                else f'For the service scope “{source_subject}”, can Teuto Business Systems deliver the described work after reviewing the detailed specifications? Please identify known constraints.'
                if general_readiness_gap
                    else "Please provide supporting documentation for the stated company capability or experience."
                    if documentary_gap
                    else f"Please provide the missing information about {_readable_assertion_label(assertion.subject_key)}."
                ),
                requirement_ids=[requirement.requirement_id],
                evidence_gap_assertion_ids=[assertion.assertion_id],
                recipient="company_representative",
                reason=(
                    "The source states a quantified service requirement, but no documented company record establishes delivery capacity. "
                    "The request is limited to the source-stated demand and adds no staffing or numerical threshold."
                    if capacity_gap
                else "The documented service portfolio is relevant, but tender-specific delivery readiness is not yet recorded. This question adds no formal staffing, FTE, concurrency, SLA, or on-call condition."
                if general_readiness_gap
                    else "The tender asks for documentary support, while the linked company assertion is not supported at the required evidence level."
                    if documentary_gap
                    else "The assessment identified a material company-information gap for this requirement."
                ),
                requested_information=(
                    "Documented delivery capacity for the source-stated tender requirement, and any known constraints."
                    if capacity_gap else "Whether the company can undertake the described work after reviewing the detailed specifications, and any known constraints."
                    if general_readiness_gap else "A supporting company record for: " + assertion.statement
                    if documentary_gap else assertion.statement
                ),
                requested_evidence=(
                    ["Documented capacity plan or equivalent company record"]
                    if capacity_gap else
                    ["Resource-allocation information, if already available; a text answer remains self-reported"]
                    if general_readiness_gap else
                    ["Supporting company record"] if documentary_gap else []
                ),
                answer_status="open",
                created_at=created_at,
                company_assertion_ids=[assertion.assertion_id],
            ))

        formal_or_record_gap = finding.status in {
            AssessmentStatus.INSUFFICIENT_EVIDENCE,
            AssessmentStatus.UNCLEAR_REQUIREMENT,
        } and is_insurance and (
            declaration_topic is None or has_explicit_insurance_policy_details(requirement)
        )
        if formal_or_record_gap:
            missing_policy_fields: list[str] = []
            unresolved_text = " ".join(finding.unresolved_items).casefold()
            if "scope" in unresolved_text:
                missing_policy_fields.append("policy scope for the tendered activities")
            if "valid" in unresolved_text or "current" in unresolved_text:
                missing_policy_fields.append("the policy's current validity period")
            if not missing_policy_fields:
                continue
            for missing_field in missing_policy_fields:
                if "scope" in missing_field:
                    target = next((
                        item for item in workspace.assertions
                        if item.subject_key.casefold() == "formal.professional_liability_covered_activities"
                    ), None)
                    field_label = "covered activities"
                    evidence_label = "Insurance schedule or endorsement showing whether the tendered activities are covered"
                else:
                    target = next((
                        item for item in workspace.assertions
                        if item.subject_key.casefold() == "formal.professional_liability_valid_to"
                    ), None)
                    field_label = "current policy validity"
                    evidence_label = "Current insurance schedule or certificate showing the policy period"
                if target is None:
                    continue
                text = f"Please provide a current insurance record confirming {field_label} for the tendered work."
                questions.append(CompanyQuestion(
                    question_id=stable_id("QCOMP", f"{requirement.requirement_id}:insurance:{field_label}"),
                    text=text,
                    requirement_ids=[requirement.requirement_id],
                    evidence_gap_assertion_ids=[target.assertion_id],
                    recipient="company_representative",
                    reason=(
                        "Insurance existence is recorded separately from activity scope and policy validity; "
                        "the available record does not establish this specific detail for the assessed work."
                    ),
                    requested_information=text,
                    requested_evidence=[evidence_label],
                    answer_status="open",
                    created_at=created_at,
                    company_assertion_ids=[target.assertion_id],
                ))

        if is_third_country_condition:
            if not third_country_question_added:
                question_text = (
                    "Will the proposed offer include a bidder, subcontractor, or consortium member established in a third country? "
                    "If so, identify the entity's country of establishment and the public-procurement agreement basis relied on, "
                    "with supporting official records. This information is for human review only."
                )
                questions.append(CompanyQuestion(
                    question_id=stable_id("QCOMP", "third-country-offer-composition:" + ":".join(third_country_requirement_ids)),
                    text=question_text,
                    requirement_ids=third_country_requirement_ids,
                    evidence_gap_assertion_ids=[],
                    recipient="company_representative",
                    reason=(
                        "The source describes conditional provisions for third-country offer participants, but the proposed offer composition "
                        "and the basis claimed for any such entity are not established in the current structured company profile."
                    ),
                    requested_information=(
                        "Offer-participant composition and, only if relevant, the entity's country of establishment and the agreement basis claimed."
                    ),
                    requested_evidence=[
                        "Official entity or consortium records and documentation of any applicable public-procurement agreement basis, if relevant"
                    ],
                    answer_status="open",
                    created_at=created_at,
                    company_assertion_ids=[],
                ))
                third_country_question_added = True
            continue

        if (
            finding.status in {AssessmentStatus.INSUFFICIENT_EVIDENCE, AssessmentStatus.UNCLEAR_REQUIREMENT}
            and requirement.kind in {
                RequirementKind.ELIGIBILITY,
                RequirementKind.SELECTION_CRITERION,
                RequirementKind.SUBMISSION_CONDITION,
            }
            and _requires_documentary_evidence(requirement)
            and not is_insurance
            and not is_reference
            and not finding.company_assertion_ids
        ):
            questions.append(CompanyQuestion(
                question_id=stable_id("QCOMP", f"{requirement.requirement_id}:documentary-evidence"),
                text="Please identify any relevant company capability or experience and provide a supporting record, if available.",
                requirement_ids=[requirement.requirement_id],
                evidence_gap_assertion_ids=[],
                recipient="company_representative",
                reason="The tender requests documentary evidence, but no relevant company assertion was identified in the current profile.",
                requested_information="Relevant company capability or experience, if any.",
                requested_evidence=["Supporting company record, if available"],
                answer_status="open",
                created_at=created_at,
                company_assertion_ids=[],
            ))

    unresolved_reference_statuses = {
        AssessmentStatus.INSUFFICIENT_EVIDENCE,
        AssessmentStatus.UNCLEAR_REQUIREMENT,
    }
    for group in _reference_groups(workspace, result):
        if not any(finding.status in unresolved_reference_statuses for finding, _ in group):
            continue
        group_findings = [finding for finding, _ in group]
        group_requirements = [requirement for _, requirement in group]
        requirement_ids = list(dict.fromkeys(item.requirement_id for item in group_requirements))
        candidate_project_ids = {
            project_id for finding in group_findings for project_id in finding.reference_project_ids
        }
        metadata_gaps = _reference_metadata_gaps(
            workspace, group_requirements, candidate_project_ids
        )
        if candidate_project_ids:
            text = (
                "Which candidate reference projects, if any, are intended for submission and human comparability review against their existing supporting records?"
            )
        else:
            text = (
                "Which company reference projects, if any, should be considered for submission and human comparability review?"
            )
        if metadata_gaps:
            text += " For selected projects, provide supporting records only for these missing tender-required details: " + "; ".join(metadata_gaps) + "."
        reason = (
            "Reference count and date checks, semantic comparability, required metadata, and submission intent are distinct. "
            "The inventory does not record submission intent; comparability requires human review. "
            + ("Only missing required metadata is requested." if metadata_gaps else "Available required metadata is not requested again.")
        )
        questions.append(CompanyQuestion(
            question_id=stable_id("QCOMP", "reference-submission:" + ":".join(requirement_ids)),
            text=text,
            requirement_ids=requirement_ids,
            evidence_gap_assertion_ids=list(dict.fromkeys(
                item for finding in group_findings for item in finding.concurrent_gap_assertion_ids
            )),
            recipient="company_representative",
            reason=reason,
            requested_information=text,
            requested_evidence=(
                ["Supporting reference records for the selected projects and the listed missing fields"]
                if metadata_gaps else []
            ),
            answer_status="open",
            created_at=created_at,
            company_assertion_ids=list(dict.fromkeys(
                item for finding in group_findings for item in finding.company_assertion_ids
            )),
        ))

    # Merge identical asks from one excerpt into one question linked to every
    # affected requirement, so the same lot/document question is not repeated.
    deduplicated: dict[tuple[Any, ...], CompanyQuestion | TenderClarificationQuestion] = {}
    for question in questions:
        source_ids = (
            question.source_excerpt_ids
            if isinstance(question, TenderClarificationQuestion)
            else list(dict.fromkeys(
                excerpt_id
                for requirement_id in question.requirement_ids
                for excerpt_id in requirements[requirement_id].source_excerpt_ids
            ))
        )
        scope_specific_readiness = (
            isinstance(question, CompanyQuestion)
            and question.text.startswith("For the service scope “")
        )
        source_unit_keys = tuple(sorted(
            (quote.source_excerpt_id, quote.source_unit_id or quote.quote)
            for requirement_id in question.requirement_ids
            for quote in requirements[requirement_id].source_quotes
        )) if isinstance(question, CompanyQuestion) and not scope_specific_readiness else ()
        key = (
            question.category,
            question.recipient,
            question.text,
            () if scope_specific_readiness else tuple(sorted(source_ids)),
            source_unit_keys,
            question.reason,
            question.requested_information,
            tuple(question.requested_evidence),
        )
        previous = deduplicated.get(key)
        stable_question_id = stable_id("Q", repr(key))
        if previous is None:
            deduplicated[key] = question.model_copy(update={"question_id": stable_question_id})
            continue
        merged = {
            "question_id": stable_question_id,
            "requirement_ids": list(dict.fromkeys([*previous.requirement_ids, *question.requirement_ids])),
            "evidence_gap_assertion_ids": list(dict.fromkeys([
                *previous.evidence_gap_assertion_ids, *question.evidence_gap_assertion_ids
            ])),
        }
        if isinstance(previous, CompanyQuestion) and isinstance(question, CompanyQuestion):
            merged["company_assertion_ids"] = list(dict.fromkeys([
                *previous.company_assertion_ids, *question.company_assertion_ids
            ]))
        elif isinstance(previous, TenderClarificationQuestion) and isinstance(question, TenderClarificationQuestion):
            merged["source_excerpt_ids"] = list(dict.fromkeys([
                *previous.source_excerpt_ids, *question.source_excerpt_ids
            ]))
        deduplicated[key] = previous.model_copy(update=merged)
    questions = list(deduplicated.values())

    # Stable ID collisions for different questions remain a defect.
    ids = [item.question_id for item in questions]
    if len(ids) != len(set(ids)):
        raise ValueError("question generation produced duplicate stable IDs")
    return questions


def start_assessment_session(
    workspace: MVPWorkspace,
    result: QualificationResult,
    *,
    created_at: datetime | None = None,
) -> MVPWorkspace:
    """Attach revision 1 and routed questions; no question means direct human review."""
    if result.execution_status != "completed":
        raise ValueError("cannot start a session from an unsuccessful qualification result")
    if result.company_knowledge_identity is not None and result.company_knowledge_identity != workspace.company_knowledge_identity:
        raise ValueError("qualification result company knowledge version does not match the workspace")
    if result.assessment_identity is not None and result.assessment_identity != workspace.assessment_identity:
        raise ValueError("qualification result identity does not match the workspace")
    if result.company_knowledge_identity is None or result.assessment_identity is None:
        result = result.model_copy(update={
            "company_knowledge_identity": workspace.company_knowledge_identity,
            "assessment_identity": workspace.assessment_identity,
        })
    if workspace.sessions:
        raise ValueError("start_assessment_session expects a workspace without existing sessions")
    workspace = materialize_normalized_requirements(workspace, result.extracted_requirements)
    created_at = created_at or datetime.now(timezone.utc)
    questions = generate_questions(workspace, result, created_at=created_at)
    session = AssessmentSession(
        session_id=stable_id("SESSION", f"{workspace.tender.tender_id}:{workspace.company.company_id}:{workspace.assessment_identity or 'legacy'}"),
        tender_id=workspace.tender.tender_id,
        company_id=workspace.company.company_id,
        assessment_identity=workspace.assessment_identity,
        source_identity=workspace.tender.source_identity,
        questions=questions,
        review_path="clarification_required" if questions else "direct_human_review",
        responses=[],
        revisions=[AssessmentRevision(
            revision_id=stable_id("REV", f"{workspace.tender.tender_id}:1"),
            revision_number=1,
            created_at=created_at,
            reason="Initial qualification assessment.",
            response_ids=[],
            findings=[_as_session_finding(item, 1) for item in result.findings],
            result_snapshot=result.model_dump(mode="json"),
        )],
    )
    raw = workspace.model_dump(mode="python")
    raw["sessions"] = [session.model_dump(mode="python")]
    return MVPWorkspace.model_validate(raw)


def _apply_company_response(
    workspace: MVPWorkspace,
    question: CompanyQuestion,
    response: UserResponse,
    *,
    partial: bool,
) -> tuple[list[CompanyAssertion], list[str], list[str]]:
    """Add a scoped self-reported assertion without replacing existing company facts."""
    assertions = list(workspace.assertions)
    affected: list[str] = []

    # The shared declaration-gap assertion is only a signal that tender-specific
    # forms are absent. Never mutate it with an answer to one particular form.
    if len(question.requirement_ids) == 1:
        requirement = next((
            item for item in workspace.requirements
            if item.requirement_id == question.requirement_ids[0]
        ), None)
        assertion_map = {item.assertion_id: item for item in assertions}
        linked_generic_declaration = any(
            assertion_id in assertion_map
            and assertion_map[assertion_id].subject_key.casefold() == "formal.tender_specific_declarations"
            for assertion_id in question.company_assertion_ids
        )
        if (
            requirement is not None
            and is_explicit_declaration_submission(requirement)
            and linked_generic_declaration
        ):
            response_assertion_id = stable_id(
                "ASSERTRESP", f"{response.response_id}:{requirement.requirement_id}"
            )
            scoped_assertion = CompanyAssertion(
                assertion_id=response_assertion_id,
                subject_key=(
                    "formal.tender_specific_declaration_response."
                    + requirement.requirement_id
                ),
                statement=(
                    "Self-reported answer about the tender-specific declaration document for "
                    + requirement.requirement_id
                    + "."
                ),
                fact={"state": InformationState.PRESENT, "value": response.response_text},
                evidence_level=EvidenceLevel.SELF_REPORTED,
                provenance=response.provenance,
                evidence_ids=[response.evidence_record_id],
            )
            return [*assertions, scoped_assertion], [response_assertion_id], [response_assertion_id]

    if len(question.company_assertion_ids) != 1:
        return assertions, affected, []
    target_id = question.company_assertion_ids[0]
    for assertion in assertions:
        if assertion.assertion_id != target_id:
            continue
        response_value = _typed_company_response(assertion.subject_key, response.response_text)
        if response_value is None:
            # Preserve unparseable narrative as a scoped text observation; it
            # remains self-reported and cannot satisfy typed deterministic checks.
            response_value = response.response_text.strip()
        response_assertion_id = stable_id("ASSERTRESP", response.response_id)
        response_subject = assertion.subject_key
        requirement = next((
            item for item in workspace.requirements
            if item.requirement_id in question.requirement_ids
        ), None)
        is_historical_field = bool(
            requirement is not None
            and (
                is_historical_turnover_reporting(requirement)
                or is_historical_workforce_reporting(requirement)
                or is_subcontracting_information_requirement(requirement)
            )
        )
        if partial and is_historical_field:
            # Keep partial reporting visible to the model without letting it
            # satisfy the structured missing-information record.
            response_subject = assertion.subject_key + ".partial_response"
        response_assertion = CompanyAssertion(
            assertion_id=response_assertion_id,
            subject_key=response_subject,
            statement=f"Self-reported response concerning {assertion.subject_key}: {response.response_text}",
            fact={"state": InformationState.PRESENT, "value": response_value},
            evidence_level=EvidenceLevel.SELF_REPORTED,
            provenance=response.provenance,
            evidence_ids=[response.evidence_record_id],
        )
        affected.append(response_assertion_id)
        additions = [response_assertion]
        new_assertion_ids = [response_assertion_id]

        if response_subject == assertion.subject_key:
            evidence_by_id = {item.evidence_id: item for item in workspace.evidence_records}
            prior_present = [
                item for item in assertions
                if item.subject_key.casefold() == assertion.subject_key.casefold()
                and item.fact.state == InformationState.PRESENT
            ]
            observations: list[FactObservation] = []
            for prior in prior_present:
                for prior_evidence_id in prior.evidence_ids:
                    evidence_record = evidence_by_id.get(prior_evidence_id)
                    observations.append(FactObservation(
                        observation_id=stable_id("OBS", f"{prior.assertion_id}:{prior_evidence_id}"),
                        value=prior.fact.value,
                        evidence_id=prior_evidence_id,
                        provenance=evidence_record.provenance if evidence_record else prior.provenance,
                    ))
            observations.append(FactObservation(
                observation_id=stable_id("OBS", f"{response_assertion_id}:{response.evidence_record_id}"),
                value=response_value,
                evidence_id=response.evidence_record_id,
                provenance=response.provenance,
            ))
            if len({repr(item.value) for item in observations}) > 1:
                conflict_id = stable_id("ASSERT-CONFLICT", f"{assertion.subject_key}:{response.response_id}")
                additions.append(CompanyAssertion(
                    assertion_id=conflict_id,
                    subject_key=assertion.subject_key,
                    statement="Conflicting company-information observations are retained for human review.",
                    fact={"state": InformationState.CONTRADICTORY, "observations": observations},
                    evidence_level=EvidenceLevel.SELF_REPORTED,
                    provenance=response.provenance,
                    evidence_ids=list(dict.fromkeys(item.evidence_id for item in observations)),
                ))
                affected.append(conflict_id)
                new_assertion_ids.append(conflict_id)
        assertions.extend(additions)
        return assertions, affected, new_assertion_ids
    return assertions, affected, []


def _typed_company_response(subject_key: str, response_text: str) -> Any | None:
    """Parse only simple values whose type is explicit in the assertion subject.

    Unparseable numeric/date answers remain recorded as response evidence but
    are not distributed into company knowledge.
    """
    import re
    from datetime import date

    subject = subject_key.casefold()
    value = response_text.strip()
    if not value:
        return None
    if any(token in subject for token in ("employee_count", "_headcount", "_count", "reference_year")):
        match = re.fullmatch(r"(?:eur\s*)?([0-9][0-9 ,.]*)\s*(?:employees?|staff|people)?", value, re.IGNORECASE)
        if not match:
            return None
        digits = re.sub(r"[ ,. ]", "", match.group(1))
        return int(digits) if digits else None
    if subject.endswith("_eur") or subject.endswith("_eur_amount"):
        match = re.fullmatch(r"(?:eur\s*)?([0-9][0-9 ,.]*)", value, re.IGNORECASE)
        if not match:
            return None
        digits = re.sub(r"[ ,. ]", "", match.group(1))
        return int(digits) if digits else None
    if subject.endswith("_from") or subject.endswith("_to") or "valid_from" in subject or "valid_to" in subject:
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError:
            return None
    if subject.endswith("_held") or subject.endswith("_confirmed"):
        folded = value.casefold()
        if folded in {"yes", "true", "ja", "held", "confirmed"}:
            return True
        if folded in {"no", "false", "nein", "not held", "not confirmed"}:
            return False
        return None
    return value


def _record_unapplied_response(
    workspace: MVPWorkspace,
    session: AssessmentSession,
    updated_session: AssessmentSession,
    response: UserResponse,
    result: QualificationResult,
    reason: str,
) -> ReassessmentOutcome:
    """Retain an answer without implying that unsupported input changed the assessment."""
    revision_number = session.current_revision.revision_number + 1
    revision = AssessmentRevision(
        revision_id=stable_id("REV", f"{session.session_id}:{revision_number}"),
        revision_number=revision_number,
        created_at=response.recorded_at,
        reason="Response retained as self-reported; assessment inputs were unchanged and no model reassessment was run.",
        response_ids=[response.response_id],
        findings=[_as_session_finding(item, revision_number) for item in result.findings],
        result_snapshot=result.model_dump(mode="json"),
    )
    open_questions = [item for item in updated_session.questions if item.answer_status != "closed"]
    final_session = updated_session.model_copy(update={
        "review_path": "clarification_required" if open_questions else "direct_human_review",
        "revisions": [*updated_session.revisions, revision],
    })
    raw = workspace.model_dump(mode="python")
    raw["sessions"] = [final_session if item.session_id == session.session_id else item for item in workspace.sessions]
    final_workspace = MVPWorkspace.model_validate(raw)
    before = {item.requirement_id: item for item in session.current_revision.findings}
    after = {item.requirement_id: item for item in final_session.current_revision.findings}
    return ReassessmentOutcome(
        workspace=final_workspace,
        result=result,
        comparison={
            "status": "response_recorded_no_input_change",
            "response_id": response.response_id,
            "response_applied_to_assessment": False,
            "limitation": reason,
            "findings": [
                {
                    "requirement_id": requirement_id,
                    "affected_by_response": False,
                    "dependency_basis": reason,
                    "status_before": before.get(requirement_id).status.value if requirement_id in before else None,
                    "status_after": after.get(requirement_id).status.value if requirement_id in after else None,
                    "rationale_before": before.get(requirement_id).rationale if requirement_id in before else None,
                    "rationale_after": after.get(requirement_id).rationale if requirement_id in after else None,
                    "linked_evidence_ids_before": before.get(requirement_id).linked_evidence_ids if requirement_id in before else [],
                    "linked_evidence_ids_after": after.get(requirement_id).linked_evidence_ids if requirement_id in after else [],
                    "supporting_evidence_ids_before": before.get(requirement_id).supporting_evidence_ids if requirement_id in before else [],
                    "supporting_evidence_ids_after": after.get(requirement_id).supporting_evidence_ids if requirement_id in after else [],
                    "source_excerpt_ids_before": before.get(requirement_id).source_excerpt_ids if requirement_id in before else [],
                    "source_excerpt_ids_after": after.get(requirement_id).source_excerpt_ids if requirement_id in after else [],
                }
                for requirement_id in before.keys() | after.keys()
            ],
            "open_question_ids": [item.question_id for item in final_session.questions if item.answer_status != "closed"],
            "review_path": final_session.review_path,
            "revision_count": len(final_session.revisions),
        },
    )


def _affected_requirement_scope(
    workspace: MVPWorkspace,
    question: CompanyQuestion | TenderClarificationQuestion,
    previous_result: QualificationResult | None,
    changed_assertion_ids: list[str],
    response_evidence_id: str,
) -> tuple[set[str], dict[str, str]]:
    """Resolve direct and shared assertion, evidence, and reference dependencies."""
    all_requirement_ids = {item.requirement_id for item in workspace.requirements}
    if previous_result is None:
        return all_requirement_ids, {
            item: "Prior full finding snapshot is unavailable; all requirements are reassessed conservatively."
            for item in all_requirement_ids
        }
    previous_by_id = {item.requirement_id: item for item in previous_result.findings}
    if set(previous_by_id) != all_requirement_ids:
        return all_requirement_ids, {
            item: "Prior finding snapshot does not cover the current normalized requirement set; all are reassessed conservatively."
            for item in all_requirement_ids
        }

    direct_ids = set(question.requirement_ids)
    if not direct_ids or direct_ids - all_requirement_ids:
        return all_requirement_ids, {
            item: "Question-to-requirement dependency is uncertain; all requirements are reassessed conservatively."
            for item in all_requirement_ids
        }

    reasons = {item: "Directly linked to the answered question." for item in direct_ids}
    affected = set(direct_ids)
    if isinstance(question, TenderClarificationQuestion):
        # User interpretations are not authoritative tender text and create no
        # company evidence dependency. Reassess only its explicitly linked items.
        return affected, reasons

    assertions = {item.assertion_id: item for item in workspace.assertions}
    seed_assertions = set(question.company_assertion_ids) | set(question.evidence_gap_assertion_ids) | set(changed_assertion_ids)
    declaration_scoped_response = (
        len(direct_ids) == 1
        and any(
            assertion_id in assertions
            and assertions[assertion_id].subject_key.casefold()
            == "formal.tender_specific_declaration_response." + next(iter(direct_ids)).casefold()
            for assertion_id in changed_assertion_ids
        )
    )
    shared_declaration_ids = {
        assertion.assertion_id for assertion in assertions.values()
        if assertion.subject_key.casefold() == "formal.tender_specific_declarations"
    } if declaration_scoped_response else set()
    if shared_declaration_ids:
        seed_assertions -= shared_declaration_ids
    if seed_assertions - set(assertions):
        return all_requirement_ids, {
            item: "Response assertion dependency could not be resolved; all requirements are reassessed conservatively."
            for item in all_requirement_ids
        }

    related_assertions = set(seed_assertions)
    related_subjects = {assertions[item].subject_key for item in related_assertions}
    related_evidence = {response_evidence_id}
    related_projects: set[str] = set()
    for assertion_id in related_assertions:
        related_evidence.update(assertions[assertion_id].evidence_ids)
    for requirement_id in direct_ids:
        prior = previous_by_id[requirement_id]
        related_assertions.update(set(prior.company_assertion_ids) - shared_declaration_ids)
        related_evidence.update(prior.linked_evidence_ids)
        related_projects.update(prior.reference_project_ids)

    changed = True
    while changed:
        changed = False
        for assertion in workspace.assertions:
            if assertion.assertion_id in related_assertions:
                continue
            if assertion.subject_key in related_subjects or set(assertion.evidence_ids).intersection(related_evidence):
                related_assertions.add(assertion.assertion_id)
                related_subjects.add(assertion.subject_key)
                related_evidence.update(assertion.evidence_ids)
                changed = True
        for requirement_id, finding in previous_by_id.items():
            linked = (
                set(finding.company_assertion_ids).intersection(related_assertions)
                or set(finding.linked_evidence_ids).intersection(related_evidence)
                or set(finding.reference_project_ids).intersection(related_projects)
            )
            if linked and requirement_id not in affected:
                affected.add(requirement_id)
                reasons[requirement_id] = "Shares an assertion, evidence record, or selected reference dependency with the response."
                related_assertions.update(finding.company_assertion_ids)
                related_evidence.update(finding.linked_evidence_ids)
                related_projects.update(finding.reference_project_ids)
                changed = True

    # Include requirements whose deterministic semantic candidate scope admits
    # a changed assertion/reference even if an earlier model omitted that link.
    try:
        for requirement in workspace.requirements:
            candidate_assertions, candidate_projects = semantic_candidate_ids(workspace, requirement)
            intersects = (
                candidate_assertions.intersection(related_assertions)
                or candidate_projects.intersection(related_projects)
            )
            if intersects and requirement.requirement_id not in affected:
                affected.add(requirement.requirement_id)
                reasons[requirement.requirement_id] = "Deterministic candidate scope shares a changed assertion or reference."
    except (KeyError, TypeError, ValueError):
        return all_requirement_ids, {
            item: "Dependency resolution was uncertain; all requirements are reassessed conservatively."
            for item in all_requirement_ids
        }

    return affected, reasons


def _workspace_for_requirements(workspace: MVPWorkspace, requirement_ids: set[str]) -> MVPWorkspace:
    raw = workspace.model_dump(mode="python")
    raw["requirements"] = [item for item in workspace.requirements if item.requirement_id in requirement_ids]
    raw["constraints"] = [item for item in workspace.constraints if item.requirement_id in requirement_ids]
    raw["sessions"] = []
    return MVPWorkspace.model_validate(raw)


def _merge_reassessment_result(
    previous_result: QualificationResult,
    refreshed_result: QualificationResult,
    affected_requirement_ids: set[str],
    workspace: MVPWorkspace,
) -> QualificationResult:
    if previous_result.company_knowledge_identity != refreshed_result.company_knowledge_identity:
        raise RuntimeError("reassessment changed the company knowledge version")
    if previous_result.assessment_identity != refreshed_result.assessment_identity:
        raise RuntimeError("reassessment changed the assessment identity")
    if previous_result.company_knowledge_identity != workspace.company_knowledge_identity:
        raise RuntimeError("reassessment workspace uses a different company knowledge version")
    previous_findings = {item.requirement_id: item for item in previous_result.findings}
    refreshed_findings = {item.requirement_id: item for item in refreshed_result.findings}
    if set(refreshed_findings) != affected_requirement_ids:
        raise RuntimeError("reassessment output does not match its dependency scope")
    if set(previous_findings) != {item.requirement_id for item in workspace.requirements}:
        raise RuntimeError("previous finding snapshot does not match normalized requirements")
    merged_findings = [
        refreshed_findings[item.requirement_id]
        if item.requirement_id in affected_requirement_ids
        else previous_findings[item.requirement_id]
        for item in workspace.requirements
    ]

    previous_normalizations = [
        item for item in previous_result.semantic_normalizations
        if getattr(item, "requirement_id", None) not in affected_requirement_ids
    ]
    new_normalizations = list(refreshed_result.semantic_normalizations)
    limitations = list(dict.fromkeys([*previous_result.limitations, *refreshed_result.limitations]))
    return refreshed_result.model_copy(update={
        "workflow_version": previous_result.workflow_version,
        "tender_id": previous_result.tender_id,
        "notice_id": previous_result.notice_id,
        "assessment_reference_date": previous_result.assessment_reference_date,
        "deadline_assessment": previous_result.deadline_assessment,
        "extracted_requirements": previous_result.extracted_requirements,
        "extraction_diagnostics": previous_result.extraction_diagnostics,
        "semantic_normalizations": [*previous_normalizations, *new_normalizations],
        "findings": merged_findings,
        "limitations": limitations,
        "execution_status": "completed",
        "error": None,
        "human_review_required": True,
    })


def record_response_and_reassess(
    workspace: MVPWorkspace,
    *,
    session_id: str,
    question_id: str,
    response_text: str,
    responder_role: str,
    provider: QualificationProvider,
    capture_semantic: Callable[[SemanticAssessmentOutput], None] | None = None,
    recorded_at: datetime | None = None,
    partial: bool = False,
    synthetic_response: bool | None = None,
) -> ReassessmentOutcome:
    """Record a self-reported response and reassess using stored requirements only."""
    recorded_at = recorded_at or datetime.now(timezone.utc)
    session = next((item for item in workspace.sessions if item.session_id == session_id), None)
    if session is None:
        raise ValueError("assessment session not found")
    question = next((item for item in session.questions if item.question_id == question_id), None)
    if question is None:
        raise ValueError("question not found in assessment session")

    response_id = stable_id("RESP", f"{session_id}:{question_id}:{len(session.responses) + 1}:{recorded_at.isoformat()}")
    evidence_id = stable_id("EVID-RESP", response_id)
    response = UserResponse(
        response_id=response_id,
        question_id=question_id,
        response_text=response_text,
        responder_role=responder_role,
        recorded_at=recorded_at,
        provenance=Provenance(source_kind=SourceKind.USER_RESPONSE, source_id=response_id, recorded_at=recorded_at),
        evidence_record_id=evidence_id,
        synthetic=(
            synthetic_response
            if synthetic_response is not None
            else workspace.data_classification == "synthetic" and workspace.company.synthetic
        ),
    )

    evidence_records = [*workspace.evidence_records, response.as_evidence_record()]
    assertions = list(workspace.assertions)
    company_assertion_ids = list(workspace.company.assertion_ids)
    changed_assertions: list[str] = []
    answer_status = "partially_answered" if partial else "answered"
    if isinstance(question, CompanyQuestion):
        assertions, changed_assertions, new_assertion_ids = _apply_company_response(
            workspace, question, response, partial=partial
        )
        company_assertion_ids.extend(new_assertion_ids)
        # Responses to requests for documentary records remain partial until an
        # artifact is separately supplied and reviewed; this service accepts text only.
        if question.requested_evidence:
            answer_status = "partially_answered"
    else:
        # A user's interpretation of the tender is recorded, never promoted to a
        # tender source excerpt or authoritative clarification.
        answer_status = "pending_authority_verification"

    if not changed_assertions and isinstance(question, CompanyQuestion):
        answer_status = "partially_answered"

    updated_question = question.model_copy(update={"answer_status": answer_status})
    questions = [updated_question if item.question_id == question_id else item for item in session.questions]
    updated_session = session.model_copy(update={
        "questions": questions,
        "responses": [*session.responses, response],
    })
    raw = workspace.model_dump(mode="python")
    raw["evidence_records"] = evidence_records
    raw["assertions"] = assertions
    raw["sessions"] = [updated_session if item.session_id == session_id else item for item in workspace.sessions]
    raw["company"]["assertion_ids"] = company_assertion_ids
    responded_workspace = MVPWorkspace.model_validate(raw)

    try:
        previous_result = QualificationResult.model_validate(session.current_revision.result_snapshot)
        if previous_result.execution_status != "completed":
            previous_result = None
    except (TypeError, ValueError):
        previous_result = None
    if not changed_assertions:
        if previous_result is None:
            raise ValueError(
                "This response cannot be reassessed because it does not update a supported assessment input and no completed prior result is available."
            )
        limitation = (
            "A tender clarification response is an unverified user interpretation; it is retained for review but does not change authoritative tender input."
            if isinstance(question, TenderClarificationQuestion)
            else "This question is linked to zero or multiple company assertions, or the answer is partial; free text is retained as self-reported but is not mapped into company knowledge."
        )
        return _record_unapplied_response(
            responded_workspace, session, updated_session, response, previous_result, limitation
        )
    affected_requirement_ids, dependency_reasons = _affected_requirement_scope(
        responded_workspace,
        question,
        previous_result,
        changed_assertions,
        evidence_id,
    )

    # The graph receives only affected, previously normalized requirements.
    semantic_workspace = _workspace_for_requirements(
        responded_workspace.model_copy(update={"sessions": []}),
        affected_requirement_ids,
    )
    refreshed_result = run_qualification(
        semantic_workspace,
        provider,
        reuse_normalized_requirements=True,
        capture_semantic=capture_semantic,
    )
    if refreshed_result.execution_status != "completed":
        return ReassessmentOutcome(
            workspace=responded_workspace,
            result=refreshed_result,
            comparison={"status": "reassessment_failed", "response_id": response_id},
        )
    if len(refreshed_result.extracted_requirements) != len(semantic_workspace.requirements) or any(
        normalized.kind != materialized.kind
        or normalized.statement != materialized.statement
        or [item.model_dump() for item in normalized.source_quotes]
        != [item.model_dump() for item in materialized.source_quotes]
        for normalized, materialized in zip(refreshed_result.extracted_requirements, semantic_workspace.requirements)
    ):
        raise RuntimeError("reassessment changed the normalized requirement set")

    if previous_result is None:
        result = refreshed_result
    else:
        result = _merge_reassessment_result(
            previous_result,
            refreshed_result,
            affected_requirement_ids,
            responded_workspace,
        )

    new_revision_number = session.current_revision.revision_number + 1
    new_revision = AssessmentRevision(
        revision_id=stable_id("REV", f"{session.session_id}:{new_revision_number}"),
        revision_number=new_revision_number,
        created_at=recorded_at,
        reason=(
            f"Reassessed {len(affected_requirement_ids)} of {len(workspace.requirements)} requirements "
            f"after response {response_id}; stored normalized requirements were reused."
        ),
        response_ids=[response_id],
        findings=[_as_session_finding(item, new_revision_number) for item in result.findings],
        result_snapshot=result.model_dump(mode="json"),
    )
    generated = generate_questions(responded_workspace, result, created_at=recorded_at)
    old_questions = {item.question_id: item for item in updated_session.questions}
    merged_questions = []
    generated_ids = {item.question_id for item in generated}
    for item in generated:
        prior = old_questions.get(item.question_id)
        merged_questions.append(prior if prior is not None else item)
    for item in updated_session.questions:
        if item.question_id not in generated_ids:
            merged_questions.append(item.model_copy(update={"answer_status": "closed"}))
    final_session = updated_session.model_copy(update={
        "questions": merged_questions,
        "review_path": "clarification_required" if any(
            item.answer_status != "closed" for item in merged_questions
        ) else "direct_human_review",
        "revisions": [*updated_session.revisions, new_revision],
    })
    final_raw = responded_workspace.model_dump(mode="python")
    final_raw["sessions"] = [final_session if item.session_id == session_id else item for item in responded_workspace.sessions]
    final_workspace = MVPWorkspace.model_validate(final_raw)
    before = {item.requirement_id: item for item in session.current_revision.findings}
    after = {item.requirement_id: item for item in new_revision.findings}
    evidence_levels = {item.evidence_id: item.evidence_level.value for item in final_workspace.evidence_records}
    before_evidence_levels = {item.evidence_id: item.evidence_level.value for item in workspace.evidence_records}
    changes = []
    for requirement_id in before.keys() | after.keys():
        old = before.get(requirement_id)
        new = after.get(requirement_id)
        changes.append({
            "requirement_id": requirement_id,
            "affected_by_response": requirement_id in affected_requirement_ids,
            "dependency_basis": dependency_reasons.get(requirement_id, "No dependency found; prior finding preserved."),
            "status_before": old.status.value if old else None,
            "status_after": new.status.value if new else None,
            "rationale_before": old.rationale if old else None,
            "linked_evidence_ids_before": old.linked_evidence_ids if old else [],
            "linked_evidence_ids_after": new.linked_evidence_ids if new else [],
            "supporting_evidence_ids_before": old.supporting_evidence_ids if old else [],
            "supporting_evidence_ids_after": new.supporting_evidence_ids if new else [],
            "source_excerpt_ids_before": old.source_excerpt_ids if old else [],
            "source_excerpt_ids_after": new.source_excerpt_ids if new else [],
            "linked_evidence_levels_before": sorted({
                before_evidence_levels[item] for item in (old.linked_evidence_ids if old else []) if item in before_evidence_levels
            }),
            "linked_evidence_levels_after": sorted({
                evidence_levels[item] for item in (new.linked_evidence_ids if new else []) if item in evidence_levels
            }),
            "rationale_after": new.rationale if new else None,
        })
    return ReassessmentOutcome(
        workspace=final_workspace,
        result=result,
        comparison={
            "status": "completed",
            "response_id": response_id,
            "changed_assertion_ids": changed_assertions,
            "findings": changes,
            "open_question_ids": [
                item.question_id for item in final_session.questions if item.answer_status != "closed"
            ],
            "review_path": final_session.review_path,
        },
    )


def record_human_review(
    workspace: MVPWorkspace,
    *,
    session_id: str,
    reviewer_role: str,
    note: str,
    business_decision: str | None = None,
    synthetic_demonstration: bool = False,
    recorded_at: datetime | None = None,
) -> tuple[MVPWorkspace, HumanReviewRecord]:
    """Record human review while allowing open questions to remain unresolved."""
    allowed_decisions = {
        "proceed_with_tender_preparation",
        "defer_pending_clarification",
        "do_not_pursue_opportunity",
    }
    if business_decision not in allowed_decisions:
        raise ValueError("an explicit human business decision is required")
    session = next((item for item in workspace.sessions if item.session_id == session_id), None)
    if session is None:
        raise ValueError("assessment session not found")
    try:
        result = QualificationResult.model_validate(session.current_revision.result_snapshot)
    except (TypeError, ValueError):
        raise ValueError("human review requires a saved assessment result") from None
    if result.execution_status != "completed":
        raise ValueError("human review requires a completed qualification result")

    open_question_ids = [
        item.question_id for item in session.questions if item.answer_status != "closed"
    ]
    outcome = (
        "completed_with_open_questions"
        if open_question_ids else "completed_no_open_questions"
    )
    timestamp = recorded_at or datetime.now(timezone.utc)
    review = HumanReviewRecord(
        review_id=stable_id(
            "HREVIEW",
            f"{session.session_id}:{session.current_revision.revision_id}:{timestamp.isoformat()}:{len(session.human_reviews) + 1}",
        ),
        reviewed_revision_id=session.current_revision.revision_id,
        reviewer_role=reviewer_role,
        recorded_at=timestamp,
        outcome=outcome,
        business_decision=business_decision,
        unresolved_question_ids=open_question_ids,
        note=note,
        synthetic_demonstration=synthetic_demonstration,
    )
    updated_session = session.model_copy(update={"human_reviews": [*session.human_reviews, review]})
    raw = workspace.model_dump(mode="python")
    raw["sessions"] = [
        updated_session if item.session_id == session_id else item
        for item in workspace.sessions
    ]
    return MVPWorkspace.model_validate(raw), review
