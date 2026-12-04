"""Tender excerpts, coverage, requirements, constraints, and deadline precision."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import Field, model_validator

from .base import (
    ConstraintOperator,
    DeadlinePrecision,
    LotApplicability,
    Provenance,
    RequirementKind,
    SourceCoverage,
    StableId,
    StrictModel,
)


class DeadlineInfo(StrictModel):
    precision: DeadlinePrecision
    date_value: date | None = None
    datetime_value: datetime | None = None
    source_excerpt_id: StableId | None = None

    @model_validator(mode="after")
    def validate_precision(self) -> "DeadlineInfo":
        if self.precision == DeadlinePrecision.DATE_ONLY:
            if self.date_value is None or self.datetime_value is not None:
                raise ValueError("date_only deadline requires only date_value")
        elif self.precision == DeadlinePrecision.DATE_TIME:
            if self.datetime_value is None or self.date_value is not None:
                raise ValueError("date_time deadline requires only datetime_value")
        elif self.date_value is not None or self.datetime_value is not None:
            raise ValueError("unknown deadline precision cannot carry a parsed value")
        if self.datetime_value is not None:
            if self.datetime_value.tzinfo is None or self.datetime_value.utcoffset() is None:
                raise ValueError("date_time deadline must include a timezone")
        return self


class TenderSourceExcerpt(StrictModel):
    excerpt_id: StableId
    text: str = Field(min_length=1, max_length=3000)
    language: str = Field(min_length=2, max_length=20)
    provenance: Provenance
    coverage: SourceCoverage
    # Set only when reviewed source structure explicitly maps this entire
    # excerpt to a lot/scope. Flattened arrays and selected-lot state are not
    # sufficient evidence for this field.
    requirement_lot_applicability: LotApplicability | None = None
    # Real public-source text remains ineligible for model transmission until
    # a person has reviewed the excerpt. Synthetic fixtures are unaffected.
    transmission_status: Literal["not_reviewed", "approved", "blocked"] = "not_reviewed"
    screening_flags: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def flagged_text_cannot_be_approved(self) -> "TenderSourceExcerpt":
        if self.screening_flags and self.transmission_status == "approved":
            raise ValueError("excerpt with screening flags cannot be approved for external model transmission")
        return self


class TenderRetrievalMetadata(StrictModel):
    source_mode: Literal["synthetic", "live", "snapshot"]
    retrieved_at: datetime | None = None
    snapshot_date: date | None = None
    fallback_reason: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_retrieval_mode(self) -> "TenderRetrievalMetadata":
        if self.source_mode == "live":
            if self.retrieved_at is None or self.snapshot_date is not None or self.fallback_reason is not None:
                raise ValueError("live source metadata requires retrieved_at and excludes snapshot fields")
            if self.retrieved_at.tzinfo is None or self.retrieved_at.utcoffset() is None:
                raise ValueError("live retrieved_at must include a timezone")
        elif self.source_mode == "snapshot":
            if self.snapshot_date is None or self.retrieved_at is not None or not self.fallback_reason:
                raise ValueError("snapshot source metadata requires snapshot_date and fallback_reason only")
        elif self.retrieved_at is not None or self.snapshot_date is not None or self.fallback_reason is not None:
            raise ValueError("synthetic source metadata cannot carry retrieval fields")
        return self


class TenderSourceIdentity(StrictModel):
    """Stable provenance for one retrieved publication and selected lot."""

    source_id: StableId
    source_url: str = Field(min_length=8, max_length=500)
    publication_version: str = Field(min_length=1, max_length=20)
    source_fingerprint_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    selected_lot_id: StableId
    retrieved_at: datetime | None = None

    @model_validator(mode="after")
    def validate_retrieval_timestamp(self) -> "TenderSourceIdentity":
        if self.retrieved_at is not None and (
            self.retrieved_at.tzinfo is None or self.retrieved_at.utcoffset() is None
        ):
            raise ValueError("source identity retrieved_at must include a timezone")
        return self


class Tender(StrictModel):
    tender_id: StableId
    notice_id: str = Field(min_length=3, max_length=100)
    title: str = Field(min_length=3, max_length=300)
    source_excerpts: list[TenderSourceExcerpt] = Field(min_length=1)
    source_coverage: SourceCoverage
    lot_applicability: LotApplicability
    submission_deadline: DeadlineInfo
    retrieval: TenderRetrievalMetadata | None = None
    source_identity: TenderSourceIdentity | None = None
    submission_deadline_source_paths: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_excerpts(self) -> "Tender":
        from .base import unique_ids

        unique_ids([item.excerpt_id for item in self.source_excerpts], "source excerpt")
        if self.source_identity is not None:
            if self.lot_applicability.status.value != "confirmed" or (
                self.lot_applicability.lot_id != self.source_identity.selected_lot_id
            ):
                raise ValueError("source identity selected lot must match confirmed tender lot applicability")
            source_ids = {item.provenance.source_id for item in self.source_excerpts}
            if source_ids != {self.source_identity.source_id}:
                raise ValueError("source identity source_id must match every tender excerpt")
            if self.retrieval is not None and self.retrieval.retrieved_at != self.source_identity.retrieved_at:
                raise ValueError("source identity and retrieval metadata timestamps must match")
        return self


class RequirementSourceQuote(StrictModel):
    source_excerpt_id: StableId
    quote: str = Field(min_length=3, max_length=1000)
    source_unit_id: StableId | None = None


class Requirement(StrictModel):
    requirement_id: StableId
    statement: str = Field(min_length=3, max_length=1000)
    kind: RequirementKind
    source_excerpt_ids: list[StableId] = Field(min_length=1)
    source_quotes: list["RequirementSourceQuote"] = Field(default_factory=list)
    lot_applicability: LotApplicability
    mandatory: bool | None = None


class ExplicitConstraint(StrictModel):
    constraint_id: StableId
    requirement_id: StableId
    source_excerpt_id: StableId
    operator: ConstraintOperator
    value: int | float | str | bool
    unit: str | None = None
    note: str | None = None
    source_quote: str | None = Field(default=None, min_length=3, max_length=1000)
