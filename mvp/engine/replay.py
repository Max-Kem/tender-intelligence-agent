"""Private, synthetic-only capture and offline replay for extraction validation."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..models import MVPWorkspace
from .rules import normalize_and_materialize_extraction
from .schemas import (
    ExtractionDiagnostic,
    NormalizedRequirementExtractionOutput,
    RequirementExtractionOutput,
    SemanticAssessmentOutput,
)


PRIVATE_REPLAY_DIR = Path(__file__).resolve().parents[2] / "mvp" / "private_replay"
CAPTURE_TYPE = "synthetic_extraction_replay_v1"
_UNSAFE_PATTERNS = (
    re.compile(r"\bsk-(?:(?:proj|svcacct)-)?[A-Za-z0-9_-]{16,}\b", re.IGNORECASE),
    re.compile(r"\blsv2_[A-Za-z0-9_-]{16,}\b", re.IGNORECASE),
    re.compile(r"(?i)\b(?:OPENAI_API_KEY|LANGSMITH_API_KEY|API[_ -]?KEY|SECRET|ACCESS[_ -]?TOKEN)\s*[:=]"),
    re.compile(r"(?i)Authorization\s*:\s*Bearer\s+\S+"),
    re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE),
    re.compile(r"(?i)\b(?:telephone|phone number|mobile number)\s*[:=]"),
    re.compile(r"(?:[A-Z]:\\Users\\|/home/[^/]+/|/Users/[^/]+/)", re.IGNORECASE),
)


class ReplaySafetyError(ValueError):
    """Raised when a capture/replay fails a privacy or provenance guard."""


def _verify_synthetic_workspace(workspace: MVPWorkspace) -> None:
    if workspace.data_classification != "synthetic" or not workspace.company.synthetic:
        raise ReplaySafetyError("Replay requires a synthetic tender and company workspace.")
    if any(not item.synthetic for item in workspace.evidence_records):
        raise ReplaySafetyError("Replay requires synthetic company evidence.")
    if any(not item.synthetic for item in workspace.reference_inventory.projects):
        raise ReplaySafetyError("Replay requires synthetic reference records.")
    if any(item.provenance.source_kind.value != "synthetic_fixture" for item in workspace.tender.source_excerpts):
        raise ReplaySafetyError("Replay requires synthetic tender excerpts.")


def _safe_serialized_response(response: RequirementExtractionOutput) -> dict[str, Any]:
    payload = response.model_dump(mode="json")
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    if any(pattern.search(serialized) for pattern in _UNSAFE_PATTERNS):
        raise ReplaySafetyError("Capture blocked by the synthetic response privacy gate.")
    return payload


def _fixture_sha256(fixture_path: Path) -> str:
    return hashlib.sha256(fixture_path.read_bytes()).hexdigest()


def capture_synthetic_extraction(
    response: RequirementExtractionOutput,
    workspace: MVPWorkspace,
    fixture_path: Path,
) -> Path:
    """Write only the structured extraction from a verified synthetic workspace."""
    _verify_synthetic_workspace(workspace)
    payload = _safe_serialized_response(response)
    PRIVATE_REPLAY_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = PRIVATE_REPLAY_DIR / f"extraction_{timestamp}.json"
    envelope = {
        "capture_type": CAPTURE_TYPE,
        "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "fixture_sha256": _fixture_sha256(fixture_path),
        "notice_id": workspace.tender.notice_id,
        "response": payload,
    }
    # Exclusive creation avoids replacing a prior captured response.
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(envelope, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    return path


def capture_synthetic_semantic(
    response: SemanticAssessmentOutput,
    workspace: MVPWorkspace,
    fixture_path: Path,
) -> Path:
    """Write only structured semantic output from a verified synthetic workspace."""
    _verify_synthetic_workspace(workspace)
    payload = response.model_dump(mode="json")
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    if any(pattern.search(serialized) for pattern in _UNSAFE_PATTERNS):
        raise ReplaySafetyError("Capture blocked by the synthetic response privacy gate.")
    PRIVATE_REPLAY_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = PRIVATE_REPLAY_DIR / f"semantic_{timestamp}.json"
    envelope = {
        "capture_type": "synthetic_semantic_replay_v1",
        "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "fixture_sha256": _fixture_sha256(fixture_path),
        "notice_id": workspace.tender.notice_id,
        "response": payload,
    }
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(envelope, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    return path


def replay_synthetic_extraction_detailed(
    capture_path: Path,
    workspace: MVPWorkspace,
    fixture_path: Path,
) -> tuple[MVPWorkspace, NormalizedRequirementExtractionOutput, list[ExtractionDiagnostic]]:
    """Replay a private capture through the exact normalization and materialization checks."""
    _verify_synthetic_workspace(workspace)
    capture_path = capture_path.resolve()
    private_root = PRIVATE_REPLAY_DIR.resolve()
    if not capture_path.is_relative_to(private_root) or not capture_path.is_file():
        raise ReplaySafetyError("Replay file must be an existing capture in the private replay directory.")
    try:
        envelope = json.loads(capture_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise ReplaySafetyError("Replay file is unreadable or invalid JSON.") from None
    if not isinstance(envelope, dict) or envelope.get("capture_type") != CAPTURE_TYPE:
        raise ReplaySafetyError("Replay file has an unsupported capture format.")
    if envelope.get("notice_id") != workspace.tender.notice_id:
        raise ReplaySafetyError("Replay file does not match the synthetic development notice.")
    if envelope.get("fixture_sha256") != _fixture_sha256(fixture_path):
        raise ReplaySafetyError("Replay file was captured from a different tender fixture version.")

    response = envelope.get("response")
    if not isinstance(response, dict):
        raise ReplaySafetyError("Replay file has no structured extraction response.")
    serialized = json.dumps(response, ensure_ascii=False, sort_keys=True)
    if any(pattern.search(serialized) for pattern in _UNSAFE_PATTERNS):
        raise ReplaySafetyError("Replay response failed the synthetic response privacy gate.")
    return normalize_and_materialize_extraction(workspace, response)


def replay_synthetic_extraction(
    capture_path: Path,
    workspace: MVPWorkspace,
    fixture_path: Path,
) -> MVPWorkspace:
    """Back-compatible workspace-only replay helper."""
    materialized, _, _ = replay_synthetic_extraction_detailed(capture_path, workspace, fixture_path)
    return materialized
