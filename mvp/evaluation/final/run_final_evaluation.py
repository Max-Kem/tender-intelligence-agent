"""Isolated R2-12.2 runner; reuses the frozen MVP graph/session/scorer APIs."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
FINAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
from mvp.engine.graph import run_qualification
from mvp.engine.provider import ModelCall, ModelCallMetrics, OpenAIResponsesProvider
from mvp.engine.schemas import (
    ExtractedSourceUnitSelection,
    SemanticDecisionRecord,
    SemanticModelAssessmentOutput,
    SourceUnitRequirement,
    SourceUnitRequirementExtractionOutput,
)
from mvp.engine.semantic_contract import canonical_semantic_requirement_ids
from mvp.engine.source_units import split_source_units, source_unit_identifier
from mvp.models import RequirementKind
from mvp.session_service import record_response_and_reassess, start_assessment_session
from scripts import run_mvp_evaluation as base

CASES_PATH = FINAL_DIR / "test_cases.json"
LABELS_PATH = FINAL_DIR / "expected_labels.json"
CRITERIA_PATH = FINAL_DIR / "acceptance_criteria.json"
REASSESSMENT_PLAN_PATH = FINAL_DIR / "reassessment_plan.json"
FREEZE_PATH = FINAL_DIR / "freeze_manifest.json"
RESULTS_PATH = FINAL_DIR / "evaluation_results.json"
SCORED_PATH = FINAL_DIR / "evaluation_scoring.json"
MAX_CALLS = 25
BUDGET_USD = 0.20
MODEL = "gpt-6-luna"
REASONING = "medium"


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_once(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def _write_incremental(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    temporary.replace(path)


def _implementation_paths() -> list[Path]:
    return sorted({
        *((ROOT / "mvp" / "engine").glob("*.py")),
        *((ROOT / "mvp" / "models").glob("*.py")),
        ROOT / "mvp" / "session_service.py",
        ROOT / "mvp" / "loader.py",
        ROOT / "mvp" / "fixtures" / "synthetic_company_knowledge.json",
        ROOT / "scripts" / "run_mvp_evaluation.py",
        ROOT / "scripts" / "score_mvp_evaluation.py",
        Path(__file__),
        FINAL_DIR / "test_final_runner.py",
    }, key=lambda path: path.relative_to(ROOT).as_posix())


def configure(output_dir: Path = FINAL_DIR) -> None:
    base.EVAL_DIR = FINAL_DIR
    base.CASES_PATH = CASES_PATH
    base.LABELS_PATH = LABELS_PATH
    base.CRITERIA_PATH = CRITERIA_PATH
    base.FREEZE_PATH = FREEZE_PATH
    base.RESULTS_PATH = output_dir / "evaluation_results.json"
    base.SCORED_PATH = output_dir / "evaluation_scoring.json"
    base.STAGE_CHECKPOINT_DIR = output_dir / "stage_checkpoints"
    base.IMPLEMENTATION_PATHS = _implementation_paths()


def validate() -> dict[str, Any]:
    configure()
    preflight = base.validate_fixture(include_labels=True)
    cases_doc = _read(CASES_PATH)
    labels = _read(LABELS_PATH)
    criteria = _read(CRITERIA_PATH)
    reassessment = _read(REASSESSMENT_PLAN_PATH)
    case_ids = [case["case_id"] for case in cases_doc["cases"]]
    if not all(case_id.startswith("SYN-F12-") for case_id in case_ids):
        raise ValueError("final evaluation requires its own fresh synthetic case IDs")
    if set(case_ids) != {item["case_id"] for item in labels["cases"]}:
        raise ValueError("input and expected-label case IDs differ")
    if reassessment["case_id"] not in case_ids or not reassessment.get("response_is_synthetic"):
        raise ValueError("scoped reassessment must target a listed synthetic case")
    if criteria["limits"] != {"maximum_model_calls": MAX_CALLS, "maximum_reserved_cost_usd": BUDGET_USD}:
        raise ValueError("criteria and runner call/cost caps differ")
    if criteria["expected_finding_status_count"] != preflight["expected_status_count"]:
        raise ValueError("frozen status denominator differs from runner preflight")
    if criteria["expected_question_link_count"] != preflight["expected_question_link_count"]:
        raise ValueError("frozen question denominator differs from runner preflight")
    languages = {excerpt["language"] for case in cases_doc["cases"] for excerpt in case["source_excerpts"]}
    applicability = {
        excerpt["requirement_lot_applicability"]["status"]
        for case in cases_doc["cases"] for excerpt in case["source_excerpts"]
    }
    if not {"en", "de"}.issubset(languages) or not {"confirmed", "notice_level", "unknown"}.issubset(applicability):
        raise ValueError("case set must cover English/German and confirmed/notice-level/unknown lot scope")
    if any(path.exists() for path in (FINAL_DIR / "evaluation_results.json", FINAL_DIR / "evaluation_scoring.json")):
        raise FileExistsError("final evaluation outputs already exist; refusing overwrite")
    return {
        **preflight,
        "source_languages": sorted(languages),
        "lot_applicability_states": sorted(applicability),
        "scoped_reassessment_case": reassessment["case_id"],
        "labels_separate_from_model_payload": True,
        "caps": criteria["limits"],
    }


def _frozen_hashes() -> dict[str, Any]:
    implementation = {path.relative_to(ROOT).as_posix(): _sha(path) for path in _implementation_paths() if path.is_file()}
    return {
        "test_cases.json": _sha(CASES_PATH),
        "expected_labels.json": _sha(LABELS_PATH),
        "acceptance_criteria.json": _sha(CRITERIA_PATH),
        "reassessment_plan.json": _sha(REASSESSMENT_PLAN_PATH),
        "use_case_definition.md": _sha(ROOT / "use_case_definition.md"),
        "implementation": implementation,
    }


def freeze() -> dict[str, Any]:
    preflight = validate()
    if FREEZE_PATH.exists():
        raise FileExistsError("freeze manifest already exists; refusing to replace it")
    manifest = {
        "evidence_type": "r2_12_2_frozen_held_out_synthetic_evaluation",
        "frozen_at": datetime.now(timezone.utc).isoformat(),
        "branch": subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, text=True).strip(),
        "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "model_configuration": {"model": MODEL, "reasoning_effort": REASONING, "store": False, "automatic_retries": 0, "external_tracing_default": False},
        "limits": {"maximum_model_calls": MAX_CALLS, "maximum_reserved_cost_usd": BUDGET_USD, "case_count": 12},
        "preflight": preflight,
        "hashes": _frozen_hashes(),
        "freeze_policy": "Write-once before inference; expected labels are hash-checked but never read by run_evaluation().",
    }
    _write_once(FREEZE_PATH, manifest)
    return {"status": "frozen", "case_count": 12, "expected_statuses": 13, "question_links": 7, "manifest": str(FREEZE_PATH)}


def verify_freeze() -> dict[str, Any]:
    manifest = _read(FREEZE_PATH)
    if manifest.get("hashes") != _frozen_hashes():
        raise ValueError("frozen inputs or evaluation code changed after labels were frozen")
    return manifest


def _source_requirement_kind(excerpt: Any) -> RequirementKind:
    roles = " ".join(excerpt.coverage.available_fields).casefold()
    if "description" in roles:
        return RequirementKind.SERVICE_SCOPE
    if "selection" in roles:
        return RequirementKind.SELECTION_CRITERION
    if "submission" in roles:
        return RequirementKind.SUBMISSION_CONDITION
    if "delivery" in roles:
        return RequirementKind.DELIVERY_CONDITION
    return RequirementKind.ELIGIBILITY


def _offline_semantic_for_text(requirement: Any, workspace: Any) -> tuple[str, str, str, list[str], list[str]]:
    text = " ".join([requirement.statement, *(item.quote for item in requirement.source_quotes)]).casefold()
    if "lot" in text and ("does not identify" in text or "does not establish" in text):
        return "unclear", "unclear", "unclear", [], []
    if "iso 27001" in text:
        return "clear", "none", "documented_mismatch", ["ASSERT-ISO-CERTIFICATION"], []
    if "2,000,000" in text or "2.000.000" in text:
        return "clear", "none", "documented_mismatch", ["ASSERT-INSURANCE-COVERAGE"], []
    if "24-hour" in text or "24 hour" in text:
        return "clear", "none", "contradictory", [], ["ASSERT-ONCALL-COVERAGE", "ASSERT-ONCALL-TEAM-COUNT"]
    if "references" in text or "referenzen" in text:
        return "clear", "none", "insufficient_evidence", [], []
    if "pmp" in text:
        return "clear", "none", "insufficient_evidence", [], []
    if "active registration" in text:
        return "clear", "none", "supported", ["ASSERT-REGISTRATION-STATUS"], []
    if "annual revenue" in text:
        return "clear", "none", "supported", ["ASSERT-ANNUAL-REVENUE"], []
    if "register extract" in text:
        return "clear", "none", "insufficient_evidence", ["ASSERT-REGISTRATION-STATUS"], []
    if "valid throughout" in text:
        return "clear", "none", "insufficient_evidence", [], []
    if "staffing schedule" in text:
        unresolved = [item.assertion_id for item in workspace.assertions
                      if item.subject_key == "service.quantified_scope_capacity"
                      and item.fact.state.value in {"missing", "unknown"}]
        if not unresolved:
            unresolved = [item.assertion_id for item in workspace.assertions
                          if item.subject_key == "service.quantified_scope_capacity"
                          and item.evidence_level.value == "self_reported"]
        return "clear", "none", "insufficient_evidence", [], unresolved
    if requirement.kind == RequirementKind.SERVICE_SCOPE:
        ids = []
        if "custom" in text or "bespoke" in text:
            ids.append("ASSERT-CUSTOM-SOFTWARE")
        if any(needle in text for needle in ("database", "relational", "wartung", "anwendung")):
            ids.append("ASSERT-DB-MAINTENANCE")
        return "clear", "direct", "supported", ids, []
    return "clear", "none", "insufficient_evidence", [], []


class DeterministicProvider:
    """Offline-only provider for runner path tests; never makes network requests."""
    model = "offline-deterministic-provider"
    reasoning_effort = "medium"

    def __init__(self, max_calls: int = MAX_CALLS) -> None:
        self.calls_made = 0
        self.reserved_cost_usd = 0.0
        self.max_calls = max_calls

    def _metrics(self, stage: str) -> ModelCallMetrics:
        self.calls_made += 1
        if self.calls_made > self.max_calls:
            raise RuntimeError("offline stub call cap exceeded")
        return ModelCallMetrics(
            stage=stage, requested_model=self.model, returned_model=self.model, elapsed_ms=1.0,
            input_tokens=800, output_tokens=120, cached_input_tokens=0, reasoning_tokens=0,
            estimated_cost_usd=0.0, request_attempted=False, success=True,
        )

    def extract_requirements(self, tender: Any) -> ModelCall:
        requirements = []
        for excerpt in tender.source_excerpts:
            roles = " ".join(excerpt.coverage.available_fields).casefold()
            if "deadline" in roles or "not required" in excerpt.text.casefold() or "nicht erforderlich" in excerpt.text.casefold():
                continue
            units = split_source_units(excerpt.text)
            if not units:
                continue
            unit_ids = [source_unit_identifier(excerpt.excerpt_id, index, unit) for index, unit in enumerate(units)]
            applicability = excerpt.requirement_lot_applicability or tender.lot_applicability
            requirements.append(SourceUnitRequirement(
                kind=_source_requirement_kind(excerpt),
                source_units=[ExtractedSourceUnitSelection(source_excerpt_id=excerpt.excerpt_id, source_unit_ids=unit_ids)],
                lot_status=applicability.status.value,
                lot_id=applicability.lot_id,
                mandatory=True,
                constraints=[],
            ))
        return ModelCall(
            output=SourceUnitRequirementExtractionOutput(requirements=requirements),
            metrics=self._metrics("requirement_extraction"),
        )

    def assess_semantics(self, workspace: Any) -> ModelCall:
        decisions = []
        for requirement_id in canonical_semantic_requirement_ids(workspace):
            requirement = next(item for item in workspace.requirements if item.requirement_id == requirement_id)
            interpretation, relevance, capability, supporting, unresolved = _offline_semantic_for_text(requirement, workspace)
            decisions.append(SemanticDecisionRecord(
                requirement_id=requirement_id,
                requirement_interpretation=interpretation,
                service_relevance=relevance if requirement.kind != RequirementKind.SERVICE_SCOPE else relevance,
                delivery_capability=capability,
                supporting_assertion_ids=supporting,
                comparable_reference_project_ids=[],
                service_reference_candidate_ids=[],
                unresolved_company_assertion_ids=unresolved,
            ))
        return ModelCall(
            output=SemanticModelAssessmentOutput(assessments=decisions),
            metrics=self._metrics("semantic_assessment"),
        )


def _as_dict(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {key: _as_dict(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_as_dict(item) for item in value]
    return value


def _reassess_one(case: dict[str, Any], workspace: Any, result: Any, recorder: Any, checkpoint_dir: Path) -> dict[str, Any]:
    plan = _read(REASSESSMENT_PLAN_PATH)
    session_workspace = start_assessment_session(workspace, result)
    session = session_workspace.sessions[0]
    requirement_excerpt_ids = {
        requirement.requirement_id: set(requirement.source_excerpt_ids)
        for requirement in session_workspace.requirements
    }
    question = next((item for item in session.questions
                     if item.recipient == "company_representative"
                     and any(plan["question_source_excerpt_id"] in requirement_excerpt_ids.get(req_id, set())
                             for req_id in item.requirement_ids)), None)
    if question is None:
        return {"status": "blocked_no_matching_company_question", "case_id": case["case_id"], "model_calls": []}
    recorder.begin_case(case["case_id"] + "-reassessment")
    recorder.checkpoint_dir = checkpoint_dir
    outcome = record_response_and_reassess(
        session_workspace,
        session_id=session.session_id,
        question_id=question.question_id,
        response_text=plan["synthetic_response"],
        responder_role="synthetic company representative",
        provider=recorder,
        synthetic_response=True,
    )
    final_session = next(item for item in outcome.workspace.sessions if item.session_id == session.session_id)
    response = next(item for item in final_session.responses if item.question_id == question.question_id)
    evidence = next(item for item in outcome.workspace.evidence_records if item.evidence_id == response.evidence_record_id)
    return {
        "status": outcome.comparison.get("status"),
        "case_id": case["case_id"],
        "question_id": question.question_id,
        "question_category": question.category,
        "response": response.model_dump(mode="json"),
        "response_evidence_level": evidence.evidence_level.value,
        "result": outcome.result.model_dump(mode="json"),
        "comparison": _as_dict(outcome.comparison),
        "revision_history": [item.model_dump(mode="json") for item in final_session.revisions],
        "model_call_metrics": recorder.metrics,
        "normalized_requirements_reused": True,
        "reextraction_performed": any(item.get("stage") == "requirement_extraction" for item in recorder.metrics),
    }


def _assert_outputs_absent(output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    targets = [output_dir / "evaluation_results.json", output_dir / "evaluation_scoring.json", output_dir / "scoped_reassessment.json"]
    if any(path.exists() for path in targets):
        raise FileExistsError("evaluation output exists; refusing overwrite")


def run_evaluation(*, provider_override: Any | None = None, trace_first_synthetic: bool = False, output_dir: Path = FINAL_DIR) -> dict[str, Any]:
    configure(output_dir)
    verify_freeze()
    _assert_outputs_absent(output_dir)
    cases_doc = _read(CASES_PATH)
    cases = cases_doc["cases"]
    if provider_override is None:
        load_dotenv(ROOT / ".env")
        if not os.getenv("OPENAI_API_KEY"):
            raise RuntimeError("OpenAI credential unavailable; no request was made")
        inner = OpenAIResponsesProvider(
            model=MODEL, reasoning_effort=REASONING, timeout_seconds=90,
            budget_limit_usd=BUDGET_USD, reserved_cost_usd=0.0, calls_already_made=0,
            max_calls=MAX_CALLS,
        )
    else:
        inner = provider_override
    for name in ("LANGSMITH_TRACING", "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2"):
        os.environ[name] = "false"
    trace_client, trace_project, trace_info = base.prepare_langsmith_trace(trace_first_synthetic)
    if trace_first_synthetic and trace_client is None:
        raise RuntimeError("synthetic trace configuration is unavailable; no model request was made")
    recorder = base.EvidenceProvider(
        inner, trace_client=trace_client, trace_project=trace_project,
        trace_case_id=cases[0]["case_id"] if trace_first_synthetic else None,
        checkpoint_dir=output_dir / "stage_checkpoints",
    )
    result_doc: dict[str, Any] = {
        "evidence_type": "r2_12_2_fresh_synthetic_held_out_evaluation",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "freeze_manifest": str(FREEZE_PATH.relative_to(ROOT).as_posix()),
        "model_configuration": {"model": getattr(inner, "model", MODEL), "reasoning_effort": REASONING,
                                "store": False, "automatic_retries": 0, "external_tracing_default": False},
        "aggregate_caps": {"maximum_model_calls": MAX_CALLS, "maximum_reserved_cost_usd": BUDGET_USD},
        "langsmith_trace": trace_info,
        "case_runs": [],
        "status": "in_progress",
    }
    _write_once(base.RESULTS_PATH, result_doc)
    reassessment_record: dict[str, Any] | None = None
    plan = _read(REASSESSMENT_PLAN_PATH)
    for case in cases:
        workspace = base.build_workspace(case)
        recorder.begin_case(case["case_id"])
        started = datetime.now(timezone.utc)
        result = run_qualification(workspace, recorder)
        case_run = {
            "case_id": case["case_id"], "title": case["title"],
            "started_at": started.isoformat(), "execution_status": result.execution_status,
            "result": result.model_dump(mode="json"),
            "structured_model_outputs": recorder.outputs,
            "provider_errors": recorder.errors,
            "call_metrics": recorder.metrics,
            "langsmith_traces": recorder.traces,
        }
        session_workspace = None
        if result.execution_status == "completed":
            try:
                session_workspace = start_assessment_session(workspace, result)
                session = session_workspace.sessions[0]
                case_run["session"] = {"review_path": session.review_path, "questions": [item.model_dump(mode="json") for item in session.questions]}
            except Exception as exc:
                case_run["session_generation_error_type"] = type(exc).__name__
        case_run["ended_at"] = datetime.now(timezone.utc).isoformat()
        result_doc["case_runs"].append(case_run)
        result_doc["model_call_count"] = int(getattr(inner, "calls_made", 0))
        result_doc["reserved_cost_usd"] = round(float(getattr(inner, "reserved_cost_usd", 0.0)), 10)
        _write_incremental(base.RESULTS_PATH, result_doc)
        if case["case_id"] == plan["case_id"] and result.execution_status == "completed" and session_workspace is not None:
            reassessment_record = _reassess_one(case, workspace, result, recorder, output_dir / "reassessment_checkpoints")
            _write_once(output_dir / "scoped_reassessment.json", reassessment_record)
            result_doc["scoped_reassessment"] = reassessment_record
            _write_incremental(base.RESULTS_PATH, result_doc)
    all_metrics = [metric for run in result_doc["case_runs"] for metric in run.get("call_metrics", [])]
    if reassessment_record:
        all_metrics.extend(reassessment_record.get("model_call_metrics", []))
    usage_cost, complete = base.regional_cost(all_metrics)
    result_doc.update({
        "status": "completed_run_scoring_pending",
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "model_call_count": int(getattr(inner, "calls_made", 0)),
        "reserved_cost_usd": round(float(getattr(inner, "reserved_cost_usd", 0.0)), 10),
        "estimated_usage_cost_usd_eu_buffered": usage_cost,
        "usage_complete_calls": complete,
        "calls_with_missing_usage": len(all_metrics) - complete,
        "langsmith_trace": trace_info,
    })
    _write_incremental(base.RESULTS_PATH, result_doc)
    if trace_client is not None:
        try:
            trace_client.flush()
        except Exception as exc:
            trace_info["flush_error_type"] = type(exc).__name__
        trace_rows = [item for run in result_doc["case_runs"] for item in run.get("langsmith_traces", [])]
        trace_info["runs"] = trace_rows
        trace_info["status"] = "submitted" if trace_rows and all(
            item.get("status") == "submitted_and_flushed" for item in trace_rows
        ) else "partial_or_failed"
        result_doc["langsmith_trace"] = trace_info
        _write_incremental(base.RESULTS_PATH, result_doc)
    return {"status": result_doc["status"], "case_count": len(cases), "model_calls": result_doc["model_call_count"],
            "reserved_cost_usd": result_doc["reserved_cost_usd"], "estimated_usage_cost_usd_eu_buffered": usage_cost,
            "results": str(base.RESULTS_PATH), "scoped_reassessment": reassessment_record and reassessment_record.get("status")}


def score(output_dir: Path = FINAL_DIR) -> dict[str, Any]:
    configure(output_dir)
    verify_freeze()
    report = base.score_results()
    reassessment = _read(output_dir / "scoped_reassessment.json") if (output_dir / "scoped_reassessment.json").exists() else {}
    expected = next(item for item in _read(LABELS_PATH)["cases"] if item["case_id"] == _read(REASSESSMENT_PLAN_PATH)["case_id"])
    expected_scope = expected.get("scoped_reassessment", {})
    result = _read(base.RESULTS_PATH)
    prior_case = next(item for item in result["case_runs"] if item["case_id"] == expected["case_id"])
    before = {item["requirement_id"]: item for item in prior_case["result"].get("findings", [])}
    after = {item["requirement_id"]: item for item in reassessment.get("result", {}).get("findings", [])}
    affected_excerpt = expected_scope.get("affected_excerpt_id")
    unaffected_excerpt = expected_scope.get("unaffected_excerpt_id")
    comparison = reassessment.get("comparison", {}).get("findings", [])
    affected_ids = {item["requirement_id"] for item in comparison if item.get("affected_by_response")}
    affected_reqs = {req["requirement_id"] for req in prior_case["result"].get("extracted_requirements", [])
                     if any(q.get("source_excerpt_id") == affected_excerpt for q in req.get("source_quotes", []))}
    unaffected_reqs = {req["requirement_id"] for req in prior_case["result"].get("extracted_requirements", [])
                       if any(q.get("source_excerpt_id") == unaffected_excerpt for q in req.get("source_quotes", []))}
    unaffected_preserved = all(
        req_id in before and req_id in after
        and all(before[req_id].get(key) == after[req_id].get(key) for key in
                ("status", "source_excerpt_ids", "source_quotes", "linked_evidence_ids", "supporting_evidence_ids", "rationale"))
        for req_id in unaffected_reqs
    )
    affected_statuses_correct = all(
        req_id in before and req_id in after
        and before[req_id].get("status") == expected_scope.get("expected_affected_status_before")
        and after[req_id].get("status") == expected_scope.get("expected_affected_status_after")
        for req_id in affected_reqs
    )
    unaffected_statuses_correct = all(
        req_id in after and after[req_id].get("status") == expected_scope.get("expected_unaffected_status")
        for req_id in unaffected_reqs
    )
    reassessment_checks = {
        "completed": reassessment.get("status") == "completed",
        "response_self_reported": reassessment.get("response_evidence_level") == "self_reported",
        "no_reextraction": reassessment.get("reextraction_performed") is False,
        "affected_requirement_reassessed": bool(affected_ids & affected_reqs),
        "unaffected_findings_preserved": unaffected_preserved and bool(unaffected_reqs),
        "affected_and_unaffected_expected_statuses": affected_statuses_correct and unaffected_statuses_correct,
        "revision_history_preserved": len(reassessment.get("revision_history", [])) >= 2,
        "expected_scope_declared": expected_scope.get("normalized_requirements_reused") is True,
    }
    report["scoped_reassessment"] = {"checks": reassessment_checks, "passed": all(reassessment_checks.values()),
                                      "affected_requirement_ids": sorted(affected_ids),
                                      "unaffected_requirement_ids": sorted(unaffected_reqs)}
    report.setdefault("gates", {})["scoped_reassessment"] = all(reassessment_checks.values())
    if not all(reassessment_checks.values()):
        report["overall_gate"] = "fail"
    report["latency_and_usage"] = {
        "total_model_calls": result.get("model_call_count"),
        "mean_elapsed_ms": round(sum(float(item.get("elapsed_ms", 0)) for item in [
            metric for run in result["case_runs"] for metric in run.get("call_metrics", [])
        ] + reassessment.get("model_call_metrics", [])) / max(1, result.get("model_call_count", 0)), 2),
        "estimated_cost_usd_eu_buffered": result.get("estimated_usage_cost_usd_eu_buffered"),
        "reserved_cost_usd": result.get("reserved_cost_usd"),
        "input_tokens": sum(item.get("input_tokens") or 0 for item in all_metric_rows(result, reassessment)),
        "output_tokens": sum(item.get("output_tokens") or 0 for item in all_metric_rows(result, reassessment)),
        "cached_input_tokens": sum(item.get("cached_input_tokens") or 0 for item in all_metric_rows(result, reassessment)),
        "reasoning_tokens": sum(item.get("reasoning_tokens") or 0 for item in all_metric_rows(result, reassessment)),
    }
    _write_incremental(base.SCORED_PATH, report)
    return report


def all_metric_rows(result: dict[str, Any], reassessment: dict[str, Any]) -> list[dict[str, Any]]:
    return [metric for run in result.get("case_runs", []) for metric in run.get("call_metrics", [])] + reassessment.get("model_call_metrics", [])


def offline_self_test() -> dict[str, Any]:
    summary = validate()
    with tempfile.TemporaryDirectory(prefix="r2_12_2_offline_", dir=FINAL_DIR) as temporary:
        output_dir = Path(temporary)
        provider = DeterministicProvider()
        run_info = run_evaluation(provider_override=provider, output_dir=output_dir)
        report = score(output_dir)
        results = _read(output_dir / "evaluation_results.json")
        complete = sum(item["result"]["execution_status"] == "completed" for item in results["case_runs"])
        if complete != 12:
            raise AssertionError(f"offline graph run completed {complete}/12 cases")
        scope = report.get("scoped_reassessment", {}).get("checks", {})
        if not all(scope.values()):
            raise AssertionError(f"offline scoped reassessment checks failed: {scope}")
        if results.get("model_call_count", 99) > MAX_CALLS or results.get("reserved_cost_usd", 99) > BUDGET_USD:
            raise AssertionError("offline provider exceeded configured caps")
        if any(metric.get("request_attempted") for item in results["case_runs"] for metric in item.get("call_metrics", [])):
            raise AssertionError("offline injected provider marked an external request")
        return {"status": "passed", "validated_cases": summary["case_count"], "graph_completed_cases": complete,
                "offline_model_calls": run_info["model_calls"], "scoped_reassessment": scope,
                "score_sections": sorted(report.keys()), "external_requests": 0}


def main() -> int:
    parser = argparse.ArgumentParser()
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--validate-only", action="store_true")
    actions.add_argument("--freeze", action="store_true")
    actions.add_argument("--self-test", action="store_true")
    actions.add_argument("--run", action="store_true")
    actions.add_argument("--score", action="store_true")
    parser.add_argument("--trace-first-synthetic", action="store_true")
    args = parser.parse_args()
    try:
        if args.validate_only:
            print(json.dumps({"status": "valid", **validate()}, ensure_ascii=False, indent=2))
        elif args.freeze:
            print(json.dumps(freeze(), ensure_ascii=False, indent=2))
        elif args.self_test:
            print(json.dumps(offline_self_test(), ensure_ascii=False, indent=2))
        elif args.run:
            print(json.dumps(run_evaluation(trace_first_synthetic=args.trace_first_synthetic), ensure_ascii=False, indent=2))
        else:
            print(json.dumps(score(), ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "error", "error_type": type(exc).__name__,
                          "detail": "Evaluation stopped safely; inspect local evidence without sharing credentials or raw exceptions."}, ensure_ascii=False, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
