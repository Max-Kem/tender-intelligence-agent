"""Build and explicitly load the reviewed Round 1 TED snapshot fallback."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from .client import DETAIL_FIELDS, TEDSearchClient
from .models import TEDSourceRecord
from .normalize import normalize_ted_notice, source_url


ROOT = Path(__file__).resolve().parents[2]
ROUND1_FIXTURE = ROOT / "data" / "processed" / "tender_demo.json"
NORMALIZED_TED = ROOT / "data" / "processed" / "ted_snapshot.json"
REVIEWED_SNAPSHOT = Path(__file__).parent.parent / "fixtures" / "reviewed_ted_snapshot.json"


class SnapshotError(ValueError):
    pass


def build_reviewed_snapshot_data(
    round1_data: dict[str, Any],
    normalized_data: dict[str, Any],
) -> dict[str, Any]:
    """Create a small allowlisted derivative from the already-reviewed R1 fixture."""
    notice_id = round1_data.get("notice", {}).get("notice_id")
    if notice_id != "825498-2026":
        raise SnapshotError("reviewed_fixture_notice_id_mismatch")
    normalized = [item for item in normalized_data.get("notices", []) if item.get("notice_id") == notice_id]
    if len(normalized) != 1:
        raise SnapshotError("normalized_source_must_contain_one_matching_notice")
    normalized_notice = normalized[0]
    criteria = round1_data.get("selection_criteria", {}).get("included", [])
    if len(criteria) != 3 or any(not item.get("source_text_de") for item in criteria):
        raise SnapshotError("reviewed_fixture_must_contain_three_source_backed_criteria")

    def first_value(field: str) -> dict[str, Any]:
        values = normalized_notice.get("fields", {}).get(field, {}).get("values", [])
        if not values:
            raise SnapshotError(f"normalized_source_field_missing:{field}")
        return values[0]

    def source_paths(item: dict[str, Any]) -> list[str]:
        return sorted(
            {
                str(provenance["source_path"])
                for provenance in item.get("provenance", [])
                if isinstance(provenance.get("source_path"), str)
            }
        )

    title_item = first_value("title")
    description_item = first_value("description")
    field_provenance: dict[str, list[dict[str, Any]]] = {
        "title-proc": [
            {
                "snapshot_item_index": 0,
                "source_paths": source_paths(title_item),
                "source_item_indices": [],
            }
        ],
        "description-proc": [
            {
                "snapshot_item_index": 0,
                "source_paths": source_paths(description_item),
                "source_item_indices": [],
            }
        ],
        "selection-criterion-description-lot": [],
        "deadline-receipt-tender-date-lot": [],
        "classification-cpv": [],
    }
    selection_texts = []
    for index, criterion in enumerate(criteria):
        occurrences = criterion.get("source_provenance", [])
        criterion_paths = sorted(
            {
                str(item["source_path"])
                for item in occurrences
                if isinstance(item.get("source_path"), str)
            }
        ) or ["TED_review_sample.json:selection-criterion-description-lot.deu"]
        source_indices = sorted(
            {
                int(item["source_item_index"])
                for item in occurrences
                if isinstance(item.get("source_item_index"), int)
            }
        )
        field_provenance["selection-criterion-description-lot"].append(
            {
                "snapshot_item_index": index,
                "source_paths": criterion_paths,
                "source_item_indices": source_indices,
            }
        )
        selection_texts.append(criterion["source_text_de"])

    deadline = round1_data.get("deadline", {})
    deadline_value = deadline.get("calendar_date") or deadline.get("value")
    if not isinstance(deadline_value, str):
        raise SnapshotError("reviewed_snapshot_deadline_missing")
    date_occurrences = max(1, int(deadline.get("observed_occurrences", 1)))
    deadline_provenance = deadline.get("source_provenance", [])
    original_date_paths = sorted(
        {
            str(item.get("source_path"))
            for item in deadline_provenance
            if isinstance(item.get("source_path"), str)
        }
    ) or ["TED_review_sample.json:deadline-receipt-tender-date-lot"]
    original_date_indices = sorted(
        {
            int(item["source_item_index"])
            for item in deadline_provenance
            if "TED_review_sample.json" in item.get("source_path", "")
            and isinstance(item.get("source_item_index"), int)
        }
    )
    field_provenance["deadline-receipt-tender-date-lot"] = [
        {
            "snapshot_item_index": index,
            "source_paths": original_date_paths,
            "source_item_indices": original_date_indices,
        }
        for index in range(date_occurrences)
    ]

    cpv_values = normalized_notice.get("fields", {}).get("cpv_codes", {}).get("values", [])
    cpvs = [item["code"] for item in cpv_values if isinstance(item.get("code"), str)]
    field_provenance["classification-cpv"] = [
        {
            "snapshot_item_index": index,
            "source_paths": source_paths(item) or ["TED_review_sample.json:classification-cpv"],
            "source_item_indices": [
                int(prov["source_item_index"])
                for prov in item.get("provenance", [])
                if isinstance(prov.get("source_item_index"), int)
            ],
        }
        for index, item in enumerate(cpv_values)
    ]

    snapshot_date_text = deadline.get("snapshot_date") or round1_data.get("deadline", {}).get("snapshot_date")
    if not isinstance(snapshot_date_text, str):
        snapshot_date_text = "2026-11-27"
    try:
        date.fromisoformat(snapshot_date_text)
    except ValueError as exc:
        raise SnapshotError("snapshot_date_invalid") from exc

    notice = {
        "publication-number": notice_id,
        "notice-title": {"deu": [title_item["value"]]},
        "title-proc": {"deu": [title_item["value"]]},
        "description-proc": {"deu": [description_item["value"]]},
        "selection-criterion-description-lot": {"deu": selection_texts},
        "classification-cpv": cpvs,
        "deadline-receipt-tender-date-lot": [deadline_value] * date_occurrences,
    }
    return {
        "dataset_label": "Reviewed, minimized TED snapshot for explicit fallback mode",
        "source_mode": "snapshot",
        "original_snapshot_date": snapshot_date_text,
        "notice": notice,
        "source_url": source_url(notice_id),
        "source_field_provenance": field_provenance,
        "selected_fields": list(DETAIL_FIELDS),
        "transformations": [
            "Retained reviewed notice title, procedure description, three deduplicated selection-criterion excerpts, CPV codes, and date-only deadline observations.",
            "Reused filtered, translated, and reformatted Round 1 content; external documents and contact fields are excluded.",
        ],
        "reuse_limitations": [
            "The source notice permits general reuse unless otherwise specified; restrictions and third-party rights must still be checked for each source.",
            "The complete original notice and referenced documents were not independently reviewed.",
            "Automated privacy screening is not comprehensive anonymization or a substitute for human review.",
        ],
        "lot_mapping_status": "unmapped; source array positions are provenance only",
        "deadline_status": "historical snapshot observation; not currently verified",
    }


def write_reviewed_snapshot(
    output_path: str | Path = REVIEWED_SNAPSHOT,
    *,
    round1_path: str | Path = ROUND1_FIXTURE,
    normalized_path: str | Path = NORMALIZED_TED,
) -> Path:
    try:
        round1 = json.loads(Path(round1_path).read_text(encoding="utf-8-sig"))
        normalized = json.loads(Path(normalized_path).read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError, UnicodeError) as exc:
        raise SnapshotError("reviewed_local_snapshot_inputs_unavailable_or_invalid") from exc
    result = build_reviewed_snapshot_data(round1, normalized)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return destination


def load_reviewed_snapshot(
    path: str | Path = REVIEWED_SNAPSHOT,
    *,
    fallback_reason: str,
) -> TEDSourceRecord:
    """Load snapshot only on an explicit caller request; never auto-fallback."""
    if not fallback_reason or not fallback_reason.strip():
        raise ValueError("an explicit fallback_reason is required")
    try:
        stored = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError, UnicodeError) as exc:
        raise SnapshotError("reviewed_snapshot_missing_or_invalid") from exc
    if stored.get("source_mode") != "snapshot":
        raise SnapshotError("fixture_is_not_labeled_snapshot_mode")
    try:
        original_date = date.fromisoformat(stored["original_snapshot_date"])
    except (KeyError, TypeError, ValueError) as exc:
        raise SnapshotError("snapshot_original_date_missing_or_invalid") from exc
    notice = stored.get("notice")
    if not isinstance(notice, dict):
        raise SnapshotError("snapshot_notice_missing")
    record = normalize_ted_notice(
        notice,
        source_mode="snapshot",
        snapshot_date=original_date,
        fallback_reason=fallback_reason.strip(),
        field_provenance=stored.get("source_field_provenance", {}),
    )
    warnings = list(record.warnings)
    warnings.append("Snapshot is a historical data capture; current deadline validity and procedure availability are unverified.")
    warnings.append("This fallback is caller-selected; an empty or failed live search does not trigger it automatically.")
    return record.model_copy(
        update={
            "source_url": stored.get("source_url", record.source_url),
            "source_mode": "snapshot",
            "retrieved_fields": stored.get("selected_fields", record.retrieved_fields),
            "warnings": [*warnings, *stored.get("reuse_limitations", [])],
        }
    )


if __name__ == "__main__":
    path = write_reviewed_snapshot()
    print(f"Wrote reviewed snapshot fixture: {path.relative_to(ROOT)}")
