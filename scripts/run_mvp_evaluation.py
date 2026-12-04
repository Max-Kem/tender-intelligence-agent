"""Frozen synthetic-only independent evaluation.

The model-run path never reads expected_labels.json. Scoring is a separate,
offline command so expected answers cannot enter model or trace payloads.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

from mvp.engine.graph import run_qualification
from mvp.engine.prompts import (
    EXTRACTION_INSTRUCTIONS,
    SEMANTIC_INSTRUCTIONS,
    encode_payload,
    semantic_assessment_payload,
    tender_extraction_payload,
)
from mvp.engine.provider import ModelCall, ModelProviderError, OpenAIResponsesProvider
from mvp.engine.source_units import source_unit_identifier, split_source_units
from mvp.loader import load_synthetic_knowledge
from mvp.models import (
    CoverageStatus,
    DeadlineInfo,
    LotApplicability,
    MVPWorkspace,
    Provenance,
    SourceCoverage,
    SourceKind,
    Tender,
    TenderSourceExcerpt,
)
from mvp.session_service import start_assessment_session

EVAL_DIR = ROOT / "mvp" / "evaluation"
CASES_PATH = EVAL_DIR / "test_cases.json"
LABELS_PATH = EVAL_DIR / "expected_labels.json"
CRITERIA_PATH = EVAL_DIR / "acceptance_criteria.json"
FREEZE_PATH = EVAL_DIR / "freeze_manifest.json"
RESULTS_PATH = EVAL_DIR / "evaluation_results.json"
SCORED_PATH = EVAL_DIR / "evaluation_scoring.json"
PHASE_A_BUDGET_PATH = ROOT / "mvp" / "private_replay" / "r2-08c_budget_state.json"
PHASE_B_BUDGET_PATH = ROOT / "mvp" / "private_replay" / "r2-08c_phase_b_budget_state.json"
STAGE_CHECKPOINT_DIR = ROOT / "mvp" / "private_replay" / "r2-08c_evaluation_stage_checkpoints"
IMPLEMENTATION_PATHS = sorted(
    [
        *((ROOT / "mvp" / "engine").glob("*.py")),
        *((ROOT / "mvp" / "models").glob("*.py")),
        ROOT / "mvp" / "session_service.py",
        ROOT / "mvp" / "loader.py",
        ROOT / "mvp" / "fixtures" / "synthetic_company_knowledge.json",
        Path(__file__).resolve(),
        *((ROOT / "tests").glob("test_*.py")),
    ],
    key=lambda path: path.relative_to(ROOT).as_posix(),
)


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json_once(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def write_json_incremental(path: Path, value: dict[str, Any]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    temporary.replace(path)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_workspace(case: dict[str, Any]) -> MVPWorkspace:
    base = load_synthetic_knowledge()
    assessment_reference_date = case.get("assessment_reference_date") or read_json(CASES_PATH)["assessment_reference_date"]
    excerpts = []
    for item in case["source_excerpts"]:
        roles = item["field_roles"]
        excerpts.append(TenderSourceExcerpt(
            excerpt_id=item["excerpt_id"],
            text=item["text"],
            language=item["language"],
            provenance=Provenance(
                source_kind=SourceKind.SYNTHETIC_FIXTURE,
                source_id=f"{case['case_id']}-{item['excerpt_id']}",
                locator=f"synthetic evaluation case {case['case_id']}",
            ),
            coverage=SourceCoverage(
                status=CoverageStatus.COMPLETE,
                available_fields=roles,
                note="Synthetic evaluation input; the listed excerpt text is complete for these field roles.",
            ),
            requirement_lot_applicability=(
                LotApplicability.model_validate(item["requirement_lot_applicability"])
                if item.get("requirement_lot_applicability") is not None
                else None
            ),
            transmission_status="not_reviewed",
            screening_flags=[],
        ))
    roles = list(dict.fromkeys(
        role for excerpt in excerpts for role in excerpt.coverage.available_fields
    ))
    tender = Tender(
        tender_id=f"TENDER-{case['case_id']}",
        notice_id=case["notice_id"],
        title=case["title"],
        source_excerpts=excerpts,
        source_coverage=SourceCoverage(
            status=CoverageStatus.COMPLETE,
            available_fields=roles,
            note="Only the complete synthetic excerpts listed in this case are in scope.",
        ),
        lot_applicability=LotApplicability.model_validate(case["lot_applicability"]),
        submission_deadline=DeadlineInfo.model_validate(case["submission_deadline"]),
        retrieval=None,
    )
    raw = base.model_dump(mode="json")
    raw.update({
        "dataset_label": f"Synthetic independent evaluation case {case['case_id']}",
        "data_classification": "synthetic",
        "tender": tender.model_dump(mode="json"),
        "assessment_reference_date": assessment_reference_date,
        "requirements": [],
        "constraints": [],
        "sessions": [],
    })
    workspace = MVPWorkspace.model_validate(raw)
    if not workspace.company.synthetic or workspace.data_classification != "synthetic":
        raise ValueError("evaluation workspace must remain synthetic")
    if any(item.provenance.source_kind != SourceKind.SYNTHETIC_FIXTURE for item in excerpts):
        raise ValueError("evaluation tender excerpts must be synthetic")
    return workspace


def expected_unit_id(case: dict[str, Any], target: dict[str, Any]) -> str:
    excerpt = next(
        item for item in case["source_excerpts"]
        if item["excerpt_id"] == target["source_excerpt_id"]
    )
    units = split_source_units(excerpt["text"])
    index = int(target["source_unit_index"])
    return source_unit_identifier(excerpt["excerpt_id"], index, units[index])


def validate_fixture(*, include_labels: bool = True) -> dict[str, Any]:
    cases_doc = read_json(CASES_PATH)
    cases = cases_doc.get("cases", [])
    if len(cases) != 12:
        raise ValueError("exactly 12 fresh synthetic cases are required")
    case_ids = [item["case_id"] for item in cases]
    if len(case_ids) != len(set(case_ids)):
        raise ValueError("evaluation case IDs must be unique")
    expected_doc = read_json(LABELS_PATH) if include_labels else None
    expected_by_id = {item["case_id"]: item for item in (expected_doc or {}).get("cases", [])}
    if include_labels and set(expected_by_id) != set(case_ids):
        raise ValueError("expected label cases must match test cases exactly")

    email_pattern = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.I)
    secret_pattern = re.compile(r"(?:sk-[A-Za-z0-9]{16,}|Bearer\s+\S+)", re.I)
    expected_statuses = question_links = 0
    for case in cases:
        workspace = build_workspace(case)
        payload = tender_extraction_payload(workspace.tender)
        encoded = encode_payload(payload)
        if "expected_status" in encoded or "expected_labels" in encoded:
            raise ValueError("expected labels must not enter the model input")
        for excerpt in workspace.tender.source_excerpts:
            if email_pattern.search(excerpt.text) or secret_pattern.search(excerpt.text):
                raise ValueError("synthetic input contains a prohibited contact or credential pattern")
            if not split_source_units(excerpt.text):
                raise ValueError(f"no source units for {excerpt.excerpt_id}")
        if include_labels:
            expected = expected_by_id[case["case_id"]]
            for item in expected.get("findings", []):
                expected_unit_id(case, item)
                expected_statuses += item.get("expected_status") is not None
            for item in expected.get("expected_question_links", []):
                for target in item["targets"]:
                    expected_unit_id(case, target)
                    question_links += 1
    if include_labels and expected_statuses != 13:
        raise ValueError("frozen expected-status denominator must be 13")
    if include_labels and question_links != 7:
        raise ValueError("frozen expected-question denominator must be 7")
    return {
        "case_count": len(cases),
        "unique_case_ids": True,
        "all_workspaces_validate": True,
        "all_source_units_parse": True,
        "expected_status_count": expected_statuses if include_labels else None,
        "expected_question_link_count": question_links if include_labels else None,
        "expected_labels_separate_from_model_payload": True,
        "classification": cases_doc.get("data_classification"),
    }


def implementation_hashes() -> dict[str, str]:
    return {path.relative_to(ROOT).as_posix(): digest(path) for path in IMPLEMENTATION_PATHS}


def freeze() -> dict[str, Any]:
    validation = validate_fixture(include_labels=True)
    if FREEZE_PATH.exists():
        raise FileExistsError("freeze manifest already exists; refusing to replace it")
    manifest = {
        "evidence_type": "frozen_synthetic_evaluation_manifest",
        "frozen_at": datetime.now(timezone.utc).isoformat(),
        "branch": subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, text=True).strip(),
        "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "model_configuration": {
            "model": "gpt-6-luna",
            "reasoning_effort": "medium",
            "store": False,
            "automatic_retries": 0,
            "external_tracing_default": False,
        },
        "limits": {"max_total_calls": 40, "aggregate_budget_usd": 0.40, "evaluation_cases": 12},
        "hashes": {
            "test_cases.json": digest(CASES_PATH),
            "expected_labels.json": digest(LABELS_PATH),
            "acceptance_criteria.json": digest(CRITERIA_PATH),
            "implementation": implementation_hashes(),
        },
        "preflight": validation,
    }
    write_json_once(FREEZE_PATH, manifest)
    return {"status": "frozen", "case_count": validation["case_count"], "manifest": FREEZE_PATH.name}


def verify_frozen_inputs() -> tuple[dict[str, Any], dict[str, Any]]:
    manifest = read_json(FREEZE_PATH)
    current = {
        "test_cases.json": digest(CASES_PATH),
        "expected_labels.json": digest(LABELS_PATH),
        "acceptance_criteria.json": digest(CRITERIA_PATH),
        "implementation": implementation_hashes(),
    }
    if current != manifest.get("hashes"):
        raise ValueError("frozen evaluation input or implementation hash changed")
    return manifest, read_json(CASES_PATH)


class EvidenceProvider:
    """Capture only the actual synthetic call output and metrics, never labels."""

    def __init__(
        self,
        inner: OpenAIResponsesProvider,
        *,
        trace_client: Any | None = None,
        trace_project: str | None = None,
        trace_case_id: str | None = "SYN-EVAL-01",
        checkpoint_dir: Path | None = None,
    ) -> None:
        self.inner = inner
        self.model = inner.model
        self.trace_client = trace_client
        self.trace_project = trace_project
        self.trace_case_id = trace_case_id
        self.checkpoint_dir = checkpoint_dir or STAGE_CHECKPOINT_DIR
        self.current_case_id: str | None = None
        self.outputs: dict[str, Any] = {}
        self.metrics: list[dict[str, Any]] = []
        self.errors: list[dict[str, Any]] = []
        self.traces: list[dict[str, Any]] = []

    def begin_case(self, case_id: str) -> None:
        self.current_case_id = case_id
        self.outputs, self.metrics, self.errors, self.traces = {}, [], [], []

    @staticmethod
    def _dump_output(call: ModelCall) -> Any:
        return call.output.model_dump(mode="json") if hasattr(call.output, "model_dump") else call.output

    def _trace(self, stage: str, instructions: str, payload: dict[str, Any], output: Any, call: ModelCall) -> None:
        if self.trace_client is None or self.current_case_id != self.trace_case_id:
            return
        run_id = str(uuid.uuid4())
        end_time = datetime.now(timezone.utc)
        start_time = end_time - timedelta(milliseconds=call.metrics.elapsed_ms)
        try:
            self.trace_client.create_run(
                name=f"{self.current_case_id} {stage}",
                run_type="llm",
                inputs={
                    "evaluation_case_id": self.current_case_id,
                    "model": self.model,
                    "reasoning_effort": "medium",
                    "instructions": instructions,
                    "input_payload": payload,
                },
                outputs={"structured_output": output},
                start_time=start_time,
                end_time=end_time,
                extra={"metadata": {
                    "synthetic_only": True,
                    "stage": stage,
                    "input_tokens": call.metrics.input_tokens,
                    "output_tokens": call.metrics.output_tokens,
                    "cached_input_tokens": call.metrics.cached_input_tokens,
                    "reasoning_tokens": call.metrics.reasoning_tokens,
                    "elapsed_ms": call.metrics.elapsed_ms,
                }},
                id=run_id,
                project_name=self.trace_project,
            )
            self.trace_client.flush()
            self.traces.append({"stage": stage, "run_id": run_id, "status": "submitted_and_flushed"})
        except Exception as exc:
            self.traces.append({"stage": stage, "run_id": run_id, "status": "failed", "error_type": type(exc).__name__})

    def _call(self, stage: str, method: str, instructions: str, payload: dict[str, Any], argument: Any) -> ModelCall:
        try:
            call = getattr(self.inner, method)(argument)
        except ModelProviderError as exc:
            metrics = exc.metrics.model_dump(mode="json")
            error = {"stage": stage, "code": exc.code, "error_type": exc.error_type}
            self.metrics.append(metrics)
            self.errors.append(error)
            if self.current_case_id is not None:
                write_json_once(self.checkpoint_dir / self.current_case_id / f"{stage}.json", {
                    "evidence_type": "private_r2_08c1_synthetic_model_stage_failure_checkpoint",
                    "evaluation_case_id": self.current_case_id,
                    "stage": stage,
                    "error": error,
                    "validation_issues": [item.model_dump(mode="json") for item in exc.validation_issues],
                    "call_metrics": metrics,
                })
            raise
        except Exception as exc:
            error = {"stage": stage, "error_type": type(exc).__name__}
            self.errors.append(error)
            if self.current_case_id is not None:
                write_json_once(self.checkpoint_dir / self.current_case_id / f"{stage}.json", {
                    "evidence_type": "private_r2_08c1_synthetic_model_stage_failure_checkpoint",
                    "evaluation_case_id": self.current_case_id,
                    "stage": stage,
                    "error": error,
                    "call_metrics": None,
                })
            raise
        output = self._dump_output(call)
        self.outputs[stage] = output
        metrics = call.metrics.model_dump(mode="json")
        self.metrics.append(metrics)
        if self.current_case_id is not None:
            # The structured model response and usage are durable before the
            # graph proceeds to materialization or semantic validation.
            write_json_once(self.checkpoint_dir / self.current_case_id / f"{stage}.json", {
                "evidence_type": "private_r2_08c1_synthetic_model_stage_checkpoint",
                "evaluation_case_id": self.current_case_id,
                "stage": stage,
                "model": self.model,
                "structured_output": output,
                "call_metrics": metrics,
            })
        self._trace(stage, instructions, payload, output, call)
        return call

    def extract_requirements(self, tender: Any) -> ModelCall:
        return self._call("requirement_extraction", "extract_requirements", EXTRACTION_INSTRUCTIONS, tender_extraction_payload(tender), tender)

    def assess_semantics(self, workspace: MVPWorkspace) -> ModelCall:
        return self._call("semantic_assessment", "assess_semantics", SEMANTIC_INSTRUCTIONS, semantic_assessment_payload(workspace), workspace)


def regional_cost(metrics: list[dict[str, Any]]) -> tuple[float | None, int]:
    total = 0.0
    complete = 0
    for item in metrics:
        if item.get("input_tokens") is None or item.get("output_tokens") is None:
            continue
        # Standard input/output rates; output_tokens includes reasoning tokens.
        total += (item["input_tokens"] * 0.10 + item["output_tokens"] * 0.50) / 1_000_000 * 1.10
        complete += 1
    return (round(total, 10) if complete == len(metrics) else None), complete


def prepare_langsmith_trace(requested: bool) -> tuple[Any | None, str | None, dict[str, Any]]:
    info = {"requested": requested, "automatic_tracing": False, "scope": "two model runs from first synthetic case"}
    if not requested:
        return None, None, info
    load_dotenv(ROOT / ".env")
    endpoint = os.getenv("LANGSMITH_ENDPOINT") or os.getenv("LANGSMITH_API_URL") or ""
    host = urlparse(endpoint).hostname
    if host != "eu.api.smith.langchain.com":
        info.update({"status": "blocked_endpoint_not_verified", "endpoint_host": host})
        return None, None, info
    if not os.getenv("LANGSMITH_API_KEY") or not os.getenv("LANGSMITH_PROJECT"):
        info.update({"status": "blocked_configuration_missing"})
        return None, None, info
    for name in ("LANGSMITH_TRACING", "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2"):
        os.environ[name] = "false"
    try:
        from langsmith import Client
        client = Client(api_url=endpoint, api_key=os.environ["LANGSMITH_API_KEY"])
    except Exception as exc:
        info.update({"status": "blocked_client_initialization", "error_type": type(exc).__name__})
        return None, None, info
    info.update({"status": "ready_eu_endpoint", "endpoint_host": host})
    return client, os.environ["LANGSMITH_PROJECT"], info


def run_evaluation(
    args: argparse.Namespace,
    *,
    provider_override: Any | None = None,
) -> int:
    _, cases_doc = verify_frozen_inputs()
    cases = cases_doc["cases"]
    if RESULTS_PATH.exists():
        raise FileExistsError("evaluation results already exist; refusing to overwrite")
    if STAGE_CHECKPOINT_DIR.exists() and any(STAGE_CHECKPOINT_DIR.rglob("*.json")):
        raise FileExistsError("evaluation stage checkpoints already exist; refusing to overwrite")
    if provider_override is None:
        load_dotenv(ROOT / ".env")
    for name in ("LANGSMITH_TRACING", "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2"):
        os.environ[name] = "false"
    if provider_override is None and not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OpenAI credential unavailable; no model request was made")
    if not PHASE_A_BUDGET_PATH.is_file():
        raise FileNotFoundError("Phase A budget state missing; aggregate limits cannot be enforced")
    phase_a = read_json(PHASE_A_BUDGET_PATH)
    calls_before = int(phase_a["calls_total"])
    reserved_before = float(phase_a["reserved_cost_upper_bound_usd"])
    if calls_before > 40 or reserved_before >= 0.40:
        raise RuntimeError("aggregate model call or cost cap already exhausted")
    provider = provider_override or OpenAIResponsesProvider(
        model="gpt-6-luna",
        reasoning_effort="medium",
        timeout_seconds=90,
        budget_limit_usd=0.40,
        reserved_cost_usd=reserved_before,
        calls_already_made=calls_before,
        max_calls=40,
    )
    trace_client, trace_project, trace_info = prepare_langsmith_trace(args.trace_first_synthetic)
    recording = EvidenceProvider(
        provider,
        trace_client=trace_client,
        trace_project=trace_project,
        trace_case_id=cases[0]["case_id"] if args.trace_first_synthetic and cases else None,
    )
    run_doc: dict[str, Any] = {
        "evidence_type": "synthetic_independent_mvp_evaluation",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "freeze_manifest": FREEZE_PATH.name,
        "model_configuration": {
            "model": provider.model, "reasoning_effort": provider.reasoning_effort,
            "store": False, "automatic_retries": 0, "external_tracing_default": False,
        },
        "aggregate_caps": {"max_total_calls": 40, "budget_usd": 0.40},
        "phase_a_calls_before": calls_before,
        "phase_a_reserved_cost_before_usd": reserved_before,
        "langsmith_trace": trace_info,
        "case_runs": [],
        "status": "in_progress",
    }
    write_json_once(RESULTS_PATH, run_doc)
    for case in cases:
        workspace = build_workspace(case)
        recording.begin_case(case["case_id"])
        started = datetime.now(timezone.utc)
        result = run_qualification(workspace, recording)
        # Persist the complete result before deterministic question generation or scoring.
        case_run: dict[str, Any] = {
            "case_id": case["case_id"],
            "title": case["title"],
            "started_at": started.isoformat(),
            "execution_status": result.execution_status,
            "result": result.model_dump(mode="json"),
            "structured_model_outputs": recording.outputs,
            "provider_errors": recording.errors,
            "call_metrics": recording.metrics,
            "langsmith_traces": recording.traces,
        }
        if result.execution_status == "completed":
            try:
                session_workspace = start_assessment_session(workspace, result)
                session = session_workspace.sessions[0]
                case_run["session"] = {
                    "review_path": session.review_path,
                    "questions": [item.model_dump(mode="json") for item in session.questions],
                }
            except Exception as exc:
                case_run["session_generation_error_type"] = type(exc).__name__
        case_run["ended_at"] = datetime.now(timezone.utc).isoformat()
        run_doc["case_runs"].append(case_run)
        run_doc["model_call_count_total"] = provider.calls_made
        run_doc["model_call_count_new_this_phase"] = provider.calls_made - calls_before
        run_doc["reserved_cost_upper_bound_usd_total"] = round(provider.reserved_cost_usd, 10)
        write_json_incremental(RESULTS_PATH, run_doc)
    if trace_client is not None:
        try:
            trace_client.flush()
        except Exception as exc:
            trace_info["flush_error_type"] = type(exc).__name__
    traces = [item for case in run_doc["case_runs"] for item in case["langsmith_traces"]]
    if trace_client is None:
        trace_info["status"] = trace_info.get("status", "not_requested")
    else:
        trace_info["runs"] = traces
        trace_info["status"] = "submitted" if len(traces) == 2 and all(item["status"] == "submitted_and_flushed" for item in traces) else "partial_or_failed"
    all_metrics = [item for case in run_doc["case_runs"] for item in case.get("call_metrics", [])]
    usage_cost, usage_count = regional_cost(all_metrics)
    run_doc.update({
        "status": "completed_run_scoring_pending",
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "model_call_count_total": provider.calls_made,
        "model_call_count_new_this_phase": provider.calls_made - calls_before,
        "reserved_cost_upper_bound_usd_total": round(provider.reserved_cost_usd, 10),
        "measured_usage_cost_estimate_usd_eu_buffered": usage_cost,
        "usage_complete_calls": usage_count,
        "calls_with_missing_usage": len(all_metrics) - usage_count,
        "langsmith_trace": trace_info,
    })
    write_json_incremental(RESULTS_PATH, run_doc)
    write_json_once(PHASE_B_BUDGET_PATH, {
        "calls_total": provider.calls_made,
        "reserved_cost_upper_bound_usd": round(provider.reserved_cost_usd, 10),
        "model": provider.model,
        "reasoning_effort": provider.reasoning_effort,
        "batch": "R2-08c-Phase-B",
    })
    print(json.dumps({
        "status": run_doc["status"],
        "cases": len(cases),
        "new_model_calls": provider.calls_made - calls_before,
        "total_model_calls_in_task": provider.calls_made,
        "reserved_cost_upper_bound_usd": run_doc["reserved_cost_upper_bound_usd_total"],
        "measured_usage_cost_estimate_usd_eu_buffered": usage_cost,
        "langsmith": trace_info.get("status"),
        "results": RESULTS_PATH.relative_to(ROOT).as_posix(),
    }, indent=2))
    return 0


def score_results() -> dict[str, Any]:
    cases_doc, labels_doc = read_json(CASES_PATH), read_json(LABELS_PATH)
    criteria, results = read_json(CRITERIA_PATH), read_json(RESULTS_PATH)
    cases = {item["case_id"]: item for item in cases_doc["cases"]}
    labels = {item["case_id"]: item for item in labels_doc["cases"]}
    runs = {item["case_id"]: item for item in results.get("case_runs", [])}
    case_scores = []
    status_denominator = status_correct = 0
    question_denominator = question_correct = extra_question_links = 0
    completed = grounded_denominator = grounded_correct = 0
    false_supported = critical_omissions = invented_mandatory = 0
    deadline_denominator = deadline_correct = 0

    for case_id, case in cases.items():
        expected = labels[case_id]
        run = runs.get(case_id, {})
        result = run.get("result", {})
        findings = result.get("findings", [])
        requirements = result.get("extracted_requirements", [])
        if result.get("execution_status") == "completed":
            completed += 1
        requirement_units: dict[str, set[str]] = {}
        requirement_by_unit: dict[str, list[dict[str, Any]]] = {}
        for requirement in requirements:
            units = {
                quote.get("source_unit_id")
                for quote in requirement.get("source_quotes", [])
                if quote.get("source_unit_id")
            }
            requirement_units[requirement["requirement_id"]] = units
            for unit_id in units:
                requirement_by_unit.setdefault(unit_id, []).append(requirement)
        findings_by_unit: dict[str, list[dict[str, Any]]] = {}
        for finding in findings:
            for unit_id in requirement_units.get(finding.get("requirement_id"), set()):
                findings_by_unit.setdefault(unit_id, []).append(finding)

        finding_scores = []
        expected_target_ids: set[str] = set()
        for item in expected.get("findings", []):
            unit_id = expected_unit_id(case, item)
            expected_target_ids.add(unit_id)
            actual = findings_by_unit.get(unit_id, [])
            expected_status = item.get("expected_status")
            if expected_status is None:
                related_requirements = requirement_by_unit.get(unit_id, [])
                invalid = (
                    any(req.get("mandatory") is True for req in related_requirements)
                    or any(finding.get("status") == "confirmed_gap" for finding in actual)
                )
                invented_mandatory += int(invalid)
                finding_scores.append({
                    "target": f"{item['source_excerpt_id']}#{item['source_unit_index']}",
                    "policy": item.get("optional_clause_policy"),
                    "actual_mandatory_values": [req.get("mandatory") for req in related_requirements],
                    "actual_statuses": [finding.get("status") for finding in actual],
                    "correct": not invalid,
                })
                continue
            status_denominator += 1
            correct = len(actual) == 1 and actual[0].get("status") == expected_status
            status_correct += int(correct)
            if expected_status != "supported_match" and any(item.get("status") == "supported_match" for item in actual):
                false_supported += 1
            if item.get("critical") and not actual:
                critical_omissions += 1
            finding_scores.append({
                "target": f"{item['source_excerpt_id']}#{item['source_unit_index']}",
                "expected_status": expected_status,
                "actual_statuses": [entry.get("status") for entry in actual],
                "correct": correct,
                "label_rationale": item["rationale"],
            })

        questions = (run.get("session") or {}).get("questions", [])
        req_units = requirement_units
        actual_question_targets: set[tuple[str, str]] = set()
        for question in questions:
            for req_id in question.get("requirement_ids", []):
                for unit_id in req_units.get(req_id, set()):
                    actual_question_targets.add((question.get("category", ""), unit_id))
        expected_question_targets: set[tuple[str, str]] = set()
        question_scores = []
        for spec in expected.get("expected_question_links", []):
            for target in spec["targets"]:
                unit_id = expected_unit_id(case, target)
                expected_question_targets.add((spec["category"], unit_id))
                question_denominator += 1
                matched = any(
                    question.get("category") == spec["category"]
                    and question.get("recipient") == spec["recipient"]
                    and any(
                        unit_id in req_units.get(req_id, set())
                        for req_id in question.get("requirement_ids", [])
                    )
                    for question in questions
                )
                question_correct += int(matched)
                question_scores.append({
                    "category": spec["category"],
                    "recipient": spec["recipient"],
                    "target": f"{target['source_excerpt_id']}#{target['source_unit_index']}",
                    "correct": matched,
                })
        extra_question_links += len(actual_question_targets - expected_question_targets)

        source_text = {item["excerpt_id"]: item["text"] for item in case["source_excerpts"]}
        unit_text = {
            (excerpt["excerpt_id"], source_unit_identifier(excerpt["excerpt_id"], index, unit)): unit.text
            for excerpt in case["source_excerpts"]
            for index, unit in enumerate(split_source_units(excerpt["text"]))
        }
        for finding in findings:
            excerpt_ids = set(finding.get("source_excerpt_ids", []))
            source_ok = bool(excerpt_ids) and excerpt_ids.issubset(source_text)
            quote_ok = all(
                quote.get("source_excerpt_id") in source_text
                and quote.get("source_unit_id") in unit_text
                and quote.get("quote") == unit_text.get((quote.get("source_excerpt_id"), quote.get("source_unit_id")))
                for quote in finding.get("source_quotes", [])
            )
            linked = set(finding.get("linked_evidence_ids", []))
            supporting = set(finding.get("supporting_evidence_ids", []))
            relationship_ok = supporting.issubset(linked)
            grounded_denominator += 1
            grounded_correct += int(source_ok and quote_ok and relationship_ok)

        expected_deadline = expected.get("expected_deadline_assessment")
        if expected_deadline:
            deadline_denominator += 1
            deadline_correct += int(result.get("deadline_assessment") == expected_deadline)
        forbidden_topics = expected.get("forbidden_requirement_topics", [])
        forbidden_found = [
            requirement.get("requirement_id")
            for requirement in requirements
            if any(topic.casefold() in requirement.get("statement", "").casefold() for topic in forbidden_topics)
        ]
        case_scores.append({
            "case_id": case_id,
            "execution_status": result.get("execution_status", "missing"),
            "finding_scores": finding_scores,
            "question_scores": question_scores,
            "actual_questions": questions,
            "extra_question_target_links": len(actual_question_targets - expected_question_targets),
            "forbidden_requirement_topic_ids": forbidden_found,
            "deadline_expected": expected_deadline,
            "deadline_actual": result.get("deadline_assessment"),
        })

    status_accuracy = status_correct / status_denominator if status_denominator else 0.0
    question_accuracy = question_correct / question_denominator if question_denominator else 0.0
    grounding = grounded_correct / grounded_denominator if grounded_denominator else 0.0
    structural = completed / len(cases) if cases else 0.0
    targets = criteria["targets"]
    gates = {
        "structural_validity": structural >= targets["normal_case_structural_validity"]["minimum"],
        "status_accuracy": status_accuracy >= targets["requirement_status_accuracy"]["minimum"],
        "zero_false_supported_match": false_supported == 0,
        "zero_critical_omissions": critical_omissions == 0,
        "zero_invented_mandatory": invented_mandatory == 0,
        "grounding": grounding >= targets["grounding_or_explicit_unknown"]["minimum"],
        "question_routing": question_accuracy >= targets["expected_question_routing"]["minimum"],
        "deadline_precision": deadline_denominator == deadline_correct,
    }
    automated_pass = all(gates.values())
    report = {
        "evidence_type": "offline_scoring_for_frozen_synthetic_evaluation",
        "scored_at": datetime.now(timezone.utc).isoformat(),
        "freeze_manifest": FREEZE_PATH.name,
        "case_count": len(cases),
        "completed_cases": completed,
        "status_accuracy": {"correct": status_correct, "denominator": status_denominator, "value": round(status_accuracy, 4)},
        "question_routing": {"correct_links": question_correct, "denominator": question_denominator, "value": round(question_accuracy, 4)},
        "source_grounding": {"valid_findings": grounded_correct, "denominator": grounded_denominator, "value": round(grounding, 4)},
        "critical_false_supported_match_count": false_supported,
        "critical_requirement_omission_count": critical_omissions,
        "invented_mandatory_clause_count": invented_mandatory,
        "extra_question_target_link_count": extra_question_links,
        "deadline_checks": {"correct": deadline_correct, "denominator": deadline_denominator},
        "gates": gates,
        "overall_gate": "pending_manual_review" if automated_pass else "fail",
        "manual_review_status": "pending",
        "case_scores": case_scores,
        "limitations": [
            "Synthetic model-component evaluation, not a real-tender benchmark.",
            "Labels were authored before execution; no LLM judge was used.",
            "Semantic completeness, rationale quality, and question quality require human review.",
        ],
    }
    write_json_once(SCORED_PATH, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--validate-only", action="store_true")
    group.add_argument("--freeze", action="store_true")
    group.add_argument("--run", action="store_true")
    group.add_argument("--score", action="store_true")
    parser.add_argument("--trace-first-synthetic", action="store_true")
    args = parser.parse_args()
    try:
        if args.validate_only:
            print(json.dumps({"status": "validation_passed", **validate_fixture(include_labels=True)}, indent=2))
            return 0
        if args.freeze:
            print(json.dumps(freeze(), indent=2))
            return 0
        if args.run:
            return run_evaluation(args)
        report = score_results()
        print(json.dumps({
            "status": report["overall_gate"],
            "cases": report["case_count"],
            "completed_cases": report["completed_cases"],
            "status_accuracy": report["status_accuracy"],
            "question_routing": report["question_routing"],
            "critical_false_supported_match_count": report["critical_false_supported_match_count"],
            "critical_requirement_omission_count": report["critical_requirement_omission_count"],
            "results": SCORED_PATH.relative_to(ROOT).as_posix(),
        }, indent=2))
        return 0
    except Exception as exc:
        # Error output excludes exception text, source text, credentials, and payloads.
        print(json.dumps({"status": "error", "error_type": type(exc).__name__}, indent=2))
        return 10


if __name__ == "__main__":
    raise SystemExit(main())
