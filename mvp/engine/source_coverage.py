"""Deterministic checks for provenance and material extraction coverage."""

from __future__ import annotations

from typing import Any

from ..models import MVPWorkspace
from .rules import (
    EngineValidationError,
    _explicit_nonrequired_only_clause,
    _explicit_source_obligation_markers,
    normalize_text,
)
from .schemas import ExtractionDiagnostic, ValidationDiagnostic
from .source_units import (
    SourceUnit,
    heading_context_for_quote,
    matching_source_unit_indexes,
    source_unit_identifier,
    split_source_units,
)


class ExtractionCoverageError(ValueError):
    """Source extraction coverage is incomplete or omits a material unit."""

    def __init__(self, diagnostics: list[ValidationDiagnostic]) -> None:
        super().__init__("Selection-criterion extraction coverage is incomplete.")
        self.diagnostics = diagnostics


_SELECTION_FIELDS = {"selection-criterion-description-lot"}
_SERVICE_DESCRIPTION_FIELDS = {"description-proc", "description-lot", "lot_service_description"}


def _is_selection_criterion_excerpt(excerpt: Any) -> bool:
    fields = set(excerpt.coverage.available_fields)
    return bool(_SELECTION_FIELDS & fields) or any(
        field.startswith("selection_criterion:") for field in fields
    )


def _is_service_description_excerpt(excerpt: Any) -> bool:
    return bool(_SERVICE_DESCRIPTION_FIELDS & set(excerpt.coverage.available_fields))


def _quotes_cover_units(
    excerpt_id: str,
    units: list[SourceUnit],
    quotes: list[Any],
) -> tuple[set[int], list[str]]:
    covered: set[int] = set()
    for quote in quotes:
        source_unit_id = getattr(quote, "source_unit_id", None)
        if source_unit_id is not None:
            matches = {
                index for index, unit in enumerate(units)
                if source_unit_identifier(excerpt_id, index, unit) == source_unit_id
                and quote.quote == unit.text
            }
            if not matches:
                continue
        else:
            matches = matching_source_unit_indexes(quote.quote, units)
        # One source quotation can preserve provenance for several clauses, but
        # does not prove those clauses were separately normalized for assessment.
        if len(matches) == 1:
            covered.update(matches)
    known_ids = {
        source_unit_identifier(excerpt_id, index, unit)
        for index, unit in enumerate(units)
    }
    invalid_ids = [
        quote.source_unit_id for quote in quotes
        if quote.source_unit_id is not None and quote.source_unit_id not in known_ids
    ]
    return covered, invalid_ids


def validate_selection_criterion_coverage(workspace: MVPWorkspace) -> list[ExtractionDiagnostic]:
    """Require each material selection-source unit to have a focused quote.

    Exact source-text and excerpt-ID provenance are validated during extraction
    materialization. Here, structural headings are associated as context, while
    a broad multi-clause quote cannot satisfy coverage by itself.
    """
    quotes_by_source: dict[str, list[Any]] = {}
    for requirement in workspace.requirements:
        for quote in requirement.source_quotes:
            quotes_by_source.setdefault(quote.source_excerpt_id, []).append(quote)

    diagnostics: list[ValidationDiagnostic] = []
    explicit_nonrequirements: list[ExtractionDiagnostic] = []
    for excerpt_index, excerpt in enumerate(workspace.tender.source_excerpts):
        if not _is_selection_criterion_excerpt(excerpt):
            continue
        units = split_source_units(excerpt.text)
        source_quotes = quotes_by_source.get(excerpt.excerpt_id, [])
        covered, invalid_unit_ids = _quotes_cover_units(excerpt.excerpt_id, units, source_quotes)
        for unit_id in invalid_unit_ids:
            diagnostics.append(ValidationDiagnostic(
                invariant_id="EXTRACTION_SOURCE_UNIT_REFERENCE_INVALID",
                field_path=f"tender.source_excerpts[{excerpt_index}].source_unit_id",
                error_type="ExtractionCoverageError",
                detail="A stored source-unit identifier does not match a unit in its referenced excerpt.",
                source_excerpt_id=excerpt.excerpt_id,
                source_unit_id=unit_id,
            ))
        for unit_index in range(len(units)):
            if unit_index not in covered:
                unit = units[unit_index]
                unit_id = source_unit_identifier(excerpt.excerpt_id, unit_index, unit)
                if _explicit_nonrequired_only_clause(unit.text):
                    explicit_nonrequirements.append(ExtractionDiagnostic(
                        invariant_id="EXTRACTION_OPTIONAL_SOURCE_UNIT_RETAINED",
                        cause_invariant_id="SOURCE_UNIT_EXPLICITLY_NOT_REQUIRED",
                        field_path=f"tender.source_excerpts[{excerpt_index}].source_units[{unit_index}]",
                        detail="This source unit explicitly says the condition is not required; it is retained as a nonrequirement and is not converted into a qualification obligation.",
                        source_excerpt_id=excerpt.excerpt_id,
                        source_unit_id=unit_id,
                        blocks_supported_conclusion=False,
                    ))
                    continue
                diagnostics.append(ValidationDiagnostic(
                    invariant_id="EXTRACTION_COVERAGE_SELECTION_CLAUSE_OMITTED",
                    field_path=f"tender.source_excerpts[{excerpt_index}].unit[{unit_index}]",
                    error_type="ExtractionCoverageError",
                    detail="A material source clause has no focused extracted quote; contextual headings are not treated as obligations.",
                    source_excerpt_id=excerpt.excerpt_id,
                    source_unit_id=unit_id,
                ))

    # Explicitly modal delivery obligations in service descriptions must be
    # linked to at least one assessment unit. Contextual quantities and dates
    # are not treated as obligations by this deterministic guard.
    for excerpt_index, excerpt in enumerate(workspace.tender.source_excerpts):
        if not _is_service_description_excerpt(excerpt):
            continue
        units = split_source_units(excerpt.text)
        source_quotes = quotes_by_source.get(excerpt.excerpt_id, [])
        covered, invalid_unit_ids = _quotes_cover_units(excerpt.excerpt_id, units, source_quotes)
        for unit_id in invalid_unit_ids:
            diagnostics.append(ValidationDiagnostic(
                invariant_id="EXTRACTION_SOURCE_UNIT_REFERENCE_INVALID",
                field_path=f"tender.source_excerpts[{excerpt_index}].source_unit_id",
                error_type="ExtractionCoverageError",
                detail="A stored source-unit identifier does not match a unit in its referenced excerpt.",
                source_excerpt_id=excerpt.excerpt_id,
                source_unit_id=unit_id,
            ))
        for unit_index, unit in enumerate(units):
            mandatory, _ = _explicit_source_obligation_markers(unit.text)
            if mandatory and unit_index not in covered:
                diagnostics.append(ValidationDiagnostic(
                    invariant_id="EXTRACTION_COVERAGE_SERVICE_OBLIGATION_OMITTED",
                    field_path=f"tender.source_excerpts[{excerpt_index}].unit[{unit_index}]",
                    error_type="ExtractionCoverageError",
                    detail="An explicitly modal service delivery obligation has no linked assessment unit.",
                    source_excerpt_id=excerpt.excerpt_id,
                source_unit_id=source_unit_identifier(excerpt.excerpt_id, unit_index, unit),
                ))
    if diagnostics:
        raise ExtractionCoverageError(diagnostics)
    return explicit_nonrequirements


def validate_empty_extraction_coverage(workspace: MVPWorkspace) -> list[ExtractionDiagnostic]:
    """Accept zero requirements only with complete coverage and no explicit obligations.

    Selection-criterion coverage is checked separately. This guard extends the
    same conservative obligation check to all supplied excerpts and refuses an
    empty assessment when source coverage is partial, unknown, or unreviewed.
    """
    if workspace.requirements:
        return []

    issues: list[ValidationDiagnostic] = []
    if workspace.tender.source_coverage.status.value != "complete" or (
        workspace.tender.source_coverage.missing_fields
        or workspace.tender.source_coverage.not_reviewed_sections
        or not workspace.tender.source_coverage.available_fields
    ):
        issues.append(ValidationDiagnostic(
            invariant_id="EXTRACTION_EMPTY_RESULT_SOURCE_COVERAGE_INCOMPLETE",
            field_path="tender.source_coverage",
            error_type="ExtractionCoverageError",
            detail="An empty extraction cannot be accepted when tender source coverage is incomplete or unknown.",
        ))

    nonrequirement_diagnostics: list[ExtractionDiagnostic] = []
    for excerpt_index, excerpt in enumerate(workspace.tender.source_excerpts):
        if excerpt.coverage.status.value != "complete" or (
            excerpt.coverage.missing_fields or excerpt.coverage.not_reviewed_sections
            or not excerpt.coverage.available_fields
        ):
            issues.append(ValidationDiagnostic(
                invariant_id="EXTRACTION_EMPTY_RESULT_SOURCE_COVERAGE_INCOMPLETE",
                field_path=f"tender.source_excerpts[{excerpt_index}].coverage",
                error_type="ExtractionCoverageError",
                detail="An empty extraction cannot be accepted when an excerpt is partial, unknown, or unreviewed.",
                source_excerpt_id=excerpt.excerpt_id,
            ))

        for unit_index, unit in enumerate(split_source_units(excerpt.text)):
            unit_id = source_unit_identifier(excerpt.excerpt_id, unit_index, unit)
            if _explicit_nonrequired_only_clause(unit.text):
                nonrequirement_diagnostics.append(ExtractionDiagnostic(
                    invariant_id="EXTRACTION_OPTIONAL_SOURCE_UNIT_RETAINED",
                    cause_invariant_id="SOURCE_UNIT_EXPLICITLY_NOT_REQUIRED",
                    field_path=f"tender.source_excerpts[{excerpt_index}].source_units[{unit_index}]",
                    detail="This source unit explicitly says the condition is not required; it is retained as a nonrequirement and is not converted into a qualification obligation.",
                    source_excerpt_id=excerpt.excerpt_id,
                    source_unit_id=unit_id,
                    blocks_supported_conclusion=False,
                ))
                continue

            mandatory, _ = _explicit_source_obligation_markers(unit.text)
            if mandatory:
                issues.append(ValidationDiagnostic(
                    invariant_id="EXTRACTION_EMPTY_RESULT_MATERIAL_OBLIGATION",
                    field_path=f"tender.source_excerpts[{excerpt_index}].source_units[{unit_index}]",
                    error_type="ExtractionCoverageError",
                    detail="An explicit source obligation has no extracted assessment requirement.",
                    source_excerpt_id=excerpt.excerpt_id,
                    source_unit_id=unit_id,
                ))

    if issues:
        raise ExtractionCoverageError(issues)

    # Keep one diagnostic per source unit even when the selection-criterion
    # validator already retained the same explicitly non-required clause.
    unique_nonrequirements = {
        (item.source_excerpt_id, item.source_unit_id): item
        for item in nonrequirement_diagnostics
    }
    unique_nonrequirements[(None, None)] = ExtractionDiagnostic(
        invariant_id="EXTRACTION_EMPTY_RESULT_HUMAN_REVIEW_REQUIRED",
        cause_invariant_id="EXTRACTION_ZERO_REQUIREMENTS_WITH_COMPLETE_COVERAGE",
        field_path="requirements",
        detail="No qualification requirements were identified from completely covered supplied material. This is not evidence of eligibility and requires human review of the source scope.",
        blocks_supported_conclusion=True,
    )
    return list(unique_nonrequirements.values())


def validate_final_source_integrity(workspace: MVPWorkspace, result: Any) -> None:
    """Require result quotations to resolve to their exact deterministic source units.

    Whitespace normalization performed while splitting a source into units is
    part of that unit's definition. This check then requires exact Unicode text
    and the source-unit ID derived from that same text. Diagnostics retain IDs
    and paths only; source quotations are never copied into error details.
    """
    excerpts = {item.excerpt_id: item for item in workspace.tender.source_excerpts}
    units_by_excerpt = {
        excerpt_id: [
            (source_unit_identifier(excerpt_id, index, unit), unit.text)
            for index, unit in enumerate(split_source_units(excerpt.text))
        ]
        for excerpt_id, excerpt in excerpts.items()
    }
    issues: list[ValidationDiagnostic] = []

    def check_quotes(records: list[Any], collection_path: str) -> None:
        for record_index, record in enumerate(records):
            requirement_id = getattr(record, "requirement_id", None)
            quotes = getattr(record, "source_quotes", [])
            for quote_index, quote in enumerate(quotes):
                path = f"{collection_path}[{record_index}].source_quotes[{quote_index}]"
                excerpt_id = quote.source_excerpt_id
                unit_id = quote.source_unit_id
                base = {
                    "field_path": f"{path}.source_unit_id",
                    "error_type": "SourceIntegrityError",
                    "source_excerpt_id": excerpt_id,
                    "source_unit_id": unit_id,
                    "requirement_id": requirement_id,
                }
                if excerpt_id not in excerpts:
                    issues.append(ValidationDiagnostic(
                        invariant_id="RESULT_SOURCE_EXCERPT_EXISTS",
                        detail="A result quotation refers to an unavailable source excerpt.",
                        **base,
                    ))
                    continue
                if not unit_id:
                    issues.append(ValidationDiagnostic(
                        invariant_id="RESULT_SOURCE_UNIT_ID_REQUIRED",
                        detail="A completed result quotation must include its deterministic source-unit identifier.",
                        **base,
                    ))
                    continue
                matches = [
                    text for candidate_id, text in units_by_excerpt[excerpt_id]
                    if candidate_id == unit_id
                ]
                if len(matches) != 1:
                    issues.append(ValidationDiagnostic(
                        invariant_id="RESULT_SOURCE_UNIT_ID_EXISTS",
                        detail="A result source-unit identifier does not resolve uniquely in its stated excerpt.",
                        **base,
                    ))
                elif quote.quote != matches[0]:
                    issues.append(ValidationDiagnostic(
                        invariant_id="RESULT_SOURCE_QUOTE_EXACT",
                        field_path=f"{path}.quote",
                        error_type="SourceIntegrityError",
                        detail="A completed result quotation differs from its exact source unit.",
                        source_excerpt_id=excerpt_id,
                        source_unit_id=unit_id,
                        requirement_id=requirement_id,
                    ))

    check_quotes(result.extracted_requirements, "extracted_requirements")
    check_quotes(result.findings, "findings")
    for finding_index, finding in enumerate(result.findings):
        quoted_sources = {item.source_excerpt_id for item in finding.source_quotes}
        if quoted_sources != set(finding.source_excerpt_ids):
            issues.append(ValidationDiagnostic(
                invariant_id="RESULT_SOURCE_EXCERPT_LINKS_MATCH_QUOTES",
                field_path=f"findings[{finding_index}].source_excerpt_ids",
                error_type="SourceIntegrityError",
                detail="Finding source excerpt links do not match its validated quotation provenance.",
                requirement_id=finding.requirement_id,
            ))
    if issues:
        raise EngineValidationError(
            "The completed result failed exact source-integrity validation.",
            invariant_id="RESULT_SOURCE_INTEGRITY",
            field_path="result",
            diagnostics=issues,
        )
