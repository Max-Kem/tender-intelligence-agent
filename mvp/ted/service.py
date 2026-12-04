"""One interface for live TED results and an explicitly selected reviewed snapshot."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Literal

from pydantic import Field

from ..loader import load_synthetic_knowledge
from ..models import MVPWorkspace
from ..models.base import StrictModel
from .client import DEFAULT_QUERY, TEDSearchClient, TEDAPIError
from .models import TEDNoticeSummary, TEDSourceRecord
from .normalize import TEDNormalizationError, normalize_ted_notice, summarize_notice
from .snapshot import load_reviewed_snapshot


class TEDDiscoveryResult(StrictModel):
    source_mode: Literal["live"] = "live"
    query: str
    scope: str
    retrieved_at: datetime
    total_count: int = Field(ge=0)
    notices: list[TEDNoticeSummary] = Field(default_factory=list)

    @property
    def result_status(self) -> str:
        return "results" if self.notices else "valid_empty_result"


class TEDDiscoveryService:
    def __init__(self, client: TEDSearchClient | None = None) -> None:
        self.client = client or TEDSearchClient()

    def discover(self, *, limit: int = 10, query: str = DEFAULT_QUERY) -> TEDDiscoveryResult:
        page = self.client.search_overview(limit=limit, query=query)
        summaries = [summarize_notice(item) for item in page.notices]
        return TEDDiscoveryResult(
            query=page.query,
            scope=page.scope,
            retrieved_at=page.retrieved_at,
            total_count=page.total_count,
            notices=summaries,
        )

    def select_live_notice(self, publication_number: str) -> TEDSourceRecord | None:
        page = self.client.retrieve_notice(publication_number)
        if page.total_count == 0 and not page.notices:
            return None
        matches = [
            item for item in page.notices
            if item.get("publication-number") == publication_number
        ]
        if page.total_count < 1 or len(matches) != 1:
            raise TEDAPIError("selected_notice_mismatch", "selected_notice", "UnexpectedNoticeCount")
        return normalize_ted_notice(matches[0], retrieved_at=page.retrieved_at)

    @staticmethod
    def select_snapshot(
        *,
        fallback_reason: str,
        path: str | None = None,
    ) -> TEDSourceRecord:
        if path is None:
            return load_reviewed_snapshot(fallback_reason=fallback_reason)
        return load_reviewed_snapshot(path, fallback_reason=fallback_reason)

    @staticmethod
    def load_workspace(
        source_record: TEDSourceRecord,
        *,
        company_path: str | None = None,
        company_version: Literal["v1", "v2"] | None = None,
    ) -> MVPWorkspace:
        company = (
            load_synthetic_knowledge(company_path, version=company_version)
            if company_path
            else load_synthetic_knowledge(version=company_version)
        )
        raw = company.model_dump(mode="json")
        raw["dataset_label"] = f"{source_record.source_mode.title()} TED qualification workspace with synthetic company data"
        raw["data_classification"] = "mixed"
        raw["tender"] = source_record.tender.model_dump(mode="json")
        raw["requirements"] = []
        raw["constraints"] = []
        raw["sessions"] = []
        raw["assessment_reference_date"] = (
            source_record.tender.retrieval.snapshot_date.isoformat()
            if source_record.source_mode == "snapshot" and source_record.tender.retrieval
            else datetime.now(timezone.utc).date().isoformat()
        )
        return MVPWorkspace.model_validate(raw)


def safe_source_record_summary(record: TEDSourceRecord) -> dict[str, object]:
    """Metadata-only summary suitable for local execution evidence."""
    return {
        "source_mode": record.source_mode,
        "notice_id": record.tender.notice_id,
        "source_url": record.source_url,
        "retrieved_at": (
            record.tender.retrieval.retrieved_at.isoformat()
            if record.tender.retrieval and record.tender.retrieval.retrieved_at
            else None
        ),
        "snapshot_date": (
            record.tender.retrieval.snapshot_date.isoformat()
            if record.tender.retrieval and record.tender.retrieval.snapshot_date
            else None
        ),
        "returned_fields": record.retrieved_fields,
        "cpv_codes": record.cpv_codes,
        "excerpt_count": len(record.tender.source_excerpts),
        "transmission_statuses": sorted({item.transmission_status for item in record.tender.source_excerpts}),
        "screening_flag_counts": {
            flag: sum(item.screening_flags.count(flag) for item in record.tender.source_excerpts)
            for flag in sorted({flag for item in record.tender.source_excerpts for flag in item.screening_flags})
        },
        "deadline_precision": record.tender.submission_deadline.precision.value,
        "deadline_observation_count": len(record.deadline_observations),
        "lot_applicability": record.tender.lot_applicability.status.value,
        "warnings": record.warnings,
    }
