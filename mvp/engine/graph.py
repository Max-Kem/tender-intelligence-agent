"""Bounded LangGraph qualification flow with two injectable model stages."""

from __future__ import annotations

from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith.run_helpers import tracing_context
from pydantic import ValidationError

from ..models import MVPWorkspace
from .provider import ModelCall, ModelProviderError, QualificationProvider
from .diagnostics import safe_validation_diagnostics
from .rules import (
    EngineValidationError,
    assess_deadline,
    build_findings,
    evaluate_deterministic_checks,
    materialize_normalized_requirements,
    normalize_and_materialize_extraction,
    normalized_extraction_from_workspace,
    normalize_semantic_relationships,
    parse_extraction_response_compat,
    success_result,
)
from .semantic_contract import canonical_semantic_requirement_ids
from .schemas import (
    ModelCallMetrics,
    QualificationError,
    QualificationResult,
    RequirementExtractionOutput,
    NormalizedRequirementExtractionOutput,
    ExtractionDiagnostic,
    SemanticModelAssessmentOutput,
    SemanticAssessmentOutput,
    ValidationDiagnostic,
)
from .source_coverage import (
    ExtractionCoverageError,
    validate_final_source_integrity,
    validate_empty_extraction_coverage,
    validate_selection_criterion_coverage,
)


class QualificationState(TypedDict, total=False):
    workspace: MVPWorkspace | dict[str, Any]
    validated_workspace: MVPWorkspace
    extracted_workspace: MVPWorkspace
    extraction: NormalizedRequirementExtractionOutput
    extraction_diagnostics: list[ExtractionDiagnostic]
    semantic_normalizations: list[Any]
    semantic_recovery_attempted: bool
    semantic_recovery_succeeded: bool | None
    semantic_recovery_diagnostics: list[ValidationDiagnostic]
    semantic: dict[str, Any]
    deterministic_checks: dict[str, Any]
    model_calls: list[ModelCallMetrics]
    error_code: str
    error_type: str
    error_stage: str
    error_issues: list[ValidationDiagnostic]
    result: QualificationResult


def _call_output(call: ModelCall, output_type: type[Any]) -> Any:
    payload = call.output.model_dump(mode="python") if hasattr(call.output, "model_dump") else call.output
    return output_type.model_validate(payload)


def _append_metrics(state: QualificationState, metrics: ModelCallMetrics) -> list[ModelCallMetrics]:
    return [*state.get("model_calls", []), metrics]


def _capture_workspace_is_synthetic(workspace: MVPWorkspace) -> bool:
    return (
        workspace.data_classification == "synthetic"
        and workspace.company.synthetic
        and all(item.synthetic for item in workspace.evidence_records)
        and all(item.synthetic for item in workspace.reference_inventory.projects)
        and all(
            item.provenance.source_kind.value == "synthetic_fixture"
            for item in workspace.tender.source_excerpts
        )
    )


def _safe_error(
    code: str,
    error_type: str,
    stage: str,
    validation_issues: list[ValidationDiagnostic] | None = None,
    semantic_recovery_attempted: bool = False,
) -> dict[str, Any]:
    details = {
        "input_validation_error": "Tender or company input failed validation; no assessment was produced.",
        "unsupported_session_state": "Existing assessment sessions are not yet supported by this engine stage.",
        "invalid_model_response": "A model response failed schema, source, or relationship validation; no finding was accepted.",
        "extraction_coverage_incomplete": "The extracted requirements do not cover every material selection-criterion clause; semantic assessment was not started.",
        "provider_error": "The model provider call failed; no finding was accepted.",
        "missing_credentials": "The required OpenAI credential is unavailable; no model request was made.",
        "budget_limit_exceeded": "The bounded model-call budget would be exceeded; no model request was made.",
        "call_limit_exceeded": "The maximum model-call count was reached; no model request was made.",
        "source_text_not_reviewed": "Public tender text has not passed human review for external model transmission; no model request was made.",
        "finalization_error": "The validated assessment could not be finalized; no result was accepted.",
        "source_integrity_failed": "The completed result failed exact source-integrity validation; no result was accepted.",
    }
    detail = details.get(code, "No assessment was produced.")
    if code == "invalid_model_response" and stage == "semantic_assessment":
        detail = (
            "The semantic response still did not match the extracted requirement set after one correction attempt. "
            "No findings were accepted; ask an operator to review the local validation diagnostic before retrying."
            if semantic_recovery_attempted else
            "The semantic response did not match the extracted requirement set. No findings were accepted; retry once, "
            "then ask an operator to review the local validation diagnostic if the problem repeats."
        )
    return {
        "code": code,
        "error_type": error_type,
        "stage": stage,
        "detail": detail,
        "validation_issues": validation_issues or [],
    }


def build_qualification_graph(
    provider: QualificationProvider,
    *,
    capture_extraction: Callable[[RequirementExtractionOutput], None] | None = None,
    capture_semantic: Callable[[SemanticAssessmentOutput], None] | None = None,
    reuse_normalized_requirements: bool = False,
) -> Any:
    """Build an actual compiled LangGraph; provider calls are injectable for tests."""

    def validate_inputs(state: QualificationState) -> dict[str, Any]:
        try:
            workspace = MVPWorkspace.model_validate(state["workspace"])
            unreviewed_public_text = [
                excerpt
                for excerpt in workspace.tender.source_excerpts
                if excerpt.provenance.source_kind.value == "tender_source"
                and excerpt.transmission_status != "approved"
            ]
            if unreviewed_public_text:
                return {
                    "validated_workspace": workspace,
                    "error_code": "source_text_not_reviewed",
                    "error_type": "SourceTextReviewRequired",
                    "error_stage": "validate_inputs",
                    "model_calls": state.get("model_calls", []),
                }
            if workspace.sessions:
                return {
                    "validated_workspace": workspace,
                    "error_code": "unsupported_session_state",
                    "error_type": "UnsupportedSessionState",
                    "error_stage": "validate_inputs",
                }
            if reuse_normalized_requirements:
                if not workspace.requirements:
                    return {
                        "validated_workspace": workspace,
                        "error_code": "input_validation_error",
                        "error_type": "MissingNormalizedRequirements",
                        "error_stage": "validate_inputs",
                    }
                extraction = normalized_extraction_from_workspace(workspace)
                extracted_workspace = materialize_normalized_requirements(
                    workspace, extraction.requirements
                )
                return {
                    "validated_workspace": workspace,
                    "extracted_workspace": extracted_workspace,
                    "extraction": extraction,
                    "extraction_diagnostics": [],
                    "semantic_normalizations": [],
                    "model_calls": state.get("model_calls", []),
                }
            return {"validated_workspace": workspace, "model_calls": state.get("model_calls", [])}
        except (KeyError, ValidationError, TypeError, ValueError) as exc:
            return {
                "error_code": "input_validation_error",
                "error_type": type(exc).__name__,
                "error_stage": "validate_inputs",
                "error_issues": safe_validation_diagnostics(
                    exc, invariant_id="INPUT_WORKSPACE_SCHEMA_VALIDATION"
                ) if isinstance(exc, ValidationError) else [],
                "model_calls": state.get("model_calls", []),
            }

    def extract_requirements(state: QualificationState) -> dict[str, Any]:
        stage = "requirement_extraction"
        model_calls = state.get("model_calls", [])
        response_received = False
        try:
            if capture_extraction is not None and not _capture_workspace_is_synthetic(
                state["validated_workspace"]
            ):
                raise EngineValidationError(
                    "Structured extraction capture is restricted to synthetic workspaces.",
                    invariant_id="EXTRACTION_CAPTURE_SYNTHETIC_ONLY",
                    field_path="data_classification",
                )
            call = provider.extract_requirements(state["validated_workspace"].tender)
            response_received = True
            model_calls = _append_metrics(state, call.metrics)
            raw_response = call.output.model_dump(mode="python") if hasattr(call.output, "model_dump") else call.output
            parsed = parse_extraction_response_compat(
                raw_response, workspace=state["validated_workspace"]
            )
            if capture_extraction is not None:
                capture_extraction(parsed)
            extracted_workspace, normalized, extraction_diagnostics = normalize_and_materialize_extraction(
                state["validated_workspace"], parsed
            )
            try:
                coverage_diagnostics = validate_selection_criterion_coverage(extracted_workspace)
                extraction_diagnostics.extend(coverage_diagnostics)
                if not normalized.requirements:
                    empty_diagnostics = validate_empty_extraction_coverage(extracted_workspace)
                    existing_keys = {
                        (item.invariant_id, item.source_excerpt_id, item.source_unit_id)
                        for item in extraction_diagnostics
                    }
                    extraction_diagnostics.extend(
                        item for item in empty_diagnostics
                        if (item.invariant_id, item.source_excerpt_id, item.source_unit_id)
                        not in existing_keys
                    )
            except ExtractionCoverageError as exc:
                return {
                    "error_code": "extraction_coverage_incomplete",
                    "error_type": type(exc).__name__,
                    "error_stage": "extraction_coverage_validation",
                    "error_issues": exc.diagnostics,
                    "extraction": normalized,
                    "extraction_diagnostics": extraction_diagnostics,
                    "extracted_workspace": extracted_workspace,
                    "model_calls": model_calls,
                }
            empty_requirements = not normalized.requirements
            return {
                "extraction": normalized,
                "extraction_diagnostics": extraction_diagnostics,
                "extracted_workspace": extracted_workspace,
                **({"semantic": {}, "deterministic_checks": {}} if empty_requirements else {}),
                "model_calls": model_calls,
            }
        except ModelProviderError as exc:
            return {
                "error_code": exc.code,
                "error_type": exc.error_type,
                "error_stage": exc.stage,
                "error_issues": exc.validation_issues,
                "model_calls": _append_metrics(state, exc.metrics),
            }
        except (ValidationError, EngineValidationError, TypeError, ValueError) as exc:
            return {
                "error_code": "invalid_model_response",
                "error_type": type(exc).__name__,
                "error_stage": "extraction_output_validation" if response_received else stage,
                "error_issues": (
                    exc.diagnostics if isinstance(exc, EngineValidationError)
                    else safe_validation_diagnostics(exc, invariant_id="EXTRACTION_OUTPUT_SCHEMA_VALIDATION")
                    if isinstance(exc, ValidationError)
                    else []
                ),
                "model_calls": model_calls,
            }
        except Exception as exc:
            return {
                "error_code": "invalid_model_response" if response_received else "provider_error",
                "error_type": type(exc).__name__,
                "error_stage": "extraction_output_processing" if response_received else stage,
                "model_calls": model_calls,
            }

    def assess_semantics(state: QualificationState) -> dict[str, Any]:
        stage = "semantic_assessment"
        model_calls = state.get("model_calls", [])
        normalizations = []
        recovery_attempted = False
        recovery_succeeded: bool | None = None
        recovery_diagnostics: list[ValidationDiagnostic] = []
        response_received = False
        try:
            workspace = state["extracted_workspace"]
            expected_requirement_ids = canonical_semantic_requirement_ids(workspace)
            call = provider.assess_semantics(workspace)
            response_received = True
            model_calls = _append_metrics(state, call.metrics)
            current_contract = isinstance(call.output, SemanticModelAssessmentOutput)
            parsed = _call_output(call, SemanticAssessmentOutput)
            if capture_semantic is not None:
                if not _capture_workspace_is_synthetic(state["validated_workspace"]):
                    raise EngineValidationError(
                        "Structured semantic capture is restricted to synthetic workspaces.",
                        invariant_id="SEMANTIC_CAPTURE_SYNTHETIC_ONLY",
                        field_path="data_classification",
                    )
                capture_semantic(parsed)
            try:
                normalized, normalizations = normalize_semantic_relationships(
                    workspace,
                    parsed,
                    enforce_candidate_policy=current_contract,
                    expected_requirement_ids=expected_requirement_ids,
                )
            except EngineValidationError as initial_error:
                identity_mismatch = any(
                    item.invariant_id == "SEMANTIC_REQUIREMENTS_EXACTLY_ONCE"
                    for item in initial_error.diagnostics
                )
                corrector = getattr(provider, "correct_semantics", None)
                if not identity_mismatch or not callable(corrector):
                    raise
                recovery_attempted = True
                recovery_diagnostics.extend(initial_error.diagnostics)
                correction_call = corrector(
                    workspace,
                    expected_requirement_ids,
                    initial_error.diagnostics[0],
                )
                model_calls = [*model_calls, correction_call.metrics]
                response_received = True
                correction_contract = isinstance(correction_call.output, SemanticModelAssessmentOutput)
                correction_parsed = _call_output(correction_call, SemanticAssessmentOutput)
                normalized, normalizations = normalize_semantic_relationships(
                    workspace,
                    correction_parsed,
                    enforce_candidate_policy=correction_contract,
                    expected_requirement_ids=expected_requirement_ids,
                )
                recovery_succeeded = True
            semantic = {
                item.requirement_id: item for item in normalized.assessments
            }
            return {
                "semantic": semantic,
                "semantic_normalizations": normalizations,
                "model_calls": model_calls,
                "semantic_recovery_attempted": recovery_attempted,
                "semantic_recovery_succeeded": recovery_succeeded,
                "semantic_recovery_diagnostics": recovery_diagnostics,
            }
        except ModelProviderError as exc:
            return {
                "error_code": exc.code,
                "error_type": exc.error_type,
                "error_stage": exc.stage,
                "error_issues": exc.validation_issues,
                "model_calls": [*model_calls, exc.metrics],
                "semantic_normalizations": normalizations,
                "semantic_recovery_attempted": recovery_attempted,
                "semantic_recovery_succeeded": False if recovery_attempted else recovery_succeeded,
                "semantic_recovery_diagnostics": recovery_diagnostics,
            }
        except (ValidationError, EngineValidationError, TypeError, ValueError) as exc:
            if recovery_attempted:
                recovery_succeeded = False
                if isinstance(exc, EngineValidationError):
                    recovery_diagnostics.extend(exc.diagnostics)
            return {
                "error_code": "invalid_model_response",
                "error_type": type(exc).__name__,
                "error_stage": stage,
                "error_issues": (
                    exc.diagnostics if isinstance(exc, EngineValidationError)
                    else safe_validation_diagnostics(exc, invariant_id="SEMANTIC_OUTPUT_SCHEMA_VALIDATION")
                    if isinstance(exc, ValidationError)
                    else []
                ),
                "model_calls": model_calls,
                "semantic_normalizations": normalizations,
                "semantic_recovery_attempted": recovery_attempted,
                "semantic_recovery_succeeded": recovery_succeeded,
                "semantic_recovery_diagnostics": recovery_diagnostics,
            }
        except Exception as exc:
            if recovery_attempted:
                recovery_succeeded = False
            return {
                "error_code": "invalid_model_response" if response_received else "provider_error",
                "error_type": type(exc).__name__,
                "error_stage": "semantic_output_processing" if response_received else stage,
                "model_calls": model_calls,
                "semantic_normalizations": normalizations,
                "semantic_recovery_attempted": recovery_attempted,
                "semantic_recovery_succeeded": recovery_succeeded,
                "semantic_recovery_diagnostics": recovery_diagnostics,
            }

    def deterministic_checks(state: QualificationState) -> dict[str, Any]:
        try:
            checks = evaluate_deterministic_checks(
                state["extracted_workspace"],
                state["semantic"],
            )
            return {"deterministic_checks": checks}
        except Exception as exc:
            return {
                "error_code": "finalization_error",
                "error_type": type(exc).__name__,
                "error_stage": "deterministic_checks",
            }

    def build_result(state: QualificationState) -> dict[str, Any]:
        model_calls = state.get("model_calls", [])
        input_workspace = state.get("validated_workspace")
        tender_id = "unavailable"
        notice_id = "unavailable"
        assessment_reference_date = None
        deadline_assessment = "unknown"
        if input_workspace is None:
            candidate = state.get("workspace")
            try:
                input_workspace = MVPWorkspace.model_validate(candidate)
            except Exception:
                if isinstance(candidate, dict):
                    tender_candidate = candidate.get("tender")
                    if isinstance(tender_candidate, dict):
                        if isinstance(tender_candidate.get("tender_id"), str):
                            tender_id = tender_candidate["tender_id"]
                        if isinstance(tender_candidate.get("notice_id"), str):
                            notice_id = tender_candidate["notice_id"]
        if input_workspace is not None:
            tender_id = input_workspace.tender.tender_id
            notice_id = input_workspace.tender.notice_id
            assessment_reference_date = (
                input_workspace.assessment_reference_date.isoformat()
                if input_workspace.assessment_reference_date
                else None
            )
            deadline_assessment = assess_deadline(input_workspace)

        if state.get("error_code"):
            result = QualificationResult(
                execution_status="error",
                workflow_version="round2-mvp-qualification-0.1",
                tender_id=tender_id,
                notice_id=notice_id,
                company_knowledge_identity=(input_workspace.company_knowledge_identity if input_workspace else None),
                assessment_identity=(input_workspace.assessment_identity if input_workspace else None),
                requested_model=getattr(provider, "model", "gpt-5-mini"),
                assessment_reference_date=assessment_reference_date,
                deadline_assessment=deadline_assessment,
                extracted_requirements=[],
                extraction_diagnostics=state.get("extraction_diagnostics", []),
                semantic_normalizations=state.get("semantic_normalizations", []),
                semantic_recovery_attempted=state.get("semantic_recovery_attempted", False),
                semantic_recovery_succeeded=state.get("semantic_recovery_succeeded"),
                semantic_recovery_diagnostics=state.get("semantic_recovery_diagnostics", []),
                findings=[],
                model_calls=model_calls,
                limitations=["No qualification result was accepted from this run."],
                human_review_required=True,
                error=_safe_error(
                    state["error_code"],
                    state.get("error_type", "UnknownError"),
                    state.get("error_stage", "unknown"),
                    state.get("error_issues", []),
                    state.get("semantic_recovery_attempted", False),
                ),
            )
            return {"result": result}

        try:
            findings = build_findings(
                state["extracted_workspace"],
                state["semantic"],
                state["deterministic_checks"],
                state.get("extraction_diagnostics", []),
            )
            result = success_result(
                state["extracted_workspace"],
                state["extraction"],
                findings,
                model_calls,
                getattr(provider, "model", "gpt-5-mini"),
                state.get("extraction_diagnostics", []),
                state.get("semantic_normalizations", []),
                state.get("semantic_recovery_attempted", False),
                state.get("semantic_recovery_succeeded"),
                state.get("semantic_recovery_diagnostics", []),
            )
            validate_final_source_integrity(state["extracted_workspace"], result)
            return {"result": result}
        except Exception as exc:
            error_code = "source_integrity_failed" if isinstance(exc, EngineValidationError) and exc.diagnostics and all(
                item.invariant_id.startswith("RESULT_SOURCE_") for item in exc.diagnostics
            ) else "finalization_error"
            error = _safe_error(
                error_code,
                type(exc).__name__,
                "source_integrity_validation" if error_code == "source_integrity_failed" else "finalize",
                exc.diagnostics if isinstance(exc, EngineValidationError) else [],
            )
            failed = QualificationResult(
                execution_status="error",
                workflow_version="round2-mvp-qualification-0.1",
                tender_id=tender_id,
                notice_id=notice_id,
                company_knowledge_identity=(input_workspace.company_knowledge_identity if input_workspace else None),
                assessment_identity=(input_workspace.assessment_identity if input_workspace else None),
                requested_model=getattr(provider, "model", "gpt-5-mini"),
                assessment_reference_date=assessment_reference_date,
                deadline_assessment=deadline_assessment,
                extracted_requirements=[],
                extraction_diagnostics=state.get("extraction_diagnostics", []),
                semantic_normalizations=state.get("semantic_normalizations", []),
                semantic_recovery_attempted=state.get("semantic_recovery_attempted", False),
                semantic_recovery_succeeded=state.get("semantic_recovery_succeeded"),
                semantic_recovery_diagnostics=state.get("semantic_recovery_diagnostics", []),
                findings=[],
                model_calls=model_calls,
                limitations=["The execution result failed final validation; review the structured error."],
                error=QualificationError(**error),
                human_review_required=True,
            )
            return {"result": failed}

    def route(state: QualificationState) -> str:
        return "error" if state.get("error_code") else "continue"

    def route_after_extraction(state: QualificationState) -> str:
        if state.get("error_code"):
            return "error"
        if not state.get("extraction", NormalizedRequirementExtractionOutput(requirements=[])).requirements:
            return "empty_result"
        return "continue"

    def route_validated(state: QualificationState) -> str:
        if state.get("error_code"):
            return "error"
        return "semantic" if reuse_normalized_requirements else "extract"

    graph = StateGraph(QualificationState)
    graph.add_node("validate_inputs", validate_inputs)
    graph.add_node("extract_source_requirements", extract_requirements)
    graph.add_node("assess_service_and_references", assess_semantics)
    graph.add_node("run_deterministic_checks", deterministic_checks)
    graph.add_node("build_result", build_result)
    graph.add_edge(START, "validate_inputs")
    graph.add_conditional_edges(
        "validate_inputs", route_validated,
        {"extract": "extract_source_requirements", "semantic": "assess_service_and_references", "error": "build_result"},
    )
    graph.add_conditional_edges(
        "extract_source_requirements", route_after_extraction,
        {"continue": "assess_service_and_references", "empty_result": "build_result", "error": "build_result"},
    )
    graph.add_conditional_edges(
        "assess_service_and_references", route,
        {"continue": "run_deterministic_checks", "error": "build_result"},
    )
    graph.add_conditional_edges(
        "run_deterministic_checks", route,
        {"continue": "build_result", "error": "build_result"},
    )
    graph.add_edge("build_result", END)
    return graph.compile()


def run_qualification(
    workspace: MVPWorkspace | dict[str, Any],
    provider: QualificationProvider,
    *,
    capture_extraction: Callable[[RequirementExtractionOutput], None] | None = None,
    capture_semantic: Callable[[SemanticAssessmentOutput], None] | None = None,
    reuse_normalized_requirements: bool = False,
) -> QualificationResult:
    """Invoke the graph with LangSmith tracing explicitly disabled."""
    graph = build_qualification_graph(
        provider,
        capture_extraction=capture_extraction,
        capture_semantic=capture_semantic,
        reuse_normalized_requirements=reuse_normalized_requirements,
    )
    with tracing_context(enabled=False):
        final_state = graph.invoke({"workspace": workspace, "model_calls": []})
    return QualificationResult.model_validate(final_state["result"])
