#!/usr/bin/env python3
"""Prepare a privacy-minimized, reproducible TED snapshot from local extracts."""

import argparse
import csv
import datetime as dt
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
SNAPSHOT_DATE = dt.date(2026, 11, 27)
PREFERRED_DEADLINE = dt.date(2026, 12, 4)

INPUTS = {
    "summary": RAW / "summary.json",
    "review": RAW / "TED_review_sample.json",
    "it": RAW / "TED_IT_sector_overview.json",
}
OUTPUT_JSON = PROCESSED / "ted_snapshot.json"
OUTPUT_METRICS = PROCESSED / "ted_snapshot_metrics.csv"
OUTPUT_CANDIDATES = PROCESSED / "ted_poc_candidates.json"
OUTPUT_TENDER_DEMO = PROCESSED / "tender_demo.json"
METRIC_FIELDS = [
    "metric_id",
    "metric_label",
    "value",
    "unit",
    "population",
    "sample_size",
    "snapshot_date",
    "source",
    "limitation",
]

EMAIL_RE = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.I)
URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)
IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}(?:[ -]?[A-Z0-9]){11,30}\b", re.I)
VAT_RE = re.compile(r"\bDE\d{9}\b", re.I)
PHONE_RE = re.compile(
    r"(?<!\w)(?:\+\d{1,3}[\s()./-]?\d[\d\s()./-]{6,}\d|"
    r"00\d{2,3}[\s()./-]?\d[\d\s()./-]{6,}\d|"
    r"0\d{1,4}[\s()./-]+\d[\d\s()./-]{5,}\d)(?!\w)"
)
PERSON_CONTACT_RE = re.compile(
    r"\b(?:contact\s+(?:person|name)|Ansprechpartner(?:in)?|Kontaktperson|"
    r"Herr|Frau|Mr|Ms|Mrs)\s*[:,-]?\s+"
    r"[A-ZÄÖÜ][A-Za-zÄÖÜäöüß'’-]+(?:\s+[A-ZÄÖÜ][A-Za-zÄÖÜäöüß'’-]+){0,2}",
    re.I,
)
DATE_RE = re.compile(
    r"^\s*(\d{4}-\d{2}-\d{2})(?:[Tt ](\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?)(Z|[+-]\d{2}:?\d{2})?|([+-]\d{2}:?\d{2}|Z))?\s*$"
)
CPV_RE = re.compile(r"^\d{8}$")
NOTICE_ID_RE = re.compile(r"^\d{6}-\d{4}$")


def stop(message: str) -> None:
    raise SystemExit(f"TED preparation failed: {message}")


def read_json(path: Path) -> Any:
    if not path.is_file():
        stop(f"input file not found: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        stop(f"could not read {path.name}: {error}")


def clean_text(value: str) -> tuple[str, Counter[str]]:
    """Remove links and redact recognizable personal/contact identifiers."""
    redactions: Counter[str] = Counter()

    def replace(pattern: re.Pattern[str], label: str, text: str, token: str) -> str:
        result, count = pattern.subn(token, text)
        if count:
            redactions[label] += count
        return result

    text = URL_RE.sub(lambda match: _counted_link(match, redactions), value)
    text = replace(EMAIL_RE, "email", text, "[email redacted]")
    text = replace(IBAN_RE, "iban", text, "[identifier redacted]")
    text = replace(VAT_RE, "tax_identifier", text, "[identifier redacted]")
    text = replace(PHONE_RE, "phone", text, "[phone redacted]")
    text = replace(PERSON_CONTACT_RE, "named_contact", text, "[contact redacted]")
    text = re.sub(r"\s+", " ", text).strip()
    return text, redactions


def _counted_link(match: re.Match[str], redactions: Counter[str]) -> str:
    redactions["url"] += 1
    return "[external link removed]"


def flatten_strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [text for item in value for text in flatten_strings(item)]
    if isinstance(value, dict):
        return [text for item in value.values() for text in flatten_strings(item)]
    return []


def parse_deadline(value: str) -> tuple[str, dt.date] | None:
    match = DATE_RE.fullmatch(value)
    if not match:
        return None
    date_text, time_text, zone, date_zone = match.groups()
    try:
        parsed_date = dt.date.fromisoformat(date_text)
    except ValueError:
        return None
    if not time_text:
        return parsed_date.isoformat() + (date_zone or ""), parsed_date
    suffix = zone or ""
    if suffix and suffix != "Z" and len(suffix) == 5:
        suffix = suffix[:3] + ":" + suffix[3:]
    normalized = f"{date_text}T{time_text}{'+00:00' if suffix == 'Z' else suffix}"
    return normalized, parsed_date


def review_sources(review: dict[str, Any]) -> list[dict[str, Any]]:
    result = []
    for group, records in review.items():
        if not isinstance(records, list):
            stop(f"review group {group!r} is not a list")
        for index, record in enumerate(records):
            if not isinstance(record, dict):
                stop(f"review group {group!r} contains a non-object record")
            result.append(
                {
                    "file": "TED_review_sample.json",
                    "record_path": f"TED_review_sample.json.{group}[{index}]",
                    "group": group,
                    "record": record,
                    "review_index": index,
                }
            )
    return result


def overview_sources(overview: list[Any]) -> list[dict[str, Any]]:
    result = []
    for index, record in enumerate(overview):
        if not isinstance(record, dict):
            stop("IT overview contains a non-object record")
        result.append(
            {
                "file": "TED_IT_sector_overview.json",
                "record_path": f"TED_IT_sector_overview.json[{index}]",
                "group": "IT overview",
                "record": record,
                "overview_index": index,
            }
        )
    return result


def source_field(source: dict[str, Any], canonical: str) -> tuple[bool, Any, str]:
    record = source["record"]
    group = source["group"]
    if source["file"] == "TED_IT_sector_overview.json":
        fields = {
            "title": "title",
            "description": "description",
            "lot_descriptions": "lot_description",
            "cpv_codes": "cpv_codes",
            "deadlines": "deadline",
        }
        key = fields.get(canonical)
        if key is None:
            return False, None, f"{source['record_path']}.{canonical}"
        return key in record, record.get(key), f"{source['record_path']}.{key}"

    fields = {
        "title": ("title-proc", "deu"),
        "description": ("description-proc", "deu"),
        "lot_descriptions": ("description-lot", "deu"),
        "cpv_codes": ("classification-cpv", None),
        "deadlines": ("deadline-receipt-tender-date-lot", None),
        "selection_criteria": ("selection-criterion-description-lot", "deu"),
    }
    path = fields.get(canonical)
    if path is None:
        return False, None, f"{source['record_path']}.{canonical}"
    outer, inner = path
    present = outer in record
    value = record.get(outer)
    if inner is not None:
        present = present and isinstance(value, dict) and inner in value
        value = value.get(inner) if isinstance(value, dict) else None
        field_path = f"{source['record_path']}.{outer}.{inner}"
    else:
        field_path = f"{source['record_path']}.{outer}"
    return present, value, field_path


def observation_status(present: bool, value: Any) -> str:
    if not present:
        return "missing"
    if value is None or value == "" or value == [] or value == {}:
        return "unknown"
    return "available"


def provenance(source: dict[str, Any], field_path: str, item_index: int | None = None) -> dict[str, Any]:
    result = {"source_file": source["file"], "source_path": field_path}
    if item_index is not None:
        result["source_item_index"] = item_index
        result["index_note"] = "source order only; no cross-field or lot mapping implied"
    return result


def add_text_values(
    values: list[dict[str, Any]],
    observations: list[dict[str, Any]],
    source: dict[str, Any],
    canonical: str,
    privacy_counts: Counter[str],
    privacy_path_counts: Counter[str],
) -> None:
    present, raw_value, field_path = source_field(source, canonical)
    state = observation_status(present, raw_value)
    if not present and canonical == "selection_criteria" and source["file"] == "TED_IT_sector_overview.json":
        state = "unavailable_in_local_extract"
    texts = flatten_strings(raw_value) if state == "available" else []
    texts = [text for text in texts if text.strip()]
    if not texts and state == "available":
        state = "unknown"
    observations.append(
        {
            "source_file": source["file"],
            "source_path": field_path,
            "status": state,
            "item_count": len(texts),
        }
    )
    for item_index, raw_text in enumerate(texts):
        sanitized, redactions = clean_text(raw_text)
        if not sanitized:
            continue
        privacy_counts.update(redactions)
        for kind, count in redactions.items():
            privacy_path_counts[f"{field_path}:{kind}"] += count
        entry = {
            "value": sanitized,
            "provenance": [provenance(source, field_path, item_index if isinstance(raw_value, list) else None)],
            "redaction_counts": dict(sorted(redactions.items())),
        }
        values.append(entry)


def merge_variants(values: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for entry in values:
        value = entry["value"]
        target = merged.setdefault(
            value,
            {"value": value, "provenance": [], "redaction_counts": Counter()},
        )
        target["provenance"].extend(entry["provenance"])
        target["redaction_counts"].update(entry["redaction_counts"])
    result = []
    for value in sorted(merged):
        entry = merged[value]
        entry["provenance"] = sorted(
            entry["provenance"],
            key=lambda p: (p["source_file"], p["source_path"], p.get("source_item_index", -1)),
        )
        entry["redaction_counts"] = dict(sorted(entry["redaction_counts"].items()))
        result.append(entry)
    return result


def build_cpv_codes(sources: list[dict[str, Any]]) -> tuple[dict[str, Any], int]:
    code_sources: dict[str, list[dict[str, Any]]] = defaultdict(list)
    observations = []
    invalid = 0
    for source in sources:
        present, raw_value, field_path = source_field(source, "cpv_codes")
        state = observation_status(present, raw_value)
        items = raw_value if isinstance(raw_value, list) else ([raw_value] if state == "available" else [])
        observations.append(
            {"source_file": source["file"], "source_path": field_path, "status": state, "item_count": len(items)}
        )
        for index, item in enumerate(items):
            # The two supplied projections encode CPV entries as eight-digit codes.
            code = str(item).strip()
            if not CPV_RE.fullmatch(code):
                invalid += 1
                continue
            code_sources[code].append(provenance(source, field_path, index if isinstance(raw_value, list) else None))
    codes = [
        {"code": code, "provenance": sorted(provs, key=lambda p: (p["source_file"], p["source_path"], p.get("source_item_index", -1)))}
        for code, provs in sorted(code_sources.items())
    ]
    if codes:
        status = "available"
    elif any(item["status"] == "unknown" for item in observations):
        status = "unknown"
    else:
        status = "unavailable_in_local_extract"
    return {"status": status, "values": codes, "source_observations": observations, "invalid_item_count": invalid}, invalid


def build_deadlines(sources: list[dict[str, Any]]) -> tuple[dict[str, Any], int, int]:
    merged: dict[tuple[str, int], dict[str, Any]] = {}
    observations = []
    unparseable = 0
    unknown_observations = 0
    for source in sources:
        present, raw_value, field_path = source_field(source, "deadlines")
        source_state = observation_status(present, raw_value)
        strings = flatten_strings(raw_value) if source_state == "available" else []
        occurrences: Counter[str] = Counter()
        valid_count = 0
        source_unparseable = 0
        for index, raw_text in enumerate(strings):
            parsed = parse_deadline(raw_text)
            if parsed is None:
                source_unparseable += 1
                continue
            normalized, date_value = parsed
            occurrences[normalized] += 1
            occurrence = occurrences[normalized]
            key = (normalized, occurrence)
            status = (
                "before_snapshot" if date_value < SNAPSHOT_DATE
                else "on_snapshot_date" if date_value == SNAPSHOT_DATE
                else "after_snapshot"
            )
            item = merged.setdefault(
                key,
                {
                    "value": normalized,
                    "date": date_value.isoformat(),
                    "snapshot_status": status,
                    "preferred_window_status": "after_2026-12-04" if date_value > PREFERRED_DEADLINE else "on_or_before_2026-12-04",
                    "same_date_occurrence": occurrence,
                    "provenance": [],
                },
            )
            item["provenance"].append(provenance(source, field_path, index if isinstance(raw_value, list) else None))
            valid_count += 1
        if source_state != "available" or (strings and valid_count == 0):
            unknown_observations += 1
        if source_unparseable:
            source_state = "unknown"
            unparseable += source_unparseable
        elif source_state == "available" and valid_count == 0:
            source_state = "unknown"
        observations.append(
            {
                "source_file": source["file"],
                "source_path": field_path,
                "status": source_state,
                "date_value_count": valid_count,
                "unparseable_value_count": source_unparseable,
            }
        )
    values = sorted(merged.values(), key=lambda item: (item["date"], item["value"], item["same_date_occurrence"]))
    for item in values:
        item["provenance"] = sorted(item["provenance"], key=lambda p: (p["source_file"], p["source_path"], p.get("source_item_index", -1)))
    if values:
        status = "available"
    elif unknown_observations:
        status = "unknown"
    else:
        status = "unavailable_in_local_extract"
    return {"status": status, "values": values, "source_observations": observations}, unparseable, unknown_observations


def build_observation_only(sources: list[dict[str, Any]], field: str, upstream_exists: bool = False) -> dict[str, Any]:
    observations = []
    for source in sources:
        observations.append(
            {
                "source_file": source["file"],
                "source_path": f"{source['record_path']}.{field}",
                "status": "unavailable_in_local_extract",
            }
        )
    return {
        "status": "unavailable_in_local_extract",
        "values": [],
        "source_observations": observations,
        "note": "Upstream summary may report field coverage; this field is not present in these local extracts." if upstream_exists else "Field is not present in the local extracts; no value is inferred.",
    }


def normalized_record(notice_id: str, sources: list[dict[str, Any]], privacy_counts: Counter[str], privacy_path_counts: Counter[str]) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, int]]:
    fields: dict[str, Any] = {}
    conflicts = []
    conflict_counts: Counter[str] = Counter()
    privacy_start = privacy_counts.copy()

    for field in ("title", "description", "lot_descriptions", "selection_criteria"):
        values: list[dict[str, Any]] = []
        observations: list[dict[str, Any]] = []
        for source in sources:
            add_text_values(values, observations, source, field, privacy_counts, privacy_path_counts)
        merged = merge_variants(values)
        has_conflict = len(merged) > 1 and len({p["source_file"] for item in merged for p in item["provenance"]}) > 1
        fields[field] = {
            "status": "available_with_conflicts" if has_conflict else ("available" if merged else "unavailable_in_local_extract"),
            "values": merged,
            "source_observations": observations,
            "lot_mapping_status": "unavailable_or_ambiguous" if field in ("lot_descriptions", "selection_criteria") else None,
        }
        if has_conflict:
            conflict = {
                "notice_id": notice_id,
                "field": field,
                "distinct_sanitized_value_count": len(merged),
                "source_files": sorted({p["source_file"] for item in merged for p in item["provenance"]}),
                "handling": "all sanitized variants retained separately with provenance",
            }
            conflicts.append(conflict)
            conflict_counts[field] += 1

    cpv, invalid_cpv = build_cpv_codes(sources)
    cpv_by_file: dict[str, set[str]] = defaultdict(set)
    for item in cpv["values"]:
        for item_provenance in item["provenance"]:
            cpv_by_file[item_provenance["source_file"]].add(item["code"])
    fields["cpv_codes"] = cpv
    if len(cpv_by_file) > 1 and any(values != next(iter(cpv_by_file.values())) for values in cpv_by_file.values()):
        fields["cpv_codes"]["source_set_difference"] = True
        conflicts.append(
            {
                "notice_id": notice_id,
                "field": "cpv_codes",
                "source_code_counts": {source_file: len(codes) for source_file, codes in sorted(cpv_by_file.items())},
                "handling": "union of normalized codes retained with per-code provenance; no lot mapping inferred",
            }
        )
        conflict_counts["cpv_codes"] += 1
    else:
        fields["cpv_codes"]["source_set_difference"] = False
    if invalid_cpv:
        conflict_counts["invalid_cpv_items"] += invalid_cpv

    deadlines, unparseable, unknown_deadlines = build_deadlines(sources)
    fields["deadlines"] = deadlines
    by_source: dict[str, set[str]] = defaultdict(set)
    for item in deadlines["values"]:
        for prov in item["provenance"]:
            by_source[prov["source_file"]].add(item["value"])
    source_deadline_sets = [values for values in by_source.values()]
    if len(source_deadline_sets) > 1 and any(values != source_deadline_sets[0] for values in source_deadline_sets[1:]):
        conflicts.append(
            {
                "notice_id": notice_id,
                "field": "deadlines",
                "source_files": sorted(by_source),
                "handling": "all distinct parsed values retained; no lot association inferred",
            }
        )
        conflict_counts["deadlines"] += 1

    fields["publication_date"] = build_observation_only(sources, "publication-date", upstream_exists=True)
    fields["document_urls"] = {
        "status": "excluded_by_minimization",
        "values": [],
        "source_observations": [
            {"source_file": source["file"], "source_path": f"{source['record_path']}.document-url-lot", "status": "not_retained"}
            for source in sources
        ],
        "note": "Dedicated links are not retained; links found in allowed free text are removed.",
    }
    fields["buyer_contact_fields"] = {
        "status": "excluded_by_allowlist",
        "values": [],
        "note": "No buyer or contact metadata is permitted in the output schema.",
    }

    source_files = sorted({source["file"] for source in sources})
    group_sources = sorted({source["group"] for source in sources})
    record_redactions = Counter({key: privacy_counts[key] - privacy_start[key] for key in privacy_counts if privacy_counts[key] > privacy_start[key]})
    record = {
        "notice_id": notice_id,
        "source_files": source_files,
        "source_groups": group_sources,
        "fields": fields,
        "lot_mapping": {
            "status": "not_established",
            "reason": "The extracts do not retain explicit lot identifiers. Source array positions are provenance only and are not joined across fields.",
        },
        "conflict_fields": sorted({item["field"] for item in conflicts}),
        "privacy_redactions": dict(sorted(record_redactions.items())),
    }
    quality = {"unparseable_deadlines": unparseable, "unknown_deadline_observations": unknown_deadlines, "invalid_cpv_items": invalid_cpv}
    return record, conflicts, quality


def metric(metric_id: str, label: str, value: int, unit: str, population: str, sample_size: int | str, source: str, limitation: str) -> dict[str, Any]:
    return {
        "metric_id": metric_id,
        "metric_label": label,
        "value": value,
        "unit": unit,
        "population": population,
        "sample_size": sample_size,
        "snapshot_date": SNAPSHOT_DATE.isoformat(),
        "source": source,
        "limitation": limitation,
    }


def build_metrics(summary: dict[str, Any], overview: list[dict[str, Any]], review: dict[str, Any], notices: list[dict[str, Any]]) -> list[dict[str, Any]]:
    tests = summary.get("tests", {})
    all_test = tests.get("TED_all", {})
    it_test = tests.get("TED_IT", {})
    all_coverage = all_test.get("field_coverage", {})
    it_coverage = it_test.get("field_coverage", {})
    if not isinstance(all_coverage, dict) or not isinstance(it_coverage, dict):
        stop("summary field_coverage is absent or not an object")

    def count_available(records: list[dict[str, Any]], key: str) -> int:
        return sum(key in record and record[key] not in (None, "", [], {}) for record in records)

    local_overview_fields = {
        "title": count_available(overview, "title"),
        "description": count_available(overview, "description"),
        "cpv_codes": count_available(overview, "cpv_codes"),
        "deadline": sum(isinstance(record.get("deadline"), list) and bool(record["deadline"]) for record in overview),
        "selection_criteria": count_available(overview, "selection_criteria"),
        "document_url": count_available(overview, "document_url"),
        "publication_date": count_available(overview, "publication_date"),
    }
    deadline_value_count = sum(len(flatten_strings(record.get("deadline"))) for record in overview if isinstance(record.get("deadline"), list))
    after_snapshot = 0
    after_preferred = 0
    for record in overview:
        dates = [
            parsed[1]
            for raw_date in flatten_strings(record.get("deadline"))
            if (parsed := parse_deadline(raw_date)) is not None
        ]
        if any(date > SNAPSHOT_DATE for date in dates):
            after_snapshot += 1
        if any(date > PREFERRED_DEADLINE for date in dates):
            after_preferred += 1

    review_it = review.get("TED_IT.json", [])
    metrics = [
        metric("ted_all_query_matches", "TED German active-standard query matches", int(all_test.get("total_matches", 0)), "notice matches", "Upstream TED query; German buyers, active standard notices, 2026-10-28 through 2026-11-27", all_test.get("sample_count", ""), "summary.json:tests.TED_all.total_matches", "Query matches are not unique procedures, open deadlines, or company-fit opportunities."),
        metric("ted_it_query_matches", "TED CPV 72 IT query matches", int(it_test.get("total_matches", 0)), "notice matches", "Upstream TED CPV 72 query, snapshot query window", it_test.get("sample_count", ""), "summary.json:tests.TED_IT.total_matches", "The query scope is broader than Teuto Business Systems' approved service portfolio; no company eligibility is inferred."),
        metric("ted_it_sample_records", "Local TED IT overview records", len(overview), "notices", "Local 25-notice IT convenience sample", len(overview), "TED_IT_sector_overview.json", "Convenience sample; not representative of the market."),
        metric("combined_unique_notices", "Unique notices after deduplicating the two extracts", len(notices), "notices", "25-notice IT overview plus 9-notice review sample", len(overview) + sum(len(items) for items in review.values()), "TED_IT_sector_overview.json + TED_review_sample.json", "Three notice IDs overlap; the combined set is a curated sample, not a population."),
        metric("combined_criteria_available", "Combined notices with selection criteria retained", sum(bool(notice["fields"]["selection_criteria"]["values"]) for notice in notices), "notices", "Combined 31-notice deduplicated extract", len(notices), "TED_review_sample.json:selection-criterion-description-lot.deu", "Criteria are available from the detailed review sample only and are not reliably mapped to individual lots."),
        metric("upstream_it_publication_date_coverage", "Upstream IT sample publication-date field coverage", int(it_coverage.get("publication-date", 0)), "notices with field", "Upstream 25-notice TED IT sample", it_test.get("sample_count", ""), "summary.json:tests.TED_IT.field_coverage.publication-date", "Publication dates are reported upstream but are not retained in either local notice extract; no dates are inferred."),
        metric("upstream_it_selection_criteria_coverage", "Upstream IT sample selection-criteria field coverage", int(it_coverage.get("selection-criterion-description-lot", 0)), "notices with field", "Upstream 25-notice TED IT sample", it_test.get("sample_count", ""), "summary.json:tests.TED_IT.field_coverage.selection-criterion-description-lot", "This upstream coverage differs from the flattened IT overview, which omits the field; it is not 22 retained records."),
        metric("upstream_it_document_url_coverage", "Upstream IT sample document-URL field coverage", int(it_coverage.get("document-url-lot", 0)), "notices with field", "Upstream 25-notice TED IT sample", it_test.get("sample_count", ""), "summary.json:tests.TED_IT.field_coverage.document-url-lot", "Links are not retained in the local IT overview; upstream presence does not grant redistribution rights."),
        metric("it_overview_titles_retained", "IT overview records with title retained", local_overview_fields["title"], "notices", "Local 25-notice IT overview", len(overview), "TED_IT_sector_overview.json:title", "Descriptive completeness in this convenience sample only."),
        metric("it_overview_descriptions_retained", "IT overview records with description retained", local_overview_fields["description"], "notices", "Local 25-notice IT overview", len(overview), "TED_IT_sector_overview.json:description", "Free text requires privacy and reuse review before publication or model use."),
        metric("it_overview_cpv_retained", "IT overview records with CPV codes retained", local_overview_fields["cpv_codes"], "notices", "Local 25-notice IT overview", len(overview), "TED_IT_sector_overview.json:cpv_codes", "CPV codes support filtering, not proof of service fit."),
        metric("it_overview_deadlines_retained", "IT overview records with deadline values retained", local_overview_fields["deadline"], "notices", "Local 25-notice IT overview", len(overview), "TED_IT_sector_overview.json:deadline", "Seven records are null/unknown; multiple lot deadlines are retained without lot mapping."),
        metric("it_overview_deadline_date_values", "Parseable deadline date values in IT overview", deadline_value_count, "date values", "Local 25-notice IT overview", len(overview), "TED_IT_sector_overview.json:deadline", "20 date values occur across 18 notices; deadlines are assessed against the snapshot date, not current availability."),
        metric("it_notices_after_snapshot", "IT overview notices with a deadline after snapshot date", after_snapshot, "notices", "Local 25-notice IT overview", len(overview), "TED_IT_sector_overview.json:deadline; snapshot 2026-11-27", "A future deadline does not establish that a procedure is currently open."),
        metric("it_notices_after_preferred_date", "IT overview notices with a deadline after 2026-12-04", after_preferred, "notices", "Local 25-notice IT overview", len(overview), "TED_IT_sector_overview.json:deadline", "Counts notices with at least one such date; no lot relationship is inferred."),
        metric("it_overview_selection_criteria_retained", "IT overview records with selection criteria retained", local_overview_fields["selection_criteria"], "notices", "Local 25-notice IT overview", len(overview), "TED_IT_sector_overview.json; field absent from schema", "Upstream summary reports 22/25 fields, but this flattened local extract has no criteria field."),
        metric("it_overview_document_urls_retained", "IT overview records with document URL field retained", local_overview_fields["document_url"], "notices", "Local 25-notice IT overview", len(overview), "TED_IT_sector_overview.json; field absent from schema", "URL fields are excluded from the output for minimization."),
        metric("it_overview_publication_dates_retained", "IT overview records with publication date retained", local_overview_fields["publication_date"], "notices", "Local 25-notice IT overview", len(overview), "TED_IT_sector_overview.json; field absent from schema", "The summary reports upstream coverage; no publication date is inferred or copied into this extract."),
        metric("review_sample_criteria_retained", "Detailed review records with criteria retained", sum(1 for record in review_it if record.get("selection-criterion-description-lot", {}).get("deu")), "notices", "Three-notice TED IT detailed review group", len(review_it), "TED_review_sample.json:TED_IT.json[].selection-criterion-description-lot.deu", "Criteria are not reliably mapped to individual lots in the supplied projection."),
        metric("it_overview_selection_criteria_upstream_minus_retained", "Selection-criteria records present upstream but absent from IT overview projection", max(0, int(it_coverage.get("selection-criterion-description-lot", 0)) - local_overview_fields["selection_criteria"]), "notices", "Upstream 25-notice TED IT sample compared with local IT overview", len(overview), "summary.json + TED_IT_sector_overview.json", "Difference reflects a narrower local projection; it is not a count of absent API-side criteria."),
    ]
    return metrics


def source_counts(summary: dict[str, Any], review: dict[str, Any], overview: list[Any]) -> dict[str, Any]:
    tests = summary.get("tests", {})
    it_test = tests.get("TED_IT", {})
    return {
        "snapshot_date": SNAPSHOT_DATE.isoformat(),
        "query_window_start": summary.get("window_start"),
        "summary_run_date": summary.get("run_date"),
        "upstream_query_matches": {
            "TED_all": tests.get("TED_all", {}).get("total_matches"),
            "TED_IT": it_test.get("total_matches"),
        },
        "local_extract_record_counts": {
            "TED_IT_sector_overview.json": len(overview),
            "TED_review_sample.json": {key: len(value) for key, value in sorted(review.items())},
            "TED_review_sample_total": sum(len(value) for value in review.values()),
        },
    }


def build_tender_demo_fixture(review: dict[str, Any], overview: list[Any]) -> dict[str, Any]:
    """Build the reviewed, privacy-minimized UC-02 fixture from local TED extracts."""
    notice_id = "825498-2026"
    review_records = review.get("TED_IT.json")
    if not isinstance(review_records, list):
        stop("TED review extract has no TED_IT.json record list")
    review_matches = [
        (index, record)
        for index, record in enumerate(review_records)
        if isinstance(record, dict) and str(record.get("publication-number")) == notice_id
    ]
    overview_matches = [
        (index, record)
        for index, record in enumerate(overview)
        if isinstance(record, dict) and str(record.get("publication_number")) == notice_id
    ]
    if len(review_matches) != 1 or len(overview_matches) != 1:
        stop(f"expected one review and one IT overview record for notice {notice_id}")

    review_index, review_record = review_matches[0]
    overview_index, _ = overview_matches[0]
    review_source = {
        "file": "TED_review_sample.json",
        "record_path": f"TED_review_sample.json.TED_IT.json[{review_index}]",
    }
    overview_source = {
        "file": "TED_IT_sector_overview.json",
        "record_path": f"TED_IT_sector_overview.json[{overview_index}]",
    }

    criterion_path = f"{review_source['record_path']}.selection-criterion-description-lot.deu"
    raw_criteria = review_record.get("selection-criterion-description-lot", {}).get("deu")
    if not isinstance(raw_criteria, list) or len(raw_criteria) != 9 or not all(isinstance(item, str) for item in raw_criteria):
        stop("expected nine German selection-criteria entries for the reviewed notice")
    exact_occurrences: dict[str, list[int]] = defaultdict(list)
    for item_index, text in enumerate(raw_criteria):
        exact_occurrences[text].append(item_index)
    if len(exact_occurrences) != 3 or any(len(indices) != 3 for indices in exact_occurrences.values()):
        stop("expected three exact criteria repeated three times each; refusing ambiguous deduplication")

    criterion_specs = {
        "references": {
            "statement_id": "R3",
            "title": "Comparable reference projects",
            "text_en": "Submit between one and three suitable references for comparable contracts previously performed or at least begun. List services delivered within the preceding three years and include contract value, service delivery date or period, and whether the recipient was public or private. The references must indicate technical and professional capability and demonstrate suitability to perform comparable maintenance, servicing, and support for the database-based web application by nature and scope for the applicable lot.",
            "requirement_details": {
                "minimum_references": 1,
                "maximum_references": 3,
                "contract_must_be": ["previously performed", "or at least begun"],
                "service_lookback_years": 3,
                "required_reference_fields": ["contract value", "service delivery date or period", "public or private recipient"],
                "recipient_types_accepted": ["public", "private"],
                "comparable_service_scope": "Maintenance, servicing, and support for a database-based web application, by nature and scope for the applicable lot.",
                "reference_evidence_available_in_company_profile": False,
                "numeric_check_status": "unresolved_missing_company_reference_records",
            },
        },
        "personnel": {
            "statement_id": "R4",
            "title": "Personnel qualification self-declaration",
            "text_en": "A complete and unambiguous personnel qualification self-declaration in text form pursuant to section 126b BGB must be submitted with the offer.",
            "requirement_details": {
                "submission_stage": "with the offer",
                "document_type": "self-declaration",
                "must_be_complete_and_unambiguous": True,
                "specific_personnel_qualifications": "not specified in the retained criterion text",
            },
        },
        "insurance": {
            "statement_id": "R5",
            "title": "Liability insurance self-declaration",
            "text_en": "A complete and unambiguous liability insurance self-declaration in text form pursuant to section 126b BGB must be submitted with the offer.",
            "requirement_details": {
                "submission_stage": "with the offer",
                "document_type": "self-declaration",
                "must_be_complete_and_unambiguous": True,
                "coverage_amount_or_terms": "not specified in the retained criterion text",
            },
        },
    }
    privacy_counts: Counter[str] = Counter()
    criteria = []
    seen_ids = set()
    for source_text, item_indices in exact_occurrences.items():
        folded = source_text.casefold()
        if "referenz" in folded:
            category = "references"
        elif "personalqualifikation" in folded or "personalqualfikation" in folded:
            category = "personnel"
        elif "haftpflicht" in folded:
            category = "insurance"
        else:
            stop("encountered an unrecognized source selection criterion")
        spec = criterion_specs[category]
        if spec["statement_id"] in seen_ids:
            stop("multiple distinct source criteria map to one statement type")
        seen_ids.add(spec["statement_id"])
        sanitized, redactions = clean_text(source_text)
        privacy_counts.update(redactions)
        if not sanitized:
            stop(f"source criterion {spec['statement_id']} was empty after privacy filtering")
        criteria.append(
            {
                "statement_id": spec["statement_id"],
                "statement_type": "selection_criterion",
                "title": spec["title"],
                "source_text_de": sanitized,
                "text_en": spec["text_en"],
                "requirement_details": spec["requirement_details"],
                "lot_mapping_status": "unverified; array positions are source provenance only",
                "source_provenance": [
                    provenance(review_source, criterion_path, item_index)
                    for item_index in item_indices
                ],
            }
        )
    criteria.sort(key=lambda item: item["statement_id"])

    title_path = f"{overview_source['record_path']}.title"
    description_path = f"{overview_source['record_path']}.description"
    review_title_path = f"{review_source['record_path']}.title-proc.deu"
    review_description_path = f"{review_source['record_path']}.description-proc.deu"
    if not overview_matches[0][1].get("title") or not overview_matches[0][1].get("description"):
        stop("notice title or description is missing from the IT overview source")
    if not review_record.get("title-proc", {}).get("deu") or not review_record.get("description-proc", {}).get("deu"):
        stop("notice title or description is missing from the detailed review source")

    raw_deadlines = review_record.get("deadline-receipt-tender-date-lot")
    if not isinstance(raw_deadlines, list):
        stop("notice deadline source is not a list")
    parsed_deadlines = [parse_deadline(item) for item in raw_deadlines if isinstance(item, str)]
    if len(parsed_deadlines) != 3 or any(item is None for item in parsed_deadlines):
        stop("expected three parseable date-only deadline occurrences")
    deadline_dates = {item[1] for item in parsed_deadlines if item is not None}
    if len(deadline_dates) != 1:
        stop("repeated deadline occurrences conflict; human review required")
    deadline_date = next(iter(deadline_dates))
    snapshot_status = "before_snapshot" if deadline_date < SNAPSHOT_DATE else "on_snapshot_date" if deadline_date == SNAPSHOT_DATE else "after_snapshot"
    deadline = {
        "value": deadline_date.isoformat(),
        "calendar_date": deadline_date.isoformat(),
        "status_at_snapshot": snapshot_status,
        "snapshot_date": SNAPSHOT_DATE.isoformat(),
        "time_of_day": "unknown; source value is date-only",
        "observed_occurrences": len(parsed_deadlines),
        "lot_association": "unknown; repeated values are not mapped to lots",
        "source_provenance": [
            provenance(overview_source, f"{overview_source['record_path']}.deadline"),
            provenance(review_source, f"{review_source['record_path']}.deadline-receipt-tender-date-lot"),
        ],
        "current_procedure_availability": "unknown",
    }
    limitations = [
        "This is a minimized notice excerpt, not the complete tender package; the complete original notice and referenced tender documents were not independently reviewed and are not included.",
        "The detailed review extract contains multiple lot-description items but no explicit lot identifiers. No criterion-to-lot or deadline-to-lot relationship is asserted.",
        "The nine raw selection-criteria entries contain three exact criteria repeated three times each. Exact criterion-to-lot associations remain unverified; repetition and source order do not establish lot mapping.",
        "No statement requires one bidder or one reference project to cover all three notice-level applications.",
        "App-specific technical requirements, service levels, acceptance conditions, and further selection information are unknown in this excerpt.",
        "The deadline is future relative to the 2026-11-27 snapshot only; current availability is unknown.",
        "This fixture does not determine eligibility, completeness, or whether Teuto Business Systems should bid. Human review is required.",
    ]
    return {
        "fixture_status": "approved_for_limited_round1_poc_use",
        "publication_approval": "approved_for_limited_publication",
        "demonstration_use_case": "UC-02 AI Tender Qualification",
        "qualification_performed": False,
        "formal_eligibility_assessment": "not_performed",
        "notice": {
            "notice_id": notice_id,
            "source_provenance": [
                provenance(overview_source, f"{overview_source['record_path']}.publication_number"),
                provenance(review_source, f"{review_source['record_path']}.publication-number"),
            ],
            "description": "The notice seeks maintenance and support for three database-based web applications. App-specific detail is referred to in tender documents that are not included in the local excerpt.",
            "description_language": "English paraphrase of the German source excerpt",
            "description_provenance": [
                provenance(overview_source, description_path),
                provenance(review_source, review_description_path),
            ],
        },
        "service_scope_statements": [
            {
                "statement_id": "R1",
                "statement_type": "service_scope",
                "text": "Provide maintenance and support for database-based web applications.",
                "scope": "Notice-level service scope stated in the procedure description.",
                "source_provenance": [
                    provenance(overview_source, description_path),
                    provenance(review_source, review_description_path),
                ],
            },
            {
                "statement_id": "R2",
                "statement_type": "service_scope",
                "text": "The stated service covers three database-based web applications.",
                "scope": "Notice-level delivery quantity only; it does not set the quantity of previous reference projects or require one reference to cover all three applications. No individual application is mapped to a lot.",
                "source_provenance": [
                    provenance(overview_source, title_path),
                    provenance(overview_source, description_path),
                    provenance(review_source, review_title_path),
                ],
            },
        ],
        "selection_criteria": {
            "included": criteria,
            "source_item_count": len(raw_criteria),
            "unique_statement_count": len(criteria),
            "deduplication": "Exact duplicate German criterion texts are represented once per statement; every original occurrence remains listed in source_provenance.",
            "lot_mapping_status": "unverified; source positions are not lot identifiers",
            "omission_reason": "The original minimized fixture excluded all selection-criteria text because the extract had ambiguous lot mapping. The reviewed criterion texts are now retained with their source provenance, but no lot association is inferred.",
        },
        "deadline": deadline,
        "known_limitations": limitations,
        "privacy_review": {
            "included_fields": "Notice ID, sanitized description, R1/R2 service-scope statements, three deduplicated selection criteria with source wording and occurrence provenance, date-only deadline, and field provenance.",
            "excluded": "Contact data, external links, and unsupported lot associations.",
            "automated_pattern_check": f"The retained notice excerpt and criteria were scanned with the local privacy patterns; redactions applied to criterion text: {dict(sorted(privacy_counts.items())) or 'none'}.",
            "residual_review": "The user approved publication of this reviewed minimized fixture and its derivatives on 2026-11-30. The complete original notice and referenced documents were not independently reviewed; deeper TED data and reuse review is planned before Round 2 live API integration.",
        },
    }


def build_candidate_assessment(notices: list[dict[str, Any]]) -> dict[str, Any]:
    review = []
    for notice in notices:
        fields = notice["fields"]
        cpv = [item["code"] for item in fields["cpv_codes"]["values"]]
        criteria = fields["selection_criteria"]["values"]
        criterion_item_count = sum(
            int(observation["item_count"])
            for observation in fields["selection_criteria"]["source_observations"]
            if observation["source_file"] == "TED_review_sample.json"
        )
        dates = fields["deadlines"]["values"]
        relevant_it = any(code.startswith("72") for code in cpv)
        if "TED_IT.json" not in notice["source_groups"] or not (relevant_it and criterion_item_count):
            continue
        lot_values = fields["lot_descriptions"]["values"]
        apparent_lot_items = sum(
            int(observation["item_count"])
            for observation in fields["lot_descriptions"]["source_observations"]
            if observation["source_file"] == "TED_review_sample.json"
        )
        after_preferred = [item["date"] for item in dates if dt.date.fromisoformat(item["date"]) > PREFERRED_DEADLINE]
        provenance_by_file: dict[str, set[str]] = defaultdict(set)
        for collection in (fields["cpv_codes"]["values"], criteria, lot_values, dates):
            for item in collection:
                for prov in item["provenance"]:
                    provenance_by_file[prov["source_file"]].add(prov["source_path"])
        for observation in fields["deadlines"]["source_observations"] + fields["selection_criteria"]["source_observations"]:
            provenance_by_file[observation["source_file"]].add(observation["source_path"])
        reasons = [
            "Explicit lot identifiers are absent, so a single-lot scope and criterion-to-lot mapping cannot be confirmed.",
            "The local IT overview omits selection criteria; the detailed criteria come only from the small review sample.",
        ]
        if not after_preferred:
            reasons.append("No retained deadline is later than 2026-12-04.")
        if not dates:
            reasons.append("No parseable deadline is available in the retained local extracts.")
        elif not any(item["snapshot_status"] == "after_snapshot" for item in dates):
            reasons.append("No retained deadline is after the original snapshot date.")
        if apparent_lot_items > 1:
            reasons.append("The detailed extract contains multiple lot-description items; no array-order mapping is inferred.")
        review.append(
            {
                "notice_id": notice["notice_id"],
                "decision": "not_selected_pending_human_source_review",
                "observed_indicators": {
                    "cpv_codes": cpv,
                    "criterion_text_items": criterion_item_count,
                    "detailed_lot_description_items": apparent_lot_items,
                    "deadline_values": [item["value"] for item in dates],
                    "deadline_after_2026_12_04": after_preferred,
                    "lot_mapping_status": notice["lot_mapping"]["status"],
                },
                "reasons": reasons,
                "source_provenance": [
                    {"source_file": source_file, "source_paths": sorted(paths)}
                    for source_file, paths in sorted(provenance_by_file.items())
                ],
            }
        )
    review.sort(
        key=lambda item: (
            -int(bool(item["observed_indicators"]["deadline_after_2026_12_04"])),
            -item["observed_indicators"]["criterion_text_items"],
            item["notice_id"],
        )
    )
    return {
        "snapshot_date": SNAPSHOT_DATE.isoformat(),
        "preferred_deadline_after": PREFERRED_DEADLINE.isoformat(),
        "selection_status": "no_safe_candidate_in_supplied_extracts",
        "candidates": [],
        "candidate_rule": "A candidate must have relevant IT CPV, substantive source-grounded criteria, a parseable deadline after the snapshot, and evidence sufficient to establish unambiguous lot scope. No output notice has explicit lot identifiers.",
        "near_matches_not_selected": review,
        "limitations": [
            "No AI qualification was performed.",
            "The extracts omit lot identifiers and external procurement documents; no array-order lot mapping is inferred.",
            "The 25-notice IT sample is a convenience sample, not representative of the query result or market.",
        ],
    }


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def write_metrics(metrics: list[dict[str, Any]]) -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    with OUTPUT_METRICS.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=METRIC_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(metrics)


def build_snapshot(summary: dict[str, Any], review: dict[str, Any], overview: list[Any]) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    sources = review_sources(review) + overview_sources(overview)
    by_id: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for source in sources:
        raw_id = source["record"].get("publication-number") if source["file"] == "TED_review_sample.json" else source["record"].get("publication_number")
        if not isinstance(raw_id, str) or not NOTICE_ID_RE.fullmatch(raw_id):
            stop(f"missing or invalid notice identifier in {source['record_path']}")
        by_id[raw_id].append(source)

    if len(by_id) != 31:
        stop(f"expected 31 unique notice IDs after deduplication, found {len(by_id)}")

    notices = []
    conflicts = []
    privacy_counts: Counter[str] = Counter()
    quality = Counter()
    privacy_path_counts: Counter[str] = Counter()
    for notice_id in sorted(by_id):
        record, record_conflicts, record_quality = normalized_record(notice_id, by_id[notice_id], privacy_counts, privacy_path_counts)
        notices.append(record)
        conflicts.extend(record_conflicts)
        quality.update(record_quality)
    counts = source_counts(summary, review, overview)
    snapshot = {
        "dataset": "TED snapshot prepared from local extracts",
        "snapshot_date": SNAPSHOT_DATE.isoformat(),
        "query_window_start": counts["query_window_start"],
        "query_window_end": SNAPSHOT_DATE.isoformat(),
        "source_counts": counts,
        "notice_count": len(notices),
        "notices": notices,
        "conflicts": sorted(conflicts, key=lambda item: (item["notice_id"], item["field"])),
        "data_quality": dict(sorted(quality.items())),
        "privacy_summary": {
            "redaction_counts_by_pattern": dict(sorted(privacy_counts.items())),
            "redaction_counts_by_source_field": dict(sorted(privacy_path_counts.items())),
            "email_pattern_candidate_in_summary_error": "excluded: summary error text is not copied into any output",
            "buyer_contact_fields": "excluded by allowlist",
            "external_links": "removed from allowed free text; dedicated URL fields are not retained",
            "human_review": "required; automated pattern checks do not grant privacy or publication clearance",
        },
        "limitations": [
            "Query counts and field coverage are upstream observations from summary.json, not necessarily fields retained in the local notice extracts.",
            "Publication dates are not present in the local notice extracts and are not inferred.",
            "Deadline status is relative only to 2026-11-27; it does not establish present availability.",
            "Lot identifiers are absent; no criterion-to-lot relationship is inferred from array order.",
            "Unresolved external-document dependencies and free-text privacy risks require human review.",
            "The full normalized snapshot and candidate outputs remain subject to TED reuse review and are not cleared for publication; the separate minimized demo fixture and its identified derivatives were approved for limited publication on 2026-11-30.",
        ],
    }
    metrics = build_metrics(summary, overview, review, notices)
    candidates = build_candidate_assessment(notices)
    return snapshot, metrics, candidates


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare reproducible TED snapshot data from local extracts.")
    parser.add_argument(
        "--tender-demo-only",
        action="store_true",
        help="rebuild only the reviewed 825498-2026 demonstration fixture",
    )
    args = parser.parse_args()
    if args.tender_demo_only:
        review = read_json(INPUTS["review"])
        overview = read_json(INPUTS["it"])
        if not isinstance(review, dict) or not isinstance(overview, list):
            stop("unexpected review or IT overview schema")
        fixture = build_tender_demo_fixture(review, overview)
        write_json(OUTPUT_TENDER_DEMO, fixture)
        print(f"Wrote {OUTPUT_TENDER_DEMO.relative_to(ROOT)}")
        return

    summary = read_json(INPUTS["summary"])
    review = read_json(INPUTS["review"])
    overview = read_json(INPUTS["it"])
    if not isinstance(summary, dict) or not isinstance(review, dict) or not isinstance(overview, list):
        stop("unexpected top-level input schema")
    snapshot, metrics, candidates = build_snapshot(summary, review, overview)
    fixture = build_tender_demo_fixture(review, overview)
    write_json(OUTPUT_JSON, snapshot)
    write_metrics(metrics)
    write_json(OUTPUT_CANDIDATES, candidates)
    write_json(OUTPUT_TENDER_DEMO, fixture)
    print(
        f"Prepared {snapshot['notice_count']} unique notices; "
        f"metrics={len(metrics)}; conflicts={len(snapshot['conflicts'])}; "
        f"safe_poc_candidates={len(candidates['candidates'])}."
    )
    print(f"Wrote {OUTPUT_JSON.relative_to(ROOT)}")
    print(f"Wrote {OUTPUT_METRICS.relative_to(ROOT)}")
    print(f"Wrote {OUTPUT_CANDIDATES.relative_to(ROOT)}")
    print(f"Wrote {OUTPUT_TENDER_DEMO.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
