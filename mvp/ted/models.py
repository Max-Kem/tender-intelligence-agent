"""Typed TED discovery records; raw API envelopes are not persisted."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import Field

from ..models import Tender
from ..models.base import StrictModel


class TEDNoticeSummary(StrictModel):
    publication_number: str = Field(min_length=3, max_length=100)
    title: str = Field(min_length=3, max_length=300)
    title_language: str
    publication_date: date | None = None
    notice_type: str | None = None
    cpv_codes: list[str] = Field(default_factory=list)
    deadline_values: list[str] = Field(default_factory=list)
    source_url: str


class TEDDeadlineObservation(StrictModel):
    date_value: str
    time_value: str | None = None
    precision_observed: Literal[
        "date_only",
        "date_time_timezone_unknown",
        "date_time_timezone_explicit",
        "date_time_association_unresolved",
        "unparseable",
    ]
    timezone: str | None = None
    source_field: str
    source_locator: str | None = None
    source_item_index: int | None = None
    lot_applicability: Literal["unmapped", "notice_level"] = "unmapped"
    note: str


class TEDSourceRecord(StrictModel):
    source_mode: Literal["live", "snapshot"]
    tender: Tender
    source_url: str
    retrieved_fields: list[str]
    cpv_codes: list[str] = Field(default_factory=list)
    publication_date: date | None = None
    notice_type: str | None = None
    deadline_observations: list[TEDDeadlineObservation] = Field(default_factory=list)
    unassociated_deadline_times: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
