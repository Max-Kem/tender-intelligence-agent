"""Allowlisted TED field normalization and conservative text screening."""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Any

from ..models import (
    CoverageStatus,
    DeadlineInfo,
    DeadlinePrecision,
    LotApplicability,
    LotApplicabilityStatus,
    Provenance,
    SourceCoverage,
    SourceKind,
    Tender,
    TenderRetrievalMetadata,
    TenderSourceExcerpt,
)
from .client import PUBLICATION_NUMBER_RE
from .models import TEDDeadlineObservation, TEDNoticeSummary, TEDSourceRecord


OFFICIAL_NOTICE_URL = "https://ted.europa.eu/en/notice/-/detail/{publication_number}"
EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)
IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}(?:[ -]?[A-Z0-9]){11,30}\b", re.I)
PHONE_RE = re.compile(r"(?<!\w)(?:\+\d[\d ()/.-]{7,}\d|00\d[\d ()/.-]{7,}\d)(?!\w)")
INJECTION_RE = re.compile(
    r"\b(ignore (?:all )?(?:previous|prior) instructions|system prompt|developer message|"
    r"reveal (?:the )?(?:prompt|credentials)|act as an assistant)\b",
    re.I,
)
CPV_RE = re.compile(r"^\d{8}(?:-\d)?$")
DATE_WITH_ZONE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})(Z|[+-]\d{2}:?\d{2})?$", re.I)
TIMEZONE_SUFFIX_RE = re.compile(r"(?:Z|[+-]\d{2}:?\d{2})$", re.I)


class TEDNormalizationError(ValueError):
    def __init__(self, code: str, field_path: str):
        super().__init__(code)
        self.code = code
        self.field_path = field_path


def source_url(publication_number: str) -> str:
    if not PUBLICATION_NUMBER_RE.fullmatch(publication_number):
        raise TEDNormalizationError("invalid_publication_number", "publication-number")
    return OFFICIAL_NOTICE_URL.format(publication_number=publication_number)


def _language_texts(value: Any) -> list[tuple[str, str, int | None]]:
    """Select one preferred language but preserve every value within that language."""
    if isinstance(value, str):
        return [("und", value, None)] if value.strip() else []
    if isinstance(value, dict):
        for language in ("deu", "eng"):
            if language in value:
                chosen = value[language]
                items = chosen if isinstance(chosen, list) else [chosen]
                return [
                    (language, item.strip(), index if isinstance(chosen, list) else None)
                    for index, item in enumerate(items)
                    if isinstance(item, str) and item.strip()
                ]
        # Some projections provide localized items as [{"language":"deu","text":"..."}].
        language = value.get("language") or value.get("lang") or "und"
        text = value.get("text") or value.get("value") or value.get("#text")
        if isinstance(text, str) and text.strip():
            return [(str(language), text.strip(), None)]
        return []
    if isinstance(value, list):
        result: list[tuple[str, str, int | None]] = []
        for index, item in enumerate(value):
            parsed = _language_texts(item)
            for language, text, nested_index in parsed:
                result.append((language, text, nested_index if nested_index is not None else index))
        return result
    return []


def _scalar_values(value: Any) -> list[tuple[str, int | None]]:
    if isinstance(value, str):
        return [(value.strip(), None)] if value.strip() else []
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return [(str(value), None)]
    if isinstance(value, list):
        result = []
        for index, item in enumerate(value):
            if isinstance(item, (str, int, float)) and not isinstance(item, bool) and str(item).strip():
                result.append((str(item).strip(), index))
        return result
    return []


def _screen_text(text: str) -> tuple[str, list[str]]:
    flags: set[str] = set()
    if INJECTION_RE.search(text):
        flags.add("instruction_like_text")

    def redact(pattern: re.Pattern[str], flag: str, replacement: str, value: str) -> str:
        nonlocal flags
        cleaned, count = pattern.subn(replacement, value)
        if count:
            flags.add(flag)
        return cleaned

    cleaned = redact(URL_RE, "external_url_removed", "[external link removed]", text)
    cleaned = redact(EMAIL_RE, "email_pattern_redacted", "[email redacted]", cleaned)
    cleaned = redact(PHONE_RE, "phone_pattern_redacted", "[phone redacted]", cleaned)
    cleaned = redact(IBAN_RE, "iban_pattern_redacted", "[identifier redacted]", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned, sorted(flags)


def _parse_date(value: str) -> date | None:
    match = DATE_WITH_ZONE_RE.fullmatch(value)
    if not match:
        return None
    try:
        return date.fromisoformat(match.group(1))
    except ValueError:
        return None


def _timezone_suffix(value: str | None) -> str | None:
    if not value:
        return None
    match = TIMEZONE_SUFFIX_RE.search(value)
    if not match:
        return None
    zone = match.group(0)
    if zone.upper() == "Z":
        return "+00:00"
    if re.fullmatch(r"[+-]\d{4}", zone):
        return f"{zone[:3]}:{zone[3:]}"
    try:
        datetime.fromisoformat(f"2000-01-01T00:00:00{zone}")
    except ValueError:
        return None
    return zone


def _source_locator(
    url: str,
    field: str,
    item_index: int | list[int] | None,
    field_provenance: dict[str, list[dict[str, Any]]],
    source_mode: str,
) -> str:
    if source_mode == "live":
        if isinstance(item_index, list):
            index_text = ",".join(str(index) for index in item_index)
            return f"{url}#{field}[{index_text}]"
        return f"{url}#{field}" + (f"[{item_index}]" if item_index is not None else "")
    entries = field_provenance.get(field, [])
    selected = None
    for entry in entries:
        indices = entry.get("source_item_indices", [])
        scalar_index = item_index[0] if isinstance(item_index, list) and item_index else item_index
        if scalar_index is None or entry.get("snapshot_item_index") == scalar_index or scalar_index in indices:
            selected = entry
            break
    if selected is None and len(entries) == 1:
        selected = entries[0]
    if selected is None:
        return f"{url}#{field}; original field-level provenance retained in snapshot metadata"
    source_paths = selected.get("source_paths") or [selected.get("source_path") or field]
    indices = selected.get("source_item_indices", [])
    locator = "; ".join(f"{url}#{source_path}" for source_path in source_paths)
    if indices:
        locator += "; source item indices " + ",".join(str(index) for index in indices)
    return locator


def summarize_notice(notice: dict[str, Any]) -> TEDNoticeSummary:
    publication_number = notice.get("publication-number")
    if not isinstance(publication_number, str) or not PUBLICATION_NUMBER_RE.fullmatch(publication_number):
        raise TEDNormalizationError("missing_or_invalid_notice_id", "publication-number")
    title_values = _language_texts(notice.get("notice-title"))
    if not title_values:
        title_values = _language_texts(notice.get("title-proc"))
    if not title_values:
        raise TEDNormalizationError("missing_notice_title", "notice-title")
    language, title, _ = title_values[0]
    safe_title, _ = _screen_text(title)
    if len(safe_title) > 300:
        safe_title = safe_title[:297].rstrip() + "..."
    pub_date = notice.get("publication-date")
    parsed_publication_date = None
    if isinstance(pub_date, str):
        parsed_publication_date = _parse_date(pub_date[:10])
    cpv_values = _scalar_values(notice.get("classification-cpv"))
    cpvs = sorted({value for value, _ in cpv_values if CPV_RE.fullmatch(value)})
    deadline_values = sorted({value for value, _ in _scalar_values(notice.get("deadline-receipt-tender-date-lot"))})
    notice_type = notice.get("notice-type")
    if not isinstance(notice_type, str):
        notice_type = None
    return TEDNoticeSummary(
        publication_number=publication_number,
        title=safe_title,
        title_language=language,
        publication_date=parsed_publication_date,
        notice_type=notice_type,
        cpv_codes=cpvs,
        deadline_values=deadline_values,
        source_url=source_url(publication_number),
    )


def normalize_ted_notice(
    notice: dict[str, Any],
    *,
    retrieved_at: datetime | None = None,
    source_mode: str = "live",
    snapshot_date: date | None = None,
    fallback_reason: str | None = None,
    field_provenance: dict[str, list[dict[str, Any]]] | None = None,
) -> TEDSourceRecord:
    """Convert one selected API result to the MVP Tender contract."""
    summary = summarize_notice(notice)
    if source_mode == "live":
        retrieved_at = retrieved_at or datetime.now(timezone.utc)
        if retrieved_at.tzinfo is None or retrieved_at.utcoffset() is None:
            raise ValueError("retrieved_at must be timezone-aware")
    elif source_mode == "snapshot":
        if retrieved_at is not None or snapshot_date is None or not fallback_reason:
            raise ValueError("snapshot normalization requires snapshot_date and an explicit fallback_reason")
    else:
        raise ValueError("source_mode must be live or snapshot")
    notice_id = summary.publication_number
    url = summary.source_url
    provenance = Provenance(
        source_kind=SourceKind.TENDER_SOURCE,
        source_id=f"TED:{notice_id}",
        locator=url,
        recorded_at=retrieved_at,
    )

    unmerged_specs: list[tuple[str, str, int | None, str]] = []
    for field, label in (
        ("description-proc", "Procedure description"),
        ("description-lot", "Lot description"),
        ("selection-criterion-description-lot", "Selection criterion description"),
    ):
        for language, text, item_index in _language_texts(notice.get(field)):
            if text:
                unmerged_specs.append((field, language, item_index, text))

    grouped_specs: dict[tuple[str, str, str], list[int]] = {}
    for field, language, item_index, text in unmerged_specs:
        grouped_specs.setdefault((field, language, text), [])
        if item_index is not None:
            grouped_specs[(field, language, text)].append(item_index)
    excerpt_specs: list[tuple[str, str, list[int] | None, str]] = []
    for (field, language, text), indices in grouped_specs.items():
        excerpt_specs.append((field, language, sorted(set(indices)) if indices else None, text))

    missing_detail_fields = [
        field for field in (
            "description-proc",
            "description-lot",
            "selection-criterion-description-lot",
            "deadline-receipt-tender-date-lot",
        )
        if not notice.get(field)
    ]
    not_reviewed = ["complete notice", "linked procurement documents", "attachments"]
    excerpt_objects: list[TenderSourceExcerpt] = []
    field_value_counts: dict[str, int] = {}
    for field, language, item_indices, original_text in excerpt_specs:
        safe_text, flags = _screen_text(original_text)
        field_value_counts[field] = field_value_counts.get(field, 0) + 1
        if not safe_text:
            continue
        was_truncated = len(safe_text) > 3000
        if was_truncated:
            safe_text = safe_text[:2997].rstrip() + "..."
            flags.append("excerpt_truncated")
        excerpt_id = f"TED-{notice_id}-{field.upper().replace('-', '-')}-{field_value_counts[field]:02d}"
        # Stable IDs disallow some source field punctuation; hyphens remain valid.
        excerpt_id = re.sub(r"[^A-Za-z0-9._:-]", "-", excerpt_id)
        scope_note = (
            "Exact duplicate values are deduplicated within this source field; every original array index is retained as provenance only. "
            "The flattened projection does not establish criterion-to-lot relationships."
            if item_indices is not None
            else "Search API text field retained as an excerpt; lot applicability is not inferred."
        )
        coverage = SourceCoverage(
            status=CoverageStatus.PARTIAL,
            available_fields=[field],
            missing_fields=[],
            not_reviewed_sections=not_reviewed,
            note=scope_note,
        )
        excerpt_objects.append(
            TenderSourceExcerpt(
                excerpt_id=excerpt_id,
                text=safe_text,
                language=language,
                provenance=provenance.model_copy(
                    update={
                        "locator": _source_locator(
                            url,
                            field,
                            item_indices,
                            field_provenance or {},
                            source_mode,
                        )
                    }
                ),
                coverage=coverage,
                transmission_status="blocked" if flags else "not_reviewed",
                screening_flags=flags,
            )
        )

    if not excerpt_objects:
        safe_title, flags = _screen_text(summary.title)
        excerpt_objects.append(
            TenderSourceExcerpt(
                excerpt_id=f"TED-{notice_id}-TITLE-01",
                text=safe_title,
                language=summary.title_language,
                provenance=provenance,
                coverage=SourceCoverage(
                    status=CoverageStatus.PARTIAL,
                    available_fields=["notice-title"],
                    missing_fields=missing_detail_fields,
                    not_reviewed_sections=not_reviewed,
                    note="Only the title was available as safe text; no requirements are inferred.",
                ),
                transmission_status="blocked" if flags else "not_reviewed",
                screening_flags=flags,
            )
        )

    proc_title_values = _language_texts(notice.get("title-proc"))
    tender_title = proc_title_values[0][1] if proc_title_values else summary.title
    tender_title, title_flags = _screen_text(tender_title)
    tender_title = tender_title[:297].rstrip() + "..." if len(tender_title) > 300 else tender_title
    if title_flags:
        # A risky title cannot be allowed through the graph's source review gate.
        for index, excerpt in enumerate(excerpt_objects):
            excerpt_objects[index] = excerpt.model_copy(
                update={
                    "transmission_status": "blocked",
                    "screening_flags": sorted(set([*excerpt.screening_flags, *title_flags])),
                }
            )

    has_lot_text = bool(notice.get("description-lot") or notice.get("selection-criterion-description-lot"))
    lot_applicability = LotApplicability(
        status=LotApplicabilityStatus.UNMAPPED if has_lot_text else LotApplicabilityStatus.NOTICE_LEVEL,
        note=(
            "TED Search API returns flattened lot-level values; no mapping is inferred from array position."
            if has_lot_text
            else "Only notice-level content was available in the selected fields."
        ),
    )

    date_values = _scalar_values(notice.get("deadline-receipt-tender-date-lot"))
    time_values = _scalar_values(notice.get("deadline-receipt-tender-time-lot"))
    unique_date_texts = {value for value, _ in date_values}
    unique_time_texts = {value for value, _ in time_values}
    date_zones = {_timezone_suffix(value) for value in unique_date_texts}
    date_zones.discard(None)
    time_zones = {_timezone_suffix(value) for value in unique_time_texts}
    time_zones.discard(None)
    zone_conflict = bool(date_zones and time_zones and date_zones != time_zones)
    unambiguous_temporal_pair = (
        len(unique_date_texts) == 1
        and len(unique_time_texts) == 1
        and not zone_conflict
    )
    common_time = next(iter(unique_time_texts)) if unambiguous_temporal_pair else None
    deadline_observations: list[TEDDeadlineObservation] = []
    for index, (date_text, item_index) in enumerate(date_values):
        # Combine fields only where there is one distinct date and one distinct
        # time. Positional alignment across flattened arrays is never used.
        matching_time = common_time if unambiguous_temporal_pair else None
        explicit_zone = bool(
            matching_time
            and (_timezone_suffix(matching_time) or _timezone_suffix(date_text))
        )
        parsed_date = _parse_date(date_text)
        precision = (
            "unparseable" if parsed_date is None
            else "date_time_association_unresolved" if time_values and not unambiguous_temporal_pair
            else "date_only" if matching_time is None
            else "date_time_timezone_explicit" if explicit_zone
            else "date_time_timezone_unknown"
        )
        zone = None
        if explicit_zone and matching_time:
            zone = _timezone_suffix(matching_time) or _timezone_suffix(date_text)
        elif _timezone_suffix(date_text):
            zone = _timezone_suffix(date_text)
        deadline_observations.append(
            TEDDeadlineObservation(
                date_value=date_text,
                time_value=matching_time,
                precision_observed=precision,
                timezone=zone,
                source_field="deadline-receipt-tender-date-lot",
                source_locator=_source_locator(
                    url,
                    "deadline-receipt-tender-date-lot",
                    item_index,
                    field_provenance or {},
                    source_mode,
                ),
                source_item_index=item_index,
                lot_applicability="unmapped",
                note="Source item order is provenance only; date/time or date-to-lot associations are not inferred from array position.",
            )
        )

    # This allowlisted TED field is flattened from lot-level values. It can
    # establish an observation, but not which lot it governs. Keep the
    # authoritative Tender deadline unknown until applicability is confirmed.
    deadline_info = DeadlineInfo(precision=DeadlinePrecision.UNKNOWN)

    available_fields = sorted(
        field for field in DETAIL_FIELDS_LOCAL
        if notice.get(field) not in (None, "", [], {})
    )
    known_source_fields = {
        "title-proc", "notice-title", "description-proc", "description-lot",
        "selection-criterion-description-lot", "classification-cpv",
        "deadline-receipt-tender-date-lot", "deadline-receipt-tender-time-lot",
        "publication-date", "notice-type",
    }
    missing_fields = sorted(
        field for field in known_source_fields
        if notice.get(field) in (None, "", [], {})
    )
    coverage = SourceCoverage(
        status=CoverageStatus.PARTIAL,
        available_fields=available_fields,
        missing_fields=missing_fields,
        not_reviewed_sections=not_reviewed,
        note=(
            "Selected fields from one TED Search API result only. Missing selection-criteria data does not mean "
            "the notice has no requirements; lot mapping, complete documents, and attachments remain unreviewed."
        ),
    )
    retrieval = (
        TenderRetrievalMetadata(source_mode="live", retrieved_at=retrieved_at)
        if source_mode == "live"
        else TenderRetrievalMetadata(
            source_mode="snapshot",
            snapshot_date=snapshot_date,
            fallback_reason=fallback_reason,
        )
    )
    tender = Tender(
        tender_id=f"TED-TENDER-{notice_id}",
        notice_id=notice_id,
        title=tender_title or summary.title,
        source_excerpts=excerpt_objects,
        source_coverage=coverage,
        lot_applicability=lot_applicability,
        submission_deadline=deadline_info,
        retrieval=retrieval,
    )
    warnings = []
    if not notice.get("selection-criterion-description-lot"):
        warnings.append("Selection-criteria text was not returned in selected fields; this is not evidence that none exist.")
    if len(deadline_observations) > 1:
        warnings.append(
            "Multiple flattened deadline observations are retained without lot mapping; a Tender date is used only when all values agree."
        )
    if deadline_observations:
        warnings.append(
            "Deadline information was observed in a flattened lot-level field; applicability is unresolved, so no authoritative Tender deadline was assigned."
        )
    elif deadline_observations and deadline_observations[0].precision_observed == "date_time_timezone_unknown":
        warnings.append("Deadline time was returned without an explicit timezone; normalized deadline remains unknown.")
    if time_values and not unambiguous_temporal_pair:
        warnings.append("Flattened deadline times could not be safely associated with date values; time values are retained separately.")
    if has_lot_text:
        warnings.append("Lot-level text is present, but item-to-lot association is not established by the flattened response.")

    return TEDSourceRecord(
        source_mode=source_mode,
        tender=tender,
        source_url=url,
        retrieved_fields=available_fields,
        cpv_codes=summary.cpv_codes,
        publication_date=summary.publication_date,
        notice_type=summary.notice_type,
        deadline_observations=deadline_observations,
        unassociated_deadline_times=(
            [] if unambiguous_temporal_pair else [value for value, _ in time_values]
        ),
        warnings=warnings,
    )


# Avoid importing the client module here except for the field-list contract.
DETAIL_FIELDS_LOCAL = (
    "publication-number", "publication-date", "notice-title", "notice-type",
    "classification-cpv", "title-proc", "description-proc", "description-lot",
    "title-lot", "selection-criterion-description-lot", "selection-criterion-lot",
    "deadline-receipt-tender-date-lot", "deadline-receipt-tender-time-lot",
)
