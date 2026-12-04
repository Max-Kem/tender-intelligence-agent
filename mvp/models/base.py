"""Shared identifiers, enums, provenance, and information-state models."""

from __future__ import annotations

import json
from datetime import date, datetime
from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


StableId = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=3,
        max_length=80,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
    ),
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True, str_strip_whitespace=True)


class AssessmentStatus(str, Enum):
    SUPPORTED_MATCH = "supported_match"
    CONFIRMED_GAP = "confirmed_gap"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    UNCLEAR_REQUIREMENT = "unclear_requirement"


class EvidenceLevel(str, Enum):
    NOT_PROVIDED = "not_provided"
    SELF_REPORTED = "self_reported"
    DOCUMENTED = "documented"
    VERIFIED = "verified"


class InformationState(str, Enum):
    PRESENT = "present"
    MISSING = "missing"
    UNKNOWN = "unknown"
    EXPLICIT_NEGATIVE = "explicit_negative"
    CONTRADICTORY = "contradictory"


class SourceKind(str, Enum):
    SYNTHETIC_FIXTURE = "synthetic_fixture"
    COMPANY_PROFILE = "company_profile"
    COMPANY_DOCUMENT = "company_document"
    TENDER_SOURCE = "tender_source"
    USER_RESPONSE = "user_response"
    INVENTORY_REVIEW = "inventory_review"


class CoverageStatus(str, Enum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    UNKNOWN = "unknown"
    UNAVAILABLE = "unavailable"
    NOT_REVIEWED = "not_reviewed"


class LotApplicabilityStatus(str, Enum):
    CONFIRMED = "confirmed"
    NOTICE_LEVEL = "notice_level"
    UNMAPPED = "unmapped"
    UNKNOWN = "unknown"
    NOT_APPLICABLE = "not_applicable"


class DeadlinePrecision(str, Enum):
    DATE_ONLY = "date_only"
    DATE_TIME = "date_time"
    UNKNOWN = "unknown"


class RequirementKind(str, Enum):
    SERVICE_SCOPE = "service_scope"
    ELIGIBILITY = "eligibility"
    SELECTION_CRITERION = "selection_criterion"
    SUBMISSION_CONDITION = "submission_condition"
    DELIVERY_CONDITION = "delivery_condition"


class ConstraintOperator(str, Enum):
    EQUALS = "equals"
    AT_LEAST = "at_least"
    GREATER_THAN = "greater_than"
    AT_MOST = "at_most"
    LESS_THAN = "less_than"
    WITHIN_YEARS = "within_years"


class ReferenceInventoryStatus(str, Enum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    UNKNOWN = "unknown"


class ReferenceDateCompleteness(str, Enum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    UNKNOWN = "unknown"


class Provenance(StrictModel):
    source_kind: SourceKind
    source_id: StableId
    locator: str | None = None
    recorded_at: datetime | None = None


class CompanyKnowledgeIdentity(StrictModel):
    version: Literal["v1", "v2"]
    source_filename: str = Field(min_length=1, max_length=200)
    fingerprint_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class VerificationMetadata(StrictModel):
    """Records who/what verified a fact without requiring a personal name."""

    reviewer_role: str = Field(min_length=2, max_length=80)
    method: str = Field(min_length=3, max_length=200)
    verified_at: datetime
    scope: str = Field(min_length=3, max_length=300)
    synthetic_validation: bool = False

    @model_validator(mode="after")
    def require_timezone(self) -> "VerificationMetadata":
        if self.verified_at.tzinfo is None or self.verified_at.utcoffset() is None:
            raise ValueError("verified_at must include a timezone")
        return self


class SourceCoverage(StrictModel):
    status: CoverageStatus
    available_fields: list[str] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    not_reviewed_sections: list[str] = Field(default_factory=list)
    note: str = Field(min_length=3, max_length=500)

    @model_validator(mode="after")
    def validate_coverage_lists(self) -> "SourceCoverage":
        groups = [
            set(self.available_fields),
            set(self.missing_fields),
            set(self.not_reviewed_sections),
        ]
        for index, first in enumerate(groups):
            if any(first & later for later in groups[index + 1 :]):
                raise ValueError("coverage fields cannot be listed in multiple categories")
        if self.status == CoverageStatus.COMPLETE and (self.missing_fields or self.not_reviewed_sections):
            raise ValueError("complete coverage cannot list missing or unreviewed sections")
        return self


class LotApplicability(StrictModel):
    status: LotApplicabilityStatus
    lot_id: StableId | None = None
    note: str = Field(min_length=3, max_length=300)

    @model_validator(mode="after")
    def validate_lot_id(self) -> "LotApplicability":
        if self.status == LotApplicabilityStatus.CONFIRMED and self.lot_id is None:
            raise ValueError("confirmed lot applicability requires lot_id")
        if self.status != LotApplicabilityStatus.CONFIRMED and self.lot_id is not None:
            raise ValueError("lot_id is only allowed when applicability is confirmed")
        return self


class FactObservation(StrictModel):
    observation_id: StableId
    value: Any
    evidence_id: StableId
    provenance: Provenance

    @model_validator(mode="after")
    def observation_must_have_value(self) -> "FactObservation":
        if self.value is None:
            raise ValueError("an observation must preserve an explicit value")
        return self


class InformationValue(StrictModel):
    """Preserves missing, unknown, negative, zero, and conflicting values distinctly."""

    state: InformationState
    value: Any | None = None
    observations: list[FactObservation] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_state_and_value(self) -> "InformationValue":
        if self.state in {InformationState.MISSING, InformationState.UNKNOWN}:
            if self.value is not None or self.observations:
                raise ValueError("missing/unknown information cannot carry a value or observations")
        elif self.state in {InformationState.PRESENT, InformationState.EXPLICIT_NEGATIVE}:
            if self.value is None or self.observations:
                raise ValueError("present/negative information requires one explicit value")
        else:
            if self.value is not None or len(self.observations) < 2:
                raise ValueError("contradictory information requires at least two preserved observations")
            values = {
                json.dumps(item.value, sort_keys=True, ensure_ascii=True, default=str)
                for item in self.observations
            }
            if len(values) < 2:
                raise ValueError("contradictory observations must disagree")
        return self


def unique_ids(values: list[str], label: str) -> None:
    if len(values) != len(set(values)):
        raise ValueError(f"{label} identifiers must be unique")


def require_known_refs(refs: list[str], known: set[str], label: str) -> None:
    missing = sorted(set(refs) - known)
    if missing:
        raise ValueError(f"{label} contains unknown references: {', '.join(missing)}")
