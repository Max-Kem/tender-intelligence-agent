"""Deterministic, revision-bound local Opportunity Decision Report rendering."""

from __future__ import annotations

from html import escape
import re
from datetime import date, datetime, time
from typing import Any

from .engine.schemas import QualificationResult
from .models import AssessmentRevision, AssessmentStatus, MVPWorkspace, RequirementKind


_DECISION_LABELS = {
    "proceed_with_tender_preparation": "Proceed with further tender preparation",
    "defer_pending_clarification": "Defer pending clarification",
    "do_not_pursue_opportunity": "Do not pursue this opportunity",
}
_STATUS_LABELS = {
    AssessmentStatus.SUPPORTED_MATCH: "Supported match",
    AssessmentStatus.CONFIRMED_GAP: "Confirmed gap",
    AssessmentStatus.INSUFFICIENT_EVIDENCE: "Insufficient evidence",
    AssessmentStatus.UNCLEAR_REQUIREMENT: "Unclear requirement",
}


def _management_implications(result: QualificationResult) -> list[str]:
    """Translate finding counts into bounded business meaning without scoring."""
    requirement_kinds = {item.requirement_id: item.kind for item in result.extracted_requirements}
    findings = [
        item for item in result.findings
        if requirement_kinds.get(item.requirement_id) != RequirementKind.SERVICE_SCOPE
    ]
    counts = {status: 0 for status in AssessmentStatus}
    for finding in findings:
        counts[finding.status] += 1
    requirements = {item.requirement_id: item for item in result.extracted_requirements}
    mandatory_gaps = [
        item for item in findings
        if item.status == AssessmentStatus.CONFIRMED_GAP
        and requirements.get(item.requirement_id) is not None
        and requirements[item.requirement_id].mandatory is True
    ]
    implications = []
    if mandatory_gaps:
        implications.append(
            f"{len(mandatory_gaps)} explicitly mandatory item(s) have a confirmed evidence gap and need human review before further preparation."
        )
    elif counts[AssessmentStatus.CONFIRMED_GAP]:
        implications.append(
            f"{counts[AssessmentStatus.CONFIRMED_GAP]} confirmed gap(s) were recorded; their formal applicability should be reviewed before treating them as blockers."
        )
    else:
        implications.append("No confirmed gap was recorded; this does not establish eligibility.")
    if counts[AssessmentStatus.INSUFFICIENT_EVIDENCE]:
        implications.append(
            f"{counts[AssessmentStatus.INSUFFICIENT_EVIDENCE]} item(s) lack sufficient company evidence; missing information remains unresolved rather than treated as failure."
        )
    if counts[AssessmentStatus.UNCLEAR_REQUIREMENT]:
        implications.append(
            f"{counts[AssessmentStatus.UNCLEAR_REQUIREMENT]} item(s) have unclear source meaning or applicability and require review."
        )
    if counts[AssessmentStatus.SUPPORTED_MATCH]:
        implications.append(
            f"{counts[AssessmentStatus.SUPPORTED_MATCH]} item(s) are supported by the supplied evidence for this assessment only, not certified as eligible."
        )
    return implications


def opportunity_decision_summary(
    workspace: MVPWorkspace,
    result: QualificationResult,
    session: Any | None = None,
    review: Any | None = None,
) -> dict[str, Any]:
    """Derive an executive-readable summary from the validated current assessment."""
    if result.execution_status != "completed":
        raise ValueError("a completed assessment is required for an opportunity summary")
    requirement_by_id = {item.requirement_id: item for item in result.extracted_requirements}
    service_findings = [
        item for item in result.findings
        if requirement_by_id.get(item.requirement_id) is not None
        and requirement_by_id[item.requirement_id].kind == RequirementKind.SERVICE_SCOPE
    ]
    formal_findings = [
        item for item in result.findings
        if requirement_by_id.get(item.requirement_id) is not None
        and requirement_by_id[item.requirement_id].kind != RequirementKind.SERVICE_SCOPE
    ]
    if service_findings:
        direct = sum(item.service_relevance == "direct" for item in service_findings)
        partial = sum(item.service_relevance == "partial" for item in service_findings)
        irrelevant = sum(item.service_relevance == "none" for item in service_findings)
        if direct or partial:
            relevance = f"Direct or partial portfolio alignment is recorded for {direct + partial} of {len(service_findings)} service descriptions."
        elif irrelevant == len(service_findings):
            relevance = "The assessed service descriptions are not recorded as relevant to the current portfolio."
        else:
            relevance = "Portfolio relevance remains unclear in the supplied assessment."
    else:
        relevance = "No separate service-description assessment was recorded."

    supported = sum(item.delivery_capability == "supported" for item in formal_findings)
    mismatches = sum(item.delivery_capability == "documented_mismatch" for item in formal_findings)
    if not formal_findings:
        readiness = "No formal qualification requirements were available for a delivery-readiness assessment."
    else:
        unresolved_readiness = len(formal_findings) - supported - mismatches
        readiness = (
            f"Supplied information is marked supported for {supported}, records a documented mismatch for {mismatches}, "
            f"and leaves {unresolved_readiness} of {len(formal_findings)} assessed tender requirements unconfirmed. "
            "This is not an eligibility determination."
        )

    candidate_ids = list(dict.fromkeys(
        project_id for finding in formal_findings for project_id in finding.reference_project_ids
    ))
    projects_by_id = {item.project_id: item for item in workspace.reference_inventory.projects}
    candidate_labels = [projects_by_id[item].label for item in candidate_ids if item in projects_by_id]
    requirement_by_id = {item.requirement_id: item for item in result.extracted_requirements}
    confirmed_gaps = [
        item for item in formal_findings
        if item.status == AssessmentStatus.CONFIRMED_GAP
        and requirement_by_id[item.requirement_id].mandatory is True
    ]
    other_confirmed_gaps = [
        item for item in formal_findings
        if item.status == AssessmentStatus.CONFIRMED_GAP
        and requirement_by_id[item.requirement_id].mandatory is not True
    ]
    unresolved = [
        item for item in formal_findings
        if item.status in {AssessmentStatus.INSUFFICIENT_EVIDENCE, AssessmentStatus.UNCLEAR_REQUIREMENT}
    ]
    responses = list(getattr(session, "responses", []))
    questions_by_id = {
        item.question_id: item for item in getattr(session, "questions", [])
    }
    response_summaries = [
        {
            "category": "Company response" if questions_by_id.get(item.question_id) is not None
            and questions_by_id[item.question_id].category == "company_question"
            else "Internal tender interpretation",
            "text": item.response_text,
            "evidence_level": item.evidence_level.value,
        }
        for item in responses
    ]
    open_questions = [
        item for item in getattr(session, "questions", []) if item.answer_status != "closed"
    ]
    next_action = suggested_next_action(workspace, result, session)
    current_review = review
    if current_review is None and session is not None:
        current_review = next((
            item for item in reversed(session.human_reviews)
            if item.reviewed_revision_id == session.current_revision.revision_id
        ), None)
    return {
        "notice_id": workspace.tender.notice_id,
        "title": workspace.tender.title,
        "source_mode": (
            workspace.tender.retrieval.source_mode if workspace.tender.retrieval
            else "synthetic" if workspace.data_classification == "synthetic"
            else "source mode not recorded"
        ),
        "service_scope_count": len(service_findings),
        "portfolio_relevance": relevance,
        "formal_requirement_count": len(formal_findings),
        "delivery_readiness": readiness,
        "potential_reference_candidates": candidate_labels,
        "confirmed_mandatory_gaps": [item.requirement for item in confirmed_gaps],
        "other_confirmed_gaps": [item.requirement for item in other_confirmed_gaps],
        "unresolved_count": len(unresolved),
        "responses_received": len(responses),
        "response_summaries": response_summaries,
        "open_questions": len(open_questions),
        "next_action": next_action,
        "human_decision": current_review.business_decision if current_review else None,
        "human_rationale": current_review.note if current_review else None,
        "review_role": current_review.reviewer_role if current_review else None,
    }


def _validated_revision_result(revision: AssessmentRevision, assessment_identity: str | None) -> QualificationResult:
    """Load a complete revision snapshot and verify it belongs to this assessment."""
    try:
        # Revalidation is deliberate: report history must come from the complete
        # result envelope, because AssessmentFinding omits reference-candidate data.
        checked_revision = AssessmentRevision.model_validate(revision.model_dump(mode="python"))
        if not checked_revision.result_snapshot:
            raise ValueError("missing result snapshot")
        snapshot = QualificationResult.model_validate(checked_revision.result_snapshot)
    except Exception as exc:
        raise ValueError("assessment history contains an incomplete or invalid revision snapshot") from exc
    if snapshot.execution_status != "completed" or snapshot.assessment_identity != assessment_identity:
        raise ValueError("assessment history contains a mismatched revision snapshot")
    return snapshot


def _display_ids(ids: list[str], labels: dict[str, str]) -> str:
    if not ids:
        return "none"
    return ", ".join(_e(labels.get(identifier, identifier)) for identifier in ids)


def suggested_next_action(
    workspace: MVPWorkspace,
    result: QualificationResult,
    session: Any | None = None,
) -> dict[str, Any]:
    """Suggest a procedural next step from explicit findings and source coverage."""
    if result.execution_status != "completed":
        raise ValueError("a completed assessment is required for a next-step suggestion")

    requirements = {item.requirement_id: item for item in result.extracted_requirements}
    open_questions = [
        item for item in getattr(session, "questions", [])
        if item.answer_status != "closed"
    ]
    material_gaps = [
        item for item in result.findings
        if item.status == AssessmentStatus.CONFIRMED_GAP
        and requirements.get(item.requirement_id) is not None
        and requirements[item.requirement_id].mandatory is True
    ]
    unresolved = [
        item for item in result.findings
        if item.status in {
            AssessmentStatus.INSUFFICIENT_EVIDENCE,
            AssessmentStatus.UNCLEAR_REQUIREMENT,
        }
    ]
    coverage = workspace.tender.source_coverage
    incomplete_source = (
        coverage.status.value != "complete"
        or bool(coverage.missing_fields)
        or bool(coverage.not_reviewed_sections)
    )

    if material_gaps:
        return {
            "action": "Review confirmed material gaps before proceeding",
            "reasons": [
                f"A mandatory source-linked finding is a confirmed gap: {item.requirement[:260]}"
                for item in material_gaps
            ],
            "boundary": "Procedural guidance only; this is not a legal eligibility conclusion or bid decision.",
        }
    if not result.findings:
        return {
            "action": "Manual review required before deciding next steps",
            "reasons": ["No assessable requirements were identified in the supplied material."],
            "boundary": "An empty assessment is not evidence of eligibility.",
        }
    if incomplete_source:
        reasons = ["The supplied tender source is incomplete or has sections not reviewed."]
        if coverage.note:
            reasons.append(coverage.note)
        return {
            "action": "Review the source limitations before proceeding",
            "reasons": reasons,
            "boundary": "Incomplete source coverage cannot establish unconditional eligibility.",
        }
    if unresolved or open_questions:
        reasons = [
            f"{len(unresolved)} finding(s) remain unclear or lack sufficient company evidence."
        ]
        if open_questions:
            reasons.append(f"{len(open_questions)} clarification or company question(s) remain open.")
        return {
            "action": "Continue qualification and clarify outstanding items",
            "reasons": reasons,
            "boundary": "Unknown information remains unresolved and is not treated as failure or approval.",
        }
    if result.findings and all(
        item.service_relevance in {"none", "not_applicable"}
        and item.delivery_capability in {"documented_mismatch", "not_applicable"}
        for item in result.findings
    ):
        return {
            "action": "Consider deprioritizing the opportunity after human review",
            "reasons": ["The supplied findings do not establish relevant service capability for the assessed requirements."],
            "boundary": "This is not an autonomous bid/no-bid decision.",
        }
    return {
        "action": "Proceed with further tender preparation",
        "reasons": ["No unresolved findings or open questions were identified in the supplied assessment."],
        "boundary": "This does not authorize a bid or certify formal eligibility.",
    }


def _e(value: Any) -> str:
    text = "" if value is None else str(value)
    text = re.sub(
        r"(?i)\b(?:OPENAI_API_KEY|LANGSMITH_API_KEY|LANGCHAIN_API_KEY|API_KEY)\s*[:=]\s*[^\s,;]+",
        "[credential omitted]",
        text,
    )
    text = re.sub(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{16,}\b", "[credential omitted]", text)
    text = re.sub(
        r"(?<![\w])[A-Za-z]:\\(?:[^\\/:*?\"<>|\r\n]+\\)*[^\\/:*?\"<>|\r\n]*",
        "[local path omitted]",
        text,
    )
    text = re.sub(r"(?<![\w])/(?:Users|home|tmp|private|var/tmp)/[^\s<>\"']+", "[local path omitted]", text)
    return escape(text, quote=True)


def _numbered(items: list[str], empty: str) -> str:
    if not items:
        return f"<p>{_e(empty)}</p>"
    list_items = [
        item if item.lstrip().lower().startswith("<li>") else f"<li>{item}</li>"
        for item in items
    ]
    return "<ol>" + "".join(list_items) + "</ol>"


def _source_url(workspace: MVPWorkspace, source_record: Any | None) -> str | None:
    candidates = [
        getattr(source_record, "source_url", None),
        workspace.tender.source_identity.source_url if workspace.tender.source_identity else None,
    ]
    for excerpt in workspace.tender.source_excerpts:
        candidates.append(excerpt.provenance.locator)
    for candidate in candidates:
        if isinstance(candidate, str) and candidate.startswith(("https://", "http://")):
            return candidate
    return None


def _read(value: Any, field: str, default: Any = None) -> Any:
    return value.get(field, default) if isinstance(value, dict) else getattr(value, field, default)


def _split_observed_offset(value: Any) -> tuple[str, str | None]:
    raw = str(value or "").strip()
    match = re.search(r"(Z|[+-]\d{2}:?\d{2})$", raw, re.IGNORECASE)
    if not match:
        return raw, None
    zone = match.group(1)
    if zone.upper() == "Z":
        zone = "+00:00"
    elif re.fullmatch(r"[+-]\d{4}", zone):
        zone = f"{zone[:3]}:{zone[3:]}"
    return raw[:match.start()], zone


def _format_observed_date(value: Any) -> str:
    if not value:
        return "Date not parsed"
    try:
        date_value, _ = _split_observed_offset(value)
        return date.fromisoformat(date_value).strftime("%d %B %Y")
    except (TypeError, ValueError):
        return str(value)


def _format_observed_datetime(value: Any, time_value: Any = None, timezone_value: Any = None) -> tuple[str, str, str, str]:
    label = _format_observed_date(value)
    _, date_offset = _split_observed_offset(value)
    raw_time, time_offset = _split_observed_offset(time_value) if time_value else ("", None)
    parsed_time: str | None = None
    if time_value:
        try:
            parsed_time = time.fromisoformat(raw_time).strftime("%H:%M")
        except ValueError:
            parsed_time = str(time_value)
        label += f", {parsed_time}"
    explicit_zone = str(timezone_value).strip() if timezone_value else (time_offset or date_offset)
    if explicit_zone:
        if explicit_zone.upper() == "Z":
            explicit_zone = "UTC"
        elif re.fullmatch(r"[+-]\d{2}:?\d{2}", explicit_zone):
            if len(explicit_zone) == 5:
                explicit_zone = f"{explicit_zone[:3]}:{explicit_zone[3:]}"
            explicit_zone = f"UTC{explicit_zone}"
        label += f" {explicit_zone}"
    date_raw, _ = _split_observed_offset(value)
    try:
        date.fromisoformat(date_raw)
        date_valid = True
    except ValueError:
        date_valid = False
    if date_valid and parsed_time is not None and explicit_zone:
        precision = "date and time with explicit timezone"
    elif date_valid and parsed_time is not None:
        precision = "date and time; timezone not stated"
    elif date_valid:
        precision = "date only"
    else:
        precision = "unparseable"
    return label, precision, date_raw, parsed_time or ""


def deadline_presentation(workspace: MVPWorkspace, source_record: Any | None = None) -> dict[str, Any]:
    """Present normalized deadline data separately from source observations and applicability."""
    deadline = workspace.tender.submission_deadline
    excerpts = {item.excerpt_id: item for item in workspace.tender.source_excerpts}
    deadline_excerpt = excerpts.get(deadline.source_excerpt_id) if deadline.source_excerpt_id else None
    scope = deadline_excerpt.requirement_lot_applicability if deadline_excerpt else None
    confirmed = bool(
        deadline.precision.value != "unknown"
        and workspace.tender.lot_applicability.status.value == "confirmed"
        and scope is not None
        and scope.status.value == "confirmed"
        and scope.lot_id == workspace.tender.lot_applicability.lot_id
    )
    if deadline.precision.value == "date_only" and deadline.date_value:
        value = deadline.date_value.strftime("%d %B %Y")
    elif deadline.precision.value == "date_time" and deadline.datetime_value:
        moment = deadline.datetime_value
        value = moment.strftime("%d %B %Y, %H:%M")
        offset = moment.strftime("%z")
        if offset:
            value += f" UTC{offset[:3]}:{offset[3:]}"
    else:
        value = ""

    grouped: dict[tuple[Any, ...], dict[str, Any]] = {}
    observations = getattr(source_record, "deadline_observations", []) if source_record is not None else []
    unassociated_times = list(dict.fromkeys(
        str(value) for value in getattr(source_record, "unassociated_deadline_times", [])
        if value not in (None, "")
    )) if source_record is not None else []
    for item in observations:
        date_value = _read(item, "date_value")
        time_value = _read(item, "time_value")
        timezone_value = _read(item, "timezone")
        precision = _read(item, "precision_observed", "unparseable")
        applicability = _read(item, "lot_applicability", "unmapped")
        note = _read(item, "note", "")
        display, inferred_precision, normalized_date, normalized_time = _format_observed_datetime(
            date_value, time_value, timezone_value,
        )
        effective_timezone = timezone_value or _split_observed_offset(time_value)[1] or _split_observed_offset(date_value)[1]
        key = (normalized_date, normalized_time, effective_timezone, applicability, note)
        group = grouped.setdefault(key, {
            "display": display,
            "precision": inferred_precision if inferred_precision != "unparseable" else str(precision).replace("_", " "),
            "applicability": str(applicability).replace("_", " "),
            "note": note,
            "raw_values": [],
            "sources": [],
        })
        raw_value = {"date": date_value, "time": time_value, "timezone": timezone_value}
        if raw_value not in group["raw_values"]:
            group["raw_values"].append(raw_value)
        source = {
            "field": _read(item, "source_field", "source field unavailable"),
            "locator": _read(item, "source_locator"),
            "item_index": _read(item, "source_item_index"),
        }
        if source not in group["sources"]:
            group["sources"].append(source)

    observation_rows = list(grouped.values())
    if value:
        label = "Confirmed applicable deadline" if confirmed else "Observed deadline"
        if not confirmed:
            value += " — lot applicability unconfirmed"
    elif observation_rows:
        label = "Observed deadline information"
        if len(observation_rows) == 1:
            value = observation_rows[0]["display"]
            if observation_rows[0]["applicability"] not in {"confirmed", "confirmed lot"}:
                value += " — lot applicability unconfirmed"
        else:
            value = f"{len(observation_rows)} distinct observed deadline values; see source details"
    elif unassociated_times:
        label = "Unassociated deadline-time information"
        value = "Time values retained separately; no date or lot pairing inferred"
    else:
        label, value = "Submission deadline", "No usable value recorded"
    normalized_precision = deadline.precision.value.replace("_", " ")
    if deadline.precision.value == "unknown" and observation_rows:
        normalized_precision = observation_rows[0]["precision"] + " observed"
    return {
        "label": label,
        "value": value,
        "confirmed_applicable": confirmed,
        "normalized_precision": normalized_precision,
        "normalized_source_excerpt_id": deadline.source_excerpt_id,
        "observations": observation_rows,
        "unassociated_times": unassociated_times,
    }


def _source_review_gaps(workspace: MVPWorkspace) -> list[str]:
    coverage_sets = [workspace.tender.source_coverage]
    coverage_sets.extend(item.coverage for item in workspace.tender.source_excerpts)
    gaps = [
        value
        for coverage in coverage_sets
        for value in [*coverage.not_reviewed_sections, *coverage.missing_fields]
        if value
    ]
    return list(dict.fromkeys(str(value).replace("_", " ") for value in gaps))


def _fact_label(value: Any) -> str:
    if value is None:
        return "Not recorded"
    state = getattr(value.state, "value", str(value.state))
    if state in {"missing", "unknown"}:
        return "Not recorded" if state == "missing" else "Unknown"
    if state == "contradictory":
        return "Conflicting recorded values"
    raw = value.value
    return str(raw)


def _project_date_label(value: Any) -> str:
    if value is None:
        return "Not recorded"
    return value.strftime("%d %B %Y") if hasattr(value, "strftime") else str(value)


def _datetime_label(value: Any) -> str:
    if not isinstance(value, datetime):
        return str(value or "Not recorded")
    zone = value.tzname()
    if zone:
        return value.strftime("%d %B %Y, %H:%M ") + zone
    offset = value.strftime("%z")
    if offset:
        offset = f"UTC{offset[:3]}:{offset[3:]}"
    return value.strftime("%d %B %Y, %H:%M") + (f" {offset}" if offset else "")


def _project_value_label(value: Any) -> str:
    if getattr(value, "state", None) is not None and value.state.value == "present":
        raw = value.value
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            amount = f"{raw:,.0f}" if float(raw).is_integer() else f"{raw:,.2f}"
            return f"EUR {amount}"
    return _fact_label(value)


def _evidence_level_label(value: Any) -> str:
    return {
        "not_provided": "Not provided",
        "self_reported": "Self-reported; not independently verified",
        "documented": "Documented",
        "verified": "Verified within the recorded scope",
    }.get(getattr(value, "value", str(value)), "Evidence level not recorded")


def _question_state_label(question: Any, *, deferred: bool = False) -> str:
    if deferred:
        if question.answer_status == "open":
            return "Deferred pending source review"
        return f"{_question_state_label(question)}; authority contact deferred pending source review"
    return {
        "open": "Awaiting information",
        "partially_answered": "Partial answer recorded; follow-up remains",
        "answered": "Response recorded; remains open for review",
        "pending_authority_verification": "Interpretation recorded; authority verification pending",
        "closed": "Closed",
    }.get(question.answer_status, str(question.answer_status).replace("_", " ").capitalize())


def build_opportunity_decision_report(
    workspace: MVPWorkspace,
    result: QualificationResult,
    session: Any,
    review: Any,
    *,
    source_record: Any | None = None,
) -> str:
    """Render a concise, safe report bound to the exact human-reviewed revision."""
    if result.execution_status != "completed":
        raise ValueError("failed assessments cannot be exported")
    if session.current_revision.revision_id != review.reviewed_revision_id:
        raise ValueError("the human decision does not cover the current assessment revision")
    if not review.business_decision:
        raise ValueError("an explicit human decision is required before report generation")
    if not any(item.model_dump(mode="json") == review.model_dump(mode="json") for item in session.human_reviews):
        raise ValueError("the human decision is not recorded in this assessment session")
    if (
        session.tender_id != workspace.tender.tender_id
        or session.company_id != workspace.company.company_id
        or session.source_identity != workspace.tender.source_identity
        or session.assessment_identity != workspace.assessment_identity
        or result.assessment_identity != session.assessment_identity
    ):
        raise ValueError("the report workspace does not match the reviewed assessment identity")
    if result.model_dump(mode="json") != session.current_revision.result_snapshot:
        raise ValueError("the report result does not match the current reviewed revision")

    revision_results = [
        _validated_revision_result(revision, session.assessment_identity)
        for revision in session.revisions
    ]
    requirements = {item.requirement_id: item for item in result.extracted_requirements}
    excerpts = {item.excerpt_id: item for item in workspace.tender.source_excerpts}
    questions = {item.question_id: item for item in session.questions}
    assertions = {item.assertion_id: item for item in workspace.assertions}
    evidence = {item.evidence_id: item for item in workspace.evidence_records}
    references = {item.project_id: item for item in workspace.reference_inventory.projects}

    # A complete revision snapshot must resolve against the report context.
    # Missing identifiers are integrity failures; do not render replacement labels.
    for revision_result in revision_results:
        for finding in revision_result.findings:
            if finding.requirement_id not in requirements:
                raise ValueError("assessment history refers to a missing requirement record")
            if set(finding.source_excerpt_ids) - set(excerpts):
                raise ValueError("assessment history refers to a missing tender source record")
            if {item.source_excerpt_id for item in finding.source_quotes} - set(finding.source_excerpt_ids):
                raise ValueError("assessment history contains a source quotation outside its source links")
            if set(finding.company_assertion_ids) - set(assertions):
                raise ValueError("assessment history refers to a missing company assertion record")
            if set(finding.linked_evidence_ids) - set(evidence):
                raise ValueError("assessment history refers to a missing evidence record")
            referenced_projects = set(finding.reference_project_ids) | set(finding.service_reference_candidate_ids)
            if referenced_projects - set(references):
                raise ValueError("assessment history refers to a missing project record")
    next_step = suggested_next_action(workspace, result, session)
    source_url = _source_url(workspace, source_record)
    source_link = (
        f'<a href="{_e(source_url)}" rel="noopener noreferrer">Open the original procurement notice</a>'
        if source_url else "The original notice URL was not retained."
    )
    retrieval = workspace.tender.retrieval
    retrieved_at = (
        _datetime_label(retrieval.retrieved_at) if retrieval and retrieval.retrieved_at
        else retrieval.snapshot_date.strftime("%d %B %Y") if retrieval and retrieval.snapshot_date
        else "Not recorded"
    )
    deadline = deadline_presentation(workspace, source_record)
    lot = workspace.tender.lot_applicability
    lot_label = (
        f"{lot.lot_id} (confirmed)" if lot.status.value == "confirmed" and lot.lot_id
        else f"Not established ({lot.status.value.replace('_', ' ')})"
    )

    def readable(value: Any) -> str:
        raw = getattr(value, "value", value)
        labels = {
            "direct": "Direct",
            "partial": "Partial",
            "none": "Not relevant",
            "not_applicable": "Not applicable",
            "unclear": "Unclear",
            "supported": "Supported by supplied evidence",
            "insufficient_evidence": "Insufficient evidence",
            "documented_mismatch": "Documented mismatch",
            "contradictory": "Conflicting information",
        }
        return labels.get(str(raw), str(raw).replace("_", " ").capitalize())

    finding_items: list[str] = []
    service_scope_items: list[str] = []
    formal_project_ids: set[str] = set()
    related_project_ids: set[str] = set()
    for index, finding in enumerate(result.findings, start=1):
        requirement = requirements.get(finding.requirement_id)
        is_service_scope = requirement.kind == RequirementKind.SERVICE_SCOPE
        mandatory = (
            "Not established" if requirement is None or requirement.mandatory is None
            else "Mandatory" if requirement.mandatory else "Optional"
        )
        status = _STATUS_LABELS.get(finding.status, readable(finding.status))
        assertion_items: list[str] = []
        unconfirmed_items: list[str] = []
        for assertion_id in finding.company_assertion_ids:
            assertion = assertions.get(assertion_id)
            if assertion is None:
                continue
            state = assertion.fact.state.value
            if state in {"missing", "unknown"} or assertion.evidence_level.value == "not_provided":
                unconfirmed_items.append(assertion.statement)
            else:
                assertion_items.append(
                    f"{assertion.statement} ({_evidence_level_label(assertion.evidence_level)})"
                )
        evidence_items: list[str] = []
        for evidence_id in finding.linked_evidence_ids:
            record = evidence.get(evidence_id)
            if record is None:
                continue
            relation = (
                "supporting this finding" if evidence_id in finding.supporting_evidence_ids
                else "linked; support for this finding is not established"
            )
            evidence_items.append(
                f"{record.label}: {record.summary} ({_evidence_level_label(record.evidence_level)}; {relation})"
            )
        company_items = [_e(assertion) for assertion in assertion_items]
        company_items.extend(_e(item) for item in evidence_items)
        company_html = _numbered(company_items, "No supporting company evidence is recorded.")
        unknown_html = _numbered(
            [_e(item) for item in dict.fromkeys([*finding.unresolved_items, *unconfirmed_items])],
            "No specific information gap was recorded.",
        )
        checks = [
            _e(f"{readable(check.outcome)}: {check.rationale}")
            for check in finding.deterministic_checks
        ]
        checks_html = _numbered(checks, "No deterministic check applied.")
        conditional = (
            _STATUS_LABELS.get(finding.conditional_company_status, readable(finding.conditional_company_status))
            if finding.conditional_company_status is not None else "Not separately assessed"
        )
        responses_for_finding = [
            response for response in session.responses
            if (question := questions.get(response.question_id)) is not None
            and finding.requirement_id in question.requirement_ids
        ]
        response_html = _numbered([
            _e(f"{response.response_text} ({_evidence_level_label(response.evidence_level)}; recorded {response.recorded_at.isoformat()})")
            for response in responses_for_finding
        ], "No response is linked to this requirement.")
        source_details = "".join(
            f"<li><blockquote>{_e(quote.quote)}</blockquote><small>{_e(excerpts[quote.source_excerpt_id].provenance.locator or quote.source_excerpt_id)}</small></li>"
            for quote in finding.source_quotes
        )
        common_details = (
            f"<p><strong>Delivery readiness:</strong> {_e(readable(finding.delivery_capability))}. "
            f"<strong>Conditional company position:</strong> {_e(conditional)}.</p>"
            f"<p><strong>Assessment note:</strong> {_e(finding.unresolved_items[0] if finding.unresolved_items else finding.rationale[:700])}</p>"
            f"<details><summary>Full assessment explanation</summary><p>{_e(finding.rationale)}</p></details>"
            f"<h4>Company information and evidence</h4>{company_html}"
            f"<h4>Recorded responses</h4>{response_html}"
            f"<h4>Still unconfirmed</h4>{unknown_html}"
            f"<details><summary>Deterministic checks and source excerpts</summary>{checks_html}"
            f"<ol>{source_details}</ol><p>{_e('; '.join(finding.unresolved_items))}</p></details></li>"
        )
        if is_service_scope:
            service_scope_items.append(
                f"<li><h3>{len(service_scope_items) + 1}. {_e(finding.requirement)}</h3>"
                f"<p><strong>Portfolio relevance:</strong> {_e(readable(finding.service_relevance))}. "
                "This service description is assessed separately from formal eligibility criteria.</p>"
                f"{common_details}"
            )
        else:
            finding_items.append(
                f"<li><h3>{len(finding_items) + 1}. {_e(status)}: {_e(finding.requirement)}</h3>"
                f"<p><strong>Source obligation:</strong> {_e(mandatory)}. "
                f"<strong>Service relevance:</strong> {_e(readable(finding.service_relevance))}.</p>"
                f"{common_details}"
            )
        if not is_service_scope:
            formal_project_ids.update(finding.reference_project_ids)
        related_project_ids.update(finding.service_reference_candidate_ids)

    project_items: list[str] = []
    for project_id in sorted(formal_project_ids | related_project_ids):
        project = references.get(project_id)
        if project is None:
            continue
        roles = []
        if project_id in formal_project_ids:
            roles.append("potential formal reference candidate")
        if project_id in related_project_ids:
            roles.append("related portfolio example")
        project_evidence = [
            evidence[item_id] for item_id in project.evidence_ids if item_id in evidence
        ]
        related_findings = [
            finding for finding in result.findings
            if project_id in finding.reference_project_ids
            or project_id in finding.service_reference_candidate_ids
        ]
        why_listed = list(dict.fromkeys(
            f"{finding.requirement} ({'formal reference candidate' if project_id in finding.reference_project_ids else 'related service example'})"
            for finding in related_findings
        ))
        evidence_summary = _numbered([
            _e(f"{item.label}: {item.summary} ({_evidence_level_label(item.evidence_level)})")
            for item in project_evidence
        ], "No separate supporting evidence record is linked.")
        value_summary = _project_value_label(project.contract_value_eur)
        project_items.append(
            f"<li><strong>{_e(project.label)}</strong> ({_e('; '.join(roles))})"
            f"<p>{_e(project.description)}</p>"
            f"<p><strong>Why listed:</strong> {_e('; '.join(why_listed) or 'No linked assessment finding was retained.')}</p>"
            f"<p>Recipient type: {_e(project.recipient_type)}. Project dates: "
            f"{_e(_project_date_label(project.start_date))} to {_e(_project_date_label(project.end_date))}. "
            f"Contract value: {_e(value_summary)}.</p>{evidence_summary}"
            f"<p>This project is not recorded as submitted or accepted. Inventory inclusion does not establish comparability or submission intent.</p></li>"
        )
    coverage_values = [
        *workspace.tender.source_coverage.not_reviewed_sections,
        *workspace.tender.source_coverage.missing_fields,
    ]
    coverage_values.extend(
        value for excerpt in workspace.tender.source_excerpts
        for value in [*excerpt.coverage.not_reviewed_sections, *excerpt.coverage.missing_fields]
    )
    review_items = [
        value for value in dict.fromkeys(coverage_values)
        if any(term in value.casefold() for term in (
            "document", "dossier", "annex", "attachment", "specification", "procurement_file"
        ))
    ]
    authority_deferred = bool(review_items)
    company_actions: list[str] = []
    authority_actions: list[str] = []
    for question in session.questions:
        if question.answer_status == "closed":
            continue
        linked_requirements = [
            requirements[item_id].statement for item_id in question.requirement_ids
            if item_id in requirements
        ]
        status_label = (
            _question_state_label(
                question,
                deferred=question.category == "tender_clarification_question" and authority_deferred,
            )
        )
        question_index = len(company_actions if question.category == "company_question" else authority_actions) + 1
        action = (
            f"<li><strong>{_e(question_index)}. {_e('Company question' if question.category == 'company_question' else 'Tender clarification')}</strong>: "
            f"{_e(question.text)}<p>recipient: {_e(question.recipient.replace('_', ' '))}. Status: {_e(status_label)}.</p>"
            f"<p>Related requirement(s): {_e('; '.join(linked_requirements) or 'Not retained')}.</p></li>"
        )
        if question.category == "company_question":
            company_actions.append(action)
        else:
            authority_actions.append(action)

    response_history = [
        _e(f"{_datetime_label(response.recorded_at)} - {response.responder_role}: {response.response_text} ({_evidence_level_label(response.evidence_level)})")
        for response in session.responses
    ]
    revision_changes: list[str] = []
    if len(revision_results) > 1:
        previous = {item.requirement_id: item for item in revision_results[-2].findings}
        current = {item.requirement_id: item for item in revision_results[-1].findings}

        for requirement_id in dict.fromkeys([*previous, *current]):
            prior, finding = previous.get(requirement_id), current.get(requirement_id)
            statement = requirements.get(requirement_id)
            label = statement.statement if statement else "A requirement in the prior assessment"
            if prior is None:
                revision_changes.append(_e(f"Added: {label}"))
                continue
            if finding is None:
                revision_changes.append(_e(f"No longer present in current assessment: {label}"))
                continue

            details = []
            if prior.status != finding.status:
                details.append(
                    f"status changed from {_STATUS_LABELS.get(prior.status, readable(prior.status))} "
                    f"to {_STATUS_LABELS.get(finding.status, readable(finding.status))}"
                )
            else:
                details.append(f"status unchanged ({_STATUS_LABELS.get(finding.status, readable(finding.status))})")
            if prior.service_relevance != finding.service_relevance:
                details.append("service relevance changed")
            if prior.delivery_capability != finding.delivery_capability:
                details.append("delivery readiness changed")
            if prior.conditional_company_status != finding.conditional_company_status:
                details.append("conditional company position changed")
            if prior.lot_applicability != finding.lot_applicability:
                details.append("lot applicability changed")
            if prior.linked_evidence_ids != finding.linked_evidence_ids or prior.supporting_evidence_ids != finding.supporting_evidence_ids:
                before_evidence = [evidence[item_id].label for item_id in prior.linked_evidence_ids]
                after_evidence = [evidence[item_id].label for item_id in finding.linked_evidence_ids]
                details.append(f"evidence links changed from {', '.join(before_evidence) or 'none'} to {', '.join(after_evidence) or 'none'}")
            if prior.company_assertion_ids != finding.company_assertion_ids:
                details.append("company information links changed")
            if prior.reference_project_ids != finding.reference_project_ids:
                before_projects = [references[item_id].label for item_id in prior.reference_project_ids]
                after_projects = [references[item_id].label for item_id in finding.reference_project_ids]
                details.append(f"formal reference candidates changed from {', '.join(before_projects) or 'none'} to {', '.join(after_projects) or 'none'}")
            if prior.service_reference_candidate_ids != finding.service_reference_candidate_ids:
                details.append("related portfolio examples changed")
            if prior.source_excerpt_ids != finding.source_excerpt_ids:
                details.append("tender source links changed")
            if prior.source_quotes != finding.source_quotes:
                details.append("quoted source wording changed")
            if prior.deterministic_checks != finding.deterministic_checks:
                details.append("deterministic checks changed")
            if prior.unresolved_items != finding.unresolved_items:
                details.append("remaining information gaps changed")
            if prior.concurrent_gap_assertion_ids != finding.concurrent_gap_assertion_ids:
                details.append("related evidence gaps changed")
            if prior.rationale != finding.rationale:
                details.append("assessment explanation updated")
            revision_changes.append(_e(f"{label}: {'; '.join(details)}."))
    limitation_items = [
        workspace.tender.source_coverage.note,
        *result.limitations,
        *workspace.tender.source_coverage.not_reviewed_sections,
        *workspace.tender.source_coverage.missing_fields,
    ]
    if lot.status.value != "confirmed":
        limitation_items.append("Lot applicability is not established; this report is not a lot-specific eligibility conclusion.")
    if not deadline["confirmed_applicable"]:
        limitation_items.append("The displayed deadline is observed information unless the source mapping confirms its applicability.")
    if authority_deferred:
        limitation_items.append("Potential tender clarifications are deferred until the listed procurement documents and source sections are reviewed.")
    limitations = list(dict.fromkeys(item for item in limitation_items if item))
    synthetic = workspace.company.synthetic or workspace.data_classification == "synthetic"
    decision_label = _DECISION_LABELS[review.business_decision]
    decision_summary = opportunity_decision_summary(workspace, result, session, review)
    source_mode_labels = {
        "live": "Live TED notice",
        "snapshot": "Historical TED snapshot",
        "synthetic": "Synthetic tender fixture",
    }
    source_mode_label = source_mode_labels.get(decision_summary["source_mode"], decision_summary["source_mode"])
    tender_source_notes = {
        "live": "Tender content comes from the cited live TED notice.",
        "snapshot": "Tender content comes from a historical TED snapshot; current deadlines and procedure availability are not reverified.",
        "synthetic": "Tender content is a synthetic development fixture, not a live procurement notice.",
    }
    tender_source_note = tender_source_notes.get(
        decision_summary["source_mode"],
        "Tender source provenance is not recorded.",
    )
    procedure_context = [
        excerpt for excerpt in workspace.tender.source_excerpts
        if "description-proc" in excerpt.coverage.available_fields
    ]
    procedure_context_html = _numbered([
        f"{_e(item.text)} <small>Source: {_e(item.provenance.locator or item.excerpt_id)}</small>"
        for item in procedure_context
    ], "No separate procedure-wide description was retained.")
    candidate_html = _numbered(
        [_e(item) for item in decision_summary["potential_reference_candidates"]],
        "No formal reference candidates were identified in this assessment.",
    )
    gap_html = _numbered(
        [_e(item) for item in decision_summary["confirmed_mandatory_gaps"]],
        "No confirmed gap against an explicitly mandatory requirement was recorded. This does not establish eligibility.",
    )
    next_action_html = _numbered(
        [_e(item) for item in decision_summary["next_action"]["reasons"]],
        "No additional reason was recorded.",
    )
    human_summary_html = (
        f"<p><strong>Recorded human business decision:</strong> {_e(decision_label)}</p>"
        f"<p><strong>Rationale:</strong> {_e(review.note)}</p>"
    )
    if not decision_summary["human_decision"]:
        human_summary_html = "<p><strong>Human business decision:</strong> Pending human review.</p>"
    response_summary_html = _numbered([
        f"{_e(item['category'])}: {_e(item['text'][:320])} ({_e(_evidence_level_label(item['evidence_level']))})"
        for item in decision_summary["response_summaries"]
    ], "No company response or internal tender interpretation has been recorded.")
    source_observations = deadline["observations"]
    observation_html = _numbered([
        _e(f"{item['display']} (precision: {item['precision']}; lot applicability: {item['applicability']}; source fields: "
           + ", ".join(str(source.get('field') or 'not recorded') for source in item['sources']))
        for item in source_observations
    ], "No separate source deadline observations were retained.")
    unassociated_deadline_html = _numbered([
        _e(f"Time value retained without an associated date or lot: {value}")
        for value in deadline["unassociated_times"]
    ], "No unassociated deadline-time values were retained.")
    technical_ids = []
    for finding in result.findings:
        technical_ids.append(
            f"Finding {finding.finding_id}; requirement {finding.requirement_id}; sources "
            f"{', '.join(finding.source_excerpt_ids)}; assertions {', '.join(finding.company_assertion_ids)}; "
            f"evidence {', '.join(finding.linked_evidence_ids)}; formal references {', '.join(finding.reference_project_ids)}; "
            f"related service examples {', '.join(finding.service_reference_candidate_ids)}."
        )
    technical_html = _numbered([_e(item) for item in technical_ids], "No technical identifiers recorded.")
    project_count = len((formal_project_ids | related_project_ids) & set(references))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Opportunity Decision Report - {_e(workspace.tender.notice_id)}</title>
<style>
body{{font-family:Arial,Helvetica,sans-serif;color:#334155;background:#E2E8F0;margin:0;line-height:1.55}}
main{{max-width:980px;margin:2rem auto;padding:2rem;background:#fff;border:1px solid #CBD5E1;border-radius:12px}}
h1,h2,h3{{color:#142C42}}h1{{margin-bottom:.25rem}}h2{{margin-top:1.7rem;border-bottom:1px solid #CBD5E1;padding-bottom:.35rem}}
.badge{{display:inline-block;background:#E6F4F4;color:#075E66;padding:.25rem .6rem;border-radius:1rem;font-weight:700}}
blockquote{{margin:.5rem 0;padding:.5rem 1rem;border-left:4px solid #087F8C;background:#F8FAFC;white-space:pre-wrap}}
.notice{{border:1px solid #CBD5E1;border-radius:8px;padding:1rem;background:#F8FAFC}}
@media print{{body{{background:#fff}}main{{margin:0;border:0;max-width:none;padding:0}}a{{color:inherit;text-decoration:none}}}}
</style></head><body><main>
<header><h1>Opportunity Decision Report</h1><p class="badge">Human-reviewed decision support - not eligibility certification</p></header>
<section><h2>1. Opportunity Decision Summary</h2><div class="notice">
<p><strong>Opportunity:</strong> {_e(workspace.tender.title)} · notice {_e(workspace.tender.notice_id)} · {_e(source_mode_label)}</p>
<p><strong>Portfolio relevance:</strong> {_e(decision_summary['portfolio_relevance'])}</p>
<p><strong>Formal qualification status:</strong> {_e(decision_summary['delivery_readiness'])}</p>
<p><strong>Potential formal reference candidates:</strong> {_e(len(decision_summary['potential_reference_candidates']))} unique project(s).</p>{candidate_html}
<p><strong>Confirmed mandatory gaps:</strong></p>{gap_html}
<p><strong>Other confirmed gaps requiring applicability review:</strong> {_e(len(decision_summary['other_confirmed_gaps']))}. They are not treated as mandatory blockers unless the source establishes that status.</p>
<p><strong>Remaining unresolved conditions:</strong> {_e(decision_summary['unresolved_count'])}. Unknown items remain unresolved and do not establish failure or eligibility.</p>
<p><strong>Assessment implications:</strong> {_e('; '.join(_management_implications(result)))}</p>
<p><strong>Clarification progress:</strong> {_e(decision_summary['responses_received'])} response(s) recorded; {_e(decision_summary['open_questions'])} question(s) remain unresolved or under review. Responses are self-reported and not independently verified.</p>
<p><strong>Information added since the first assessment:</strong></p>{response_summary_html}
<p><strong>Suggested next action:</strong> {_e(decision_summary['next_action']['action'])}</p>{next_action_html}
{human_summary_html}<p>{_e(decision_summary['next_action']['boundary'])}</p></div></section>
<section><h2>2. Opportunity and source</h2><div class="notice"><p><strong>Notice:</strong> {_e(workspace.tender.notice_id)} - {_e(workspace.tender.title)}</p>
<p><strong>Source type:</strong> {_e(source_mode_label)} · {source_link}</p><p><strong>Retrieved or snapshot date:</strong> {_e(retrieved_at)}</p>
<p><strong>Lot:</strong> {_e(lot_label)}. <strong>{_e(deadline['label'])}:</strong> {_e(deadline['value'])} ({_e(deadline['normalized_precision'])}).</p>
<p>The deadline is observed information unless source structure confirms the selected lot and current applicability.</p></div>
<h3>Procedure-wide opportunity context</h3>{procedure_context_html}
<details><summary>Deadline observations and provenance</summary>{observation_html}<h3>Unassociated deadline times</h3>{unassociated_deadline_html}<p>Time values listed here are not paired with dates or lots by position.</p></details></section>
<section><h2>3. Service alignment</h2><p>These source descriptions are assessed for portfolio relevance and delivery readiness. They are not counted as formal eligibility criteria unless the tender states a separate obligation.</p>{_numbered(service_scope_items, 'No separate service descriptions were assessed.')}</section>
<section><h2>4. Tender qualification findings</h2>{_numbered(finding_items, 'No formal tender requirements were assessed. An empty assessment does not establish eligibility.')}</section>
<section><h2>5. Reference and related project experience</h2><p>{_e(project_count)} unique project record(s) are available across formal reference candidates and related portfolio examples. A project is counted once even if it has several evidence records.</p>
{_numbered(project_items, 'No reference candidates or related project examples were recorded.')}</section>
<section><h2>6. Outstanding actions and clarifications</h2><h3>Company actions</h3>{_numbered(company_actions, 'No open company questions are recorded.')}
<h3>Tender clarifications</h3>{_numbered(authority_actions, 'No open tender clarification is recorded.')}
<p>Potential authority questions marked deferred are not requests to the contracting authority; source review is required first.</p></section>
<section><h2>7. Clarifications and reassessment</h2>{_numbered(response_history, 'No user responses were recorded.')}
<p><strong>Assessment revision:</strong> {_e(session.current_revision.revision_number)}.</p>
<p><strong>Revision history:</strong> Current assessment revision {_e(session.current_revision.revision_number)}.</p>
{_numbered(revision_changes, 'This is the initial assessment revision.')}
<p>Ordinary user responses remain self-reported and are not independently verified by this report.</p></section>
<section><h2>8. Human decision record</h2><p><strong>Reviewer:</strong> {_e(review.reviewer_role)}. <strong>Recorded:</strong> {_e(_datetime_label(review.recorded_at))}.</p>
<p><strong>Reviewed assessment revision:</strong> {_e(session.current_revision.revision_number)}. Proceeding means further preparation only; it is not bid authorization.</p></section>
<section><h2>9. Source limitations and prototype context</h2>{_numbered([_e(item) for item in limitations], 'No additional source limitations were recorded.')}
<p><strong>Tender source:</strong> {_e(source_mode_label)}. {tender_source_note} {'Company profile and company records are fictional synthetic demonstration data.' if synthetic else 'Company information is limited to the records supplied to this assessment.'}</p>
<p>This report is generated locally for internal review. The application does not send it to a recipient. Downloading it does not grant permission to redistribute procurement content.</p></section>
<details><summary>Technical audit appendix</summary>{technical_html}</details>
<footer><p>Assessment created: {_e(session.current_revision.created_at.isoformat())}. Local decision-support artifact.</p></footer>
</main></body></html>"""
