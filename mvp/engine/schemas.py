"""Structured model outputs and validated engine results."""

from __future__ import annotations

import hashlib
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..models import AssessmentStatus, CompanyKnowledgeIdentity, ConstraintOperator, LotApplicability, RequirementKind, StableId


class ModelOutput(BaseModel):
    """Strict JSON-schema base used for OpenAI Structured Outputs."""

    model_config = ConfigDict(extra="forbid")


class ValidationDiagnostic(ModelOutput):
    invariant_id: str
    field_path: str
    error_type: str
    detail: str
    source_excerpt_id: str | None = None
    source_unit_id: str | None = None
    requirement_id: str | None = None
    expected_requirement_ids: list[str] = Field(default_factory=list)
    returned_requirement_ids: list[str] = Field(default_factory=list)
    missing_requirement_ids: list[str] = Field(default_factory=list)
    duplicate_requirement_ids: list[str] = Field(default_factory=list)
    unexpected_requirement_ids: list[str] = Field(default_factory=list)


class ExtractionDiagnostic(ModelOutput):
    invariant_id: str
    field_path: str
    detail: str
    cause_invariant_id: str | None = None
    source_excerpt_id: str | None = None
    source_unit_id: str | None = None
    requirement_id: str | None = None
    blocks_supported_conclusion: bool = False
    candidate_operator: str | None = None
    candidate_value_type: str | None = None
    candidate_unit_present: bool | None = None
    candidate_value: str | None = None


class ExtractedSourceQuote(ModelOutput):
    source_excerpt_id: str = Field(description="ID of the exact tender excerpt supporting this statement")
    quote: str = Field(description="Verbatim text copied from that tender excerpt")
    source_unit_id: StableId | None = None


class ExtractedSourceUnitSelection(ModelOutput):
    source_excerpt_id: StableId
    source_unit_ids: list[StableId] = Field(min_length=1)


class ExtractedConstraint(ModelOutput):
    source_excerpt_id: str = Field(description="Excerpt containing the explicit bidder/delivery condition")
    source_quote: str = Field(description="Verbatim text that states the explicit bidder/delivery condition")
    operator: ConstraintOperator = Field(description="Relationship explicitly stated by the source wording")
    value: int | float | str | bool = Field(description="Value of the source-stated bidder/delivery condition")
    unit: str | None = Field(description="Unit explicitly stated by the source; null when none is stated")


class ExtractedRequirement(ModelOutput):
    kind: RequirementKind
    source_quotes: list[ExtractedSourceQuote]
    lot_status: Literal["confirmed", "notice_level", "unmapped", "unknown", "not_applicable"]
    lot_id: str | None
    mandatory: bool | None
    constraints: list[ExtractedConstraint] = Field(
        description="Only explicit tender-imposed bidder or delivery conditions, not descriptive scope quantities"
    )


class RequirementExtractionOutput(ModelOutput):
    requirements: list[ExtractedRequirement]


class SourceUnitConstraint(ModelOutput):
    source_excerpt_id: StableId
    source_unit_id: StableId
    operator: ConstraintOperator
    value: int | float | str | bool
    unit: str | None


class SourceUnitRequirement(ModelOutput):
    kind: RequirementKind
    source_units: list[ExtractedSourceUnitSelection] = Field(min_length=1)
    lot_status: Literal["confirmed", "notice_level", "unmapped", "unknown", "not_applicable"]
    lot_id: StableId | None
    mandatory: bool | None
    constraints: list[SourceUnitConstraint]


class SourceUnitRequirementExtractionOutput(ModelOutput):
    """Model response containing only validated source-unit references, never quotations."""

    requirements: list[SourceUnitRequirement]


class NormalizedExtractedRequirement(ExtractedRequirement):
    requirement_id: StableId | None = None
    statement: str = Field(description="Derived from an exact validated source quote")
    lot_note: str = Field(description="Generated concise explanation grounded in source coverage")

    @model_validator(mode="after")
    def recover_legacy_identifier(self) -> "NormalizedExtractedRequirement":
        # Earlier recorded result envelopes omitted this materialized ID. Keep
        # those read-only evidence records loadable while giving every current
        # normalized requirement a stable identity.
        if self.requirement_id is None:
            first_quote = self.source_quotes[0].quote if self.source_quotes else ""
            normalized_quote = re.sub(r"\s+", " ", first_quote).casefold().strip()
            source_ids = list(dict.fromkeys(item.source_excerpt_id for item in self.source_quotes))
            material = "|".join([self.kind.value, normalized_quote, *source_ids])
            identifier = "REQ-" + hashlib.sha256(material.encode("utf-8")).hexdigest()[:14].upper()
            object.__setattr__(self, "requirement_id", identifier)
        return self


class NormalizedRequirementExtractionOutput(ModelOutput):
    requirements: list[NormalizedExtractedRequirement]


class SemanticDecisionRecord(ModelOutput):
    requirement_id: str
    requirement_interpretation: Literal["clear", "unclear"]
    service_relevance: Literal["direct", "partial", "none", "unclear", "not_applicable"]
    delivery_capability: Literal[
        "supported",
        "insufficient_evidence",
        "documented_mismatch",
        "contradictory",
        "unclear",
        "not_applicable",
    ]
    supporting_assertion_ids: list[str]
    comparable_reference_project_ids: list[str]
    # Informational examples for service-scope comparison only. These are not
    # submitted references and cannot establish delivery readiness.
    service_reference_candidate_ids: list[str] = Field(default_factory=list)
    unresolved_company_assertion_ids: list[str]


class SemanticAssessmentRecord(SemanticDecisionRecord):
    """Compatibility record for historical responses and offline providers."""

    supporting_assertion_ids: list[str] = Field(default_factory=list)
    service_reference_candidate_ids: list[str] = Field(default_factory=list)
    relevant_assertion_ids: list[str] = Field(default_factory=list)
    supporting_reference_project_ids: list[str] = Field(default_factory=list)
    rationale: str = ""
    limitations: list[str] = Field(default_factory=list)


class SemanticRequirementAssessment(SemanticAssessmentRecord):
    """Compatibility type for historical semantic captures with evidence IDs."""

    supporting_evidence_ids: list[str] = Field(default_factory=list)


class SemanticAssessmentOutput(ModelOutput):
    assessments: list[SemanticRequirementAssessment]


class SemanticModelAssessmentOutput(ModelOutput):
    """Minimal live contract; Python derives relationships and factual rationales."""

    assessments: list[SemanticDecisionRecord]


class SemanticNormalization(ModelOutput):
    invariant_id: str
    requirement_id: str
    field_path: str
    added_relevant_assertion_ids: list[str] = Field(default_factory=list)
    added_unresolved_company_assertion_ids: list[str] = Field(default_factory=list)
    removed_company_assertion_ids: list[str] = Field(default_factory=list)
    removed_reference_project_ids: list[str] = Field(default_factory=list)
    removed_evidence_ids: list[str] = Field(default_factory=list)
    added_comparable_reference_project_ids: list[str] = Field(default_factory=list)
    added_supporting_reference_project_ids: list[str] = Field(default_factory=list)
    added_service_reference_candidate_ids: list[str] = Field(default_factory=list)
    previous_value: str | None = None
    normalized_value: str | None = None
    detail: str


class ModelCallMetrics(ModelOutput):
    stage: str
    requested_model: str
    returned_model: str | None
    elapsed_ms: float
    input_tokens: int | None
    output_tokens: int | None
    cached_input_tokens: int | None
    reasoning_tokens: int | None
    estimated_cost_usd: float | None = None
    request_attempted: bool
    success: bool = True


class DeterministicCheck(ModelOutput):
    constraint_id: str
    outcome: Literal["supported", "confirmed_gap", "insufficient_evidence", "not_evaluated"]
    rationale: str
    company_assertion_ids: list[str]
    evidence_ids: list[str]
    reference_project_ids: list[str]
    observed_value: str | None
    required_value: str | None


class QualificationFinding(ModelOutput):
    finding_id: str
    requirement_id: str
    requirement: str
    requirement_kind: RequirementKind
    lot_applicability: LotApplicability | None = None
    status: AssessmentStatus
    conditional_company_status: AssessmentStatus | None = Field(
        default=None,
        description="Company evidence assessment if the requirement applies; not the overall tender conclusion.",
    )
    rationale: str
    service_relevance: str
    delivery_capability: str
    source_excerpt_ids: list[str]
    source_quotes: list[ExtractedSourceQuote]
    company_assertion_ids: list[str]
    linked_evidence_ids: list[str]
    supporting_evidence_ids: list[str]
    # Compatibility alias retained for Round 1/R2-04 development evidence.
    evidence_ids: list[str]
    reference_project_ids: list[str]
    service_reference_candidate_ids: list[str] = Field(default_factory=list)
    concurrent_gap_assertion_ids: list[str]
    deterministic_checks: list[DeterministicCheck]
    unresolved_items: list[str]
    human_review_required: Literal[True] = True


class QualificationError(ModelOutput):
    code: str
    error_type: str
    stage: str
    detail: str
    validation_issues: list[ValidationDiagnostic] = Field(default_factory=list)


class QualificationResult(ModelOutput):
    execution_status: Literal["completed", "error"]
    workflow_version: str
    tender_id: str
    notice_id: str
    company_knowledge_identity: CompanyKnowledgeIdentity | None = None
    assessment_identity: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    requested_model: str
    assessment_reference_date: str | None
    deadline_assessment: Literal[
        "upcoming_date_only",
        "past_date_only",
        "on_reference_date_time_unknown",
        "upcoming_datetime",
        "past_datetime",
        "on_reference_date",
        "unknown",
        "reference_date_unavailable",
    ]
    extracted_requirements: list[NormalizedExtractedRequirement]
    extraction_diagnostics: list[ExtractionDiagnostic] = Field(default_factory=list)
    semantic_normalizations: list[SemanticNormalization] = Field(default_factory=list)
    semantic_recovery_attempted: bool = False
    semantic_recovery_succeeded: bool | None = None
    semantic_recovery_diagnostics: list[ValidationDiagnostic] = Field(default_factory=list)
    findings: list[QualificationFinding]
    model_calls: list[ModelCallMetrics]
    limitations: list[str]
    human_review_required: Literal[True] = True
    error: QualificationError | None = None
