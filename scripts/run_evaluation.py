#!/usr/bin/env python3
"""Evaluate the existing tender-qualification model component with synthetic cases."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_PATH = ROOT / "n8n" / "workflow.json"
PROMPT_PATH = ROOT / "n8n" / "qualification_prompt.txt"
CASES_PATH = ROOT / "langsmith" / "test_cases.json"
RESULTS_PATH = ROOT / "langsmith" / "evaluation_results.json"
SUMMARY_PATH = ROOT / "langsmith" / "evaluation_summary.md"
MODEL = "gpt-5-mini"
PRICING_AS_OF = "2026-11-30"
PRICING_URL = "https://developers.openai.com/api/docs/models/gpt-5-mini"
INPUT_USD_PER_MILLION = 0.25
CACHED_INPUT_USD_PER_MILLION = 0.025
OUTPUT_USD_PER_MILLION = 2.00
ALLOWED_STATUSES = {
    "supported_match",
    "confirmed_gap",
    "insufficient_evidence",
    "unclear_requirement",
}
REQUIRED_FINDING_FIELDS = {
    "statement_id",
    "statement_type",
    "tender_statement",
    "assessment_status",
    "relevant_company_information",
    "supporting_evidence",
    "evidence_based_explanation",
    "source_references",
}
REQUIRED_ASSESSMENT_FIELDS = {
    "executive_summary",
    "service_relevance",
    "findings",
    "missing_company_evidence",
    "missing_tender_information",
    "follow_up_questions",
    "recommended_human_verification_steps",
    "explicit_limitations",
    "human_review_required",
}


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def get_node(workflow: dict[str, Any], name: str) -> dict[str, Any]:
    matches = [node for node in workflow.get("nodes", []) if node.get("name") == name]
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one workflow node named {name!r}.")
    return matches[0]


def model_input_statements(model_input: dict[str, Any]) -> list[dict[str, Any]]:
    fixture = model_input.get("tender_fixture_json")
    if not isinstance(fixture, dict):
        raise ValueError("Each case must contain a tender_fixture_json object.")
    statements = fixture.get("service_scope_statements", [])
    criteria = fixture.get("selection_criteria", {}).get("included", [])
    if not isinstance(statements, list) or not isinstance(criteria, list):
        raise ValueError("Fixture statements and selection criteria must be arrays.")
    combined = statements + criteria
    ids: set[str] = set()
    for item in combined:
        if not isinstance(item, dict):
            raise ValueError("Each tender statement must be an object.")
        statement_id = item.get("statement_id")
        statement_type = item.get("statement_type")
        if not isinstance(statement_id, str) or not statement_id:
            raise ValueError("Every tender statement needs a non-empty statement_id.")
        if statement_id in ids:
            raise ValueError(f"Duplicate statement_id in model input: {statement_id}.")
        if statement_type not in {"service_scope", "selection_criterion"}:
            raise ValueError(f"Unsupported statement_type for {statement_id}.")
        ids.add(statement_id)
    if not isinstance(model_input.get("company_profile"), str):
        raise ValueError("Each case must contain a synthetic company_profile string.")
    return combined


def build_messages(
    case: dict[str, Any],
    system_prompt: str,
    user_template: str,
) -> list[dict[str, str]]:
    model_input = case["model_input"]
    fixture_text = json.dumps(
        model_input["tender_fixture_json"], ensure_ascii=False, indent=2
    )
    user_message = user_template.replace(
        "{{ $json.tender_fixture_json }}", fixture_text
    ).replace("{{ $json.company_profile }}", model_input["company_profile"])
    if "{{ $json." in user_message:
        raise ValueError("Unresolved n8n expression remains in the model input.")
    expected_json = json.dumps(case.get("expected", {}), ensure_ascii=False)
    if expected_json and expected_json in user_message:
        raise ValueError("Expected answers must not be included in model input.")
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_message},
    ]


def validate_assets() -> tuple[dict[str, Any], str, str, list[dict[str, Any]]]:
    workflow = read_json(WORKFLOW_PATH)
    if not isinstance(workflow.get("nodes"), list):
        raise ValueError("Workflow nodes are missing or invalid.")
    ai_node = get_node(workflow, "AI Tender Qualification")
    model = ai_node.get("parameters", {}).get("modelId", {}).get("value")
    if model != MODEL:
        raise ValueError(f"Workflow model is {model!r}; expected {MODEL!r}.")
    prompt = PROMPT_PATH.read_text(encoding="utf-8").strip()
    responses = ai_node.get("parameters", {}).get("responses", {}).get("values", [])
    if len(responses) != 2 or responses[0].get("role") != "system":
        raise ValueError("Workflow must define separate system and user messages.")
    embedded_prompt = responses[0].get("content", "").strip()
    if prompt != embedded_prompt:
        raise ValueError("Prompt file and embedded workflow system prompt differ.")
    user_template = responses[1].get("content", "")
    if user_template.startswith("="):
        user_template = user_template[1:]
    for placeholder in ("{{ $json.tender_fixture_json }}", "{{ $json.company_profile }}"):
        if placeholder not in user_template:
            raise ValueError(f"Workflow user message is missing {placeholder}.")
    output_format = ai_node.get("parameters", {}).get("options", {}).get("textFormat", {})
    if output_format.get("textOptions", {}).get("type") != "json_object":
        raise ValueError("Workflow output format is not JSON Object.")
    cases_doc = read_json(CASES_PATH)
    if not isinstance(cases_doc, dict):
        raise ValueError("Test-case file must contain a JSON object.")
    cases = cases_doc.get("cases")
    if cases_doc.get("model") != MODEL or not isinstance(cases, list) or len(cases) != 10:
        raise ValueError("Expected exactly 10 test cases configured for GPT-5-mini.")
    case_ids: set[str] = set()
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError("Every test case must be an object.")
        case_id = case.get("case_id")
        if not isinstance(case_id, str) or case_id in case_ids:
            raise ValueError("Test case identifiers must be unique non-empty strings.")
        case_ids.add(case_id)
        statements = model_input_statements(case.get("model_input", {}))
        expected = case.get("expected", {})
        expected_statuses = expected.get("finding_statuses")
        rationales = expected.get("rationales")
        statement_ids = {item["statement_id"] for item in statements}
        if not isinstance(expected_statuses, dict) or set(expected_statuses) != statement_ids:
            raise ValueError(f"Expected statuses do not cover the input statements in {case_id}.")
        if not isinstance(rationales, dict) or set(rationales) != statement_ids:
            raise ValueError(f"Expected rationales do not cover the input statements in {case_id}.")
        if any(status not in ALLOWED_STATUSES for status in expected_statuses.values()):
            raise ValueError(f"Unsupported expected status in {case_id}.")
        messages = build_messages(case, prompt, user_template)
        raw_model_input = "\n".join(message["content"] for message in messages)
        if re.search(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", raw_model_input):
            raise ValueError(f"Potential email pattern found in synthetic model input {case_id}.")
    statuses = {status for case in cases for status in case["expected"]["finding_statuses"].values()}
    if statuses != ALLOWED_STATUSES:
        raise ValueError("Test set must cover all four assessment statuses.")
    return workflow, prompt, user_template, cases


def validate_assessment(
    assessment: Any, statements: list[dict[str, Any]]
) -> tuple[bool, list[str]]:
    errors: list[str] = []
    if not isinstance(assessment, dict):
        return False, ["response is not a JSON object"]
    missing = sorted(REQUIRED_ASSESSMENT_FIELDS - set(assessment))
    if missing:
        errors.append("missing assessment fields: " + ", ".join(missing))
    if not isinstance(assessment.get("executive_summary"), str):
        errors.append("executive_summary must be a string")
    if not isinstance(assessment.get("service_relevance"), str):
        errors.append("service_relevance must be a string")
    findings = assessment.get("findings")
    if not isinstance(findings, list):
        errors.append("findings must be an array")
        findings = []
    expected = {item["statement_id"]: item["statement_type"] for item in statements}
    actual_ids: list[str] = []
    for index, finding in enumerate(findings):
        if not isinstance(finding, dict):
            errors.append(f"finding {index} is not an object")
            continue
        missing_fields = sorted(REQUIRED_FINDING_FIELDS - set(finding))
        if missing_fields:
            errors.append(f"finding {index} is missing fields: " + ", ".join(missing_fields))
        statement_id = finding.get("statement_id")
        if not isinstance(statement_id, str):
            errors.append(f"finding {index} has no string statement_id")
            continue
        actual_ids.append(statement_id)
        if statement_id not in expected:
            errors.append(f"unexpected statement_id: {statement_id}")
        elif finding.get("statement_type") != expected[statement_id]:
            errors.append(f"wrong statement_type for {statement_id}")
        if finding.get("assessment_status") not in ALLOWED_STATUSES:
            errors.append(f"invalid assessment_status for {statement_id}")
        for field in (
            "tender_statement",
            "relevant_company_information",
            "supporting_evidence",
            "evidence_based_explanation",
        ):
            if not isinstance(finding.get(field), str):
                errors.append(f"{field} must be a string for {statement_id}")
        if not isinstance(finding.get("source_references"), list) or not all(
            isinstance(value, str) for value in finding.get("source_references", [])
        ):
            errors.append(f"source_references must be an array of strings for {statement_id}")
    if len(actual_ids) != len(expected) or set(actual_ids) != set(expected):
        errors.append("finding IDs do not cover each input statement exactly once")
    if len(actual_ids) != len(set(actual_ids)):
        errors.append("duplicate finding IDs")
    for field in (
        "missing_company_evidence",
        "missing_tender_information",
        "follow_up_questions",
        "recommended_human_verification_steps",
        "explicit_limitations",
    ):
        value = assessment.get(field)
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            errors.append(f"{field} must be an array of strings")
    questions = assessment.get("follow_up_questions")
    if isinstance(questions, list) and len(questions) > 5:
        errors.append("more than five follow-up questions")
    if assessment.get("human_review_required") is not True:
        errors.append("human_review_required must be true")
    return not errors, errors


def get_value(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def usage_record(usage: Any) -> dict[str, Any] | None:
    if usage is None:
        return None
    input_tokens = get_value(usage, "input_tokens")
    output_tokens = get_value(usage, "output_tokens")
    input_details = get_value(usage, "input_tokens_details")
    output_details = get_value(usage, "output_tokens_details")
    cached_tokens = get_value(input_details, "cached_tokens")
    reasoning_tokens = get_value(output_details, "reasoning_tokens")
    total_tokens = get_value(usage, "total_tokens")
    return {
        "input_tokens": input_tokens,
        "cached_input_tokens": cached_tokens,
        "uncached_input_tokens": (
            max(0, input_tokens - cached_tokens)
            if isinstance(input_tokens, int) and isinstance(cached_tokens, int)
            else None
        ),
        "output_tokens_including_reasoning": output_tokens,
        "reasoning_tokens_included_in_output": reasoning_tokens,
        "total_tokens": total_tokens,
    }


def estimate_cost(usage: dict[str, Any] | None) -> dict[str, Any]:
    if not usage or not isinstance(usage.get("input_tokens"), int) or not isinstance(
        usage.get("output_tokens_including_reasoning"), int
    ):
        return {"estimated_cost_usd": None, "assumption": "Usage details unavailable."}
    cached = usage.get("cached_input_tokens")
    assumption = None
    if not isinstance(cached, int):
        cached = 0
        assumption = "Cached-input count unavailable; cost assumes all reported input tokens were uncached."
    cached = max(0, min(cached, usage["input_tokens"]))
    uncached = usage["input_tokens"] - cached
    output_tokens = usage["output_tokens_including_reasoning"]
    # Responses API output_tokens already includes reasoning tokens; do not add them again.
    cost = (
        uncached * INPUT_USD_PER_MILLION
        + cached * CACHED_INPUT_USD_PER_MILLION
        + output_tokens * OUTPUT_USD_PER_MILLION
    ) / 1_000_000
    return {
        "estimated_cost_usd": round(cost, 10),
        "assumption": assumption or "Calculated from reported input/output usage and published standard token rates.",
    }


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_results(results: dict[str, Any]) -> None:
    RESULTS_PATH.write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    write_summary(results)


def write_summary(results: dict[str, Any]) -> None:
    if not isinstance(results, dict):
        results = {}
    status = results.get("status") or "not_run"
    raw_cases = results.get("cases")
    cases = raw_cases if isinstance(raw_cases, list) else []
    case_records = [case for case in cases if isinstance(case, dict)]
    completed = [
        case for case in case_records
        if case.get("execution_status") == "completed"
    ]
    errors = len(cases) - len(completed)
    aggregate = results.get("aggregate")
    if not isinstance(aggregate, dict):
        aggregate = {}
    score = aggregate.get("status_accuracy")
    if status == "not_run":
        content = (
            "# Tender Qualification Evaluation Summary\n\n"
            "**Status: not run.** No model API calls have been made. The evaluation runner and ten synthetic cases are prepared; execute `python scripts/run_evaluation.py` when ready.\n"
        )
    else:
        is_number = lambda value: (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(float(value))
        )
        accuracy_text = f"{score:.1%}" if is_number(score) else "not available"
        total_cost = aggregate.get("estimated_cost_usd")
        cost_text = f"${total_cost:.8f}" if is_number(total_cost) else "not available"
        mean_latency = aggregate.get("mean_elapsed_seconds")
        latency_text = f"{mean_latency:.2f} s" if is_number(mean_latency) else "not available"
        content = (
            "# Tender Qualification Evaluation Summary\n\n"
            f"**Status:** {status}\n\n"
            f"- Model component: `{results.get('model', MODEL)}`\n"
            f"- Completed cases: {len(completed)} / {len(cases)}; non-completed cases: {errors}\n"
            f"- Expected finding-status accuracy: {accuracy_text}\n"
            f"- Mean elapsed time per completed case: {latency_text}\n"
            f"- Estimated API cost: {cost_text}\n"
            "- Scope: model-component evaluation, not an end-to-end n8n evaluation.\n"
            "- Semantic quality beyond status agreement requires manual review.\n"
        )
    SUMMARY_PATH.write_text(content, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="validate local configuration and synthetic cases without API calls",
    )
    args = parser.parse_args()
    try:
        workflow, system_prompt, user_template, cases = validate_assets()
    except (OSError, json.JSONDecodeError, ValueError, KeyError) as exc:
        print(f"Offline validation failed: {exc}", file=sys.stderr)
        return 2

    if args.validate_only:
        print(
            f"Offline validation passed: {len(cases)} cases, four statuses, "
            f"model {MODEL}, prompt and fixture format synchronized. No API calls made."
        )
        return 0

    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env", override=False)
    except ImportError:
        print("Missing python-dotenv. Install dependencies with: python -m pip install -r requirements.txt", file=sys.stderr)
        return 2

    import os

    for optional_env in ("LANGSMITH_ENDPOINT", "LANGSMITH_PROJECT"):
        if not os.environ.get(optional_env, "").strip():
            os.environ.pop(optional_env, None)

    missing_env = [
        name
        for name in ("OPENAI_API_KEY", "LANGSMITH_API_KEY")
        if not os.environ.get(name, "").strip()
    ]
    if os.environ.get("LANGSMITH_TRACING", "").strip().lower() != "true":
        missing_env.append("LANGSMITH_TRACING=true")
    if missing_env:
        print(
            "Evaluation not started. Configure required values in the ignored .env file: "
            + ", ".join(missing_env),
            file=sys.stderr,
        )
        return 2

    try:
        from langsmith import traceable
        from langsmith.run_helpers import get_current_run_tree
        from langsmith.wrappers import wrap_openai
        from openai import OpenAI
    except ImportError as exc:
        print(f"Missing evaluation dependency ({type(exc).__name__}). Install requirements.txt first.", file=sys.stderr)
        return 2

    project_name = os.environ.get("LANGSMITH_PROJECT", "").strip() or "tender-qualification-r1-evaluation"
    openai_client = wrap_openai(OpenAI(max_retries=0))

    class TracedCallError(Exception):
        def __init__(self, trace_id: str | None, error_type: str, status_code: int | None):
            super().__init__("OpenAI Responses API call failed.")
            self.trace_id = trace_id
            self.error_type = error_type
            self.status_code = status_code

    @traceable(
        name="tender-qualification-model-call",
        run_type="chain",
        project_name=project_name,
        metadata={"component": "qualification-model", "model": MODEL},
        tags=["round-1", "synthetic-evaluation"],
    )
    def traced_model_call(case_id: str, messages: list[dict[str, str]]) -> dict[str, Any]:
        tree = get_current_run_tree()
        trace_id = str(tree.id) if tree is not None else None
        try:
            response = openai_client.responses.create(
                model=MODEL,
                input=messages,
                text={"format": {"type": "json_object"}},
                store=False,
            )
        except Exception as exc:
            status_code = getattr(exc, "status_code", None)
            raise TracedCallError(trace_id, type(exc).__name__, status_code) from None
        usage = usage_record(get_value(response, "usage"))
        return {
            "case_id": case_id,
            "trace_id": trace_id,
            "response_id": get_value(response, "id"),
            "model": get_value(response, "model", MODEL),
            "output_text": get_value(response, "output_text", ""),
            "usage": usage,
        }

    started_at = now_utc()
    results: dict[str, Any] = {
        "schema_version": "1.0",
        "status": "running",
        "started_at_utc": started_at,
        "completed_at_utc": None,
        "model": MODEL,
        "evaluation_scope": "model_component_only_not_end_to_end_n8n",
        "pricing": {
            "as_of_date": PRICING_AS_OF,
            "source_url": PRICING_URL,
            "currency": "USD",
            "rates_per_million_tokens": {
                "uncached_input": INPUT_USD_PER_MILLION,
                "cached_input": CACHED_INPUT_USD_PER_MILLION,
                "output_including_reasoning": OUTPUT_USD_PER_MILLION,
            },
            "reasoning_token_note": "Reasoning tokens are included in output_tokens and are not added separately.",
        },
        "cases": [],
        "aggregate": None,
    }
    write_results(results)

    for case in cases:
        case_id = case["case_id"]
        statements = model_input_statements(case["model_input"])
        messages = build_messages(case, system_prompt, user_template)
        case_started = time.perf_counter()
        record: dict[str, Any] = {
            "case_id": case_id,
            "scenario": case["scenario"],
            "execution_status": "error",
            "trace_id": None,
            "elapsed_seconds": None,
            "usage": None,
            "estimated_cost": None,
            "structural_validation": {"valid": False, "errors": []},
            "status_comparison": None,
            "expected": case["expected"],
            "actual_assessment": None,
            "error": None,
        }
        try:
            call_result = traced_model_call(case_id, messages)
            record["trace_id"] = call_result.get("trace_id")
            record["elapsed_seconds"] = round(time.perf_counter() - case_started, 4)
            record["usage"] = call_result.get("usage")
            record["estimated_cost"] = estimate_cost(record["usage"])
            record["response_id"] = call_result.get("response_id")
            record["actual_model"] = call_result.get("model")
            output_text = call_result.get("output_text", "")
            try:
                assessment = json.loads(output_text)
            except (json.JSONDecodeError, TypeError):
                assessment = None
                errors = ["model output was not valid JSON"]
                valid = False
            else:
                valid, errors = validate_assessment(assessment, statements)
            record["structural_validation"] = {"valid": valid, "errors": errors}
            record["actual_assessment"] = assessment
            if assessment is not None:
                expected_statuses = case["expected"]["finding_statuses"]
                actual_statuses = {
                    finding.get("statement_id"): finding.get("assessment_status")
                    for finding in assessment.get("findings", [])
                    if isinstance(finding, dict)
                }
                comparisons = {
                    statement_id: {
                        "expected": expected_status,
                        "actual": actual_statuses.get(statement_id),
                        "matched": actual_statuses.get(statement_id) == expected_status,
                        "rationale": case["expected"]["rationales"][statement_id],
                    }
                    for statement_id, expected_status in expected_statuses.items()
                }
                record["status_comparison"] = comparisons
            record["execution_status"] = "completed" if valid else "invalid_model_output"
        except TracedCallError as exc:
            record["trace_id"] = exc.trace_id
            record["elapsed_seconds"] = round(time.perf_counter() - case_started, 4)
            record["error"] = {
                "type": exc.error_type,
                "http_status": exc.status_code,
                "message": "OpenAI Responses API call failed; inspect the associated trace and provider account for details.",
            }
        except Exception as exc:
            record["elapsed_seconds"] = round(time.perf_counter() - case_started, 4)
            record["error"] = {
                "type": type(exc).__name__,
                "message": "Case processing failed; inspect local runner diagnostics.",
            }
        results["cases"].append(record)
        write_results(results)
        print(f"{case_id}: {record['execution_status']} (trace {record['trace_id'] or 'unavailable'})")

    completed_at = now_utc()
    completed = [case for case in results["cases"] if case["execution_status"] == "completed"]
    expected_total = sum(len(case["expected"]["finding_statuses"]) for case in cases)
    matched_total = sum(
        1
        for case in results["cases"]
        if case.get("structural_validation", {}).get("valid") is True
        for item in (case.get("status_comparison") or {}).values()
        if item["matched"]
    )
    elapsed_values = [case["elapsed_seconds"] for case in completed if case.get("elapsed_seconds") is not None]
    costs = [
        case["estimated_cost"]["estimated_cost_usd"]
        for case in completed
        if isinstance(case.get("estimated_cost", {}).get("estimated_cost_usd"), (int, float))
    ]
    results["completed_at_utc"] = completed_at
    errors_count = len(results["cases"]) - len(completed)
    results["status"] = "completed" if errors_count == 0 else "completed_with_errors"
    results["aggregate"] = {
        "case_count": len(results["cases"]),
        "completed_case_count": len(completed),
        "error_or_invalid_case_count": errors_count,
        "finding_statuses_matched": matched_total,
        "finding_statuses_compared": expected_total,
        "status_accuracy": matched_total / expected_total if expected_total else None,
        "mean_elapsed_seconds": sum(elapsed_values) / len(elapsed_values) if elapsed_values else None,
        "estimated_cost_usd": round(math.fsum(costs), 10) if costs else None,
    }
    write_results(results)
    print(f"Results: {RESULTS_PATH.relative_to(ROOT)}")
    print(f"Summary: {SUMMARY_PATH.relative_to(ROOT)}")
    return 0 if errors_count == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
