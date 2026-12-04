"""Company assertions, evidence records, service capabilities, and references."""

from __future__ import annotations

from datetime import date
from enum import Enum

from pydantic import Field, model_validator

from .base import (
    EvidenceLevel,
    InformationState,
    InformationValue,
    Provenance,
    ReferenceDateCompleteness,
    ReferenceInventoryStatus,
    SourceKind,
    StableId,
    StrictModel,
    VerificationMetadata,
    unique_ids,
)


class EvidenceKind(str, Enum):
    PROFILE_STATEMENT = "profile_statement"
    COMPANY_DOCUMENT = "company_document"
    FINANCIAL_RECORD = "financial_record"
    INSURANCE_RECORD = "insurance_record"
    FORMAL_RECORD = "formal_record"
    SERVICE_CATALOGUE = "service_catalogue"
    REFERENCE_RECORD = "reference_record"
    USER_RESPONSE = "user_response"
    ABSENCE_CHECK = "absence_check"
    OTHER = "other"


class EvidenceRecord(StrictModel):
    evidence_id: StableId
    label: str = Field(min_length=2, max_length=160)
    kind: EvidenceKind
    evidence_level: EvidenceLevel
    provenance: Provenance
    summary: str = Field(min_length=3, max_length=600)
    synthetic: bool
    artifact_ref: str | None = None
    verification: VerificationMetadata | None = None

    @model_validator(mode="after")
    def validate_evidence_level(self) -> "EvidenceRecord":
        if self.evidence_level == EvidenceLevel.VERIFIED:
            if self.verification is None:
                raise ValueError("verified evidence requires verification metadata")
            if self.synthetic != self.verification.synthetic_validation:
                raise ValueError("synthetic verification metadata must match the record classification")
        elif self.verification is not None:
            raise ValueError("verification metadata is only valid for verified evidence")
        if self.evidence_level == EvidenceLevel.NOT_PROVIDED and self.artifact_ref is not None:
            raise ValueError("not_provided evidence cannot point to an artifact")
        if (
            self.provenance.source_kind == SourceKind.USER_RESPONSE
            and self.evidence_level != EvidenceLevel.SELF_REPORTED
        ):
            raise ValueError("user-response evidence must remain self_reported")
        return self


class CompanyAssertion(StrictModel):
    assertion_id: StableId
    subject_key: str = Field(min_length=3, max_length=120)
    statement: str = Field(min_length=3, max_length=500)
    fact: InformationValue
    evidence_level: EvidenceLevel
    provenance: Provenance
    evidence_ids: list[StableId] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_evidence_links(self) -> "CompanyAssertion":
        if self.evidence_level == EvidenceLevel.NOT_PROVIDED:
            if self.evidence_ids:
                raise ValueError("not_provided assertions cannot link supporting evidence")
            if self.fact.state not in {InformationState.MISSING, InformationState.UNKNOWN}:
                raise ValueError("not_provided assertions must be missing or unknown")
        elif not self.evidence_ids:
            raise ValueError("assertions above not_provided require evidence_ids")

        if self.fact.state == InformationState.CONTRADICTORY:
            observed_ids = {item.evidence_id for item in self.fact.observations}
            if observed_ids != set(self.evidence_ids):
                raise ValueError("contradictory observations and assertion evidence_ids must match")
        unique_ids(self.evidence_ids, "assertion evidence")
        return self


class ServiceCapability(StrictModel):
    service_id: StableId
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(min_length=3, max_length=400)
    assertion_ids: list[StableId] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_assertions(self) -> "ServiceCapability":
        unique_ids(self.assertion_ids, "service assertion")
        return self


class CompanyProfile(StrictModel):
    company_id: StableId
    name: str = Field(min_length=3, max_length=180)
    industry: str = Field(min_length=3, max_length=160)
    country: str = Field(min_length=2, max_length=80)
    founded_year: int = Field(ge=1800, le=2200)
    synthetic: bool
    provenance: Provenance
    services: list[ServiceCapability] = Field(min_length=1)
    assertion_ids: list[StableId] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_profile_links(self) -> "CompanyProfile":
        unique_ids([item.service_id for item in self.services], "service")
        unique_ids(self.assertion_ids, "company assertion")
        return self


class ReferenceProject(StrictModel):
    project_id: StableId
    label: str = Field(min_length=3, max_length=160)
    client_label: str = Field(min_length=3, max_length=120)
    recipient_type: str = Field(min_length=3, max_length=80)
    sector: str = Field(min_length=3, max_length=100)
    description: str = Field(min_length=3, max_length=700)
    service_tags: list[str] = Field(min_length=1)
    project_role: InformationValue
    date_completeness: ReferenceDateCompleteness
    start_date: date | None = None
    end_date: date | None = None
    contract_value_eur: InformationValue
    evidence_level: EvidenceLevel
    evidence_ids: list[StableId] = Field(default_factory=list)
    provenance: Provenance
    synthetic: bool

    @model_validator(mode="after")
    def validate_reference_details(self) -> "ReferenceProject":
        if self.date_completeness == ReferenceDateCompleteness.COMPLETE:
            if self.start_date is None or self.end_date is None:
                raise ValueError("complete project dates require both start_date and end_date")
        elif self.date_completeness == ReferenceDateCompleteness.PARTIAL:
            if (self.start_date is None) == (self.end_date is None):
                raise ValueError("partial project dates require exactly one date")
        elif self.start_date is not None or self.end_date is not None:
            raise ValueError("unknown project dates cannot carry date values")

        if self.start_date is not None and self.end_date is not None and self.start_date > self.end_date:
            raise ValueError("project start_date cannot be after end_date")
        if self.evidence_level == EvidenceLevel.NOT_PROVIDED and self.evidence_ids:
            raise ValueError("not_provided reference cannot link evidence")
        if self.evidence_level != EvidenceLevel.NOT_PROVIDED and not self.evidence_ids:
            raise ValueError("reference with an evidence level requires evidence_ids")
        unique_ids(self.evidence_ids, "reference evidence")
        return self


class ReferenceInventory(StrictModel):
    inventory_id: StableId
    status: ReferenceInventoryStatus
    coverage_scope: str = Field(min_length=5, max_length=400)
    as_of_date: date
    projects: list[ReferenceProject] = Field(default_factory=list)
    known_gaps: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_inventory_completeness(self) -> "ReferenceInventory":
        unique_ids([item.project_id for item in self.projects], "reference project")
        if self.status == ReferenceInventoryStatus.COMPLETE and self.known_gaps:
            raise ValueError("a complete inventory cannot list known_gaps")
        if self.status == ReferenceInventoryStatus.PARTIAL and not self.known_gaps:
            raise ValueError("a partial inventory must describe its known_gaps")
        return self


class ServiceCapacityRecord(StrictModel):
    """Evidence-linked, service-specific capacity for a defined period."""

    capacity_id: StableId
    service_id: StableId
    scope: str = Field(min_length=3, max_length=180)
    available_quantity: float = Field(ge=0)
    unit: str = Field(min_length=1, max_length=40)
    period_start: date
    period_end: date
    evidence_level: EvidenceLevel
    evidence_ids: list[StableId] = Field(min_length=1)
    provenance: Provenance

    @model_validator(mode="after")
    def validate_capacity_period(self) -> "ServiceCapacityRecord":
        if self.period_start > self.period_end:
            raise ValueError("service capacity period_start cannot be after period_end")
        if self.evidence_level == EvidenceLevel.NOT_PROVIDED:
            raise ValueError("capacity records require an evidence level above not_provided")
        unique_ids(self.evidence_ids, "capacity evidence")
        return self
