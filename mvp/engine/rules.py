"""Source validation, deterministic checks, and conservative status precedence."""

from __future__ import annotations

import hashlib
import copy
import json
import re
import unicodedata
from collections import Counter
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import ValidationError

from ..models import (
    AssessmentStatus,
    ConstraintOperator,
    EvidenceLevel,
    ExplicitConstraint,
    InformationState,
    LotApplicability,
    LotApplicabilityStatus,
    MVPWorkspace,
    Requirement,
    RequirementKind,
    RequirementSourceQuote,
)
from .schemas import (
    DeterministicCheck,
    ExtractionDiagnostic,
    ExtractedConstraint,
    ExtractedRequirement,
    ExtractedSourceQuote,
    ModelCallMetrics,
    QualificationFinding,
    QualificationResult,
    SemanticNormalization,
    RequirementExtractionOutput,
    SourceUnitRequirementExtractionOutput,
    NormalizedExtractedRequirement,
    NormalizedRequirementExtractionOutput,
    SemanticAssessmentOutput,
    SemanticRequirementAssessment,
    ValidationDiagnostic,
)
from .diagnostics import safe_identifier, safe_validation_diagnostics
from .semantic_context import (
    _formal_topics,
    has_documented_service_capacity,
    has_documented_service_readiness,
    declaration_gap_assertion_ids,
    is_explicit_declaration_submission,
    is_historical_turnover_reporting,
    is_historical_workforce_reporting,
    is_historical_reporting_text,
    is_reference_record_requirement,
    historical_reporting_gap_assertion_ids,
    reference_required_metadata,
    requires_explicit_capacity_evidence,
    semantic_candidate_ids,
    service_readiness_assertion_ids,
    unresolved_service_readiness_assertion_ids,
)
from .source_units import (
    SourceUnit,
    matching_source_phrase_unit_indexes,
    matching_source_unit_indexes,
    source_unit_identifier,
    split_source_units,
)
from .semantic_contract import canonical_semantic_requirement_ids


class EngineValidationError(ValueError):
    def __init__(
        self,
        detail: str,
        *,
        invariant_id: str = "ENGINE_VALIDATION",
        field_path: str = "response",
        source_excerpt_id: str | None = None,
        requirement_id: str | None = None,
        diagnostics: list[ValidationDiagnostic] | None = None,
    ) -> None:
        super().__init__(detail)
        self.diagnostics = diagnostics or [
            ValidationDiagnostic(
                invariant_id=invariant_id,
                field_path=field_path[:240],
                error_type="EngineValidationError",
                detail=detail,
                source_excerpt_id=safe_identifier(source_excerpt_id),
                requirement_id=safe_identifier(requirement_id),
            )
        ]


def _obligation_text(text: str) -> str:
    folded_text = text.casefold().translate(str.maketrans({
        "ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss",
    }))
    decomposed = unicodedata.normalize("NFKD", folded_text)
    return "".join(character for character in decomposed if not unicodedata.combining(character))


def _explicit_source_obligation_markers(text: str) -> tuple[bool, bool]:
    """Return explicit English/German obligation signals, masking negated markers first."""
    value = _obligation_text(text)
    optional_phrases = (
        r"\bnot\s+(?:required|mandatory|necessary)\b",
        r"\b(?:is|are|was|were)\s+not\s+(?:required|mandatory|necessary)\b",
        r"\bnicht\s+(?:erforderlich|verpflichtend|obligatorisch)\b",
        r"\b(?:optional|voluntary|freiwillig|kann|koennen)\b",
        r"\bmay\s+be\s+(?:included|submitted|provided)\b",
        r"\bkann(?:en)?\b[^.!?]{0,120}\b(?:eingereicht|aufgenommen|angegeben)\s+werden\b",
    )
    optional_text = re.sub(
        r"\b(?:not optional|not voluntary|nicht optional|nicht freiwillig)\b", " ", value
    )
    optional = any(re.search(pattern, optional_text) for pattern in optional_phrases)
    mandatory_text = re.sub(
        r"\b(?:not\s+(?:required|mandatory|necessary)|(?:is|are|was|were)\s+not\s+(?:required|mandatory|necessary)|"
        r"nicht\s+(?:erforderlich|verpflichtend|obligatorisch))\b",
        " ",
        value,
    )
    mandatory = bool(re.search(
        r"\b(?:must|shall|mandatory|has to|have to|is required to|are required to|"
        r"is to be submitted|are to be submitted|muss|muessen|verpflichtend|not optional|not voluntary|"
        r"nicht optional|nicht freiwillig|"
        r"ist verpflichtet|sind verpflichtet)\b",
        mandatory_text,
    )) or bool(re.search(
        r"\b(?:ist|sind|hat|haben)\b[^.!?]{0,240}\bzu\s+(?:uebermitteln|einzureichen|vorzulegen|abzugeben|nachzuweisen|beizufuegen)\b",
        mandatory_text,
    )) or bool(re.match(
        r"^\s*(?:(?:please|bitte)\s+)?(?:submit|provide|include|attach|supply|upload|maintain|hold|demonstrate|state|reichen|legen|geben|fuegen|weisen|uebermitteln)\b",
        mandatory_text,
    ))
    return mandatory, optional


def _explicit_nonrequired_only_clause(text: str) -> bool:
    """Only waive extraction coverage for a clear negation of requirement."""
    value = _obligation_text(text)
    explicit_negation = bool(re.search(
        r"\b(?:(?:is|are|was|were)\s+)?not\s+(?:required|mandatory|necessary)\b|"
        r"\bnicht\s+(?:erforderlich|verpflichtend|obligatorisch)\b|"
        r"\b(?:nicht notwendig|nicht vorgeschrieben)\b",
        value,
    ))
    mandatory, _ = _explicit_source_obligation_markers(text)
    return explicit_negation and not mandatory


_LOT_APPLICABILITY_UNCERTAINTY = re.compile(
    r"\b(?:does not establish|does not specify|not established|not specified|"
    r"unclear whether|not clear whether|applicability is unclear|"
    r"nicht ersichtlich,? ob|unklar,? ob|nicht festgelegt,? ob|"
    r"anwendbarkeit.{0,50}unklar|nicht zugeordnet)\b",
    re.IGNORECASE,
)


def _structured_requirement_lot_scope(
    source_ids: list[str],
    excerpt_map: dict[str, Any],
) -> tuple[LotApplicability | None, bool]:
    """Return only unanimous per-excerpt source scope metadata, never selected-lot inference."""
    if not source_ids:
        return None, False
    mappings = [
        excerpt_map[source_id].requirement_lot_applicability
        for source_id in source_ids
        if source_id in excerpt_map
    ]
    if not any(item is not None for item in mappings):
        return None, False
    if len(mappings) != len(source_ids) or any(item is None for item in mappings):
        return LotApplicability(
            status=LotApplicabilityStatus.UNKNOWN,
            note="Cited source excerpts do not provide a complete, consistent requirement-to-lot mapping.",
        ), True
    first = mappings[0]
    if any(
        item.status != first.status or item.lot_id != first.lot_id
        for item in mappings[1:]
    ):
        return LotApplicability(
            status=LotApplicabilityStatus.UNKNOWN,
            note="Cited source excerpts provide conflicting requirement-to-lot mappings.",
        ), True
    return first, False


def _validate_mandatory_source_label(
    mandatory: bool | None,
    quoted_text: str,
    *,
    field_path: str,
    source_excerpt_id: str | None,
    requirement_id: str,
) -> None:
    source_mandatory, source_optional = _explicit_source_obligation_markers(quoted_text)
    if source_mandatory and source_optional:
        if mandatory is None:
            return
        raise EngineValidationError(
            "The cited source text contains conflicting mandatory and optional signals.",
            invariant_id="EXTRACTION_MANDATORY_APPLICABILITY_CONFLICT",
            field_path=field_path,
            source_excerpt_id=source_excerpt_id,
            requirement_id=requirement_id,
        )
    if mandatory is True and not source_mandatory:
        raise EngineValidationError(
            "Mandatory status is not explicit in the source quote.",
            invariant_id="EXTRACTION_MANDATORY_SOURCE_SUPPORT",
            field_path=field_path,
            source_excerpt_id=source_excerpt_id,
            requirement_id=requirement_id,
        )
    if mandatory is False and not source_optional:
        raise EngineValidationError(
            "Optional status is not explicit in the source quote.",
            invariant_id="EXTRACTION_OPTIONAL_SOURCE_SUPPORT",
            field_path=field_path,
            source_excerpt_id=source_excerpt_id,
            requirement_id=requirement_id,
        )


_NUMBER_WORDS = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "eins": 1, "ein": 1, "eine": 1, "einen": 1,
    "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "fuenf": 5,
    "sechs": 6, "sieben": 7, "acht": 8, "neun": 9, "zehn": 10,
    "elf": 11, "zwölf": 12, "zwoelf": 12, "dreizehn": 13,
    "vierzehn": 14, "fünfzehn": 15, "fuenfzehn": 15,
    "sechzehn": 16, "siebzehn": 17, "achtzehn": 18, "neunzehn": 19,
    "zwanzig": 20,
}


def stable_id(prefix: str, material: str) -> str:
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()[:14].upper()
    return f"{prefix}-{digest}"


def normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).casefold().strip()


def _normalize_lot_id(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.casefold())


def _canonical_lot_id(
    value: str,
    *,
    field_path: str,
    source_excerpt_id: str | None,
    requirement_id: str,
) -> str:
    """Convert a displayed lot label to a stable internal ID without changing its source quote."""
    canonical = re.sub(r"[^A-Za-z0-9._:-]+", "-", value.strip()).strip("-:").upper()
    if not canonical:
        raise EngineValidationError(
            "Confirmed lot ID cannot be normalized to a stable identifier.",
            invariant_id="EXTRACTION_CONFIRMED_LOT_ID_NORMALIZABLE",
            field_path=field_path,
            source_excerpt_id=source_excerpt_id,
            requirement_id=requirement_id,
        )
    return canonical


def _number_appears(value: int | float | str | bool, quote: str) -> bool:
    if isinstance(value, bool):
        return True
    if isinstance(value, str):
        return normalize_text(value) in normalize_text(quote)
    try:
        expected = Decimal(str(value))
    except InvalidOperation:
        return False

    for token in re.findall(r"(?<!\w)\d[\d.,]*(?!\w)", quote):
        try:
            if _parse_number(token) == expected:
                return True
        except InvalidOperation:
            continue
    words = re.findall(r"[a-zäöüß]+", quote.casefold())
    return any(Decimal(_NUMBER_WORDS[word]) == expected for word in words if word in _NUMBER_WORDS)


def _parse_number(token: str) -> Decimal:
    """Parse common English/German decimal and thousands separators conservatively."""
    token = token.replace(" ", "")
    if "." in token and "," in token:
        decimal_mark = "," if token.rfind(",") > token.rfind(".") else "."
        thousands_mark = "." if decimal_mark == "," else ","
        token = token.replace(thousands_mark, "").replace(decimal_mark, ".")
    elif token.count(",") > 1:
        token = token.replace(",", "")
    elif token.count(".") > 1:
        token = token.replace(".", "")
    elif "," in token:
        left, right = token.split(",", 1)
        token = left + right if len(right) == 3 and len(left) <= 3 else left + "." + right
    elif "." in token:
        left, right = token.split(".", 1)
        token = left + right if len(right) == 3 and len(left) <= 3 else token
    return Decimal(token)


def _unit_appears(unit: str | None, quote: str) -> bool:
    if not unit:
        return True
    normalized_unit = normalize_text(unit)
    normalized_quote = normalize_text(quote)
    if normalized_unit in normalized_quote:
        return True
    if normalized_unit == "eur":
        return "eur" in normalized_quote or "€" in normalized_quote
    if normalized_unit in {"year", "years", "jahr", "jahre", "jahren"}:
        return bool(re.search(r"\b(?:year|years|jahr|jahre|jahren)\b", normalized_quote))
    if normalized_unit in {"referenz", "referenzen", "reference", "references", "reference project", "reference projects"}:
        return bool(re.search(r"\b(?:referenz(?:en)?|references?(?:\s+projects?)?)\b", normalized_quote))
    unit_tokens = [token for token in re.findall(r"[a-z0-9]+", normalized_unit) if token not in {"of", "the", "per"}]
    quote_tokens = set(re.findall(r"[a-z0-9]+", normalized_quote))
    return bool(unit_tokens) and all(token in quote_tokens for token in unit_tokens)


def _recover_parenthetical_reference_count_span(
    constraint: Any,
    source_text: str,
    *,
    field_path: str,
    requirement_id: str,
) -> Any | None:
    """Recover a reference unit only from its directly attached explicit count range."""
    if constraint.operator not in {
        ConstraintOperator.AT_LEAST,
        ConstraintOperator.GREATER_THAN,
        ConstraintOperator.AT_MOST,
        ConstraintOperator.LESS_THAN,
        ConstraintOperator.EQUALS,
    }:
        return None
    unit = normalize_text(constraint.unit or "")
    if unit not in {"referenz", "referenzen", "reference", "references", "reference project", "reference projects"}:
        return None

    units = split_source_units(source_text)
    unit_indexes = matching_source_phrase_unit_indexes(constraint.source_quote, units)
    if len(unit_indexes) != 1:
        return None
    source_unit = units[next(iter(unit_indexes))]
    groups = list(re.finditer(r"\(([^()]*)\)", source_unit.text))
    matching_groups = [
        group for group in groups
        if matching_source_phrase_unit_indexes(
            constraint.source_quote, [SourceUnit(group.group(1))]
        ) == {0}
    ]
    if len(matching_groups) != 1:
        return None
    group = matching_groups[0]
    prefix = source_unit.text[:group.start()]
    noun = re.search(
        r"\b(?:referenz(?:en)?|references?(?:\s+projects?)?)\s*$",
        prefix,
        re.IGNORECASE,
    )
    if noun is None:
        return None

    # First ensure the model's own quoted condition supports its operator and
    # value. Only a missing unit may be recovered from the attached noun.
    without_unit = constraint.model_copy(update={"unit": None})
    try:
        _validate_constraint_literal(
            without_unit,
            field_path=field_path,
            requirement_id=requirement_id,
        )
    except EngineValidationError:
        return None

    recovered_quote = source_unit.text[noun.start():group.end()]
    recovered = constraint.model_copy(update={"source_quote": recovered_quote})
    try:
        _validate_constraint_literal(
            recovered,
            field_path=field_path,
            requirement_id=requirement_id,
        )
    except EngineValidationError:
        return None
    return recovered


def _validate_constraint_literal(
    extracted: Any,
    *,
    field_path: str,
    requirement_id: str,
) -> None:
    source_excerpt_id = extracted.source_excerpt_id
    if (
        extracted.operator == ConstraintOperator.EQUALS
        and isinstance(extracted.value, str)
        and re.search(
            r"\b(?:each|every)\s+.{0,80}\b(?:must|shall)\b|"
            r"\b(?:must|shall|is required to|are required to)\s+"
            r"(?:provide|state|include|submit|hold|possess)\b",
            extracted.value,
            re.IGNORECASE,
        )
    ):
        raise EngineValidationError(
            "An obligation sentence is not a literal equality value.",
            invariant_id="EXTRACTION_CONSTRAINT_VALUE_IS_OBLIGATION",
            field_path=f"{field_path}.value",
            source_excerpt_id=source_excerpt_id,
            requirement_id=requirement_id,
        )
    if not _number_appears(extracted.value, extracted.source_quote):
        raise EngineValidationError(
            "Constraint value is not present in its source quote.",
            invariant_id="EXTRACTION_CONSTRAINT_VALUE_SOURCE",
            field_path=f"{field_path}.value",
            source_excerpt_id=source_excerpt_id,
            requirement_id=requirement_id,
        )
    if not _unit_appears(extracted.unit, extracted.source_quote):
        raise EngineValidationError(
            "Constraint unit is not present in its source quote.",
            invariant_id="EXTRACTION_CONSTRAINT_UNIT_SOURCE",
            field_path=f"{field_path}.unit",
            source_excerpt_id=source_excerpt_id,
            requirement_id=requirement_id,
        )
    quote = normalize_text(extracted.source_quote)
    if isinstance(extracted.value, bool):
        affirmative = bool(re.search(r"\b(?:must|shall|is required to|are required to|hold|holds|possess|possesses|muss|müssen|muessen|hat|haben|besitzen)\b", quote))
        negative = bool(re.search(r"\b(?:must not|shall not|not required to|does not hold|do not hold|must lack|darf nicht|dürfen nicht|duerfen nicht|hält nicht|haelt nicht|besitzt nicht)\b", quote))
        if extracted.value and (not affirmative or negative):
            raise EngineValidationError(
                "Boolean constraint direction is not supported by its source quote.",
                invariant_id="EXTRACTION_CONSTRAINT_BOOLEAN_DIRECTION_SOURCE",
                field_path=f"{field_path}.value",
                source_excerpt_id=source_excerpt_id,
                requirement_id=requirement_id,
            )
        if not extracted.value and not negative:
            raise EngineValidationError(
                "Negative boolean constraint is not explicit in its source quote.",
                invariant_id="EXTRACTION_CONSTRAINT_NEGATIVE_SOURCE",
                field_path=f"{field_path}.value",
                source_excerpt_id=source_excerpt_id,
                requirement_id=requirement_id,
            )
    elif isinstance(extracted.value, (int, float)):
        operator_patterns = {
            ConstraintOperator.AT_LEAST: r"\bat least\b|\bminimum(?: of)?\b|\bno fewer than\b|\bmindestens\b|\bwenigstens\b",
            ConstraintOperator.GREATER_THAN: r"\bgreater than\b|\bmore than\b|\bexceed(?:s|ing)?\b|\bmehr als\b|\büber\b|\bueber\b",
            ConstraintOperator.AT_MOST: r"\bat most\b|\bmaximum(?: of)?\b|\bno more than\b|\bup to\b|\bhöchstens\b|\bhoechstens\b|\bmaximal\b|\bnicht mehr als\b",
            ConstraintOperator.LESS_THAN: r"\bless than\b|\bfewer than\b|\bunder\b|\bbelow\b|\bweniger als\b|\bunter\b",
            ConstraintOperator.WITHIN_YEARS: r"\bwithin\b|\bprevious\b|\bpreceding\b|\bpast\b|\blast\b|\binnerhalb\b|\bin den letzten\b|\bvorangegangenen\b",
            ConstraintOperator.EQUALS: r"\bequal to\b|\bexactly\b|\bgenau\b|\bexakt\b|\bentspricht\b",
        }
        pattern = operator_patterns.get(extracted.operator)
        if pattern is not None and re.search(pattern, quote) is None:
            raise EngineValidationError(
                "Constraint operator is not supported by its source quote.",
                invariant_id="EXTRACTION_CONSTRAINT_OPERATOR_SOURCE",
                field_path=f"{field_path}.operator",
                source_excerpt_id=source_excerpt_id,
                requirement_id=requirement_id,
            )
    if extracted.operator == ConstraintOperator.WITHIN_YEARS:
        if not isinstance(extracted.value, int) or extracted.value <= 0:
            raise EngineValidationError(
                "within_years requires a positive integer number of years.",
                invariant_id="EXTRACTION_PERIOD_VALUE_POSITIVE_INTEGER",
                field_path=f"{field_path}.value",
                source_excerpt_id=source_excerpt_id,
                requirement_id=requirement_id,
            )
        if normalize_text(extracted.unit or "") not in {"year", "years", "jahr", "jahre", "jahren"}:
            raise EngineValidationError(
                "within_years requires a year unit.",
                invariant_id="EXTRACTION_PERIOD_UNIT_YEARS",
                field_path=f"{field_path}.unit",
                source_excerpt_id=source_excerpt_id,
                requirement_id=requirement_id,
            )


def _parse_extraction_compat(
    workspace: MVPWorkspace,
    extraction: RequirementExtractionOutput | SourceUnitRequirementExtractionOutput | dict[str, Any],
) -> tuple[RequirementExtractionOutput, dict[str, Any], dict[int, str | None]]:
    """Accept the former statement/lot_note fields for private captured replay only."""
    extraction = _resolve_source_unit_extraction(workspace, extraction)
    raw = extraction.model_dump(mode="python") if isinstance(extraction, RequirementExtractionOutput) else copy.deepcopy(extraction)
    if not isinstance(raw, dict) or not isinstance(raw.get("requirements"), list):
        raise EngineValidationError("Structured extraction does not match the required response schema.", invariant_id="EXTRACTION_SCHEMA_VALIDATION", field_path="requirements")
    legacy_statements: dict[int, str | None] = {}
    for index, item in enumerate(raw["requirements"]):
        if isinstance(item, dict):
            legacy_statements[index] = item.pop("statement", None)
            item.pop("lot_note", None)
    try:
        parsed = RequirementExtractionOutput.model_validate(raw)
    except ValidationError as exc:
        raise EngineValidationError(
            "Structured extraction does not match the required response schema.",
            invariant_id="EXTRACTION_SCHEMA_VALIDATION",
            diagnostics=safe_validation_diagnostics(exc, invariant_id="EXTRACTION_SCHEMA_VALIDATION"),
        ) from None
    if workspace.sessions:
        raise EngineValidationError("Existing assessment sessions are outside this engine stage.", invariant_id="EXTRACTION_SESSION_STATE_UNSUPPORTED", field_path="sessions")
    excerpt_map = {item.excerpt_id: item for item in workspace.tender.source_excerpts}
    for index, item in enumerate(parsed.requirements):
        path = f"requirements[{index}]"
        source_ids = [quote.source_excerpt_id for quote in item.source_quotes]
        unique_source_ids = list(dict.fromkeys(source_ids))
        requirement_id = stable_id("REQ", "|".join([item.kind.value, normalize_text(item.source_quotes[0].quote) if item.source_quotes else "", *unique_source_ids]))
        if not item.source_quotes:
            raise EngineValidationError("An extracted requirement has no source quote.", invariant_id="EXTRACTION_SOURCE_QUOTES_PRESENT", field_path=f"{path}.source_quotes", requirement_id=requirement_id)
        for quote_index, quote in enumerate(item.source_quotes):
            quote_path = f"{path}.source_quotes[{quote_index}]"
            excerpt = excerpt_map.get(quote.source_excerpt_id)
            if excerpt is None:
                raise EngineValidationError("An extracted requirement references an unknown source excerpt.", invariant_id="EXTRACTION_SOURCE_ID_EXISTS", field_path=f"{quote_path}.source_excerpt_id", source_excerpt_id=quote.source_excerpt_id, requirement_id=requirement_id)
            if normalize_text(quote.quote) not in normalize_text(excerpt.text):
                raise EngineValidationError("An extracted source quote is not verbatim in its excerpt.", invariant_id="EXTRACTION_SOURCE_QUOTE_VERBATIM", field_path=f"{quote_path}.quote", source_excerpt_id=quote.source_excerpt_id, requirement_id=requirement_id)
        legacy_statement = legacy_statements.get(index)
        if legacy_statement is not None and not any(normalize_text(legacy_statement) == normalize_text(q.quote) for q in item.source_quotes):
            raise EngineValidationError("Legacy requirement statement must equal a validated verbatim source quote.", invariant_id="EXTRACTION_STATEMENT_VERBATIM", field_path=f"{path}.statement", source_excerpt_id=unique_source_ids[0] if unique_source_ids else None, requirement_id=requirement_id)
    return parsed, excerpt_map, legacy_statements


def _resolve_source_unit_extraction(
    workspace: MVPWorkspace,
    extraction: RequirementExtractionOutput | SourceUnitRequirementExtractionOutput | dict[str, Any],
) -> RequirementExtractionOutput | dict[str, Any]:
    """Resolve model-selected IDs to authentic source text from the local tender."""
    if isinstance(extraction, RequirementExtractionOutput):
        return extraction
    raw = extraction.model_dump(mode="python") if isinstance(
        extraction, SourceUnitRequirementExtractionOutput
    ) else copy.deepcopy(extraction)
    rows = raw.get("requirements") if isinstance(raw, dict) else None
    if not isinstance(rows, list) or not any(
        isinstance(item, dict) and "source_units" in item for item in rows
    ):
        return raw
    try:
        parsed = SourceUnitRequirementExtractionOutput.model_validate(raw)
    except ValidationError as exc:
        raise EngineValidationError(
            "Source-unit extraction does not match the required response schema.",
            invariant_id="EXTRACTION_SOURCE_UNIT_SCHEMA_VALIDATION",
            diagnostics=safe_validation_diagnostics(
                exc, invariant_id="EXTRACTION_SOURCE_UNIT_SCHEMA_VALIDATION"
            ),
        ) from None

    excerpts = {item.excerpt_id: item for item in workspace.tender.source_excerpts}
    unit_indexes: dict[str, dict[str, SourceUnit]] = {}
    for excerpt_id, excerpt in excerpts.items():
        by_id: dict[str, SourceUnit] = {}
        for index, unit in enumerate(split_source_units(excerpt.text)):
            unit_id = source_unit_identifier(excerpt_id, index, unit)
            if unit_id in by_id:
                raise EngineValidationError(
                    "A stable source-unit identifier was not unique within its excerpt.",
                    invariant_id="EXTRACTION_SOURCE_UNIT_IDENTIFIER_UNIQUE",
                    field_path=f"source_excerpts[{excerpt_id}].source_units[{index}]",
                    source_excerpt_id=excerpt_id,
                )
            by_id[unit_id] = unit
        unit_indexes[excerpt_id] = by_id

    materialized_rows: list[dict[str, Any]] = []
    for row_index, row in enumerate(parsed.requirements):
        path = f"requirements[{row_index}]"
        quotes: list[dict[str, Any]] = []
        selected_pairs: set[tuple[str, str]] = set()
        selected_by_excerpt: dict[str, set[str]] = {}
        for selection_index, selection in enumerate(row.source_units):
            selection_path = f"{path}.source_units[{selection_index}]"
            excerpt_id = selection.source_excerpt_id
            if excerpt_id not in excerpts:
                raise EngineValidationError(
                    "A selected source unit refers to an unknown tender excerpt.",
                    invariant_id="EXTRACTION_SOURCE_UNIT_EXCERPT_EXISTS",
                    field_path=f"{selection_path}.source_excerpt_id",
                    source_excerpt_id=excerpt_id,
                )
            for unit_index, unit_id in enumerate(selection.source_unit_ids):
                ref_path = f"{selection_path}.source_unit_ids[{unit_index}]"
                unit = unit_indexes[excerpt_id].get(unit_id)
                if unit is None:
                    raise EngineValidationError(
                        "A selected source-unit identifier does not belong to its stated excerpt.",
                        invariant_id="EXTRACTION_SOURCE_UNIT_ID_EXISTS",
                        field_path=ref_path,
                        source_excerpt_id=excerpt_id,
                    )
                pair = (excerpt_id, unit_id)
                if pair in selected_pairs:
                    raise EngineValidationError(
                        "A source unit was selected more than once for one requirement.",
                        invariant_id="EXTRACTION_SOURCE_UNIT_DUPLICATE",
                        field_path=ref_path,
                        source_excerpt_id=excerpt_id,
                    )
                selected_pairs.add(pair)
                selected_by_excerpt.setdefault(excerpt_id, set()).add(unit_id)
                quotes.append({
                    "source_excerpt_id": excerpt_id,
                    "source_unit_id": unit_id,
                    "quote": unit.text,
                })

        constraints: list[dict[str, Any]] = []
        for constraint_index, constraint in enumerate(row.constraints):
            constraint_path = f"{path}.constraints[{constraint_index}]"
            excerpt_id = constraint.source_excerpt_id
            if excerpt_id not in excerpts:
                raise EngineValidationError(
                    "An extracted constraint refers to an unknown tender excerpt.",
                    invariant_id="EXTRACTION_CONSTRAINT_SOURCE_UNIT_EXCERPT_EXISTS",
                    field_path=f"{constraint_path}.source_excerpt_id",
                    source_excerpt_id=excerpt_id,
                )
            unit = unit_indexes[excerpt_id].get(constraint.source_unit_id)
            if unit is None:
                raise EngineValidationError(
                    "An extracted constraint refers to a source unit outside its stated excerpt.",
                    invariant_id="EXTRACTION_CONSTRAINT_SOURCE_UNIT_EXISTS",
                    field_path=f"{constraint_path}.source_unit_id",
                    source_excerpt_id=excerpt_id,
                )
            if constraint.source_unit_id not in selected_by_excerpt.get(excerpt_id, set()):
                raise EngineValidationError(
                    "A constraint source unit must also be linked to its requirement.",
                    invariant_id="EXTRACTION_CONSTRAINT_SOURCE_UNIT_REQUIREMENT_LINK",
                    field_path=f"{constraint_path}.source_unit_id",
                    source_excerpt_id=excerpt_id,
                )
            constraints.append({
                "source_excerpt_id": excerpt_id,
                "source_quote": unit.text,
                "operator": constraint.operator.value,
                "value": constraint.value,
                "unit": constraint.unit,
            })

        if not quotes:
            raise EngineValidationError(
                "An extracted requirement has no selected source units.",
                invariant_id="EXTRACTION_SOURCE_UNITS_PRESENT",
                field_path=f"{path}.source_units",
            )
        materialized_rows.append({
            "kind": row.kind.value,
            "source_quotes": quotes,
            "lot_status": row.lot_status,
            "lot_id": row.lot_id,
            "mandatory": row.mandatory,
            "constraints": constraints,
        })
    return {"requirements": materialized_rows}


def parse_extraction_response_compat(
    extraction: RequirementExtractionOutput | SourceUnitRequirementExtractionOutput | dict[str, Any],
    workspace: MVPWorkspace | None = None,
) -> RequirementExtractionOutput:
    """Validate a current or legacy capture against the simplified model-facing schema."""
    if workspace is not None:
        return _parse_extraction_compat(workspace, extraction)[0]
    raw = extraction.model_dump(mode="python") if isinstance(extraction, RequirementExtractionOutput) else copy.deepcopy(extraction)
    if isinstance(raw, dict) and isinstance(raw.get("requirements"), list):
        for item in raw["requirements"]:
            if isinstance(item, dict):
                item.pop("statement", None)
                item.pop("lot_note", None)
    try:
        return RequirementExtractionOutput.model_validate(raw)
    except ValidationError as exc:
        raise EngineValidationError(
            "Structured extraction does not match the required response schema.",
            invariant_id="EXTRACTION_SCHEMA_VALIDATION",
            diagnostics=safe_validation_diagnostics(exc, invariant_id="EXTRACTION_SCHEMA_VALIDATION"),
        ) from None


def _explicit_lot_labels(quoted_text: str) -> list[str]:
    # Avoid treating ordinary German prose such as "je Los nach Art" as a
    # named lot. Accepted labels are numbered, single-letter, or segmented IDs.
    labels = re.findall(
        r"\b(?:lot|los)\s+((?:[A-Z]?\d+[A-Z]?|[A-Z]|[A-Z0-9]+(?:[._-][A-Z0-9]+)+))\b",
        quoted_text,
        re.IGNORECASE,
    )
    return list(dict.fromkeys("LOT-" + re.sub(r"[^A-Z0-9._:-]+", "-", label.strip()).strip("-:").upper() for label in labels))


_DIRECT_LOT_SCOPE = re.compile(
    r"\b(?:applies?|applicable|limited|relevant)\b[^.!?]{0,60}\b(?:to|for)\s+lot\s+[a-z0-9]"
    r"|\b(?:gilt|anwendbar|bezieht sich)\b[^.!?]{0,60}\b(?:fuer|auf)\s+los\s+[a-z0-9]",
    re.IGNORECASE,
)


def _explicit_requirement_lot_labels(quoted_text: str) -> list[str]:
    """Accept a text mapping only where the source explicitly states the relationship."""
    if not _DIRECT_LOT_SCOPE.search(_obligation_text(quoted_text)):
        return []
    return _explicit_lot_labels(quoted_text)


def _explicit_notice_scope(quoted_text: str) -> bool:
    return bool(re.search(r"\bnotice[- ]level(?:\s+scope)?\b|\ball lots\b|\bevery lot\b|\bekanntmachungsebene\b|\ballen losen\b", quoted_text, re.IGNORECASE))


def _neutral_lot_note(status: str, lot_id: str | None) -> str:
    if status == "confirmed" and lot_id:
        return f"The source quote explicitly associates this requirement with {lot_id}."
    if status == "notice_level":
        return "The source quote explicitly labels this information at notice level."
    if status == "not_applicable":
        return "The source quote explicitly states that no lot applies."
    if status == "unmapped":
        return "The available source coverage does not map this requirement to a lot."
    return "The source does not establish the requirement's lot applicability."


def _descriptive_scope_quantity(item: ExtractedRequirement, constraint: Any) -> bool:
    if item.kind != RequirementKind.SERVICE_SCOPE:
        return False
    quote = normalize_text(constraint.source_quote)
    conditional = r"\b(?:must|shall|requires?|at least|minimum|exactly|equal to|mindestens|muss|müssen|muessen|genau)\b"
    if re.search(conditional, quote):
        return False
    tokens = [token for token in re.findall(r"[a-z0-9]+", normalize_text(constraint.unit or "")) if token]
    quoted_tokens = set(re.findall(r"[a-z0-9]+", quote))
    return bool(tokens) and all(token in quoted_tokens for token in tokens) and _number_appears(constraint.value, quote)


def _candidate_diagnostic(
    exc: EngineValidationError,
    constraint: Any,
    *,
    path: str,
    source_id: str,
    requirement_id: str,
    blocks: bool,
) -> ExtractionDiagnostic:
    return ExtractionDiagnostic(
        invariant_id="EXTRACTION_CONSTRAINT_UNRESOLVED",
        cause_invariant_id=exc.diagnostics[0].invariant_id,
        field_path=path,
        detail="A source-linked constraint candidate could not be interpreted safely and was not used as a deterministic fact.",
        source_excerpt_id=safe_identifier(source_id),
        requirement_id=safe_identifier(requirement_id),
        blocks_supported_conclusion=blocks,
        candidate_operator=getattr(getattr(constraint, "operator", None), "value", None),
        candidate_value_type=type(constraint.value).__name__,
        candidate_unit_present=bool(constraint.unit),
        candidate_value=(str(constraint.value)[:40] if isinstance(constraint.value, (int, float)) and not isinstance(constraint.value, bool) else (str(constraint.value).lower() if isinstance(constraint.value, bool) else None)),
    )


_INDEPENDENT_OBLIGATION_PATTERN = re.compile(
    r"\b(?:must|shall|is required to|are required to|must provide|must state|must include|"
    r"muss|müssen|muessen|ist verpflichtet|sind verpflichtet|muss vorlegen|müssen angeben|muessen angeben)\b",
    re.IGNORECASE,
)


def _split_independent_obligation_sentences(quote: str) -> list[str] | None:
    """Split only when every sentence in one source quote is a standalone obligation."""
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+(?=[A-Z\u00c0-\u00de])", quote.strip())]
    if len(sentences) < 2 or not all(_INDEPENDENT_OBLIGATION_PATTERN.search(part) for part in sentences):
        return None
    return sentences


def _expand_independent_source_obligations(
    requirements: list[ExtractedRequirement],
) -> list[ExtractedRequirement]:
    """Separate standalone obligations quoted from one excerpt when constraints map uniquely."""
    expanded: list[ExtractedRequirement] = []
    for item in requirements:
        quotes: list[ExtractedSourceQuote] = []
        for quote in item.source_quotes:
            sentences = _split_independent_obligation_sentences(quote.quote)
            if sentences is None:
                quotes.append(quote)
            else:
                quotes.extend(quote.model_copy(update={"quote": sentence}) for sentence in sentences)
        if len(quotes) < 2 or len({quote.source_excerpt_id for quote in quotes}) != 1:
            expanded.append(item)
            continue
        if not all(_INDEPENDENT_OBLIGATION_PATTERN.search(quote.quote) for quote in quotes):
            expanded.append(item)
            continue
        constraints_by_quote: list[list[Any]] = [[] for _ in quotes]
        assignment_is_unambiguous = True
        for constraint in item.constraints:
            matches: list[int] = []
            for quote_index, quote in enumerate(quotes):
                candidate = constraint.model_copy(update={"source_quote": quote.quote})
                try:
                    _validate_constraint_literal(
                        candidate,
                        field_path=f"requirements.constraints[{quote_index}]",
                        requirement_id="REQ-NORMALIZE",
                    )
                except EngineValidationError:
                    continue
                matches.append(quote_index)
            if len(matches) == 1:
                constraints_by_quote[matches[0]].append(constraint)
                continue
            # A malformed scalar candidate can still be attached to its exact
            # quoted sentence so it can be diagnosed and excluded later. This
            # keeps it from blocking safe splitting of adjacent obligations.
            exact_quote_matches = [
                quote_index for quote_index, quote in enumerate(quotes)
                if normalize_text(constraint.source_quote) == normalize_text(quote.quote)
            ]
            if len(exact_quote_matches) == 1:
                constraints_by_quote[exact_quote_matches[0]].append(constraint)
                continue
            assignment_is_unambiguous = False
            break
        if not assignment_is_unambiguous:
            expanded.append(item)
            continue
        expanded.extend(
            item.model_copy(update={"source_quotes": [quote], "constraints": constraints_by_quote[index]})
            for index, quote in enumerate(quotes)
        )
    return expanded


def _expand_structural_source_units(
    requirements: list[ExtractedRequirement],
    excerpt_map: dict[str, Any],
) -> list[ExtractedRequirement]:
    """Split a broad, source-verbatim quote into independently assessed list/sentence units.

    A split is applied only when one quote maps to multiple structural source
    units and every extracted constraint can be assigned to exactly one unit.
    If the relationship is ambiguous, the original quote remains intact and the
    independent coverage gate will keep it unresolved.
    """
    expanded: list[ExtractedRequirement] = []
    for item in requirements:
        if len(item.source_quotes) != 1:
            expanded.append(item)
            continue
        source_quote = item.source_quotes[0]
        excerpt = excerpt_map.get(source_quote.source_excerpt_id)
        if excerpt is None or item.lot_status == "confirmed":
            expanded.append(item)
            continue
        units = split_source_units(excerpt.text)
        matched_indexes = sorted(matching_source_unit_indexes(source_quote.quote, units))
        if len(matched_indexes) < 2:
            expanded.append(item)
            continue

        constraints_by_unit: dict[int, list[Any]] = {index: [] for index in matched_indexes}
        unambiguous = True
        for constraint in item.constraints:
            if constraint.source_excerpt_id != source_quote.source_excerpt_id:
                unambiguous = False
                break
            # Constraint phrases can be shorter than the whole clause. Locate
            # them by exact token-bounded containment, but do not let that
            # association count as source coverage.
            matches = matching_source_phrase_unit_indexes(constraint.source_quote, units)
            if len(matches) != 1 or next(iter(matches)) not in constraints_by_unit:
                unambiguous = False
                break
            constraints_by_unit[next(iter(matches))].append(constraint)
        if not unambiguous:
            expanded.append(item)
            continue

        for unit_index in matched_indexes:
            unit = units[unit_index]
            mandatory_signal, optional_signal = _explicit_source_obligation_markers(unit.text)
            mandatory = (
                True if mandatory_signal and not optional_signal
                else False if optional_signal and not mandatory_signal
                else None
            )
            expanded.append(item.model_copy(update={
                "source_quotes": [source_quote.model_copy(update={
                    "quote": unit.text,
                    "source_unit_id": source_unit_identifier(
                        source_quote.source_excerpt_id, unit_index, unit
                    ),
                })],
                "constraints": constraints_by_unit[unit_index],
                "mandatory": mandatory,
            }))
    return expanded


def _bind_exact_source_units(
    requirements: list[Any],
    excerpt_map: dict[str, Any],
) -> list[Any]:
    """Bind verbatim extracted spans to deterministic source units.

    Legacy-compatible extractors may return a complete excerpt rather than
    unit IDs. When the quote is exactly that excerpt, retain provenance by
    expanding it to the parser's exact source units. No approximate quote is
    repaired here; unmatched spans remain subject to the final integrity gate.
    """
    bound: list[Any] = []
    for item in requirements:
        quotes: list[ExtractedSourceQuote] = []
        for quote in item.source_quotes:
            excerpt = excerpt_map.get(quote.source_excerpt_id)
            if excerpt is None:
                quotes.append(quote)
                continue
            units = split_source_units(excerpt.text)
            exact = [
                (index, unit) for index, unit in enumerate(units)
                if normalize_text(unit.text) == normalize_text(quote.quote)
            ]
            if quote.source_unit_id is not None:
                expected = [
                    source_unit_identifier(quote.source_excerpt_id, index, unit)
                    for index, unit in exact
                ]
                if expected == [quote.source_unit_id]:
                    quotes.append(quote.model_copy(update={
                        "quote": exact[0][1].text,
                    }))
                    continue
                quotes.append(quote)
                continue
            if len(exact) == 1:
                index, unit = exact[0]
                quotes.append(quote.model_copy(update={
                    "quote": unit.text,
                    "source_unit_id": source_unit_identifier(quote.source_excerpt_id, index, unit),
                }))
                continue
            if normalize_text(quote.quote) == normalize_text(excerpt.text) and units:
                quotes.extend(
                    ExtractedSourceQuote(
                        source_excerpt_id=quote.source_excerpt_id,
                        quote=unit.text,
                        source_unit_id=source_unit_identifier(quote.source_excerpt_id, index, unit),
                    )
                    for index, unit in enumerate(units)
                )
                continue
            quotes.append(quote)

        bound.append(item.model_copy(update={"source_quotes": quotes}))
    return bound


def _deduplicate_identical_normalized_requirements(
    requirements: list[NormalizedExtractedRequirement],
) -> list[NormalizedExtractedRequirement]:
    """Merge exact repeated source obligations while retaining every source link."""
    grouped: dict[tuple[Any, ...], NormalizedExtractedRequirement] = {}
    quote_keys: dict[tuple[Any, ...], set[tuple[str, str]]] = {}
    constraint_keys: dict[tuple[Any, ...], set[tuple[Any, ...]]] = {}
    for item in requirements:
        key = (
            item.kind.value,
            normalize_text(item.statement),
            item.lot_status,
            item.lot_id,
            item.mandatory,
        )
        existing = grouped.get(key)
        if existing is None:
            grouped[key] = item
            quote_keys[key] = {
                (quote.source_excerpt_id, normalize_text(quote.quote))
                for quote in item.source_quotes
            }
            constraint_keys[key] = {
                (
                    constraint.source_excerpt_id,
                    constraint.operator.value,
                    str(constraint.value),
                    constraint.unit,
                    normalize_text(constraint.source_quote),
                )
                for constraint in item.constraints
            }
            continue

        quotes = list(existing.source_quotes)
        for quote in item.source_quotes:
            quote_key = (quote.source_excerpt_id, normalize_text(quote.quote))
            if quote_key not in quote_keys[key]:
                quotes.append(quote)
                quote_keys[key].add(quote_key)

        constraints = list(existing.constraints)
        for constraint in item.constraints:
            constraint_key = (
                constraint.source_excerpt_id,
                constraint.operator.value,
                str(constraint.value),
                constraint.unit,
                normalize_text(constraint.source_quote),
            )
            if constraint_key not in constraint_keys[key]:
                constraints.append(constraint)
                constraint_keys[key].add(constraint_key)

        grouped[key] = existing.model_copy(update={
            "source_quotes": quotes,
            "constraints": constraints,
        })
    return list(grouped.values())


def _original_mandatory_proposal(
    item: ExtractedRequirement,
    originals: list[ExtractedRequirement],
) -> tuple[bool | None, int | None, bool]:
    """Find the raw proposal associated with a structurally normalized source unit."""
    candidates: list[tuple[int, int, bool | None]] = []
    item_quotes = list(item.source_quotes)
    for original_index, original in enumerate(originals):
        if original.kind != item.kind:
            continue
        exact_count = 0
        matched_all = True
        for quote in item_quotes:
            matching = [
                prior for prior in original.source_quotes
                if prior.source_excerpt_id == quote.source_excerpt_id
                and normalize_text(quote.quote) in normalize_text(prior.quote)
            ]
            if not matching:
                matched_all = False
                break
            if any(normalize_text(quote.quote) == normalize_text(prior.quote) for prior in matching):
                exact_count += 1
        if matched_all:
            candidates.append((exact_count, original_index, original.mandatory))
    if not candidates:
        return item.mandatory, None, False
    best_score = max(score for score, _, _ in candidates)
    best = [(index, value) for score, index, value in candidates if score == best_score]
    values = {value for _, value in best}
    if len(values) == 1:
        return next(iter(values)), best[0][0], False
    return None, best[0][0], True


def _normalize_mandatory_proposal(
    item: ExtractedRequirement,
    *,
    proposed: bool | None,
    proposal_index: int | None,
    proposal_ambiguous: bool,
    source_excerpt_id: str | None,
    requirement_id: str,
    source_text: str | None = None,
) -> tuple[bool | None, ExtractionDiagnostic | None]:
    quoted = source_text if source_text is not None else " ".join(quote.quote for quote in item.source_quotes)
    source_mandatory, source_optional = _explicit_source_obligation_markers(quoted)
    formal_kind = item.kind in {
        RequirementKind.ELIGIBILITY,
        RequirementKind.SELECTION_CRITERION,
        RequirementKind.SUBMISSION_CONDITION,
    }
    field_path = f"requirements[{proposal_index if proposal_index is not None else 0}].mandatory"

    if source_mandatory and source_optional:
        resolved = None
        invariant_id = "EXTRACTION_MANDATORY_APPLICABILITY_CONFLICT"
        cause = invariant_id
        detail = (
            f"The {item.kind.value} source contains conflicting mandatory and optional signals; "
            "applicability remains unresolved."
        )
    elif source_mandatory:
        resolved = True
        invariant_id = "EXTRACTION_MANDATORY_SOURCE_PROPOSAL_CONFLICT"
        cause = "EXTRACTION_MANDATORY_SOURCE_SUPPORT"
        detail = f"The source establishes mandatory {item.kind.value} status; the source-based value was retained."
    elif source_optional:
        resolved = False
        invariant_id = "EXTRACTION_OPTIONAL_SOURCE_PROPOSAL_CONFLICT"
        cause = "EXTRACTION_OPTIONAL_SOURCE_SUPPORT"
        detail = f"The source establishes optional {item.kind.value} status; the source-based value was retained."
    else:
        resolved = None
        invariant_id = (
            "EXTRACTION_MANDATORY_STATUS_UNRESOLVED"
            if proposed is True else "EXTRACTION_OPTIONAL_STATUS_UNRESOLVED"
        )
        cause = (
            "EXTRACTION_MANDATORY_SOURCE_SUPPORT"
            if proposed is True else "EXTRACTION_OPTIONAL_SOURCE_SUPPORT"
        )
        detail = (
            f"The source does not establish mandatory or optional {item.kind.value} status; "
            "the proposal was normalized to unknown, not to optional or mandatory."
        )

    conflict = proposal_ambiguous or (proposed is not None and proposed != resolved)
    needs_diagnostic = conflict or (source_mandatory and source_optional)
    if not needs_diagnostic:
        return resolved, None

    if proposal_ambiguous:
        candidate_type, candidate_value = "multiple", "conflicting_original_proposals"
    elif proposed is None:
        candidate_type, candidate_value = "NoneType", None
    else:
        candidate_type, candidate_value = "bool", str(proposed).lower()
    return resolved, ExtractionDiagnostic(
        invariant_id=invariant_id,
        cause_invariant_id=cause,
        field_path=field_path,
        detail=detail,
        source_excerpt_id=safe_identifier(source_excerpt_id),
        requirement_id=safe_identifier(requirement_id),
        blocks_supported_conclusion=formal_kind and resolved is None,
        candidate_value_type=candidate_type,
        candidate_value=candidate_value,
    )


def normalize_extraction(
    workspace: MVPWorkspace,
    extraction: RequirementExtractionOutput | dict[str, Any],
) -> tuple[NormalizedRequirementExtractionOutput, list[ExtractionDiagnostic]]:
    """Derive statements and neutral lot notes; retain uncertain candidates as diagnostics."""
    parsed, excerpt_map, _ = _parse_extraction_compat(workspace, extraction)
    diagnostics: list[ExtractionDiagnostic] = []
    normalized: list[NormalizedExtractedRequirement] = []
    original_requirements = list(parsed.requirements)
    # If the model emits an explicitly non-required clause as a qualification
    # record, omit that record from assessment. Source coverage later retains
    # the exact clause as a nonblocking diagnostic; no mandatory obligation is
    # fabricated and the original tender excerpt remains unchanged.
    parsed_requirements = [
        item for item in original_requirements
        if not item.source_quotes or not all(
            _explicit_nonrequired_only_clause(quote.quote)
            for quote in item.source_quotes
        )
    ]
    exact_duplicate_excerpt_ids: dict[str, list[str]] = {}
    for excerpt in workspace.tender.source_excerpts:
        exact_duplicate_excerpt_ids.setdefault(normalize_text(excerpt.text), []).append(excerpt.excerpt_id)
    independently_assessed_requirements = _expand_independent_source_obligations(parsed_requirements)
    independently_assessed_requirements = _expand_structural_source_units(
        independently_assessed_requirements, excerpt_map
    )
    requirement_source_statements = [
        item.source_quotes[0].quote if item.source_quotes else ""
        for item in independently_assessed_requirements
    ]
    requirement_source_texts = [
        " ".join(quote.quote for quote in item.source_quotes)
        for item in independently_assessed_requirements
    ]
    original_proposals = [
        _original_mandatory_proposal(item, original_requirements)
        for item in independently_assessed_requirements
    ]
    independently_assessed_requirements = _bind_exact_source_units(
        independently_assessed_requirements, excerpt_map
    )
    for index, item in enumerate(independently_assessed_requirements):
        original_proposal, original_index, proposal_ambiguous = original_proposals[index]
        # A quote that exactly equals multiple flattened procedure/lot excerpts
        # has the same source content. Preserve all exact provenance links so
        # the requirement is neither duplicated nor silently detached from one
        # of the identical source locations.
        expanded_quotes: list[ExtractedSourceQuote] = []
        expanded_quote_keys: set[tuple[str, str]] = set()
        for quote in item.source_quotes:
            original_excerpt = excerpt_map.get(quote.source_excerpt_id)
            matched_source_ids = (
                exact_duplicate_excerpt_ids.get(normalize_text(original_excerpt.text), [])
                if original_excerpt is not None
                else []
            )
            target_ids = (
                matched_source_ids
                if len(matched_source_ids) > 1
                else [quote.source_excerpt_id]
            )
            for source_id in target_ids:
                key = (source_id, normalize_text(quote.quote))
                if key not in expanded_quote_keys:
                    unit_id = quote.source_unit_id
                    if source_id != quote.source_excerpt_id:
                        target_units = split_source_units(excerpt_map[source_id].text)
                        exact_units = [
                            (unit_index, unit)
                            for unit_index, unit in enumerate(target_units)
                            if normalize_text(unit.text) == normalize_text(quote.quote)
                        ]
                        unit_id = (
                            source_unit_identifier(source_id, exact_units[0][0], exact_units[0][1])
                            if len(exact_units) == 1 else None
                        )
                    expanded_quotes.append(quote.model_copy(update={
                        "source_excerpt_id": source_id,
                        "source_unit_id": unit_id,
                    }))
                    expanded_quote_keys.add(key)
        if expanded_quotes != item.source_quotes:
            item = item.model_copy(update={"source_quotes": expanded_quotes})
        path = f"requirements[{index}]"
        source_ids = list(dict.fromkeys(quote.source_excerpt_id for quote in item.source_quotes))
        requirement_id = stable_id("REQ", "|".join([item.kind.value, normalize_text(requirement_source_statements[index]), *source_ids]))
        quoted = requirement_source_texts[index] or " ".join(q.quote for q in item.source_quotes)
        resolved_mandatory, mandatory_diagnostic = _normalize_mandatory_proposal(
            item,
            proposed=original_proposal,
            proposal_index=original_index,
            proposal_ambiguous=proposal_ambiguous,
            source_excerpt_id=source_ids[0] if source_ids else None,
            requirement_id=requirement_id,
            source_text=quoted,
        )
        if mandatory_diagnostic is not None:
            diagnostics.append(mandatory_diagnostic)
        coverage = [excerpt_map[q.source_excerpt_id].coverage for q in item.source_quotes]
        labels = _explicit_requirement_lot_labels(quoted)
        source_lot_scope, source_scope_conflict = _structured_requirement_lot_scope(source_ids, excerpt_map)
        lot_scope_uncertain_in_text = bool(_LOT_APPLICABILITY_UNCERTAINTY.search(_obligation_text(quoted)))
        status, lot_id = item.lot_status, None
        explicit_not_applicable = bool(re.search(r"\b(?:not applicable|no lot|does not apply to a lot|nicht anwendbar|kein los)\b", quoted, re.IGNORECASE))
        if source_lot_scope is not None:
            status = source_lot_scope.status.value
            lot_id = source_lot_scope.lot_id
            if lot_scope_uncertain_in_text and status in {"confirmed", "notice_level", "not_applicable"}:
                status, lot_id, source_scope_conflict = "unknown", None, True
            if source_scope_conflict:
                status, lot_id = "unknown", None
                diagnostics.append(ExtractionDiagnostic(
                    invariant_id="EXTRACTION_LOT_SOURCE_METADATA_CONFLICT",
                    cause_invariant_id="EXTRACTION_LOT_MAPPING_EVIDENCE_CONFLICT",
                    field_path=f"{path}.lot_applicability",
                    detail="Structured scope metadata is incomplete or conflicts with the cited source text; applicability remains unresolved.",
                    source_excerpt_id=safe_identifier(source_ids[0] if source_ids else None),
                    source_unit_id=safe_identifier(item.source_quotes[0].source_unit_id if item.source_quotes else None),
                    requirement_id=safe_identifier(requirement_id),
                    blocks_supported_conclusion=True,
                    candidate_value_type="lot_status",
                    candidate_value=item.lot_status,
                ))
            elif item.lot_status != status or (status == "confirmed" and item.lot_id and item.lot_id != lot_id):
                diagnostics.append(ExtractionDiagnostic(
                    invariant_id="EXTRACTION_LOT_PROPOSAL_NORMALIZED_FROM_SOURCE_METADATA",
                    cause_invariant_id="EXTRACTION_LOT_MODEL_PROPOSAL_NOT_AUTHORITATIVE",
                    field_path=f"{path}.lot_applicability",
                    detail="The model lot proposal was replaced by reviewed structured source-scope metadata.",
                    source_excerpt_id=safe_identifier(source_ids[0] if source_ids else None),
                    source_unit_id=safe_identifier(item.source_quotes[0].source_unit_id if item.source_quotes else None),
                    requirement_id=safe_identifier(requirement_id),
                    blocks_supported_conclusion=False,
                    candidate_value_type="lot_status",
                    candidate_value=item.lot_status,
                ))
        elif lot_scope_uncertain_in_text:
            status, lot_id = "unknown", None
            if item.lot_status != "unknown" or item.lot_id is not None:
                diagnostics.append(ExtractionDiagnostic(
                    invariant_id="EXTRACTION_LOT_APPLICABILITY_AMBIGUOUS",
                    cause_invariant_id="EXTRACTION_LOT_TEXT_EXPLICITLY_UNCERTAIN",
                    field_path=f"{path}.lot_applicability",
                    detail="A lot name is mentioned, but the same source text says applicability is uncertain; the name is not treated as a mapping.",
                    source_excerpt_id=safe_identifier(source_ids[0] if source_ids else None),
                    source_unit_id=safe_identifier(item.source_quotes[0].source_unit_id if item.source_quotes else None),
                    requirement_id=safe_identifier(requirement_id),
                    blocks_supported_conclusion=True,
                    candidate_value_type="lot_status",
                    candidate_value=item.lot_status,
                ))
        elif _explicit_notice_scope(quoted):
            status = "notice_level"
        elif explicit_not_applicable:
            status = "not_applicable"
        elif len(labels) == 1:
            if item.lot_status in {"confirmed", "unmapped", "unknown"}:
                proposed_id = _canonical_lot_id(item.lot_id, field_path=f"{path}.lot_id", source_excerpt_id=source_ids[0], requirement_id=requirement_id) if item.lot_id else labels[0]
                if item.lot_status != "confirmed" or _normalize_lot_id(proposed_id) == _normalize_lot_id(labels[0]):
                    status, lot_id = "confirmed", labels[0]
                else:
                    status = "unknown"
            else:
                status = "unknown"
        elif item.lot_status in {"confirmed", "notice_level", "not_applicable"}:
            status = "unknown"
            diagnostics.append(ExtractionDiagnostic(
                invariant_id="EXTRACTION_LOT_APPLICABILITY_UNRESOLVED",
                cause_invariant_id="EXTRACTION_LOT_SOURCE_MAPPING_UNSUPPORTED",
                field_path=f"{path}.lot_applicability",
                detail="The model proposal is not supported by a requirement-specific source mapping or explicit source statement.",
                source_excerpt_id=safe_identifier(source_ids[0] if source_ids else None),
                source_unit_id=safe_identifier(item.source_quotes[0].source_unit_id if item.source_quotes else None),
                requirement_id=safe_identifier(requirement_id),
                blocks_supported_conclusion=True,
                candidate_value_type="lot_status",
                candidate_value=item.lot_status,
            ))
        if len(labels) > 1 and item.lot_status == "confirmed":
            status, lot_id = "unknown", None
        if len(labels) > 1:
            diagnostics.append(ExtractionDiagnostic(
                invariant_id="EXTRACTION_LOT_APPLICABILITY_AMBIGUOUS",
                cause_invariant_id="EXTRACTION_MULTIPLE_LOT_LABELS",
                field_path=f"{path}.lot_applicability",
                detail="Multiple lot labels occur in the source quotes, so no single lot mapping was accepted.",
                source_excerpt_id=safe_identifier(source_ids[0] if source_ids else None),
                requirement_id=safe_identifier(requirement_id),
                blocks_supported_conclusion=True,
                candidate_value_type="lot_status",
                candidate_value=item.lot_status,
            ))
        if status == "notice_level" and source_lot_scope is None and any(
            "lot_applicability" in c.missing_fields or "lot_applicability" in c.not_reviewed_sections for c in coverage
        ) and not _explicit_notice_scope(quoted):
            status, lot_id = "unknown", None
            diagnostics.append(ExtractionDiagnostic(
                invariant_id="EXTRACTION_LOT_APPLICABILITY_UNRESOLVED",
                cause_invariant_id="EXTRACTION_LOT_SCOPE_COVERAGE",
                field_path=f"{path}.lot_applicability",
                detail="Source coverage does not establish notice-level applicability.",
                source_excerpt_id=safe_identifier(source_ids[0] if source_ids else None),
                requirement_id=safe_identifier(requirement_id),
                blocks_supported_conclusion=True,
                candidate_value_type="lot_status",
                candidate_value="notice_level",
            ))
        accepted = []
        for constraint_index, constraint in enumerate(item.constraints):
            constraint_path = f"{path}.constraints[{constraint_index}]"
            if constraint.source_excerpt_id not in source_ids or constraint.source_excerpt_id not in excerpt_map:
                raise EngineValidationError("An explicit constraint references an unknown or unrelated source excerpt.", invariant_id="EXTRACTION_CONSTRAINT_SOURCE_LINK", field_path=f"{constraint_path}.source_excerpt_id", source_excerpt_id=constraint.source_excerpt_id, requirement_id=requirement_id)
            if normalize_text(constraint.source_quote) not in normalize_text(excerpt_map[constraint.source_excerpt_id].text):
                raise EngineValidationError("An explicit-constraint quote is not verbatim in its excerpt.", invariant_id="EXTRACTION_CONSTRAINT_QUOTE_VERBATIM", field_path=f"{constraint_path}.source_quote", source_excerpt_id=constraint.source_excerpt_id, requirement_id=requirement_id)
            if (
                constraint.operator == ConstraintOperator.WITHIN_YEARS
                and is_historical_reporting_text(" ".join([quoted, constraint.source_quote]))
            ):
                diagnostics.append(ExtractionDiagnostic(
                    invariant_id="EXTRACTION_REPORTING_PERIOD_IS_NOT_REFERENCE_RECENCY",
                    cause_invariant_id="EXTRACTION_HISTORICAL_REPORTING_PERIOD_CONTEXT",
                    field_path=constraint_path,
                    detail="The source states a historical turnover or workforce reporting period. It is retained in the exact requirement text and is not evaluated as a bidder threshold or reference-project age limit.",
                    source_excerpt_id=safe_identifier(constraint.source_excerpt_id),
                    source_unit_id=safe_identifier(next((quote.source_unit_id for quote in item.source_quotes if quote.source_excerpt_id == constraint.source_excerpt_id), None)),
                    requirement_id=safe_identifier(requirement_id),
                    blocks_supported_conclusion=False,
                    candidate_operator=constraint.operator.value,
                    candidate_value_type=type(constraint.value).__name__,
                    candidate_unit_present=bool(constraint.unit),
                    candidate_value=str(constraint.value)[:40],
                ))
                continue
            try:
                _validate_constraint_literal(constraint, field_path=constraint_path, requirement_id=requirement_id)
            except EngineValidationError as exc:
                recovered = None
                if exc.diagnostics and exc.diagnostics[0].invariant_id == "EXTRACTION_CONSTRAINT_UNIT_SOURCE":
                    recovered = _recover_parenthetical_reference_count_span(
                        constraint,
                        excerpt_map[constraint.source_excerpt_id].text,
                        field_path=constraint_path,
                        requirement_id=requirement_id,
                    )
                if recovered is not None:
                    accepted.append(recovered)
                    diagnostics.append(ExtractionDiagnostic(
                        invariant_id="EXTRACTION_CONSTRAINT_SOURCE_SPAN_RECOVERED",
                        cause_invariant_id="EXTRACTION_CONSTRAINT_UNIT_SOURCE",
                        field_path=f"{constraint_path}.source_quote",
                        detail=(
                            "The exact source span was extended to include the directly attached reference unit; "
                            "the original operator and value were independently validated."
                        ),
                        source_excerpt_id=safe_identifier(constraint.source_excerpt_id),
                        requirement_id=safe_identifier(requirement_id),
                        blocks_supported_conclusion=False,
                        candidate_operator=constraint.operator.value,
                        candidate_value_type=type(constraint.value).__name__,
                        candidate_unit_present=bool(constraint.unit),
                        candidate_value=str(constraint.value)[:40],
                    ))
                    continue
                descriptive = _descriptive_scope_quantity(item, constraint)
                diag = _candidate_diagnostic(exc, constraint, path=constraint_path, source_id=constraint.source_excerpt_id, requirement_id=requirement_id, blocks=not descriptive)
                if descriptive:
                    diag.invariant_id = "EXTRACTION_DESCRIPTIVE_SCOPE_QUANTITY"
                    diag.detail = "A quantity describing service scope was retained in the source statement, not accepted as a bidder threshold."
                diagnostics.append(diag)
                continue
            accepted.append(constraint)
        normalized.append(NormalizedExtractedRequirement(
            requirement_id=requirement_id,
            kind=item.kind,
            source_quotes=item.source_quotes,
            lot_status=status,
            lot_id=lot_id,
            mandatory=resolved_mandatory,
            constraints=accepted,
            statement=requirement_source_statements[index] or item.source_quotes[0].quote,
            lot_note=(
                source_lot_scope.note
                if source_lot_scope is not None and status == source_lot_scope.status.value
                else _neutral_lot_note(status, lot_id)
            ),
        ))
    normalized = _deduplicate_identical_normalized_requirements(normalized)
    return NormalizedRequirementExtractionOutput(requirements=normalized), diagnostics


def _materialize_normalized_extraction(
    workspace: MVPWorkspace,
    extraction: NormalizedRequirementExtractionOutput | dict[str, Any],
) -> MVPWorkspace:
    """Convert normalized extraction into typed records after relationship checks."""
    if workspace.sessions:
        raise EngineValidationError(
            "Existing assessment sessions are outside this engine stage.",
            invariant_id="EXTRACTION_SESSION_STATE_UNSUPPORTED",
            field_path="sessions",
        )
    try:
        parsed = NormalizedRequirementExtractionOutput.model_validate(extraction)
    except ValidationError as exc:
        raise EngineValidationError(
            "Structured extraction does not match the required response schema.",
            invariant_id="EXTRACTION_SCHEMA_VALIDATION",
            diagnostics=safe_validation_diagnostics(
                exc,
                invariant_id="EXTRACTION_SCHEMA_VALIDATION",
            ),
        ) from None
    excerpt_map = {item.excerpt_id: item for item in workspace.tender.source_excerpts}
    requirement_records: list[Requirement] = []
    constraint_records: list[ExplicitConstraint] = []
    for requirement_index, item in enumerate(parsed.requirements):
        requirement_path = f"requirements[{requirement_index}]"
        source_excerpt_ids = list(dict.fromkeys(quote.source_excerpt_id for quote in item.source_quotes))
        requirement_id = stable_id(
            "REQ",
            "|".join([item.kind.value, normalize_text(item.statement), *source_excerpt_ids]),
        )
        if not item.source_quotes:
            raise EngineValidationError(
                "An extracted requirement has no source quote.",
                invariant_id="EXTRACTION_SOURCE_QUOTES_PRESENT",
                field_path=f"{requirement_path}.source_quotes",
                requirement_id=requirement_id,
            )
        for quote_index, quote in enumerate(item.source_quotes):
            quote_path = f"{requirement_path}.source_quotes[{quote_index}]"
            if quote.source_excerpt_id not in excerpt_map:
                raise EngineValidationError(
                    "An extracted requirement references an unknown source excerpt.",
                    invariant_id="EXTRACTION_SOURCE_ID_EXISTS",
                    field_path=f"{quote_path}.source_excerpt_id",
                    source_excerpt_id=quote.source_excerpt_id,
                    requirement_id=requirement_id,
                )
            if normalize_text(quote.quote) not in normalize_text(excerpt_map[quote.source_excerpt_id].text):
                raise EngineValidationError(
                    "An extracted source quote is not verbatim in its excerpt.",
                    invariant_id="EXTRACTION_SOURCE_QUOTE_VERBATIM",
                    field_path=f"{quote_path}.quote",
                    source_excerpt_id=quote.source_excerpt_id,
                    requirement_id=requirement_id,
                )
        statement_is_source_backed = any(
            normalize_text(item.statement) == normalize_text(quote.quote)
            or normalize_text(item.statement) == normalize_text(excerpt_map[quote.source_excerpt_id].text)
            for quote in item.source_quotes
            if quote.source_excerpt_id in excerpt_map
        )
        if not statement_is_source_backed:
            raise EngineValidationError(
                "Requirement statement must equal a verbatim source quote or its complete linked source excerpt.",
                invariant_id="EXTRACTION_STATEMENT_VERBATIM",
                field_path=f"{requirement_path}.statement",
                source_excerpt_id=source_excerpt_ids[0] if source_excerpt_ids else None,
                requirement_id=requirement_id,
            )
        quoted_text = " ".join(quote.quote for quote in item.source_quotes)
        _validate_mandatory_source_label(
            item.mandatory,
            quoted_text,
            field_path=f"{requirement_path}.mandatory",
            source_excerpt_id=source_excerpt_ids[0] if source_excerpt_ids else None,
            requirement_id=requirement_id,
        )

        if item.lot_status == "notice_level":
            scope_is_explicit = any(
                re.search(r"\bnotice[- ]level\b|\ball lots\b|\bevery lot\b", quote.quote, re.IGNORECASE)
                for quote in item.source_quotes
            ) or any(
                excerpt_map[quote.source_excerpt_id].requirement_lot_applicability is not None
                and excerpt_map[quote.source_excerpt_id].requirement_lot_applicability.status == LotApplicabilityStatus.NOTICE_LEVEL
                for quote in item.source_quotes
            )
            coverage_omits_lot = any(
                "lot_applicability" in excerpt_map[quote.source_excerpt_id].coverage.missing_fields
                or "lot_applicability" in excerpt_map[quote.source_excerpt_id].coverage.not_reviewed_sections
                for quote in item.source_quotes
            )
            if coverage_omits_lot and not scope_is_explicit:
                raise EngineValidationError(
                    "Notice-level applicability conflicts with source coverage gaps.",
                    invariant_id="EXTRACTION_LOT_SCOPE_COVERAGE",
                    field_path=f"{requirement_path}.lot_status",
                    source_excerpt_id=source_excerpt_ids[0] if source_excerpt_ids else None,
                    requirement_id=requirement_id,
                )
        if item.lot_status == "not_applicable" and not any(
            excerpt_map[quote.source_excerpt_id].requirement_lot_applicability is not None
            and excerpt_map[quote.source_excerpt_id].requirement_lot_applicability.status == LotApplicabilityStatus.NOT_APPLICABLE
            for quote in item.source_quotes
        ) and re.search(
            r"\b(?:not applicable|no lot|does not apply to a lot)\b",
            " ".join(quote.quote for quote in item.source_quotes),
            re.IGNORECASE,
        ) is None:
            raise EngineValidationError(
                "Not-applicable lot status is not explicit in the source quote.",
                invariant_id="EXTRACTION_LOT_NOT_APPLICABLE_SOURCE_SUPPORT",
                field_path=f"{requirement_path}.lot_status",
                source_excerpt_id=source_excerpt_ids[0] if source_excerpt_ids else None,
                requirement_id=requirement_id,
            )

        canonical_lot_id = (
            _canonical_lot_id(
                item.lot_id,
                field_path=f"{requirement_path}.lot_id",
                source_excerpt_id=source_excerpt_ids[0] if source_excerpt_ids else None,
                requirement_id=requirement_id,
            )
            if item.lot_id is not None
            else None
        )
        if item.lot_status == "confirmed" and canonical_lot_id is None:
            raise EngineValidationError(
                "Confirmed lot applicability requires a lot ID.",
                invariant_id="EXTRACTION_CONFIRMED_LOT_ID_REQUIRED",
                field_path=f"{requirement_path}.lot_id",
                source_excerpt_id=source_excerpt_ids[0] if source_excerpt_ids else None,
                requirement_id=requirement_id,
            )
        if item.lot_status != "confirmed" and canonical_lot_id is not None:
            raise EngineValidationError(
                "A lot ID is only allowed when lot applicability is confirmed.",
                invariant_id="EXTRACTION_LOT_ID_REQUIRES_CONFIRMED_STATUS",
                field_path=f"{requirement_path}.lot_id",
                source_excerpt_id=source_excerpt_ids[0] if source_excerpt_ids else None,
                requirement_id=requirement_id,
            )
        try:
            lot = LotApplicability(
                status=LotApplicabilityStatus(item.lot_status),
                lot_id=canonical_lot_id,
                note=item.lot_note,
            )
        except ValidationError as exc:
            raise EngineValidationError(
                "Extracted lot applicability failed domain validation.",
                invariant_id="EXTRACTION_LOT_APPLICABILITY_VALIDATION",
                diagnostics=safe_validation_diagnostics(
                    exc,
                    invariant_id="EXTRACTION_LOT_APPLICABILITY_VALIDATION",
                    field_prefix=f"{requirement_path}.lot_applicability",
                    source_excerpt_id=source_excerpt_ids[0] if source_excerpt_ids else None,
                    requirement_id=requirement_id,
                ),
            ) from None
        if lot.status == LotApplicabilityStatus.CONFIRMED:
            quoted_text = " ".join(quote.quote for quote in item.source_quotes)
            structured_scope_support = any(
                excerpt_map[quote.source_excerpt_id].requirement_lot_applicability is not None
                and excerpt_map[quote.source_excerpt_id].requirement_lot_applicability.status == LotApplicabilityStatus.CONFIRMED
                and excerpt_map[quote.source_excerpt_id].requirement_lot_applicability.lot_id == lot.lot_id
                for quote in item.source_quotes
            )
            if lot.lot_id is None or (
                _normalize_lot_id(lot.lot_id) not in _normalize_lot_id(quoted_text)
                and not structured_scope_support
            ):
                raise EngineValidationError(
                    "Confirmed lot association is not present in its source quote.",
                    invariant_id="EXTRACTION_CONFIRMED_LOT_SOURCE_SUPPORT",
                    field_path=f"{requirement_path}.lot_id",
                    source_excerpt_id=source_excerpt_ids[0] if source_excerpt_ids else None,
                    requirement_id=requirement_id,
                )
        try:
            quotes = [
                RequirementSourceQuote(
                    source_excerpt_id=quote.source_excerpt_id,
                    quote=quote.quote,
                    source_unit_id=quote.source_unit_id,
                )
                for quote in item.source_quotes
            ]
            requirement = Requirement(
                requirement_id=requirement_id,
                statement=item.statement,
                kind=item.kind,
                source_excerpt_ids=source_excerpt_ids,
                source_quotes=quotes,
                lot_applicability=lot,
                mandatory=item.mandatory,
            )
        except ValidationError as exc:
            raise EngineValidationError(
                "Materialized requirement failed domain validation.",
                invariant_id="EXTRACTION_MATERIALIZED_REQUIREMENT_VALIDATION",
                diagnostics=safe_validation_diagnostics(
                    exc,
                    invariant_id="EXTRACTION_MATERIALIZED_REQUIREMENT_VALIDATION",
                    field_prefix=requirement_path,
                    source_excerpt_id=source_excerpt_ids[0] if source_excerpt_ids else None,
                    requirement_id=requirement_id,
                ),
            ) from None
        requirement_records.append(requirement)

        for constraint_index, constraint in enumerate(item.constraints):
            constraint_path = f"{requirement_path}.constraints[{constraint_index}]"
            if constraint.source_excerpt_id not in source_excerpt_ids:
                raise EngineValidationError(
                    "An explicit constraint is linked outside its requirement sources.",
                    invariant_id="EXTRACTION_CONSTRAINT_SOURCE_LINK",
                    field_path=f"{constraint_path}.source_excerpt_id",
                    source_excerpt_id=constraint.source_excerpt_id,
                    requirement_id=requirement_id,
                )
            if normalize_text(constraint.source_quote) not in normalize_text(
                excerpt_map[constraint.source_excerpt_id].text
            ):
                raise EngineValidationError(
                    "An explicit-constraint quote is not verbatim in its excerpt.",
                    invariant_id="EXTRACTION_CONSTRAINT_QUOTE_VERBATIM",
                    field_path=f"{constraint_path}.source_quote",
                    source_excerpt_id=constraint.source_excerpt_id,
                    requirement_id=requirement_id,
                )
            _validate_constraint_literal(
                constraint,
                field_path=constraint_path,
                requirement_id=requirement_id,
            )
            constraint_material = "|".join(
                [
                    requirement_id,
                    constraint.source_excerpt_id,
                    constraint.operator.value,
                    str(constraint.value),
                    constraint.unit or "",
                    normalize_text(constraint.source_quote),
                ]
            )
            try:
                constraint_records.append(
                    ExplicitConstraint(
                        constraint_id=stable_id("CON", constraint_material),
                        requirement_id=requirement_id,
                        source_excerpt_id=constraint.source_excerpt_id,
                        operator=constraint.operator,
                        value=constraint.value,
                        unit=constraint.unit,
                        source_quote=constraint.source_quote,
                    )
                )
            except ValidationError as exc:
                raise EngineValidationError(
                    "Materialized constraint failed domain validation.",
                    invariant_id="EXTRACTION_MATERIALIZED_CONSTRAINT_VALIDATION",
                    diagnostics=safe_validation_diagnostics(
                        exc,
                        invariant_id="EXTRACTION_MATERIALIZED_CONSTRAINT_VALIDATION",
                        field_prefix=constraint_path,
                        source_excerpt_id=constraint.source_excerpt_id,
                        requirement_id=requirement_id,
                    ),
                ) from None

    raw = workspace.model_dump(mode="json")
    raw["requirements"] = [record.model_dump(mode="json") for record in requirement_records]
    raw["constraints"] = [record.model_dump(mode="json") for record in constraint_records]
    try:
        return MVPWorkspace.model_validate(raw)
    except ValidationError as exc:
        raise EngineValidationError(
            "Materialized requirements failed relationship validation.",
            invariant_id="EXTRACTION_MATERIALIZED_RELATIONSHIPS",
            diagnostics=safe_validation_diagnostics(
                exc,
                invariant_id="EXTRACTION_MATERIALIZED_RELATIONSHIPS",
                source_excerpt_id=(requirement_records[-1].source_excerpt_ids[0] if requirement_records and requirement_records[-1].source_excerpt_ids else None),
                requirement_id=requirement_records[-1].requirement_id if requirement_records else None,
            ),
        ) from None


def normalize_and_materialize_extraction(
    workspace: MVPWorkspace,
    extraction: RequirementExtractionOutput | dict[str, Any],
) -> tuple[MVPWorkspace, NormalizedRequirementExtractionOutput, list[ExtractionDiagnostic]]:
    normalized, diagnostics = normalize_extraction(workspace, extraction)
    normalized = _append_source_service_scope_cases(workspace, normalized, diagnostics)
    normalized = _deduplicate_related_service_scopes(normalized, diagnostics, workspace)
    return _materialize_normalized_extraction(workspace, normalized), normalized, diagnostics


_SERVICE_DESCRIPTION_FIELDS = {
    "service_scope", "description-proc", "description-lot", "lot_service_description",
}
_SERVICE_ACTIVITY_TERMS = re.compile(
    r"\b(?:software|application|applications|web|mobile|app|development|develop|maintenance|maintain|"
    r"support|integration|integrate|migration|migrate|implementation|implement|service|services|"
    r"platform|system|systems|portal|database|wartung|betreuung|unterstuetzung|entwicklung|"
    r"anwendung|anwendungen|schnittstelle|integration|migration|implementierung|dienstleistung|"
    r"leistungen|betrieb|pflege)\w*\b",
    re.IGNORECASE,
)


def _bounded_scope_quotes(text: str, *, maximum: int = 900) -> list[str]:
    """Split long service descriptions into exact, bounded quote spans."""
    units = split_source_units(text)
    quotes: list[str] = []
    for unit in units:
        value = unit.text
        start = 0
        while start < len(value):
            end = min(start + maximum, len(value))
            if end < len(value):
                boundary = value.rfind(" ", start, end)
                if boundary > start:
                    end = boundary
            excerpt = value[start:end].strip()
            if excerpt:
                quotes.append(excerpt)
            start = end
            while start < len(value) and value[start].isspace():
                start += 1
    return quotes


def _append_source_service_scope_cases(
    workspace: MVPWorkspace,
    extraction: NormalizedRequirementExtractionOutput,
    diagnostics: list[ExtractionDiagnostic],
) -> NormalizedRequirementExtractionOutput:
    """Add deterministic service-scope cases for unrepresented source descriptions.

    These cases preserve exact procurement prose and provenance, while keeping
    service relevance separate from formal selection criteria and eligibility.
    """
    # With no assessable obligations there is no qualification case to enrich.
    # Preserve the legitimate zero-requirement path instead of turning
    # background context alone into a standalone qualification finding.
    if not extraction.requirements:
        return extraction
    excerpts = {item.excerpt_id: item for item in workspace.tender.source_excerpts}
    represented: dict[str, list[str]] = {}
    for requirement in extraction.requirements:
        if requirement.kind != RequirementKind.SERVICE_SCOPE:
            continue
        for quote in requirement.source_quotes:
            represented.setdefault(quote.source_excerpt_id, []).append(normalize_text(quote.quote))

    additions: list[NormalizedExtractedRequirement] = []
    selected = workspace.tender.lot_applicability
    for excerpt in workspace.tender.source_excerpts:
        fields = set(excerpt.coverage.available_fields)
        if not fields.intersection(_SERVICE_DESCRIPTION_FIELDS):
            continue
        # Some source extract fields or synthetic test fixtures carry a broad
        # role label around a formal declaration. Do not turn a certificate,
        # insurance, or other non-service clause into a service-scope finding.
        if not _SERVICE_ACTIVITY_TERMS.search(excerpt.text):
            continue
        source_lot = excerpt.requirement_lot_applicability
        if selected.status == LotApplicabilityStatus.CONFIRMED:
            if source_lot is not None and source_lot.status == LotApplicabilityStatus.CONFIRMED and source_lot.lot_id != selected.lot_id:
                continue
            if fields.intersection({"description-lot", "lot_service_description"}) and not (
                source_lot is not None
                and source_lot.status == LotApplicabilityStatus.CONFIRMED
                and source_lot.lot_id == selected.lot_id
            ):
                continue
        if source_lot is not None:
            lot_status, lot_id = source_lot.status.value, source_lot.lot_id
        elif "description-proc" in fields:
            lot_status, lot_id = "notice_level", None
        elif "service_scope" in fields and selected.status == LotApplicabilityStatus.NOTICE_LEVEL:
            lot_status, lot_id = "notice_level", None
        elif selected.status == LotApplicabilityStatus.CONFIRMED:
            lot_status, lot_id = "unmapped", None
        else:
            lot_status, lot_id = workspace.tender.lot_applicability.status.value, None

        existing_quotes = represented.get(excerpt.excerpt_id, [])
        for quote_text in _bounded_scope_quotes(excerpt.text):
            normalized_quote = normalize_text(quote_text)
            if any(
                normalized_quote == existing
                or (len(normalized_quote) >= 24 and normalized_quote in existing)
                for existing in existing_quotes
            ):
                continue
            matching_units = [
                (index, unit) for index, unit in enumerate(split_source_units(excerpt.text))
                if normalize_text(unit.text) == normalized_quote
            ]
            unit_id = (
                source_unit_identifier(excerpt.excerpt_id, matching_units[0][0], matching_units[0][1])
                if len(matching_units) == 1 else None
            )
            quote = ExtractedSourceQuote(
                source_excerpt_id=excerpt.excerpt_id,
                quote=quote_text,
                source_unit_id=unit_id,
            )
            identifier_material = "|".join([
                "service_scope", normalized_quote, lot_status, lot_id or "", excerpt.excerpt_id,
            ])
            requirement_id = "REQ-SCOPE-" + hashlib.sha256(identifier_material.encode("utf-8")).hexdigest()[:24]
            additions.append(NormalizedExtractedRequirement(
                requirement_id=requirement_id,
                kind=RequirementKind.SERVICE_SCOPE,
                source_quotes=[quote],
                lot_status=lot_status,
                lot_id=lot_id,
                mandatory=None,
                constraints=[],
                statement=quote_text,
                lot_note=(
                    "Service description retained for separate relevance and delivery-capability review; this does not create a formal qualification criterion."
                ),
            ))
            diagnostics.append(ExtractionDiagnostic(
                invariant_id="SOURCE_SERVICE_SCOPE_CASE_ADDED",
                field_path="service_scope_context",
                detail="A source-backed procedure or lot description was added as a separate service-scope assessment case; no formal threshold or eligibility requirement was inferred.",
                source_excerpt_id=excerpt.excerpt_id,
                source_unit_id=unit_id,
                requirement_id=requirement_id,
                blocks_supported_conclusion=False,
                candidate_value_type="service_scope",
            ))
            existing_quotes.append(normalized_quote)
            represented[excerpt.excerpt_id] = existing_quotes

    if not additions:
        return extraction
    merged = _deduplicate_identical_normalized_requirements([*extraction.requirements, *additions])
    return NormalizedRequirementExtractionOutput(requirements=merged)


_SERVICE_SCOPE_STOP_WORDS = {
    "a", "an", "and", "as", "at", "auf", "aus", "der", "die", "das", "dem", "den",
    "des", "ein", "eine", "einer", "eines", "for", "from", "im", "in", "into", "mit",
    "of", "on", "or", "the", "to", "und", "von", "with", "zu", "zur", "zum", "provide",
    "provided", "providing", "service", "services", "leistungen", "leistung", "supplier",
    "anbieter", "auftragnehmer", "shall", "must", "will", "soll", "muss", "werden",
    "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "eins", "zwei", "drei", "vier", "fuenf", "funf", "sechs", "sieben", "acht", "neun", "zehn",
}
_SERVICE_SCOPE_ACTIONS = {
    "develop", "development", "entwickl", "entwickeln", "build", "building", "maintain",
    "maintenance", "wartung", "support", "unterstutz", "operate", "operation", "betrieb",
    "integrate", "integration", "migration", "migrate", "host", "hosting", "test", "testing",
}


def _service_scope_tokens(value: str) -> tuple[set[str], set[str]]:
    folded = normalize_text(value)
    aliases = {
        "applications": "app", "application": "app", "apps": "app", "anwendung": "app",
        "anwendungen": "app", "entwickelt": "entwickl", "entwicklung": "entwickl",
        "entwicklungsleistungen": "entwickl", "entwicklungsleistung": "entwickl",
        "maintaining": "maintenance", "maintained": "maintenance", "wartungsleistungen": "wartung",
    }
    tokens = {aliases.get(token, token) for token in re.findall(r"[\w]+", folded, flags=re.UNICODE)}
    actions = tokens & _SERVICE_SCOPE_ACTIONS
    return tokens - _SERVICE_SCOPE_STOP_WORDS - _SERVICE_SCOPE_ACTIONS, actions


def _related_service_scope_quotes(left: str, right: str) -> bool:
    if normalize_text(left) == normalize_text(right):
        return True
    left_tokens, left_actions = _service_scope_tokens(left)
    right_tokens, right_actions = _service_scope_tokens(right)
    if left_actions and right_actions and left_actions != right_actions:
        return False
    smaller, larger = sorted((left_tokens, right_tokens), key=len)
    # Merge only a clear title/detail elaboration; similar but distinct services
    # (development vs maintenance, web vs mobile) remain separate.
    return len(smaller) >= 2 and smaller.issubset(larger)


def _procedure_scope_summary_quote_keys(
    extraction: NormalizedRequirementExtractionOutput,
    workspace: MVPWorkspace,
) -> set[tuple[str, str]]:
    """Find source-identified procedure summaries elaborated by 2+ scopes."""
    excerpts = {item.excerpt_id: item for item in workspace.tender.source_excerpts}
    scope_quotes = [
        (requirement, quote)
        for requirement in extraction.requirements
        if requirement.kind == RequirementKind.SERVICE_SCOPE
        for quote in requirement.source_quotes
    ]
    summaries: set[tuple[str, str]] = set()
    for requirement, quote in scope_quotes:
        excerpt = excerpts.get(quote.source_excerpt_id)
        if excerpt is None or "description-proc" not in excerpt.coverage.available_fields:
            continue
        if requirement.constraints:
            continue
        if not _service_scope_tokens(quote.quote)[1]:
            # A short procedure title (for example, "Mobile application") can
            # be related to several scopes without summarizing their obligations.
            continue
        related_details = {
            normalize_text(other_quote.quote)
            for other_requirement, other_quote in scope_quotes
            if other_requirement.requirement_id != requirement.requirement_id
            and normalize_text(other_quote.quote) != normalize_text(quote.quote)
            and _related_service_scope_quotes(quote.quote, other_quote.quote)
        }
        if len(related_details) >= 2:
            summaries.add((quote.source_excerpt_id, normalize_text(quote.quote)))
    return summaries


def _deduplicate_related_service_scopes(
    extraction: NormalizedRequirementExtractionOutput,
    diagnostics: list[ExtractionDiagnostic],
    workspace: MVPWorkspace | None = None,
) -> NormalizedRequirementExtractionOutput:
    """Merge same-scope title/detail duplicates without losing source provenance."""
    if workspace is not None:
        summary_keys = _procedure_scope_summary_quote_keys(extraction, workspace)
        if summary_keys:
            retained: list[NormalizedExtractedRequirement] = []
            for requirement in extraction.requirements:
                if requirement.kind != RequirementKind.SERVICE_SCOPE:
                    retained.append(requirement)
                    continue
                remaining_quotes = [
                    quote for quote in requirement.source_quotes
                    if (quote.source_excerpt_id, normalize_text(quote.quote)) not in summary_keys
                ]
                removed_quotes = [
                    quote for quote in requirement.source_quotes
                    if (quote.source_excerpt_id, normalize_text(quote.quote)) in summary_keys
                ]
                if not removed_quotes:
                    retained.append(requirement)
                    continue
                for quote in removed_quotes:
                    diagnostics.append(ExtractionDiagnostic(
                        invariant_id="PROCEDURE_SCOPE_SUMMARY_CONTEXT_ONLY",
                        field_path="requirements.service_scope",
                        detail=(
                            "A broad procedure description elaborated by multiple distinct service scopes remains in the source record as context; it is not counted as another independent service obligation."
                        ),
                        source_excerpt_id=quote.source_excerpt_id,
                        source_unit_id=quote.source_unit_id,
                        requirement_id=requirement.requirement_id,
                        blocks_supported_conclusion=False,
                        candidate_value_type="procedure_scope_summary",
                    ))
                if remaining_quotes:
                    statement_quote = max(remaining_quotes, key=lambda item: len(normalize_text(item.quote)))
                    retained.append(requirement.model_copy(update={
                        "source_quotes": remaining_quotes,
                        "statement": statement_quote.quote,
                    }))
            extraction = NormalizedRequirementExtractionOutput(requirements=retained)

    groups: list[NormalizedExtractedRequirement] = []
    for requirement in extraction.requirements:
        if requirement.kind != RequirementKind.SERVICE_SCOPE:
            groups.append(requirement)
            continue
        match_index = None
        for index, prior in enumerate(groups):
            if prior.kind != RequirementKind.SERVICE_SCOPE:
                continue
            if (
                prior.mandatory != requirement.mandatory
                or prior.lot_status != requirement.lot_status
                or prior.lot_id != requirement.lot_id
            ):
                continue
            prior_actions = set().union(*(
                _service_scope_tokens(item.quote)[1] for item in prior.source_quotes
            ))
            incoming_actions = set().union(*(
                _service_scope_tokens(item.quote)[1] for item in requirement.source_quotes
            ))
            if prior_actions and incoming_actions and prior_actions != incoming_actions:
                continue
            if any(
                _related_service_scope_quotes(left.quote, right.quote)
                for left in prior.source_quotes for right in requirement.source_quotes
            ):
                match_index = index
                break
        if match_index is None:
            groups.append(requirement)
            continue

        prior = groups[match_index]
        quote_keys = {
            (item.source_excerpt_id, item.source_unit_id, normalize_text(item.quote))
            for item in prior.source_quotes
        }
        quotes = list(prior.source_quotes)
        for item in requirement.source_quotes:
            key = (item.source_excerpt_id, item.source_unit_id, normalize_text(item.quote))
            if key not in quote_keys:
                quotes.append(item)
                quote_keys.add(key)
        best_quote = max(quotes, key=lambda item: (len(normalize_text(item.quote)), item.quote))
        constraint_keys = {
            (item.source_excerpt_id, item.source_quote, item.operator, str(item.value), item.unit)
            for item in prior.constraints
        }
        constraints = list(prior.constraints)
        for item in requirement.constraints:
            key = (item.source_excerpt_id, item.source_quote, item.operator, str(item.value), item.unit)
            if key not in constraint_keys:
                constraints.append(item)
                constraint_keys.add(key)
        groups[match_index] = prior.model_copy(update={
            "source_quotes": quotes,
            "statement": best_quote.quote,
            "constraints": constraints,
            "requirement_id": stable_id(
                "REQ-SCOPE",
                "|".join(sorted({
                    *(item.source_excerpt_id for item in quotes),
                    normalize_text(best_quote.quote),
                    prior.lot_status,
                    prior.lot_id or "",
                })),
            ),
        })
        diagnostics.append(ExtractionDiagnostic(
            invariant_id="DUPLICATE_SERVICE_SCOPE_MERGED",
            field_path="requirements.service_scope",
            detail="Equivalent service title and detail descriptions were merged into one assessment; all distinct source excerpts, original quotes, and explicit constraints were retained.",
            source_excerpt_id=requirement.source_quotes[0].source_excerpt_id if requirement.source_quotes else None,
            requirement_id=groups[match_index].requirement_id,
            blocks_supported_conclusion=False,
        ))
    return NormalizedRequirementExtractionOutput(requirements=groups)


def materialize_normalized_requirements(
    workspace: MVPWorkspace,
    requirements: list[NormalizedExtractedRequirement],
) -> MVPWorkspace:
    """Attach an already-validated normalized result without calling extraction again."""
    excerpts = {item.excerpt_id: item for item in workspace.tender.source_excerpts}
    normalized = NormalizedRequirementExtractionOutput(
        requirements=_bind_exact_source_units(requirements, excerpts)
    )
    return _materialize_normalized_extraction(workspace, normalized)


def normalized_extraction_from_workspace(
    workspace: MVPWorkspace,
) -> NormalizedRequirementExtractionOutput:
    """Build the result envelope from already-normalized requirements without extraction."""
    constraints_by_requirement: dict[str, list[ExplicitConstraint]] = {}
    for item in workspace.constraints:
        constraints_by_requirement.setdefault(item.requirement_id, []).append(item)
    excerpts = {item.excerpt_id: item for item in workspace.tender.source_excerpts}
    normalized: list[NormalizedExtractedRequirement] = []
    for requirement in workspace.requirements:
        quotes = [
            ExtractedSourceQuote(
                source_excerpt_id=item.source_excerpt_id,
                quote=item.quote,
                source_unit_id=item.source_unit_id,
            )
            for item in requirement.source_quotes
        ]
        constraint_records: list[ExtractedConstraint] = []
        for item in constraints_by_requirement.get(requirement.requirement_id, []):
            source_quote = item.source_quote
            if source_quote is None:
                source_quote = next(
                    (quote.quote for quote in requirement.source_quotes if quote.source_excerpt_id == item.source_excerpt_id),
                    None,
                )
            if source_quote is not None:
                constraint_records.append(ExtractedConstraint(
                    source_excerpt_id=item.source_excerpt_id,
                    source_quote=source_quote,
                    operator=item.operator,
                    value=item.value,
                    unit=item.unit,
                ))
        normalized.append(NormalizedExtractedRequirement(
            requirement_id=requirement.requirement_id,
            kind=requirement.kind,
            source_quotes=quotes,
            lot_status=requirement.lot_applicability.status.value,
            lot_id=requirement.lot_applicability.lot_id,
            mandatory=requirement.mandatory,
            constraints=constraint_records,
            statement=requirement.statement,
            lot_note=requirement.lot_applicability.note,
        ))
    normalized = _bind_exact_source_units(normalized, excerpts)
    return NormalizedRequirementExtractionOutput(requirements=normalized)


def materialize_extraction(
    workspace: MVPWorkspace,
    extraction: RequirementExtractionOutput | dict[str, Any],
) -> MVPWorkspace:
    """Compatibility helper returning the materialized workspace only."""
    materialized, _, _ = normalize_and_materialize_extraction(workspace, extraction)
    return materialized


def validate_semantic_output(
    workspace: MVPWorkspace,
    output: SemanticAssessmentOutput | dict[str, Any],
    *,
    expected_requirement_ids: tuple[str, ...] | list[str] | None = None,
) -> dict[str, SemanticRequirementAssessment]:
    parsed, _ = normalize_semantic_relationships(
        workspace, output, expected_requirement_ids=expected_requirement_ids
    )
    return {item.requirement_id: item for item in parsed.assessments}


def normalize_semantic_relationships(
    workspace: MVPWorkspace,
    output: SemanticAssessmentOutput | dict[str, Any],
    *,
    enforce_candidate_policy: bool = False,
    expected_requirement_ids: tuple[str, ...] | list[str] | None = None,
) -> tuple[SemanticAssessmentOutput, list[SemanticNormalization]]:
    """Validate IDs and unresolved states, then deterministically link valid unresolved assertions."""
    parsed = SemanticAssessmentOutput.model_validate(output)
    expected_ids = tuple(
        expected_requirement_ids
        if expected_requirement_ids is not None
        else canonical_semantic_requirement_ids(workspace)
    )
    expected = set(expected_ids)
    actual_ids = [item.requirement_id for item in parsed.assessments]
    actual_counts = Counter(actual_ids)
    missing_ids = sorted(expected - set(actual_ids))
    duplicate_ids = sorted(item_id for item_id, count in actual_counts.items() if count > 1)
    unexpected_ids = sorted(set(actual_ids) - expected)
    if missing_ids or duplicate_ids or unexpected_ids:
        raise EngineValidationError(
            "semantic response must assess each extracted requirement exactly once",
            invariant_id="SEMANTIC_REQUIREMENTS_EXACTLY_ONCE",
            field_path="assessments",
            diagnostics=[ValidationDiagnostic(
                invariant_id="SEMANTIC_REQUIREMENTS_EXACTLY_ONCE",
                field_path="assessments",
                error_type="EngineValidationError",
                detail="Semantic response IDs do not exactly match the canonical requirement set supplied for assessment.",
                expected_requirement_ids=[
                    item for item in expected_ids[:100] if safe_identifier(item)
                ],
                returned_requirement_ids=[
                    item for item in actual_ids[:100] if safe_identifier(item)
                ],
                missing_requirement_ids=[
                    item for item in missing_ids[:100] if safe_identifier(item)
                ],
                duplicate_requirement_ids=[
                    item for item in duplicate_ids[:100] if safe_identifier(item)
                ],
                unexpected_requirement_ids=[
                    item for item in unexpected_ids[:100] if safe_identifier(item)
                ],
            )],
        )

    assertions = {item.assertion_id: item for item in workspace.assertions}
    references = {item.project_id: item for item in workspace.reference_inventory.projects}
    evidence_ids = {item.evidence_id for item in workspace.evidence_records}
    reference_ids = {item.project_id for item in workspace.reference_inventory.projects}
    normalized_assessments: list[SemanticRequirementAssessment] = []
    normalizations: list[SemanticNormalization] = []
    for index, item in enumerate(parsed.assessments):
        field_prefix = f"assessments[{index}]"
        for field, values, allowed, invariant in (
            ("relevant_assertion_ids", item.relevant_assertion_ids, set(assertions), "SEMANTIC_RELEVANT_ASSERTIONS_EXIST"),
            ("unresolved_company_assertion_ids", item.unresolved_company_assertion_ids, set(assertions), "SEMANTIC_UNRESOLVED_ASSERTIONS_EXIST"),
            ("comparable_reference_project_ids", item.comparable_reference_project_ids, reference_ids, "SEMANTIC_REFERENCE_IDS_EXIST"),
            ("service_reference_candidate_ids", item.service_reference_candidate_ids, reference_ids, "SEMANTIC_SERVICE_REFERENCE_CANDIDATES_EXIST"),
            ("supporting_assertion_ids", item.supporting_assertion_ids, set(assertions), "SEMANTIC_SUPPORTING_ASSERTIONS_EXIST"),
            ("supporting_reference_project_ids", item.supporting_reference_project_ids, reference_ids, "SEMANTIC_SUPPORTING_REFERENCES_EXIST"),
            ("supporting_evidence_ids", item.supporting_evidence_ids, evidence_ids, "SEMANTIC_EVIDENCE_IDS_EXIST"),
        ):
            if set(values) - allowed:
                raise EngineValidationError(
                    "semantic response references an unknown record ID",
                    invariant_id=invariant,
                    field_path=f"{field_prefix}.{field}",
                    requirement_id=item.requirement_id,
                )

        requirement = next(
            requirement for requirement in workspace.requirements
            if requirement.requirement_id == item.requirement_id
        )
        service_scope = requirement.kind == RequirementKind.SERVICE_SCOPE
        allowed_assertions, allowed_references = semantic_candidate_ids(workspace, requirement)
        requested_assertions = set(item.relevant_assertion_ids) | set(item.supporting_assertion_ids) | set(item.unresolved_company_assertion_ids)
        out_of_scope_assertions = requested_assertions - allowed_assertions
        if out_of_scope_assertions and enforce_candidate_policy:
            raise EngineValidationError(
                "semantic response used company assertions outside this requirement's scoped context",
                invariant_id="SEMANTIC_ASSERTION_OUTSIDE_REQUIREMENT_CONTEXT",
                field_path=f"{field_prefix}.supporting_assertion_ids",
                requirement_id=item.requirement_id,
            )
        legacy_reference_ids = set(item.comparable_reference_project_ids) | set(item.supporting_reference_project_ids)
        if service_scope:
            if enforce_candidate_policy and legacy_reference_ids:
                raise EngineValidationError(
                    "service-scope project examples must use the informational candidate field",
                    invariant_id="SEMANTIC_SERVICE_REFERENCE_CHANNEL",
                    field_path=f"{field_prefix}.comparable_reference_project_ids",
                    requirement_id=item.requirement_id,
                )
            service_candidate_ids = set(item.service_reference_candidate_ids)
            if not enforce_candidate_policy:
                service_candidate_ids.update(legacy_reference_ids)
            requested_references = service_candidate_ids
            if legacy_reference_ids:
                normalizations.append(SemanticNormalization(
                    invariant_id="SEMANTIC_SERVICE_REFERENCES_SEPARATED",
                    requirement_id=item.requirement_id,
                    field_path=f"{field_prefix}.service_reference_candidate_ids",
                    added_service_reference_candidate_ids=sorted(legacy_reference_ids),
                    detail="Compatibility reference selections for a service-scope case were retained as informational candidates only; they are not supporting evidence or submitted references.",
                ))
                item = item.model_copy(update={
                    "service_reference_candidate_ids": sorted(service_candidate_ids),
                    "comparable_reference_project_ids": [],
                    "supporting_reference_project_ids": [],
                })
        else:
            requested_references = legacy_reference_ids
        out_of_scope_references = requested_references - allowed_references
        if out_of_scope_references and enforce_candidate_policy:
            raise EngineValidationError(
                "semantic response used reference records outside this requirement's scoped context",
                invariant_id="SEMANTIC_REFERENCE_OUTSIDE_REQUIREMENT_CONTEXT",
                field_path=f"{field_prefix}.comparable_reference_project_ids",
                requirement_id=item.requirement_id,
            )

        if out_of_scope_assertions or out_of_scope_references:
            # Older retained replay payloads predate requirement-scoped model
            # context. Strip only known but out-of-scope IDs, record every
            # removal, and keep the stricter reject policy for the live contract.
            if out_of_scope_assertions:
                normalizations.append(SemanticNormalization(
                    invariant_id="SEMANTIC_OUT_OF_SCOPE_ASSERTIONS_REMOVED",
                    requirement_id=item.requirement_id,
                    field_path=f"{field_prefix}.supporting_assertion_ids",
                    removed_company_assertion_ids=sorted(out_of_scope_assertions),
                    detail="Known company assertion IDs outside the requirement-scoped context were excluded from a compatibility replay and recorded.",
                ))
            if out_of_scope_references:
                normalizations.append(SemanticNormalization(
                    invariant_id="SEMANTIC_OUT_OF_SCOPE_REFERENCES_REMOVED",
                    requirement_id=item.requirement_id,
                    field_path=f"{field_prefix}.comparable_reference_project_ids",
                    removed_reference_project_ids=sorted(out_of_scope_references),
                    detail="Known reference IDs outside the requirement-scoped context were excluded from a compatibility replay and recorded.",
                ))
            kept_assertions = set(item.relevant_assertion_ids) | set(item.supporting_assertion_ids) | set(item.unresolved_company_assertion_ids)
            kept_assertions &= allowed_assertions
            kept_references = requested_references & allowed_references
            available_evidence = {
                evidence_id
                for assertion_id in kept_assertions
                for evidence_id in assertions[assertion_id].evidence_ids
            } | {
                evidence_id
                for reference_id in kept_references
                for evidence_id in references[reference_id].evidence_ids
            }
            removed_evidence = set(item.supporting_evidence_ids) - available_evidence
            if removed_evidence:
                normalizations.append(SemanticNormalization(
                    invariant_id="SEMANTIC_OUT_OF_SCOPE_EVIDENCE_REMOVED",
                    requirement_id=item.requirement_id,
                    field_path=f"{field_prefix}.supporting_evidence_ids",
                    removed_evidence_ids=sorted(removed_evidence),
                    detail="Known evidence linked only to excluded records was removed from a compatibility replay and recorded.",
                ))
            item = item.model_copy(update={
                "relevant_assertion_ids": [
                    value for value in item.relevant_assertion_ids if value in allowed_assertions
                ],
                "supporting_assertion_ids": [
                    value for value in item.supporting_assertion_ids if value in allowed_assertions
                ],
                "unresolved_company_assertion_ids": [
                    value for value in item.unresolved_company_assertion_ids if value in allowed_assertions
                ],
                "comparable_reference_project_ids": [
                    value for value in item.comparable_reference_project_ids if value in allowed_references
                ],
                "service_reference_candidate_ids": [
                    value for value in item.service_reference_candidate_ids if value in allowed_references
                ],
                "supporting_reference_project_ids": [
                    value for value in item.supporting_reference_project_ids if value in allowed_references
                ],
                "supporting_evidence_ids": [
                    value for value in item.supporting_evidence_ids if value in available_evidence
                ],
            })

        added_support_assertions = [
            item_id for item_id in item.supporting_assertion_ids
            if item_id not in item.relevant_assertion_ids
        ]
        added_unresolved_assertions = [
            item_id for item_id in item.unresolved_company_assertion_ids
            if item_id not in item.relevant_assertion_ids
            and item_id not in added_support_assertions
        ]
        derived_assertions = list(dict.fromkeys([
            *item.relevant_assertion_ids,
            *added_support_assertions,
            *added_unresolved_assertions,
        ]))
        if added_support_assertions:
            normalizations.append(SemanticNormalization(
                invariant_id="SEMANTIC_RELEVANT_ASSERTIONS_DERIVED",
                requirement_id=item.requirement_id,
                field_path=f"{field_prefix}.relevant_assertion_ids",
                added_relevant_assertion_ids=added_support_assertions,
                detail="Relevant assertion IDs were derived from the model's validated supporting assertion selections.",
            ))
        if added_unresolved_assertions:
            normalizations.append(SemanticNormalization(
                invariant_id="SEMANTIC_UNRESOLVED_ASSERTIONS_INCLUDED",
                requirement_id=item.requirement_id,
                field_path=f"{field_prefix}.relevant_assertion_ids",
                added_relevant_assertion_ids=added_unresolved_assertions,
                detail="Validated unresolved assertion IDs were included in the relevant set; their unresolved state was preserved.",
            ))
        if added_support_assertions or added_unresolved_assertions:
            item = item.model_copy(update={"relevant_assertion_ids": derived_assertions})

        # Source-grounded, explicitly missing company records are deterministic
        # information gaps even when the model omitted them from its labels.
        service_readiness_gaps = unresolved_service_readiness_assertion_ids(
            workspace, requirement
        )
        declaration_gaps = declaration_gap_assertion_ids(workspace, requirement)
        for invariant_id, gap_ids, detail in (
            (
                "SEMANTIC_SERVICE_READINESS_GAP_INCLUDED",
                service_readiness_gaps,
                "Tender-specific service readiness remains unresolved because no documented company record establishes it; this is an internal readiness gap, not an inferred tender criterion.",
            ),
            (
                "SEMANTIC_TENDER_DECLARATION_GAP_INCLUDED",
                declaration_gaps,
                "The source explicitly requires a tender-specific declaration and the linked company record is missing, unknown, contradictory, or self-reported only.",
            ),
        ):
            if set(gap_ids) - allowed_assertions:
                raise EngineValidationError(
                    "deterministic gap assertion is outside the requirement-scoped context",
                    invariant_id="SEMANTIC_DERIVED_GAP_OUTSIDE_REQUIREMENT_CONTEXT",
                    field_path=f"{field_prefix}.unresolved_company_assertion_ids",
                    requirement_id=item.requirement_id,
                )
            added_gaps = [
                assertion_id for assertion_id in gap_ids
                if assertion_id not in item.unresolved_company_assertion_ids
            ]
            if not added_gaps:
                continue
            item = item.model_copy(update={
                "relevant_assertion_ids": list(dict.fromkeys([
                    *item.relevant_assertion_ids, *added_gaps,
                ])),
                "unresolved_company_assertion_ids": list(dict.fromkeys([
                    *item.unresolved_company_assertion_ids, *added_gaps,
                ])),
            })
            normalizations.append(SemanticNormalization(
                invariant_id=invariant_id,
                requirement_id=item.requirement_id,
                field_path=f"{field_prefix}.unresolved_company_assertion_ids",
                added_relevant_assertion_ids=added_gaps,
                added_unresolved_company_assertion_ids=added_gaps,
                detail=detail,
            ))

        relevant_or_unresolved = set(item.relevant_assertion_ids) | set(item.unresolved_company_assertion_ids)
        if set(item.supporting_assertion_ids) - relevant_or_unresolved:
            raise EngineValidationError(
                "supporting assertions must be included in the relevant assertion set",
                invariant_id="SEMANTIC_SUPPORTING_ASSERTIONS_RELEVANT",
                field_path=f"{field_prefix}.supporting_assertion_ids",
                requirement_id=item.requirement_id,
            )
        added_support_references = [] if service_scope else [
            value for value in item.supporting_reference_project_ids
            if value not in item.comparable_reference_project_ids
        ]
        if added_support_references:
            normalizations.append(SemanticNormalization(
                invariant_id="SEMANTIC_SUPPORTING_REFERENCES_INCLUDED",
                requirement_id=item.requirement_id,
                field_path=f"{field_prefix}.comparable_reference_project_ids",
                added_comparable_reference_project_ids=added_support_references,
                detail="Known model-selected supporting references were added to the comparable reference set; their evidence links are derived from those records.",
            ))
        if added_support_references:
            item = item.model_copy(update={
                "comparable_reference_project_ids": list(dict.fromkeys([
                    *item.comparable_reference_project_ids, *added_support_references
                ])),
            })

        if enforce_candidate_policy and not service_scope:
            # The current model contract has one reference-selection field.
            # Its selected, scoped reference records are used to derive evidence
            # links; a second model-generated support list is redundant.
            added_supporting_references = [
                value for value in item.comparable_reference_project_ids
                if value not in item.supporting_reference_project_ids
            ]
            if added_supporting_references:
                normalizations.append(SemanticNormalization(
                    invariant_id="SEMANTIC_REFERENCE_SUPPORT_DERIVED",
                    requirement_id=item.requirement_id,
                    field_path=f"{field_prefix}.supporting_reference_project_ids",
                    added_supporting_reference_project_ids=added_supporting_references,
                    detail="Evidence links were derived from the semantically selected reference records after scoped ID validation.",
                ))
                item = item.model_copy(update={
                    "supporting_reference_project_ids": list(dict.fromkeys([
                        *item.supporting_reference_project_ids,
                        *added_supporting_references,
                    ])),
                })

        # Older retained captures named evidence IDs directly. Validate every ID
        # and its relationship, then normalize it into record-level support links.
        if item.supporting_evidence_ids:
            available_by_record: dict[str, set[str]] = {
                assertion_id: set(assertions[assertion_id].evidence_ids)
                for assertion_id in relevant_or_unresolved
            }
            available_by_record.update({
                project_id: set(references[project_id].evidence_ids)
                for project_id in item.comparable_reference_project_ids
            })
            allowed_evidence = set().union(*available_by_record.values()) if available_by_record else set()
            if set(item.supporting_evidence_ids) - allowed_evidence:
                raise EngineValidationError(
                    "semantic evidence must be linked to a cited assertion or reference",
                    invariant_id="SEMANTIC_LEGACY_EVIDENCE_RELATIONSHIP",
                    field_path=f"{field_prefix}.supporting_evidence_ids",
                    requirement_id=item.requirement_id,
                )
            legacy_assertions = [
                record_id for record_id in item.relevant_assertion_ids
                if set(assertions[record_id].evidence_ids) & set(item.supporting_evidence_ids)
            ]
            legacy_references = [
                record_id for record_id in item.comparable_reference_project_ids
                if set(references[record_id].evidence_ids) & set(item.supporting_evidence_ids)
            ]
            item = item.model_copy(update={
                "supporting_assertion_ids": list(dict.fromkeys([
                    *item.supporting_assertion_ids, *legacy_assertions
                ])),
                "supporting_reference_project_ids": list(dict.fromkeys([
                    *item.supporting_reference_project_ids, *legacy_references
                ])),
                "supporting_evidence_ids": [],
            })
        for assertion_id in item.unresolved_company_assertion_ids:
            assertion = assertions[assertion_id]
            unresolved_information_state = assertion.fact.state in {
                InformationState.MISSING,
                InformationState.UNKNOWN,
                InformationState.CONTRADICTORY,
            }
            unresolved_evidence_adequacy = (
                assertion.fact.state == InformationState.PRESENT
                and assertion.evidence_level == EvidenceLevel.SELF_REPORTED
            )
            if not (unresolved_information_state or unresolved_evidence_adequacy):
                raise EngineValidationError(
                    "unresolved assertions must be missing, unknown, contradictory, or present only as self-reported information",
                    invariant_id="SEMANTIC_UNRESOLVED_ASSERTION_STATE",
                    field_path=f"{field_prefix}.unresolved_company_assertion_ids",
                    requirement_id=item.requirement_id,
                )

        relevant_assertions = [assertions[assertion_id] for assertion_id in item.relevant_assertion_ids]
        if (
            item.delivery_capability == "contradictory"
            and not any(assertion.fact.state == InformationState.CONTRADICTORY for assertion in relevant_assertions)
            and any(
                assertion.fact.state == InformationState.EXPLICIT_NEGATIVE
                and assertion.evidence_level in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
                for assertion in relevant_assertions
            )
        ):
            normalizations.append(SemanticNormalization(
                invariant_id="SEMANTIC_DOCUMENTED_NEGATIVE_NOT_CONTRADICTION",
                requirement_id=item.requirement_id,
                field_path=f"{field_prefix}.delivery_capability",
                previous_value="contradictory",
                normalized_value="documented_mismatch",
                detail="Documented explicit-negative evidence is a mismatch with the tender requirement, not contradictory company information.",
            ))
            item = item.model_copy(update={"delivery_capability": "documented_mismatch"})

        assessed_requirement = next(
            requirement for requirement in workspace.requirements
            if requirement.requirement_id == item.requirement_id
        )
        is_reference_requirement = is_reference_record_requirement(assessed_requirement, workspace)
        removed_company_assertion_ids = list(dict.fromkeys([
            *item.relevant_assertion_ids,
            *item.unresolved_company_assertion_ids,
            *item.supporting_assertion_ids,
        ])) if is_reference_requirement else []
        if removed_company_assertion_ids:
            normalizations.append(SemanticNormalization(
                invariant_id="SEMANTIC_REFERENCE_ASSERTIONS_EXCLUDED",
                requirement_id=item.requirement_id,
                field_path=f"{field_prefix}.relevant_assertion_ids",
                removed_company_assertion_ids=removed_company_assertion_ids,
                detail=(
                    "Company assertion links were removed from this reference-record requirement; "
                    "reference information is assessed through the structured reference inventory."
                ),
            ))
            item = item.model_copy(update={
                "relevant_assertion_ids": [],
                "unresolved_company_assertion_ids": [],
                "supporting_assertion_ids": [],
            })
        normalized_assessments.append(item)

    return parsed.model_copy(update={"assessments": normalized_assessments}), normalizations


def _subtract_years(value: date, years: int) -> date:
    try:
        return value.replace(year=value.year - years)
    except ValueError:
        return value.replace(year=value.year - years, day=28)


def _evidence_for_assertion(assertion: Any) -> list[str]:
    return list(assertion.evidence_ids)


def _check_reference_count(
    workspace: MVPWorkspace,
    constraint: ExplicitConstraint,
    candidate_ids: list[str],
) -> DeterministicCheck:
    supported_ops = {
        ConstraintOperator.EQUALS,
        ConstraintOperator.AT_LEAST,
        ConstraintOperator.GREATER_THAN,
        ConstraintOperator.AT_MOST,
        ConstraintOperator.LESS_THAN,
    }
    if constraint.operator not in supported_ops:
        return DeterministicCheck(
            constraint_id=constraint.constraint_id, outcome="not_evaluated",
            rationale="The reference-count operator is unsupported for deterministic comparison.",
            company_assertion_ids=[], evidence_ids=[], reference_project_ids=[],
            observed_value=None, required_value=str(constraint.value),
        )
    if not isinstance(constraint.value, int) or isinstance(constraint.value, bool) or constraint.value < 0:
        return DeterministicCheck(
            constraint_id=constraint.constraint_id,
            outcome="not_evaluated",
            rationale="The reference count is not a non-negative integer.",
            company_assertion_ids=[], evidence_ids=[], reference_project_ids=[],
            observed_value=None, required_value=str(constraint.value),
        )
    by_id = {project.project_id: project for project in workspace.reference_inventory.projects}
    candidates = [by_id[item] for item in dict.fromkeys(candidate_ids) if item in by_id]
    documented = [
        project for project in candidates
        if project.evidence_level in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
        and project.evidence_ids
    ]
    rationale = (
        "The tender sets a maximum for submitted references, but no intended submission set is recorded. "
        "Available inventory size is not compared with that maximum."
        if constraint.operator in {ConstraintOperator.AT_MOST, ConstraintOperator.LESS_THAN}
        else "Available documented projects are candidates only; no intended submission set is recorded, so their count cannot establish the minimum submitted-reference count."
    )
    if workspace.reference_inventory.status.value == "partial":
        rationale += " The supplied reference inventory is partial."
    return DeterministicCheck(
        constraint_id=constraint.constraint_id,
        outcome="insufficient_evidence",
        rationale=rationale,
        company_assertion_ids=[],
        evidence_ids=list(dict.fromkeys(evidence_id for project in documented for evidence_id in project.evidence_ids)),
        reference_project_ids=[project.project_id for project in documented],
        observed_value=None,
        required_value=f"{constraint.operator.value} {constraint.value}",
    )


def _reference_count_bounds(
    constraints: list[ExplicitConstraint],
) -> tuple[int | None, int | None, str | None]:
    """Return integral reference-count bounds without treating a maximum as a minimum."""
    lower_bounds: list[int] = []
    upper_bounds: list[int] = []
    equalities: list[int] = []

    for constraint in constraints:
        value = constraint.value
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            return None, None, "A reference-count constraint is not a non-negative integer."
        if constraint.operator == ConstraintOperator.AT_LEAST:
            lower_bounds.append(value)
        elif constraint.operator == ConstraintOperator.GREATER_THAN:
            lower_bounds.append(value + 1)
        elif constraint.operator == ConstraintOperator.AT_MOST:
            upper_bounds.append(value)
        elif constraint.operator == ConstraintOperator.LESS_THAN:
            upper_bounds.append(value - 1)
        elif constraint.operator == ConstraintOperator.EQUALS:
            equalities.append(value)
        else:
            return None, None, "A reference-count operator cannot be interpreted as a count bound."

    if len(set(equalities)) > 1:
        return None, None, "Conflicting equality constraints specify different reference counts."

    minimum = max(lower_bounds) if lower_bounds else None
    maximum = min(upper_bounds) if upper_bounds else None
    if maximum is not None and maximum < 0:
        return None, None, "A strict upper reference-count bound admits no non-negative count."
    if equalities:
        exact = equalities[0]
        if (minimum is not None and exact < minimum) or (maximum is not None and exact > maximum):
            return None, None, "Reference-count equality conflicts with a lower or upper bound."
        minimum = maximum = exact
    if minimum is not None and maximum is not None and minimum > maximum:
        return None, None, "Reference-count lower and upper bounds are contradictory."
    return minimum, maximum, None


def _reference_projects_in_period(
    workspace: MVPWorkspace,
    constraint: ExplicitConstraint,
    candidate_ids: list[str],
) -> tuple[list[Any], list[Any]]:
    if workspace.assessment_reference_date is None or not isinstance(constraint.value, int) or isinstance(constraint.value, bool) or constraint.value <= 0:
        return [], []
    by_id = {project.project_id: project for project in workspace.reference_inventory.projects}
    start_window = _subtract_years(workspace.assessment_reference_date, constraint.value)
    qualifying, unknown = [], []
    for project_id in dict.fromkeys(candidate_ids):
        project = by_id.get(project_id)
        if project is None:
            continue
        if (
            project.date_completeness.value != "complete"
            or project.start_date is None
            or project.end_date is None
            or project.evidence_level not in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
        ):
            unknown.append(project)
        elif (
            start_window <= project.start_date <= workspace.assessment_reference_date
            or start_window <= project.end_date <= workspace.assessment_reference_date
        ):
            qualifying.append(project)
    return qualifying, unknown


def _check_reference_period(
    workspace: MVPWorkspace,
    constraint: ExplicitConstraint,
    candidate_ids: list[str],
    required_count: int | None,
) -> DeterministicCheck:
    if constraint.operator != ConstraintOperator.WITHIN_YEARS or normalize_text(constraint.unit or "") not in {"year", "years", "jahr", "jahre"}:
        return DeterministicCheck(
            constraint_id=constraint.constraint_id, outcome="not_evaluated",
            rationale="The period operator or unit is not supported for deterministic comparison.",
            company_assertion_ids=[], evidence_ids=[], reference_project_ids=[],
            observed_value=None, required_value=str(constraint.value),
        )
    if workspace.assessment_reference_date is None:
        outcome = "insufficient_evidence"
        rationale = "No explicit assessment reference date is supplied; the period cannot be evaluated."
        observed = None
    elif required_count is None:
        outcome = "not_evaluated"
        rationale = (
            "No unambiguous explicit lower-bound or equality reference count is available. "
            "An upper bound is not used as a minimum requirement."
        )
        observed = None
    elif not isinstance(constraint.value, int) or isinstance(constraint.value, bool) or constraint.value <= 0:
        outcome = "not_evaluated"
        rationale = "The reference period is not a positive integer number of years."
        observed = None
    else:
        qualifying, unknown = _reference_projects_in_period(workspace, constraint, candidate_ids)
        observed = len(qualifying)
        enough = observed >= required_count
        reference_date = workspace.assessment_reference_date.isoformat()
        if enough:
            outcome = "supported"
            rationale = (
                f"{observed} documented candidate reference(s) meet the date comparison using assessment reference date "
                f"{reference_date}. This does not establish the tender-specific period anchor or which projects will be submitted; "
                "reference comparability remains subject to human review."
            )
        else:
            outcome = "insufficient_evidence"
            rationale = (
                f"Date comparison used assessment reference date {reference_date}. At least one candidate has incomplete or unverified date evidence."
                if unknown
                else f"The identified candidates do not establish the required count within the period measured from assessment reference date {reference_date}; incomplete inventory or semantic matching prevents a confirmed gap."
            )
        evidence_ids = list(dict.fromkeys(
            evidence_id for project in [*qualifying, *unknown] for evidence_id in project.evidence_ids
        ))
        return DeterministicCheck(
            constraint_id=constraint.constraint_id,
            outcome=outcome,
            rationale=rationale,
            company_assertion_ids=[],
            evidence_ids=evidence_ids,
            reference_project_ids=[project.project_id for project in [*qualifying, *unknown]],
            observed_value=str(observed),
            required_value=(
                f"at least {required_count} candidate(s) within {constraint.value} years; "
                f"assessment reference date {reference_date}"
            ),
        )

    return DeterministicCheck(
        constraint_id=constraint.constraint_id,
        outcome=outcome,
        rationale=rationale,
        company_assertion_ids=[], evidence_ids=[], reference_project_ids=[],
        observed_value=observed, required_value=str(required_count),
    )


def _is_reference_count_constraint(requirement: Requirement, constraint: ExplicitConstraint) -> bool:
    if constraint.operator == ConstraintOperator.WITHIN_YEARS:
        return False
    unit = normalize_text(constraint.unit or "")
    count_unit = re.compile(
        r"^(?:(?:comparable|suitable|submitted|qualifying|"
        r"geeignet(?:e|en|er|es)?|vergleichbar(?:e|en|er|es)?)\s+)?"
        r"(?:references?(?:\s+projects?)?|projects?\s+references?|"
        r"referenz(?:en|projekt(?:e|en)?)?)$"
    )
    if count_unit.fullmatch(unit):
        return True
    source = normalize_text(constraint.source_quote or "")
    return (
        constraint.unit is None
        and requirement.kind == RequirementKind.SELECTION_CRITERION
        and isinstance(constraint.value, int)
        and not isinstance(constraint.value, bool)
        and bool(re.search(
            r"\b(?:(?:comparable|suitable)\s+)?(?:references?(?:\s+projects?)?|"
            r"referenz(?:en|projekt(?:e|en)?))\b",
            source,
        ))
    )


_SUBJECT_STOP_WORDS = {
    "the", "a", "an", "of", "for", "to", "and", "or", "must", "shall", "bidder",
    "supplier", "provide", "provides", "hold", "holds", "required", "requirement", "at",
    "least", "more", "than", "minimum", "maximum", "within", "previous", "years", "year",
    "euro", "euros", "lot", "applicable", "company", "formal", "service",
}


def _concept_tokens(value: str) -> set[str]:
    tokens = set(re.findall(r"[a-z0-9]+", _obligation_text(value).replace("_", " ")))
    return tokens - _SUBJECT_STOP_WORDS


def _company_assertions_for_constraint(workspace: MVPWorkspace, constraint: ExplicitConstraint) -> list[Any]:
    requirement = next((item for item in workspace.requirements if item.requirement_id == constraint.requirement_id), None)
    if requirement is None:
        return []
    source = _obligation_text(" ".join([
        requirement.statement,
        *(quote.quote for quote in requirement.source_quotes),
        constraint.source_quote or "",
        constraint.unit or "",
    ]))
    # Explicit subject mapping prevents a shared unit (for example EUR) from
    # turning revenue, insurance and project values into interchangeable facts.
    if is_reference_record_requirement(requirement, workspace):
        return []
    if re.search(r"\b(?:annual revenue|yearly revenue|turnover|annual sales|jahresumsatz|umsatz pro jahr)\b", source):
        allowed_subjects = {"company.annual_revenue_eur"}
        if not re.search(r"\b(?:eur|euro)\b", _obligation_text(constraint.unit or "")):
            return []
        requested_year = re.search(r"\b(20\d{2})\b", source)
        if requested_year:
            year_fact = next((item for item in workspace.assertions if item.subject_key == "company.annual_revenue_reference_year"), None)
            if year_fact is None or year_fact.fact.value != int(requested_year.group(1)):
                return []
    elif re.search(r"\b(?:employee count|number of employees|headcount|total employees|employees?|mitarbeiterzahl|besch[a-z]*ftigte insgesamt)\b", source):
        allowed_subjects = {"company.employee_count"}
    elif re.search(r"\b(?:professional liability|berufshaftpflicht(?:versicherung)?|haftpflichtversicherung|insurance coverage|versicherungssumme|liability insurance)\b", source):
        allowed_subjects = {"formal.professional_liability_coverage_eur"}
        if not re.search(r"\b(?:eur|euro)\b", _obligation_text(constraint.unit or "")):
            return []
    elif re.search(r"\b(?:certificate count|number of certificates|certification count|anzahl zertifikate|zertifikatsanzahl)\b", source):
        allowed_subjects = {"formal.iso_27001_certificate_count"}
    elif re.search(r"\b(?:iso\s*27001|certification|certificate|zertifizierung|zertifikat)\b", source):
        allowed_subjects = {"formal.iso_27001_held"}
    elif re.search(r"\b(?:registration status|registered|registration|handelsregister|registrierung)\b", source):
        allowed_subjects = {"formal.registration_status"}
    else:
        return []
    eligible_assertion_ids, _ = semantic_candidate_ids(workspace, requirement)
    compatible = []
    for assertion in workspace.assertions:
        if assertion.assertion_id not in eligible_assertion_ids or assertion.subject_key not in allowed_subjects:
            continue
        value = assertion.fact.value
        if assertion.fact.state in {InformationState.MISSING, InformationState.UNKNOWN, InformationState.CONTRADICTORY}:
            compatible.append(assertion)
        elif isinstance(constraint.value, bool) and isinstance(value, bool):
            compatible.append(assertion)
        elif isinstance(constraint.value, (int, float)) and not isinstance(constraint.value, bool) and isinstance(value, (int, float)) and not isinstance(value, bool):
            compatible.append(assertion)
        elif isinstance(constraint.value, str) and isinstance(value, str):
            compatible.append(assertion)
    return compatible

    eligible_assertion_ids, _ = semantic_candidate_ids(workspace, requirement)
    requirement_tokens = _concept_tokens(requirement.statement)
    query_tokens = _concept_tokens(requirement.statement + " " + (constraint.unit or ""))
    unit_tokens = _concept_tokens(constraint.unit or "")
    requirement_topics = _formal_topics(requirement.statement)
    unit_text = _obligation_text(constraint.unit or "")
    is_eur = bool(re.search(r"\b(?:eur|euro)\b", unit_text)) or "€" in (constraint.unit or "")
    candidates: list[tuple[int, Any]] = []
    for assertion in workspace.assertions:
        if assertion.assertion_id not in eligible_assertion_ids:
            continue
        subject_tokens = _concept_tokens(assertion.subject_key)
        overlap = query_tokens & subject_tokens
        topic_overlap = requirement_topics & _formal_topics(assertion.subject_key)
        if (
            (not overlap and not topic_overlap)
            or (not (requirement_tokens & subject_tokens) and not topic_overlap)
            or (unit_tokens and not (unit_tokens & subject_tokens))
        ):
            continue
        if is_eur and not ("eur" in subject_tokens or "currency" in subject_tokens):
            continue
        value = assertion.fact.value
        if assertion.fact.state in {InformationState.MISSING, InformationState.UNKNOWN, InformationState.CONTRADICTORY}:
            type_compatible = True
        elif isinstance(constraint.value, bool):
            type_compatible = isinstance(value, bool)
        elif isinstance(constraint.value, (int, float)):
            type_compatible = isinstance(value, (int, float)) and not isinstance(value, bool)
        else:
            type_compatible = isinstance(value, str)
        if type_compatible:
            candidates.append((len(overlap), assertion))
    if not candidates:
        return []
    best_score = max(score for score, _ in candidates)
    return [assertion for score, assertion in candidates if score == best_score]


def _compare(actual: Any, operator: ConstraintOperator, required: Any) -> bool | None:
    try:
        if operator == ConstraintOperator.EQUALS:
            if isinstance(actual, bool) or isinstance(required, bool):
                return actual is required if isinstance(actual, bool) and isinstance(required, bool) else None
            if isinstance(actual, (int, float, Decimal)) and isinstance(required, (int, float, Decimal)):
                return Decimal(str(actual)) == Decimal(str(required))
            return actual == required if type(actual) is type(required) else None
        if isinstance(actual, bool) or isinstance(required, bool):
            return None
        left, right = Decimal(str(actual)), Decimal(str(required))
        if operator == ConstraintOperator.AT_LEAST:
            return left >= right
        if operator == ConstraintOperator.GREATER_THAN:
            return left > right
        if operator == ConstraintOperator.AT_MOST:
            return left <= right
        if operator == ConstraintOperator.LESS_THAN:
            return left < right
    except (InvalidOperation, TypeError):
        return None
    return None


def _check_reference_project_value(
    workspace: MVPWorkspace,
    constraint: ExplicitConstraint,
    candidate_ids: list[str],
) -> DeterministicCheck:
    """Compare a reference threshold with project values, never company revenue."""
    projects = {item.project_id: item for item in workspace.reference_inventory.projects}
    candidates = [projects[item] for item in dict.fromkeys(candidate_ids) if item in projects]
    observed: list[dict[str, Any]] = []
    evidence_ids: list[str] = []
    for project in candidates:
        value = project.contract_value_eur
        evidence_ids.extend(project.evidence_ids)
        if value.state == InformationState.PRESENT and isinstance(value.value, (int, float)) and not isinstance(value.value, bool):
            observed.append({
                "project_id": project.project_id,
                "value_eur": value.value,
                "comparison": _compare(value.value, constraint.operator, constraint.value),
            })
        else:
            observed.append({"project_id": project.project_id, "value_state": value.state.value, "comparison": None})
    return DeterministicCheck(
        constraint_id=constraint.constraint_id,
        outcome="insufficient_evidence",
        rationale=(
            "The value threshold was evaluated only against candidate project values. The project inventory does not "
            "establish which references will be submitted, so this cannot establish a submitted-reference pass or gap."
        ),
        company_assertion_ids=[],
        evidence_ids=list(dict.fromkeys(evidence_ids)),
        reference_project_ids=[item.project_id for item in candidates],
        observed_value=json.dumps(observed, sort_keys=True),
        required_value=f"{constraint.operator.value} {constraint.value} {constraint.unit or ''}".strip(),
    )


def _check_company_fact(workspace: MVPWorkspace, constraint: ExplicitConstraint) -> DeterministicCheck:
    assertions = _company_assertions_for_constraint(workspace, constraint)
    if len(assertions) != 1:
        return DeterministicCheck(
            constraint_id=constraint.constraint_id,
            outcome="insufficient_evidence",
            rationale="No unique company assertion with a compatible subject and unit is available.",
            company_assertion_ids=[item.assertion_id for item in assertions],
            evidence_ids=list(dict.fromkeys(evidence_id for item in assertions for evidence_id in item.evidence_ids)),
            reference_project_ids=[], observed_value=None, required_value=str(constraint.value),
        )

    assertion = assertions[0]
    evidence_ids = _evidence_for_assertion(assertion)
    requirement = next(item for item in workspace.requirements if item.requirement_id == constraint.requirement_id)
    if _is_future_registration_requirement(requirement):
        return DeterministicCheck(
            constraint_id=constraint.constraint_id,
            outcome="insufficient_evidence",
            rationale="A current registration observation does not establish registration at the future award date.",
            company_assertion_ids=[assertion.assertion_id],
            evidence_ids=evidence_ids,
            reference_project_ids=[],
            observed_value=str(assertion.fact.value),
            required_value=str(constraint.value),
        )
    if assertion.fact.state in {InformationState.MISSING, InformationState.UNKNOWN, InformationState.CONTRADICTORY}:
        return DeterministicCheck(
            constraint_id=constraint.constraint_id,
            outcome="insufficient_evidence",
            rationale=f"The linked company information is {assertion.fact.state.value}; no pass or gap is inferred.",
            company_assertion_ids=[assertion.assertion_id], evidence_ids=evidence_ids,
            reference_project_ids=[], observed_value=None, required_value=str(constraint.value),
        )

    if assertion.evidence_level not in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}:
        declaration_allowed = _explicit_declaration_allowed(requirement)
        evidence_by_id = {item.evidence_id: item for item in workspace.evidence_records}
        is_formal_declaration = any(
            evidence_by_id.get(evidence_id) is not None
            and evidence_by_id[evidence_id].kind.value == "formal_record"
            for evidence_id in assertion.evidence_ids
        )
        if not (assertion.evidence_level == EvidenceLevel.SELF_REPORTED and declaration_allowed and is_formal_declaration):
            return DeterministicCheck(
                constraint_id=constraint.constraint_id,
                outcome="insufficient_evidence",
                rationale="The value is self-reported and the tender does not establish an acceptable declaration route.",
                company_assertion_ids=[assertion.assertion_id], evidence_ids=evidence_ids,
                reference_project_ids=[], observed_value=str(assertion.fact.value), required_value=str(constraint.value),
            )

    comparison = _compare(assertion.fact.value, constraint.operator, constraint.value)
    if comparison is None:
        outcome = "insufficient_evidence"
        rationale = "The stated company value cannot be safely compared with the tender constraint."
    elif comparison:
        outcome = "supported"
        rationale = "The documented company value meets this explicitly quoted constraint. This is not a legal or eligibility certification."
    else:
        outcome = "confirmed_gap"
        rationale = "Documented company information affirmatively does not meet this explicitly quoted constraint. Human review is still required."
    return DeterministicCheck(
        constraint_id=constraint.constraint_id,
        outcome=outcome,
        rationale=rationale,
        company_assertion_ids=[assertion.assertion_id],
        evidence_ids=evidence_ids,
        reference_project_ids=[],
        observed_value=str(assertion.fact.value),
        required_value=f"{constraint.operator.value} {constraint.value} {constraint.unit or ''}".strip(),
    )


def evaluate_deterministic_checks(
    workspace: MVPWorkspace,
    semantic: dict[str, SemanticRequirementAssessment],
) -> dict[str, list[DeterministicCheck]]:
    by_requirement: dict[str, list[ExplicitConstraint]] = {}
    for constraint in workspace.constraints:
        by_requirement.setdefault(constraint.requirement_id, []).append(constraint)
    results: dict[str, list[DeterministicCheck]] = {}
    for requirement in workspace.requirements:
        constraints = by_requirement.get(requirement.requirement_id, [])
        sem = semantic[requirement.requirement_id]
        candidate_ids = sem.comparable_reference_project_ids
        reference_group = [
            item for item in workspace.requirements
            if is_reference_record_requirement(item, workspace)
            and set(item.source_excerpt_ids).intersection(requirement.source_excerpt_ids)
        ] if is_reference_record_requirement(requirement, workspace) else [requirement]
        shared_candidate_ids = set(candidate_ids)
        for grouped_requirement in reference_group:
            shared_candidate_ids.intersection_update(
                semantic[grouped_requirement.requirement_id].comparable_reference_project_ids
            )
        candidate_ids = [item for item in candidate_ids if item in shared_candidate_ids]
        count_constraints = [item for item in constraints if _is_reference_count_constraint(requirement, item)]
        period_constraints = [
            item for item in constraints
            if item.operator == ConstraintOperator.WITHIN_YEARS
            and is_reference_record_requirement(requirement, workspace)
        ]
        reference_count, _reference_count_maximum, reference_count_error = _reference_count_bounds(count_constraints)
        period_constraint = period_constraints[0] if len(period_constraints) == 1 else None
        shared_reference_ids = list(dict.fromkeys(candidate_ids))
        period_is_valid = bool(
            period_constraint
            and len(period_constraints) == 1
            and normalize_text(period_constraint.unit or "") in {"year", "years", "jahr", "jahre"}
            and isinstance(period_constraint.value, int)
            and not isinstance(period_constraint.value, bool)
            and period_constraint.value > 0
            and workspace.assessment_reference_date is not None
        )
        if period_is_valid and period_constraint is not None:
            qualifying, unknown = _reference_projects_in_period(workspace, period_constraint, shared_reference_ids)
            shared_reference_ids = [project.project_id for project in [*qualifying, *unknown]]
        checked: list[DeterministicCheck] = []
        for constraint in constraints:
            unit = normalize_text(constraint.unit or "")
            if _is_reference_count_constraint(requirement, constraint):
                if reference_count_error:
                    checked.append(DeterministicCheck(
                        constraint_id=constraint.constraint_id,
                        outcome="not_evaluated",
                        rationale=reference_count_error,
                        company_assertion_ids=[],
                        evidence_ids=[],
                        reference_project_ids=[],
                        observed_value=None,
                        required_value=f"{constraint.operator.value} {constraint.value}",
                    ))
                else:
                    checked.append(_check_reference_count(workspace, constraint, shared_reference_ids))
            elif constraint.operator == ConstraintOperator.WITHIN_YEARS:
                if is_historical_turnover_reporting(requirement) or is_historical_workforce_reporting(requirement):
                    # A reporting-period phrase does not describe a reference age
                    # limit and does not prove historical series completeness.
                    continue
                if not is_reference_record_requirement(requirement, workspace):
                    checked.append(DeterministicCheck(
                        constraint_id=constraint.constraint_id,
                        outcome="not_evaluated",
                        rationale="This year-period condition is retained for semantic and human review; deterministic recency comparison is limited to explicit reference-project requirements.",
                        company_assertion_ids=[], evidence_ids=[], reference_project_ids=[],
                        observed_value=None, required_value=str(constraint.value),
                    ))
                    continue
                if len(period_constraints) != 1:
                    checked.append(DeterministicCheck(
                        constraint_id=constraint.constraint_id, outcome="not_evaluated",
                        rationale="Multiple period constraints cannot be combined safely.",
                        company_assertion_ids=[], evidence_ids=[], reference_project_ids=[],
                        observed_value=None, required_value=str(constraint.value),
                    ))
                elif reference_count_error:
                    checked.append(DeterministicCheck(
                        constraint_id=constraint.constraint_id,
                        outcome="not_evaluated",
                        rationale=f"Reference period comparison was not evaluated: {reference_count_error}",
                        company_assertion_ids=[], evidence_ids=[], reference_project_ids=[],
                        observed_value=None, required_value=str(constraint.value),
                    ))
                else:
                    checked.append(_check_reference_period(workspace, constraint, shared_reference_ids, reference_count))
            elif (
                is_reference_record_requirement(requirement, workspace)
                and isinstance(constraint.value, (int, float))
                and not isinstance(constraint.value, bool)
                and re.search(r"\b(?:eur|euro)\b", _obligation_text(constraint.unit or ""))
            ):
                checked.append(_check_reference_project_value(workspace, constraint, shared_reference_ids))
            else:
                checked.append(_check_company_fact(workspace, constraint))
        results[requirement.requirement_id] = checked
    return results


def assess_deadline(workspace: MVPWorkspace) -> str:
    deadline = workspace.tender.submission_deadline
    reference_date = workspace.assessment_reference_date
    if deadline.precision.value == "unknown" or (deadline.date_value is None and deadline.datetime_value is None):
        return "unknown"
    if reference_date is None:
        return "reference_date_unavailable"
    deadline_date = deadline.date_value or deadline.datetime_value.date()
    if deadline_date < reference_date:
        return "past_date_only" if deadline.date_value is not None else "past_datetime"
    if deadline_date > reference_date:
        return "upcoming_date_only" if deadline.date_value is not None else "upcoming_datetime"
    return "on_reference_date_time_unknown" if deadline.date_value is not None else "on_reference_date"


def _assertion_gaps(workspace: MVPWorkspace, assertion_ids: list[str]) -> list[str]:
    assertions = {item.assertion_id: item for item in workspace.assertions}
    return list(dict.fromkeys(
        item_id for item_id in assertion_ids
        if item_id in assertions
        and assertions[item_id].fact.state in {
            InformationState.MISSING,
            InformationState.UNKNOWN,
            InformationState.CONTRADICTORY,
        }
    ))


def _explicit_declaration_allowed(requirement: Requirement) -> bool:
    text = _obligation_text(" ".join(quote.quote for quote in requirement.source_quotes))
    return bool(re.search(
        r"\b(?:self[- ]declaration|declaration on (?:honou?r|oath)|own declaration|eigenerklärung|eigenerklaerung|ersatzweise eine erklärung|ersatzweise eine erklaerung)\b",
        text,
    ))


def _formal_assertion_support_is_adequate(
    workspace: MVPWorkspace,
    requirement: Requirement,
    assertion_id: str,
) -> bool:
    assertions = {item.assertion_id: item for item in workspace.assertions}
    evidence = {item.evidence_id: item for item in workspace.evidence_records}
    assertion = assertions.get(assertion_id)
    if assertion is None or assertion.fact.state in {
        InformationState.MISSING,
        InformationState.UNKNOWN,
        InformationState.CONTRADICTORY,
    }:
        return False
    if _is_future_registration_requirement(requirement):
        return False
    linked_records = [evidence.get(evidence_id) for evidence_id in assertion.evidence_ids]
    if assertion.evidence_level in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}:
        return bool(linked_records) and all(
            item is not None
            and item.evidence_level in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
            for item in linked_records
        )
    if assertion.evidence_level != EvidenceLevel.SELF_REPORTED or not _explicit_declaration_allowed(requirement):
        return False
    return any(
        evidence.get(evidence_id) is not None
        and evidence[evidence_id].kind.value == "formal_record"
        for evidence_id in assertion.evidence_ids
    )


def _formal_support_is_adequate(
    workspace: MVPWorkspace,
    requirement: Requirement,
    assertion_ids: list[str],
    reference_ids: list[str],
) -> bool:
    if requirement.kind not in {
        RequirementKind.ELIGIBILITY,
        RequirementKind.SELECTION_CRITERION,
        RequirementKind.SUBMISSION_CONDITION,
    }:
        return True
    assertions = {item.assertion_id: item for item in workspace.assertions}
    evidence = {item.evidence_id: item for item in workspace.evidence_records}
    if _is_future_registration_requirement(requirement):
        # The schema records a status at an observation time, not validity
        # through a future award date.
        return False
    for assertion_id in assertion_ids:
        assertion = assertions.get(assertion_id)
        if assertion is None or not _formal_assertion_support_is_adequate(
            workspace, requirement, assertion_id
        ):
            return False
    projects = {item.project_id: item for item in workspace.reference_inventory.projects}
    for project_id in reference_ids:
        project = projects.get(project_id)
        if project is None or project.evidence_level not in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED} or not project.evidence_ids:
            return False
    return True


def _is_future_registration_requirement(requirement: Requirement) -> bool:
    text = _obligation_text(" ".join([
        requirement.statement,
        *(quote.quote for quote in requirement.source_quotes),
    ]))
    registration = bool(re.search(
        r"\b(?:registration|registered|register|handelsregister|eingetragen)\b", text
    ))
    future_award = bool(re.search(
        r"\b(?:at|by|upon|on)\s+(?:the\s+)?(?:date\s+of\s+)?award\b|"
        r"\bat\s+the\s+time\s+of\s+(?:the\s+)?(?:contract\s+)?award\b|"
        r"\bwhen\s+(?:the\s+)?(?:contract\s+is\s+)?awarded\b|"
        r"\bbei\s+(?:erteilung\s+des\s+)?zuschlag\b|"
        r"\bzum\s+zeitpunkt\s+(?:des\s+)?zuschlags\b|"
        r"\bbeim\s+zuschlag\b",
        text,
    ))
    return registration and future_award


def _reference_metadata_gaps(
    workspace: MVPWorkspace,
    requirement: Requirement,
    reference_ids: list[str],
) -> list[str]:
    """Check explicitly requested reference fields against each cited project record."""
    required_fields = reference_required_metadata(requirement)
    if not required_fields:
        return []
    if not reference_ids:
        return ["No company reference records were linked to verify the required reference details."]

    projects = {item.project_id: item for item in workspace.reference_inventory.projects}
    gaps: list[str] = []
    for project_id in dict.fromkeys(reference_ids):
        project = projects.get(project_id)
        if project is None:
            gaps.append("A cited reference record is unavailable in the supplied inventory.")
            continue
        missing: list[str] = []
        mismatches: list[str] = []
        if "delivery period" in required_fields and not (
            project.date_completeness.value == "complete"
            and project.start_date is not None
            and project.end_date is not None
        ):
            missing.append("delivery period")
        if "contract value" in required_fields and not (
            project.contract_value_eur.state.value == "present"
            and project.contract_value_eur.value is not None
        ):
            missing.append("contract value")
        if "public-sector recipient type" in required_fields and project.recipient_type != "public_sector":
            mismatches.append("known recipient-type mismatch (not a missing field)")
        if "private-sector recipient type" in required_fields and project.recipient_type != "private_sector":
            mismatches.append("known recipient-type mismatch (not a missing field)")
        if "recipient type" in required_fields and project.recipient_type not in {"public_sector", "private_sector"}:
            missing.append("recipient type")
        if project.evidence_level not in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED} or not project.evidence_ids:
            missing.append("documented reference evidence")
        if missing:
            gaps.append(
                f"Reference {project_id} lacks adequate information for: {', '.join(dict.fromkeys(missing))}."
            )
        if mismatches:
            gaps.append(f"Reference {project_id} has a known {mismatches[0]} for the stated recipient condition.")
    return gaps


def _requires_documentary_evidence(requirement: Requirement) -> bool:
    if requirement.kind not in {
        RequirementKind.ELIGIBILITY,
        RequirementKind.SELECTION_CRITERION,
        RequirementKind.SUBMISSION_CONDITION,
    }:
        return False
    text = _obligation_text(" ".join([
        requirement.statement,
        *(quote.quote for quote in requirement.source_quotes),
    ]))
    return bool(re.search(
        r"\b(?:documented|documentary|documentation|written evidence|supporting documents?|proof|prove|"
        r"nachweis(?:e|en)?|dokumentiert|dokumentation|belegen|vorzulegen|nachzuweisen)\b",
        text,
    ))


def _service_gaps_blocked_by_source(
    workspace: MVPWorkspace,
    requirement: Requirement,
    gap_assertion_ids: list[str],
) -> list[str]:
    """Exclude company-only operational uncertainties absent from tender scope."""
    if requirement.kind != RequirementKind.SERVICE_SCOPE or not gap_assertion_ids:
        return gap_assertion_ids
    source = " ".join(quote.quote for quote in requirement.source_quotes).casefold()
    explicit_operational_scope = bool(re.search(
        r"\b(?:on[- ]call|24\s*[/x-]?\s*7|around[- ]the[- ]clock|after[- ]hours|continuous coverage|"
        r"support hours|staffing|team size|response time|service level|sla|rota)\b",
        source,
    ))
    if explicit_operational_scope:
        return gap_assertion_ids
    assertions = {item.assertion_id: item for item in workspace.assertions}
    operational_terms = re.compile(
        r"\b(?:on[- ]call|continuous support|support coverage|support hours|staffing|team count|team size)\b",
        re.IGNORECASE,
    )
    return [
        assertion_id for assertion_id in gap_assertion_ids
        if assertion_id not in assertions
        or not operational_terms.search(
            f"{assertions[assertion_id].subject_key} {assertions[assertion_id].statement}"
        )
    ]


def has_explicit_insurance_policy_details(requirement: Requirement) -> bool:
    """Whether the tender text specifies a substantive policy detail.

    A request to submit a liability-insurance declaration is a document
    obligation by itself. It does not imply a coverage scope, amount, policy
    period, or other underlying insurance threshold.
    """
    source = _obligation_text(" ".join([
        requirement.statement,
        *(quote.quote for quote in requirement.source_quotes),
    ]))
    return bool(re.search(
        r"\b(?:eur\s*[\d.,]+|[\d.,]+\s*(?:eur|euro)|(?:minimum|at least|mindestens|in hoehe von)\s*"
        r"(?:eur\s*)?[\d.,]+|coverage (?:limit|amount|scope)|sum insured|policy scope|"
        r"covered activities|insurance covers?|versicherte taetigkeiten|deckungsumfang|"
        r"versicherungsschutz.*(?:umfasst|deckt|gueltig|bestehen)|per event|per claim|"
        r"annual aggregate|policy period|validity period|remain valid|throughout the contract|"
        r"je versicherungsfall|pro schadensfall|jahresaggregate|versicherungszeitraum)\b",
        source,
        re.IGNORECASE,
    ))


def _insurance_policy_gaps(
    workspace: MVPWorkspace,
    requirement: Requirement,
    assertion_ids: list[str],
) -> list[str]:
    source = _obligation_text(" ".join([
        requirement.statement,
        *(quote.quote for quote in requirement.source_quotes),
    ]))
    if requirement.mandatory is False or _explicit_nonrequired_only_clause(source):
        return []
    if not re.search(
        r"\b(?:insurance|versicherung|berufshaftpflicht|betriebshaftpflicht|haftpflichtversicherung|"
        r"liability(?:\s+(?:insurance|coverage))?|professional liability|general liability)\b",
        source,
    ):
        return []
    if is_explicit_declaration_submission(requirement) and not has_explicit_insurance_policy_details(requirement):
        return []
    assertions = {item.assertion_id: item for item in workspace.assertions}
    records = {item.evidence_id: item for item in workspace.evidence_records}
    by_subject = {
        item.subject_key: item
        for item in workspace.assertions
        if item.assertion_id in set(assertion_ids)
    }

    def documented(subject: str) -> Any | None:
        item = by_subject.get(subject)
        if (
            item is None
            or item.fact.state != InformationState.PRESENT
            or item.evidence_level not in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
        ):
            return None
        if not any(
            evidence_id in records
            and records[evidence_id].kind.value == "insurance_record"
            and records[evidence_id].evidence_level in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
            for evidence_id in item.evidence_ids
        ):
            return None
        return item

    if workspace.company_knowledge_identity is not None and workspace.company_knowledge_identity.version == "v2":
        gaps: list[str] = []
        scope_fact = documented("formal.professional_liability_covered_activities")
        source_activities = []
        for phrases, label in (
            (("custom software", "software development", "custom application"), "custom software development"),
            (("maintenance", "wartung"), "application maintenance"),
            (("integration", "schnittstelle"), "system integration"),
        ):
            if any(phrase in source for phrase in phrases):
                source_activities.append(label)
        if scope_fact is None:
            gaps.append("Documented policy scope for the required activities is unavailable.")
        elif source_activities:
            covered = {str(value).casefold() for value in scope_fact.fact.value}
            if any(activity.casefold() not in covered for activity in source_activities):
                gaps.append("The documented policy schedule does not establish coverage for every stated activity.")

        basis_fact = documented("formal.professional_liability_coverage_basis")
        if re.search(r"\b(?:per event|per claim|each insured event|je versicherungsfall|pro schadensfall)\b", source):
            if basis_fact is None or basis_fact.fact.value != "per_insured_event":
                gaps.append("The required per-event coverage basis is not established by linked documented evidence.")
        if re.search(r"\b(?:annual aggregate|aggregate limit|jahresaggregate|gesamtleistung pro jahr)\b", source):
            aggregate_fact = documented("formal.professional_liability_annual_aggregate_eur")
            if aggregate_fact is None:
                gaps.append("The required annual aggregate limit is unknown or lacks documented evidence.")

        validity_requested = bool(re.search(r"\b(?:current|valid|validity|policy period|in force|gueltig|versicherungszeitraum)\b", source))
        start_fact = documented("formal.professional_liability_valid_from")
        end_fact = documented("formal.professional_liability_valid_to")
        if validity_requested:
            if start_fact is None or end_fact is None:
                gaps.append("The policy validity period is not established by linked documented evidence.")
            else:
                try:
                    from datetime import date
                    start = date.fromisoformat(str(start_fact.fact.value))
                    end = date.fromisoformat(str(end_fact.fact.value))
                    reference_date = workspace.assessment_reference_date
                    if reference_date is None or not (start <= reference_date <= end):
                        gaps.append("The policy period does not establish validity on the assessment reference date.")
                    if re.search(r"\b(?:award date|date of award|contract period|throughout the contract|bei zuschlag|vertragslaufzeit)\b", source):
                        gaps.append("Current policy dates do not establish continued coverage at a future award or throughout a future contract period.")
                except ValueError:
                    gaps.append("The policy validity dates could not be parsed as dates.")
        if re.search(r"\b(?:renewal|renewed|verl[a-z]*ngerung|anschlussdeckung)\b", source):
            renewal = by_subject.get("formal.professional_liability_renewal_confirmed")
            if renewal is None or renewal.fact.state != InformationState.PRESENT or renewal.fact.value is not True:
                gaps.append("Policy renewal is unconfirmed.")
        return gaps

    linked_ids = list(dict.fromkeys(
        evidence_id
        for assertion_id in assertion_ids
        if assertion_id in assertions
        and re.search(r"insurance|liability|coverage", assertions[assertion_id].subject_key, re.IGNORECASE)
        for evidence_id in assertions[assertion_id].evidence_ids
    ))
    policy_records = [
        records[evidence_id] for evidence_id in linked_ids
        if evidence_id in records
        and records[evidence_id].kind.value == "insurance_record"
        and records[evidence_id].evidence_level in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
    ]
    if not policy_records:
        return [
            "No linked documented insurance-policy record is available for this condition.",
            "The available company evidence does not establish policy scope for the tendered activities.",
            "The available company evidence does not establish the policy's current validity period.",
        ]

    # EvidenceRecord has no typed policy activities, scope, effective date, or
    # expiry date. Free-text labels and summaries are not proof of those facts.
    return [
        "The available insurance data do not structurally establish policy scope for the tendered activities.",
        "The available insurance data do not structurally establish the policy's current validity period.",
    ]


def _insurance_threshold_mismatch_is_comparable(
    workspace: MVPWorkspace,
    requirement: Requirement,
    check: DeterministicCheck,
) -> bool:
    """Accept a numeric mismatch only when its documented assertion is type-compatible."""
    if check.outcome != "confirmed_gap" or len(check.company_assertion_ids) != 1:
        return False
    assertions = {item.assertion_id: item for item in workspace.assertions}
    evidence = {item.evidence_id: item for item in workspace.evidence_records}
    assertion = assertions.get(check.company_assertion_ids[0])
    if (
        assertion is None
        or assertion.fact.state != InformationState.PRESENT
        or not isinstance(assertion.fact.value, (int, float, Decimal))
        or isinstance(assertion.fact.value, bool)
        or assertion.evidence_level not in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
    ):
        return False
    linked_records = [evidence.get(item) for item in assertion.evidence_ids]
    if not any(
        item is not None
        and item.kind.value == "insurance_record"
        and item.evidence_level in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
        for item in linked_records
    ):
        return False

    source = _obligation_text(" ".join([
        requirement.statement,
        *(quote.quote for quote in requirement.source_quotes),
    ]))
    required_basis = (
        "per_insured_event"
        if re.search(r"\b(?:per event|per claim|each insured event|je versicherungsfall|pro schadensfall)\b", source)
        else None
    )
    if required_basis:
        basis = next((
            item for item in workspace.assertions
            if item.subject_key == "formal.professional_liability_coverage_basis"
            and item.fact.state == InformationState.PRESENT
            and item.fact.value == required_basis
            and item.evidence_level in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
            and any(
                evidence_id in evidence and evidence[evidence_id].kind.value == "insurance_record"
                for evidence_id in item.evidence_ids
            )
        ), None)
        if basis is None:
            return False
    subject = _obligation_text(assertion.subject_key)
    if re.search(r"\b(?:professional liability|berufshaftpflicht)\b", source):
        return "professional" in subject and "liability" in subject
    if re.search(r"\b(?:general liability|commercial liability|betriebshaftpflicht)\b", source):
        return any(term in subject for term in ("general", "commercial", "betrieb")) and "liability" in subject
    if re.search(r"\b(?:liability insurance|haftpflichtversicherung|versicherung)\b", source):
        return "liability" in subject or "haftpflicht" in subject
    return "insurance" in subject or "versicherung" in subject


def _controlled_finding_rationale(
    workspace: MVPWorkspace,
    requirement: Requirement,
    *,
    status: AssessmentStatus,
    service_relevance: str,
    delivery_capability: str,
    assertion_ids: list[str],
    reference_ids: list[str],
    checks: list[DeterministicCheck],
    unresolved_items: list[str],
    requirement_lot_unresolved: bool,
    selected_lot_unresolved: bool,
) -> str:
    """Assemble user-facing reasoning from validated records and fixed wording."""
    parts = [f"Source requirement: {requirement.statement}"]
    parts.extend(
        f"Validated source excerpt {quote.source_excerpt_id}: {quote.quote}"
        for quote in requirement.source_quotes
    )
    parts.append(f"Service relevance: {service_relevance}. Delivery capability: {delivery_capability}.")

    assertions = {item.assertion_id: item for item in workspace.assertions}
    evidence_records = {item.evidence_id: item for item in workspace.evidence_records}
    for assertion_id in assertion_ids:
        assertion = assertions[assertion_id]
        value = (
            f"; stated value {assertion.fact.value}"
            if assertion.fact.state == InformationState.PRESENT and assertion.fact.value is not None
            else ""
        )
        parts.append(
            f"Company assertion {assertion_id}: {assertion.statement} "
            f"Information state: {assertion.fact.state.value}{value}; evidence level: {assertion.evidence_level.value}; "
            f"linked evidence: {', '.join(assertion.evidence_ids) if assertion.evidence_ids else 'none'}."
        )
        for evidence_id in assertion.evidence_ids:
            record = evidence_records.get(evidence_id)
            if record is not None:
                parts.append(
                    f"Evidence record {record.evidence_id}: {record.label}; level {record.evidence_level.value}."
                )

    references = {item.project_id: item for item in workspace.reference_inventory.projects}
    for project_id in reference_ids:
        project = references[project_id]
        value = project.contract_value_eur
        value_text = (
            f"{value.value} EUR" if value.state == InformationState.PRESENT and value.value is not None
            else f"{value.state.value}"
        )
        parts.append(
            f"Reference inventory record {project_id}: {project.description} "
            f"Dates {project.start_date or 'unknown'} to {project.end_date or 'unknown'} "
            f"({project.date_completeness.value}); contract value {value_text}; "
            f"recipient type {project.recipient_type}; evidence level {project.evidence_level.value}."
        )

    if requirement.kind == RequirementKind.SERVICE_SCOPE:
        parts.append(
            "Service relevance and proven delivery capability are separate assessments; relevance alone does not establish capacity."
        )
        source = " ".join([requirement.statement, *(quote.quote for quote in requirement.source_quotes)])
        if not re.search(
            r"\b(?:on[- ]call|24\s*[/x-]?\s*7|staffing|team size|team count|support hours|response time|service level|sla|rota|concurrent(?:ly)?)\b",
            source,
            re.IGNORECASE,
        ):
            parts.append(
                "The source does not state staffing, concurrency, service-level, on-call, or support-hours conditions; those details are not treated as unstated tender conditions."
            )
        if (
            requires_explicit_capacity_evidence(requirement)
            and not has_documented_service_capacity(workspace, requirement)
        ):
            parts.append(
                "No documented company evidence establishes delivery capacity for the quantified service scope; "
                "this is a company planning evidence gap, not an additional tender condition."
            )

    if is_reference_record_requirement(requirement, workspace):
        if workspace.reference_inventory.status.value == "partial":
            parts.append(
                "The supplied partial internal inventory is not a record of references submitted for this tender."
            )
        else:
            parts.append("Reference inventory records do not establish which projects will be submitted for this tender.")
        parts.append("Model-selected records are candidates for human comparability review, not a certification of comparability.")

    for check in checks:
        parts.append(f"Deterministic check ({check.outcome}): {check.rationale}")

    if any("insurance" in gap.casefold() or "policy" in gap.casefold() for gap in unresolved_items):
        if any(check.outcome == "supported" for check in checks):
            parts.append(
                "The documented amount meets the numeric insurance threshold, but policy scope or current validity is not established."
            )
    if any(
        assertions[item_id].fact.state == InformationState.EXPLICIT_NEGATIVE
        and assertions[item_id].evidence_level in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
        for item_id in assertion_ids
    ):
        parts.append("The documented negative is an affirmative mismatch, not contradictory company evidence.")

    if requirement_lot_unresolved or selected_lot_unresolved:
        parts.append("The source does not establish this requirement's applicability to the selected lot; no lot-specific conclusion is made.")
    if unresolved_items:
        parts.append("Open evidence or scope questions: " + " ".join(unresolved_items))

    status_text = {
        AssessmentStatus.SUPPORTED_MATCH: "The cited information supports the assessed requirement aspect, subject to human verification.",
        AssessmentStatus.CONFIRMED_GAP: "The assessment identifies documented negative information or a deterministic mismatch; it is not a binding eligibility decision.",
        AssessmentStatus.INSUFFICIENT_EVIDENCE: "The evidence is incomplete; missing information is not treated as evidence of absence.",
        AssessmentStatus.UNCLEAR_REQUIREMENT: "The source meaning or applicability is unresolved, so no definitive conclusion is made.",
    }[status]
    parts.append(f"Status: {status.value}. {status_text} Human review is required.")
    return " ".join(dict.fromkeys(parts))


def build_findings(
    workspace: MVPWorkspace,
    semantic: dict[str, SemanticRequirementAssessment],
    checks_by_requirement: dict[str, list[DeterministicCheck]],
    extraction_diagnostics: list[ExtractionDiagnostic] | None = None,
) -> list[QualificationFinding]:
    assertions = {item.assertion_id: item for item in workspace.assertions}
    references = {item.project_id: item for item in workspace.reference_inventory.projects}
    result: list[QualificationFinding] = []
    for requirement in workspace.requirements:
        sem = semantic[requirement.requirement_id]
        checks = checks_by_requirement.get(requirement.requirement_id, [])
        check_outcomes = [item.outcome for item in checks]
        reference_record_requirement = is_reference_record_requirement(requirement, workspace)
        formal_requirement = requirement.kind in {
            RequirementKind.ELIGIBILITY,
            RequirementKind.SELECTION_CRITERION,
            RequirementKind.SUBMISSION_CONDITION,
        }
        formal_applicability_relevant = formal_requirement
        if formal_requirement:
            requirement_tokens = _concept_tokens(requirement.statement)
            eligible_assertion_ids, _ = semantic_candidate_ids(workspace, requirement)
            source_text = _obligation_text(" ".join([
                requirement.statement,
                *(quote.quote for quote in requirement.source_quotes),
            ]))
            documented_v2_policy_details = []
            if (
                workspace.company_knowledge_identity is not None
                and workspace.company_knowledge_identity.version == "v2"
                and re.search(r"\b(?:professional liability|berufshaftpflicht)\b", source_text)
            ):
                evidence_records = {item.evidence_id: item for item in workspace.evidence_records}
                policy_detail_subjects = {
                    "formal.professional_liability_covered_activities",
                    "formal.professional_liability_coverage_basis",
                    "formal.professional_liability_valid_from",
                    "formal.professional_liability_valid_to",
                    "formal.professional_liability_annual_aggregate_eur",
                    "formal.professional_liability_renewal_confirmed",
                }
                documented_v2_policy_details = [
                    assertion.assertion_id
                    for assertion in workspace.assertions
                    if assertion.assertion_id in eligible_assertion_ids
                    and assertion.subject_key.casefold() in policy_detail_subjects
                    and assertion.fact.state == InformationState.PRESENT
                    and assertion.evidence_level in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
                    and any(
                        evidence_records.get(evidence_id) is not None
                        and evidence_records[evidence_id].kind.value == "insurance_record"
                        and evidence_records[evidence_id].evidence_level
                        in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
                        for evidence_id in assertion.evidence_ids
                    )
                ]
            documented_negative_ids = [
                assertion.assertion_id for assertion in workspace.assertions
                if assertion.assertion_id in eligible_assertion_ids
                and assertion.fact.state == InformationState.EXPLICIT_NEGATIVE
                and assertion.evidence_level in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
                and bool(_concept_tokens(assertion.subject_key) & requirement_tokens)
            ]
            historical_gap_ids = historical_reporting_gap_assertion_ids(workspace, requirement)
            relevant_ids = list(dict.fromkeys([
                *(
                    assertion_id
                    for assertion_id in [
                        *sem.relevant_assertion_ids,
                        *sem.supporting_assertion_ids,
                        *sem.unresolved_company_assertion_ids,
                    ]
                    if assertion_id in eligible_assertion_ids
                ),
                *(assertion_id for check in checks for assertion_id in check.company_assertion_ids),
                *documented_negative_ids,
                *documented_v2_policy_details,
                *historical_gap_ids,
            ]))
        elif reference_record_requirement:
            relevant_ids = []
        else:
            relevant_ids = list(dict.fromkeys([
                *sem.relevant_assertion_ids,
                *(assertion_id for check in checks for assertion_id in check.company_assertion_ids),
                *service_readiness_assertion_ids(workspace, requirement),
                *(
                    assertion.assertion_id for assertion in workspace.assertions
                    if requires_explicit_capacity_evidence(requirement)
                    and assertion.subject_key.casefold().startswith("service.")
                    and "capacity" in assertion.subject_key.casefold()
                ),
            ]))
        if reference_record_requirement:
            # Formal reference evidence is represented by the reference
            # inventory. Unrelated company assertions must not be attached to
            # reference requirements merely because the model listed their IDs.
            relevant_ids = []
        explicit_negative_ids = [
            item_id for item_id in relevant_ids
            if assertions[item_id].fact.state == InformationState.EXPLICIT_NEGATIVE
            and assertions[item_id].evidence_level in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
            and bool(_concept_tokens(assertions[item_id].subject_key) & _concept_tokens(requirement.statement))
        ]
        reference_evidence_ids = (
            [] if requirement.kind == RequirementKind.SERVICE_SCOPE else [
                evidence_id
                for project_id in sem.comparable_reference_project_ids
                for evidence_id in references[project_id].evidence_ids
            ]
        )
        linked_evidence_ids = list(dict.fromkeys([
            *(evidence_id for assertion_id in relevant_ids for evidence_id in assertions[assertion_id].evidence_ids),
            *reference_evidence_ids,
            *(evidence_id for check in checks for evidence_id in check.evidence_ids),
        ]))
        supporting_assertion_ids = (
            list(dict.fromkeys([
                *(
                    assertion_id for assertion_id in sem.supporting_assertion_ids
                    if assertion_id in relevant_ids
                    and (
                        not formal_requirement
                        or _formal_assertion_support_is_adequate(workspace, requirement, assertion_id)
                    )
                ),
                *(
                    assertion_id for assertion_id in service_readiness_assertion_ids(workspace, requirement)
                    if has_documented_service_readiness(workspace, requirement)
                ),
            ]))
            if not reference_record_requirement
            else []
        )
        supporting_check_ids = []
        for check in checks:
            if check.outcome == "supported":
                supporting_check_ids.append(check.constraint_id)
            elif check.outcome == "confirmed_gap":
                source_text = _obligation_text(" ".join([
                    requirement.statement,
                    *(quote.quote for quote in requirement.source_quotes),
                ]))
                insurance_check = bool(re.search(
                    r"\b(?:insurance|versicherung|haftpflicht|liability)\b", source_text
                ))
                if not insurance_check or _insurance_threshold_mismatch_is_comparable(
                    workspace, requirement, check
                ):
                    supporting_check_ids.append(check.constraint_id)
        supporting_evidence_ids = list(dict.fromkeys([
            *(
                evidence_id
                for assertion_id in supporting_assertion_ids
                for evidence_id in assertions[assertion_id].evidence_ids
            ),
            *(
                evidence_id
                for project_id in sem.supporting_reference_project_ids
                if project_id in references and requirement.kind != RequirementKind.SERVICE_SCOPE
                for evidence_id in references[project_id].evidence_ids
            ),
            *(
                evidence_id for check in checks
                if check.constraint_id in supporting_check_ids
                for evidence_id in check.evidence_ids
            ),
            *(
                evidence_id
                for assertion_id in explicit_negative_ids if assertion_id in assertions
                for evidence_id in assertions[assertion_id].evidence_ids
            ),
        ]))
        evidence_ids = linked_evidence_ids
        reference_ids = list(dict.fromkeys([
            *sem.comparable_reference_project_ids,
            *(project_id for check in checks for project_id in check.reference_project_ids),
        ]))
        company_gaps = _assertion_gaps(
            workspace,
            list(dict.fromkeys([
                *([] if reference_record_requirement or formal_requirement else sem.unresolved_company_assertion_ids),
                *relevant_ids,
            ])),
        )
        company_gaps.extend(
            unresolved_service_readiness_assertion_ids(workspace, requirement)
        )
        if formal_requirement and _requires_documentary_evidence(requirement):
            company_gaps.extend(
                assertion_id for assertion_id in relevant_ids
                if not _formal_assertion_support_is_adequate(workspace, requirement, assertion_id)
                and assertions[assertion_id].fact.state in {
                    InformationState.PRESENT,
                    InformationState.EXPLICIT_NEGATIVE,
                }
            )
        if formal_requirement and _is_future_registration_requirement(requirement):
            company_gaps.extend(
                assertion_id for assertion_id in relevant_ids
                if assertions[assertion_id].fact.state == InformationState.PRESENT
                and assertion_id not in company_gaps
            )
        company_gaps = list(dict.fromkeys(company_gaps))
        company_gaps = _service_gaps_blocked_by_source(workspace, requirement, company_gaps)
        requirement_lot_unresolved = requirement.lot_applicability.status in {
            LotApplicabilityStatus.UNMAPPED,
            LotApplicabilityStatus.UNKNOWN,
        }
        selected_lot_unresolved = (
            requirement.lot_applicability.status == LotApplicabilityStatus.CONFIRMED
            and (
                workspace.tender.lot_applicability.status != LotApplicabilityStatus.CONFIRMED
                or workspace.tender.lot_applicability.lot_id != requirement.lot_applicability.lot_id
            )
        )
        requirement_diagnostics = [
            item for item in (extraction_diagnostics or [])
            if item.requirement_id == requirement.requirement_id
        ]
        blocking_diagnostics = [item for item in requirement_diagnostics if item.blocks_supported_conclusion]
        formal_evidence_adequate = _formal_support_is_adequate(
            workspace, requirement, relevant_ids, sem.comparable_reference_project_ids
        )
        reference_metadata_gaps = _reference_metadata_gaps(
            workspace, requirement, sem.comparable_reference_project_ids
        )
        blocking_company_gaps = company_gaps
        insurance_policy_gaps = _insurance_policy_gaps(
            workspace, requirement, relevant_ids
        )
        service_capacity_gap = (
            requires_explicit_capacity_evidence(requirement)
            and not has_documented_service_capacity(workspace, requirement)
        )
        service_readiness_gap = bool(
            service_readiness_assertion_ids(workspace, requirement)
            and not has_documented_service_readiness(workspace, requirement)
        )
        unresolved_evidence = bool(
            blocking_company_gaps or reference_metadata_gaps or insurance_policy_gaps
        ) or service_capacity_gap or service_readiness_gap or (
            not formal_requirement
            and sem.delivery_capability in {"insufficient_evidence", "contradictory", "unclear"}
        ) or not formal_evidence_adequate
        has_unresolved_check = any(outcome in {"insufficient_evidence", "not_evaluated"} for outcome in check_outcomes)
        mandatory_applicability_unresolved = formal_applicability_relevant and requirement.mandatory is None
        source_text = _obligation_text(" ".join([
            requirement.statement,
            *(quote.quote for quote in requirement.source_quotes),
        ]))
        is_insurance_requirement = bool(re.search(
            r"\b(?:insurance|versicherung|haftpflicht|liability)\b", source_text
        ))
        confirmed_check_outcomes = [
            check for check in checks
            if check.outcome == "confirmed_gap"
            and (
                not is_insurance_requirement
                or _insurance_threshold_mismatch_is_comparable(workspace, requirement, check)
            )
        ]
        if blocking_diagnostics:
            conditional_company_status = AssessmentStatus.INSUFFICIENT_EVIDENCE
            status = conditional_company_status
        elif confirmed_check_outcomes:
            conditional_company_status = AssessmentStatus.CONFIRMED_GAP
            status = conditional_company_status
        elif explicit_negative_ids and not company_gaps:
            conditional_company_status = AssessmentStatus.CONFIRMED_GAP
            status = conditional_company_status
        elif blocking_company_gaps or insurance_policy_gaps or service_capacity_gap or service_readiness_gap:
            conditional_company_status = AssessmentStatus.INSUFFICIENT_EVIDENCE
            status = conditional_company_status
        elif has_unresolved_check:
            conditional_company_status = AssessmentStatus.INSUFFICIENT_EVIDENCE
            status = conditional_company_status
        elif unresolved_evidence:
            conditional_company_status = AssessmentStatus.INSUFFICIENT_EVIDENCE
            status = conditional_company_status
        elif checks and all(outcome == "supported" for outcome in check_outcomes):
            conditional_company_status = AssessmentStatus.SUPPORTED_MATCH
            status = conditional_company_status
        else:
            explicit_negative = [
                assertions[item_id]
                for item_id in relevant_ids
                if assertions[item_id].fact.state == InformationState.EXPLICIT_NEGATIVE
                and assertions[item_id].evidence_level in {EvidenceLevel.DOCUMENTED, EvidenceLevel.VERIFIED}
            ]
            has_contradiction_or_gap = bool(blocking_company_gaps)
            has_supporting_assertion = any(
                assertions[item_id].fact.state in {InformationState.PRESENT, InformationState.EXPLICIT_NEGATIVE}
                and assertions[item_id].evidence_level != EvidenceLevel.NOT_PROVIDED
                for item_id in relevant_ids
            )
            if explicit_negative:
                conditional_company_status = AssessmentStatus.CONFIRMED_GAP
            elif has_contradiction_or_gap or sem.delivery_capability in {
                "insufficient_evidence",
                "contradictory",
                "unclear",
            }:
                conditional_company_status = AssessmentStatus.INSUFFICIENT_EVIDENCE
            elif (
                sem.delivery_capability == "supported"
                and has_supporting_assertion
                and (
                    requirement.kind != RequirementKind.SERVICE_SCOPE
                    or sem.service_relevance in {"direct", "partial"}
                )
            ):
                conditional_company_status = AssessmentStatus.SUPPORTED_MATCH
            else:
                conditional_company_status = AssessmentStatus.INSUFFICIENT_EVIDENCE

        applicability_unresolved = (
            requirement_lot_unresolved or selected_lot_unresolved or mandatory_applicability_unresolved
        )
        if sem.requirement_interpretation == "unclear":
            status = AssessmentStatus.UNCLEAR_REQUIREMENT
            independently_grounded_company_result = bool(
                formal_requirement and (confirmed_check_outcomes or explicit_negative_ids)
            )
            if not applicability_unresolved or not independently_grounded_company_result:
                conditional_company_status = None
        elif applicability_unresolved:
            status = AssessmentStatus.UNCLEAR_REQUIREMENT
        else:
            status = conditional_company_status
            conditional_company_status = None

        unresolved = list(dict.fromkeys([
            *(assertions[item_id].statement for item_id in company_gaps),
            *(["The semantic comparison identified potentially conflicting company statements; both records are retained for human review."] if sem.delivery_capability == "contradictory" else []),
            *reference_metadata_gaps,
            *insurance_policy_gaps,
            *(check.rationale for check in checks if check.outcome in {"insufficient_evidence", "not_evaluated"}),
            *(
                item.detail for item in requirement_diagnostics
                if item.invariant_id != "EXTRACTION_CONSTRAINT_SOURCE_SPAN_RECOVERED"
            ),
        ]))
        if requirement_lot_unresolved or selected_lot_unresolved:
            unresolved.append("Requirement-to-lot applicability is unresolved in the supplied source.")
        if mandatory_applicability_unresolved:
            unresolved.append("The supplied source does not establish whether this formal condition is mandatory or optional; it is not treated as optional or supported.")
        if conditional_company_status is not None:
            unresolved.append(
                f"Conditional company-side assessment if this requirement applies: {conditional_company_status.value}; this does not resolve requirement applicability."
            )
        if requirement.kind == RequirementKind.SUBMISSION_CONDITION:
            unresolved.append("A document submission obligation does not establish that the underlying substantive qualification is met.")
        if not evidence_ids and status != AssessmentStatus.UNCLEAR_REQUIREMENT:
            unresolved.append("No linked company evidence was identified for this requirement.")
        if requirement.kind == RequirementKind.SERVICE_SCOPE:
            source = " ".join([requirement.statement, *(quote.quote for quote in requirement.source_quotes)])
            if not re.search(
                r"\b(?:on[- ]call|24\s*[/x-]?\s*7|staffing|team size|team count|support hours|response time|service level|sla|rota|concurrent(?:ly)?)\b",
                source,
                re.IGNORECASE,
            ):
                unresolved.append(
                    "The source does not state staffing, concurrency, service-level, on-call, or support-hours conditions; none are treated as tender requirements."
                )
            if service_capacity_gap:
                unresolved.append(
                    "No documented company evidence establishes delivery capacity for the quantified service scope."
                )
            if service_readiness_gap:
                unresolved.append(
                    "Documented portfolio evidence supports service relevance but does not establish readiness to take on this specific work. Review of detailed specifications and an appropriate tender-specific resource allocation remain open; this internal readiness gap is not an additional tender qualification criterion."
                )
        if reference_record_requirement:
            unresolved.append(
                "The supplied reference inventory is not a record of which projects will be submitted for this tender."
            )
        service_relevance = (
            sem.service_relevance
            if requirement.kind == RequirementKind.SERVICE_SCOPE or reference_record_requirement
            else "not_applicable"
        )
        if formal_requirement:
            if explicit_negative_ids or AssessmentStatus.CONFIRMED_GAP.value in check_outcomes:
                delivery_capability = "documented_mismatch"
            elif insurance_policy_gaps or has_unresolved_check or not formal_evidence_adequate:
                delivery_capability = "insufficient_evidence"
            elif checks and all(outcome == "supported" for outcome in check_outcomes):
                delivery_capability = "supported"
            else:
                delivery_capability = "insufficient_evidence"
        elif service_capacity_gap or service_readiness_gap:
            delivery_capability = "insufficient_evidence"
        else:
            delivery_capability = sem.delivery_capability
        rationale = _controlled_finding_rationale(
            workspace,
            requirement,
            status=status,
            service_relevance=service_relevance,
            delivery_capability=delivery_capability,
            assertion_ids=relevant_ids,
            reference_ids=reference_ids,
            checks=checks,
            unresolved_items=list(dict.fromkeys(unresolved)),
            requirement_lot_unresolved=requirement_lot_unresolved,
            selected_lot_unresolved=selected_lot_unresolved,
        )
        if conditional_company_status is not None:
            rationale += (
                f" Conditional company-side assessment if applicable: {conditional_company_status.value}. "
                "This is not an overall eligibility conclusion."
            )

        result.append(
            QualificationFinding(
                finding_id=stable_id("FIND", requirement.requirement_id),
                requirement_id=requirement.requirement_id,
                requirement=requirement.statement,
                requirement_kind=requirement.kind,
                lot_applicability=requirement.lot_applicability,
                status=status,
                conditional_company_status=conditional_company_status,
                rationale=rationale,
                service_relevance=service_relevance,
                delivery_capability=delivery_capability,
                source_excerpt_ids=requirement.source_excerpt_ids,
                source_quotes=[
                    {
                        "source_excerpt_id": quote.source_excerpt_id,
                        "quote": quote.quote,
                        "source_unit_id": quote.source_unit_id,
                    }
                    for quote in requirement.source_quotes
                ],
                company_assertion_ids=relevant_ids,
                linked_evidence_ids=linked_evidence_ids,
                supporting_evidence_ids=supporting_evidence_ids,
                evidence_ids=evidence_ids,
                reference_project_ids=reference_ids,
                service_reference_candidate_ids=sem.service_reference_candidate_ids,
                concurrent_gap_assertion_ids=company_gaps,
                deterministic_checks=checks,
                unresolved_items=list(dict.fromkeys(unresolved)),
                human_review_required=True,
            )
        )
    return result


def success_result(
    workspace: MVPWorkspace,
    requirements: NormalizedRequirementExtractionOutput,
    findings: list[QualificationFinding],
    model_calls: list[ModelCallMetrics],
    provider_model: str,
    extraction_diagnostics: list[ExtractionDiagnostic] | None = None,
    semantic_normalizations: list[SemanticNormalization] | None = None,
    semantic_recovery_attempted: bool = False,
    semantic_recovery_succeeded: bool | None = None,
    semantic_recovery_diagnostics: list[ValidationDiagnostic] | None = None,
) -> QualificationResult:
    limitations = [
        "The synthetic fixture does not contain a complete tender dossier or linked tender documents.",
        "LLM extraction and semantic relevance are not proof of source completeness or factual truth.",
        "Reference comparability, document authenticity, legal meaning, and formal eligibility require human review.",
        "An incomplete reference inventory cannot establish absence of qualifying projects.",
        "No aggregate eligibility score or autonomous bid/no-bid decision is produced.",
    ]
    if extraction_diagnostics:
        limitations.extend(dict.fromkeys(item.detail for item in extraction_diagnostics))
    if not requirements.requirements:
        limitations.append(
            "No qualification requirements were identified from the supplied material; an empty assessment is not evidence of tender eligibility."
        )
    return QualificationResult(
        execution_status="completed",
        workflow_version="round2-mvp-qualification-0.1",
        tender_id=workspace.tender.tender_id,
        notice_id=workspace.tender.notice_id,
        company_knowledge_identity=workspace.company_knowledge_identity,
        assessment_identity=workspace.assessment_identity,
        requested_model=provider_model,
        assessment_reference_date=workspace.assessment_reference_date.isoformat() if workspace.assessment_reference_date else None,
        deadline_assessment=assess_deadline(workspace),
        extracted_requirements=requirements.requirements,
        extraction_diagnostics=extraction_diagnostics or [],
        semantic_normalizations=semantic_normalizations or [],
        semantic_recovery_attempted=semantic_recovery_attempted,
        semantic_recovery_succeeded=semantic_recovery_succeeded,
        semantic_recovery_diagnostics=semantic_recovery_diagnostics or [],
        findings=findings,
        model_calls=model_calls,
        limitations=limitations,
        human_review_required=True,
    )
