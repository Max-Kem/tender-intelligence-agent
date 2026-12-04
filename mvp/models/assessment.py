"""Findings, routed questions, self-reported responses, and immutable revisions."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal, Union

from pydantic import Field, model_validator

from .base import (
    AssessmentStatus,
    EvidenceLevel,
    LotApplicability,
    Provenance,
    SourceKind,
    StableId,
    StrictModel,
    unique_ids,
)
from .company import EvidenceKind, EvidenceRecord
from .tender import TenderSourceIdentity


class AssessmentFinding(StrictModel):
    finding_id: StableId
    requirement_id: StableId
    status: AssessmentStatus
    lot_applicability: LotApplicability | None = None
    conditional_company_status: AssessmentStatus | None = None
    rationale: str = Field(min_length=3, max_length=6000)
    company_assertion_ids: list[StableId] = Field(default_factory=list)
    linked_evidence_ids: list[StableId] = Field(default_factory=list)
    supporting_evidence_ids: list[StableId] = Field(default_factory=list)
    evidence_ids: list[StableId] = Field(default_factory=list)
    source_excerpt_ids: list[StableId] = Field(min_length=1)
    unresolved_items: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_evidence_relationships(self) -> "AssessmentFinding":
        linked = self.linked_evidence_ids or self.evidence_ids
        if self.evidence_ids and self.linked_evidence_ids and set(self.evidence_ids) != set(self.linked_evidence_ids):
            raise ValueError("evidence_ids compatibility field must equal linked_evidence_ids")
        if set(self.supporting_evidence_ids) - set(linked):
            raise ValueError("supporting evidence must be included in linked evidence")
        object.__setattr__(self, "linked_evidence_ids", list(dict.fromkeys(linked)))
        object.__setattr__(self, "evidence_ids", list(dict.fromkeys(linked)))
        return self


class QuestionBase(StrictModel):
    question_id: StableId
    text: str = Field(min_length=3, max_length=700)
    requirement_ids: list[StableId] = Field(min_length=1)
    evidence_gap_assertion_ids: list[StableId] = Field(default_factory=list)
    recipient: Literal["company_representative", "contracting_authority"]
    reason: str = Field(min_length=3, max_length=500)
    requested_information: str = Field(min_length=3, max_length=700)
    requested_evidence: list[str] = Field(default_factory=list)
    answer_status: Literal[
        "open", "answered", "partially_answered", "pending_authority_verification", "closed"
    ] = "open"
    created_at: datetime


class CompanyQuestion(QuestionBase):
    category: Literal["company_question"] = "company_question"
    company_assertion_ids: list[StableId] = Field(default_factory=list)

    @model_validator(mode="after")
    def route_to_company(self) -> "CompanyQuestion":
        if self.recipient != "company_representative":
            raise ValueError("company questions must be routed to a company representative")
        return self


class TenderClarificationQuestion(QuestionBase):
    category: Literal["tender_clarification_question"] = "tender_clarification_question"
    source_excerpt_ids: list[StableId] = Field(min_length=1)

    @model_validator(mode="after")
    def route_to_authority(self) -> "TenderClarificationQuestion":
        if self.recipient != "contracting_authority":
            raise ValueError("tender clarifications must be routed to the contracting authority")
        return self


Question = Annotated[
    Union[CompanyQuestion, TenderClarificationQuestion],
    Field(discriminator="category"),
]


class UserResponse(StrictModel):
    response_id: StableId
    question_id: StableId
    response_text: str = Field(min_length=1, max_length=3000)
    responder_role: str = Field(min_length=2, max_length=100)
    recorded_at: datetime
    provenance: Provenance
    evidence_record_id: StableId
    synthetic: bool
    evidence_level: Literal[EvidenceLevel.SELF_REPORTED] = EvidenceLevel.SELF_REPORTED

    @model_validator(mode="after")
    def response_is_self_reported(self) -> "UserResponse":
        if self.provenance.source_kind != SourceKind.USER_RESPONSE:
            raise ValueError("response provenance must identify a user_response")
        if self.provenance.source_id != self.response_id:
            raise ValueError("response provenance source_id must equal response_id")
        return self

    def as_evidence_record(self) -> EvidenceRecord:
        """Convert an answer to evidence while retaining its self-reported level."""
        return EvidenceRecord(
            evidence_id=self.evidence_record_id,
            label=f"Response to {self.question_id}",
            kind=EvidenceKind.USER_RESPONSE,
            evidence_level=EvidenceLevel.SELF_REPORTED,
            provenance=self.provenance,
            summary=self.response_text,
            synthetic=self.synthetic,
        )


class AssessmentRevision(StrictModel):
    revision_id: StableId
    revision_number: int = Field(ge=1)
    created_at: datetime
    reason: str = Field(min_length=3, max_length=300)
    response_ids: list[StableId] = Field(default_factory=list)
    findings: list[AssessmentFinding] = Field(default_factory=list)
    result_snapshot: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def unique_revision_records(self) -> "AssessmentRevision":
        unique_ids(self.response_ids, "revision response")
        unique_ids([item.finding_id for item in self.findings], "revision finding")
        if self.result_snapshot:
            snapshots = {
                item.get("requirement_id"): item
                for item in self.result_snapshot.get("findings", [])
                if isinstance(item, dict) and item.get("requirement_id")
            }
            if set(snapshots) != {item.requirement_id for item in self.findings}:
                raise ValueError("revision result snapshot must contain exactly its recorded findings")
            for finding in self.findings:
                snapshot = snapshots[finding.requirement_id]
                if (
                    snapshot.get("status") != finding.status.value
                    or snapshot.get("lot_applicability") != (
                        finding.lot_applicability.model_dump(mode="json")
                        if finding.lot_applicability else None
                    )
                    or snapshot.get("conditional_company_status") != (
                        finding.conditional_company_status.value
                        if finding.conditional_company_status else None
                    )
                    or snapshot.get("rationale") != finding.rationale
                    or snapshot.get("linked_evidence_ids", []) != finding.linked_evidence_ids
                    or snapshot.get("supporting_evidence_ids", []) != finding.supporting_evidence_ids
                    or snapshot.get("source_excerpt_ids", []) != finding.source_excerpt_ids
                ):
                    raise ValueError("revision result snapshot does not match its finding history")
        return self


class HumanReviewRecord(StrictModel):
    review_id: StableId
    reviewed_revision_id: StableId
    reviewer_role: str = Field(min_length=2, max_length=80)
    recorded_at: datetime
    outcome: Literal["completed_no_open_questions", "completed_with_open_questions"]
    business_decision: Literal[
        "proceed_with_tender_preparation",
        "defer_pending_clarification",
        "do_not_pursue_opportunity",
    ] | None = None
    unresolved_question_ids: list[StableId] = Field(default_factory=list)
    note: str = Field(min_length=3, max_length=1200)
    synthetic_demonstration: bool = False


class AssessmentSession(StrictModel):
    session_id: StableId
    tender_id: StableId
    company_id: StableId
    assessment_identity: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    source_identity: TenderSourceIdentity | None = None
    questions: list[Question] = Field(default_factory=list)
    review_path: Literal["clarification_required", "direct_human_review"] = "direct_human_review"
    responses: list[UserResponse] = Field(default_factory=list)
    revisions: list[AssessmentRevision] = Field(min_length=1)
    human_reviews: list[HumanReviewRecord] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_history(self) -> "AssessmentSession":
        open_questions = [item for item in self.questions if item.answer_status != "closed"]
        if self.review_path == "direct_human_review" and open_questions:
            raise ValueError("a session with generated questions requires clarification_required review_path")
        if self.review_path == "clarification_required" and not open_questions:
            raise ValueError("sessions without questions use the direct_human_review path")
        unique_ids([item.question_id for item in self.questions], "session question")
        unique_ids([item.response_id for item in self.responses], "session response")
        unique_ids([item.revision_id for item in self.revisions], "session revision")
        unique_ids([item.review_id for item in self.human_reviews], "human review")

        question_ids = {item.question_id for item in self.questions}
        open_question_ids = {item.question_id for item in open_questions}
        response_ids = {item.response_id for item in self.responses}
        for response in self.responses:
            if response.question_id not in question_ids:
                raise ValueError(f"response {response.response_id} refers to an unknown question")

        expected_numbers = list(range(1, len(self.revisions) + 1))
        actual_numbers = [item.revision_number for item in self.revisions]
        if actual_numbers != expected_numbers:
            raise ValueError("revision numbers must be consecutive and ordered from 1")
        for revision in self.revisions:
            unknown = set(revision.response_ids) - response_ids
            if unknown:
                raise ValueError("revision refers to a response absent from session history")
        revision_ids = {item.revision_id for item in self.revisions}
        for review in self.human_reviews:
            if review.reviewed_revision_id not in revision_ids:
                raise ValueError("human review refers to an unknown assessment revision")
            if set(review.unresolved_question_ids) - question_ids:
                raise ValueError("human review refers to an unknown question")
            if review.outcome == "completed_with_open_questions":
                if set(review.unresolved_question_ids) != open_question_ids:
                    raise ValueError("human review must preserve every currently open question")
            elif review.unresolved_question_ids or open_question_ids:
                raise ValueError("a review without open questions cannot claim unresolved questions")
        return self

    @property
    def current_revision(self) -> AssessmentRevision:
        return self.revisions[-1]
