"""Bounded, payload-free diagnostics for schema and invariant validation."""

from __future__ import annotations

import re
from typing import Any

from pydantic import ValidationError

from .schemas import ValidationDiagnostic


_SAFE_IDENTIFIER = re.compile(r"[A-Z0-9][A-Z0-9._:-]{0,79}\Z")
_SAFE_FIELD = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}\Z")

_DETAIL_BY_TYPE = {
    "missing": "A required structured-output field is missing.",
    "extra_forbidden": "An unexpected structured-output field is not allowed.",
    "enum": "A value is outside the allowed set.",
    "literal_error": "A value is outside the allowed set.",
    "string_type": "A value has the wrong data type.",
    "string_too_short": "A string does not meet the minimum length.",
    "string_too_long": "A string exceeds the maximum length.",
    "int_type": "A value has the wrong data type.",
    "float_type": "A value has the wrong data type.",
    "bool_type": "A value has the wrong data type.",
    "list_type": "A value has the wrong data type.",
    "model_type": "A value has the wrong data type.",
    "value_error": "A value failed a validation rule.",
}


def safe_identifier(value: Any) -> str | None:
    if (
        isinstance(value, str)
        and _SAFE_IDENTIFIER.fullmatch(value)
        and not re.search(r"(?i)(?:sk|ls)-[A-Za-z0-9_-]{20,}", value)
    ):
        return value
    return None


def safe_validation_diagnostics(
    exc: ValidationError,
    *,
    invariant_id: str,
    field_prefix: str = "",
    source_excerpt_id: str | None = None,
    requirement_id: str | None = None,
) -> list[ValidationDiagnostic]:
    """Extract at most 12 paths/types; never retain input, context, or raw messages."""
    diagnostics: list[ValidationDiagnostic] = []
    safe_prefix = field_prefix.strip(".")
    for error in exc.errors(include_input=False, include_context=False, include_url=False)[:12]:
        segments: list[str] = []
        for item in error.get("loc", ()):
            if isinstance(item, int) and 0 <= item < 1_000_000:
                segments.append(str(item))
            elif isinstance(item, str) and _SAFE_FIELD.fullmatch(item):
                segments.append(item)
            else:
                segments.append("<redacted>")
        suffix = ".".join(segments)
        field_path = ".".join(part for part in (safe_prefix, suffix) if part) or "response"
        error_type = str(error.get("type", "validation_error"))[:80]
        diagnostics.append(
            ValidationDiagnostic(
                invariant_id=invariant_id,
                field_path=field_path[:240],
                error_type=error_type,
                detail=_DETAIL_BY_TYPE.get(error_type, "A value failed validation."),
                source_excerpt_id=safe_identifier(source_excerpt_id),
                requirement_id=safe_identifier(requirement_id),
            )
        )
    return diagnostics
