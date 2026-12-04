"""Injectable Responses API provider with bounded retries and privacy-safe metrics."""

from __future__ import annotations

import os
import json
import time
from dataclasses import dataclass
from typing import Any, Protocol, TypeVar

from openai import OpenAI
from pydantic import BaseModel, ValidationError

from ..models import MVPWorkspace, Tender
from .diagnostics import safe_validation_diagnostics
from .prompts import (
    EXTRACTION_INSTRUCTIONS,
    SEMANTIC_INSTRUCTIONS,
    encode_payload,
    semantic_assessment_payload,
    tender_extraction_payload,
)
from .schemas import (
    ModelCallMetrics,
    SourceUnitRequirementExtractionOutput,
    SemanticModelAssessmentOutput,
    ValidationDiagnostic,
)
from .semantic_contract import canonical_semantic_requirement_ids


T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class ModelCall:
    output: BaseModel
    metrics: ModelCallMetrics


class QualificationProvider(Protocol):
    def extract_requirements(self, tender: Tender) -> ModelCall: ...

    def assess_semantics(self, workspace: MVPWorkspace) -> ModelCall: ...


class ModelProviderError(RuntimeError):
    """Provider error that omits raw request/response text and credentials."""

    def __init__(
        self,
        code: str,
        error_type: str,
        stage: str,
        metrics: ModelCallMetrics,
        validation_issues: list[ValidationDiagnostic] | None = None,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.error_type = error_type
        self.stage = stage
        self.metrics = metrics
        self.validation_issues = validation_issues or []


class OpenAIResponsesProvider:
    """Structured Responses adapter with optional bounded spend and call limits."""

    _GPT6_LUNA_INPUT_USD_PER_MILLION = 0.10
    _GPT6_LUNA_OUTPUT_USD_PER_MILLION = 0.50
    _REGIONAL_PRICE_BUFFER = 1.10
    _REQUEST_ENVELOPE_BYTES = 2048

    def __init__(
        self,
        model: str = "gpt-5-mini",
        reasoning_effort: str | None = "medium",
        client: Any | None = None,
        timeout_seconds: float = 90.0,
        budget_limit_usd: float | None = None,
        reserved_cost_usd: float = 0.0,
        calls_already_made: int = 0,
        max_calls: int | None = None,
    ) -> None:
        if reasoning_effort not in {None, "none", "low", "medium", "high", "xhigh", "max"}:
            raise ValueError("unsupported reasoning effort")
        if budget_limit_usd is not None and model != "gpt-6-luna":
            raise ValueError("the bounded cost estimate is configured only for gpt-6-luna")
        self.model = model
        self.reasoning_effort = reasoning_effort
        self._client = client
        self.timeout_seconds = timeout_seconds
        self.budget_limit_usd = budget_limit_usd
        self.reserved_cost_usd = reserved_cost_usd
        self.calls_made = calls_already_made
        self.max_calls = max_calls

    def extract_requirements(self, tender: Tender) -> ModelCall:
        return self._call(
            stage="requirement_extraction",
            output_schema=SourceUnitRequirementExtractionOutput,
            instructions=EXTRACTION_INSTRUCTIONS,
            payload=tender_extraction_payload(tender),
            max_output_tokens=5000,
        )

    def assess_semantics(self, workspace: MVPWorkspace) -> ModelCall:
        return self._call(
            stage="semantic_assessment",
            output_schema=SemanticModelAssessmentOutput,
            instructions=SEMANTIC_INSTRUCTIONS,
            payload=semantic_assessment_payload(workspace),
            max_output_tokens=7000,
        )

    def correct_semantics(
        self,
        workspace: MVPWorkspace,
        expected_requirement_ids: tuple[str, ...],
        mismatch: ValidationDiagnostic,
    ) -> ModelCall:
        """Make one bounded correction call using the identical semantic payload."""
        if expected_requirement_ids != canonical_semantic_requirement_ids(workspace):
            raise ValueError("semantic recovery contract no longer matches the assessment workspace")
        correction = (
            "\n\nCORRECTION REQUEST: The prior semantic response was rejected because its assessment IDs "
            "did not match the canonical requirement set. Reassess the same supplied cases and return exactly "
            "one record for each expected ID, with no duplicate or unexpected IDs. "
            f"Expected requirement IDs: {list(expected_requirement_ids)!r}. "
            f"Missing IDs: {mismatch.missing_requirement_ids!r}. "
            f"Duplicate IDs: {mismatch.duplicate_requirement_ids!r}. "
            f"Unexpected IDs: {mismatch.unexpected_requirement_ids!r}. "
            "Use the same source and company evidence as the prior request; do not add facts or requirements."
        )
        return self._call(
            stage="semantic_assessment_recovery",
            output_schema=SemanticModelAssessmentOutput,
            instructions=SEMANTIC_INSTRUCTIONS + correction,
            payload=semantic_assessment_payload(workspace),
            max_output_tokens=7000,
        )

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        if not os.getenv("OPENAI_API_KEY"):
            raise RuntimeError("missing OpenAI credential")
        self._client = OpenAI(max_retries=0, timeout=self.timeout_seconds)
        return self._client

    def _call(
        self,
        *,
        stage: str,
        output_schema: type[T],
        instructions: str,
        payload: dict[str, Any],
        max_output_tokens: int,
    ) -> ModelCall:
        started = time.perf_counter()
        request_started = False
        returned_model = None
        usage_values: dict[str, int | None] = {
            "input_tokens": None,
            "output_tokens": None,
            "cached_input_tokens": None,
            "reasoning_tokens": None,
        }
        try:
            client = self._get_client()
            reserved_cost = self._reserve_request_budget(
                stage=stage,
                instructions=instructions,
                payload=payload,
                output_schema=output_schema,
                max_output_tokens=max_output_tokens,
                started=started,
                usage_values=usage_values,
            )
            if reserved_cost is not None:
                self.reserved_cost_usd += reserved_cost
            if self.max_calls is not None and self.calls_made >= self.max_calls:
                metrics = self._metrics(stage, returned_model, started, usage_values, False, False)
                raise ModelProviderError("call_limit_exceeded", "CallLimit", stage, metrics)
            self.calls_made += 1
            request_started = True
            try:
                request = {
                    "model": self.model,
                    "instructions": instructions,
                    "input": encode_payload(payload),
                    "text_format": output_schema,
                    "store": False,
                    "max_output_tokens": max_output_tokens,
                }
                if self.reasoning_effort is not None:
                    request["reasoning"] = {"effort": self.reasoning_effort}
                response = client.responses.parse(**request)
            except ValidationError as exc:
                metrics = self._metrics(stage, returned_model, started, usage_values, False, request_started)
                raise ModelProviderError(
                    "invalid_model_response", "ValidationError", stage, metrics,
                    validation_issues=safe_validation_diagnostics(
                        exc,
                        invariant_id=f"{stage.upper()}_SCHEMA_VALIDATION",
                    ),
                ) from None
            returned_model = getattr(response, "model", None)
            usage = getattr(response, "usage", None)
            if usage is not None:
                usage_values["input_tokens"] = getattr(usage, "input_tokens", None)
                usage_values["output_tokens"] = getattr(usage, "output_tokens", None)
                input_details = getattr(usage, "input_tokens_details", None)
                output_details = getattr(usage, "output_tokens_details", None)
                usage_values["cached_input_tokens"] = (
                    getattr(input_details, "cached_tokens", None) if input_details else None
                )
                usage_values["reasoning_tokens"] = (
                    getattr(output_details, "reasoning_tokens", None) if output_details else None
                )

            parsed = getattr(response, "output_parsed", None)
            if getattr(response, "status", None) != "completed" or parsed is None:
                metrics = self._metrics(stage, returned_model, started, usage_values, False, request_started)
                raise ModelProviderError(
                    "invalid_model_response",
                    "UnparsedOrIncompleteResponse",
                    stage,
                    metrics,
                )
            try:
                output = output_schema.model_validate(parsed)
            except ValidationError as exc:
                metrics = self._metrics(stage, returned_model, started, usage_values, False, request_started)
                raise ModelProviderError(
                    "invalid_model_response",
                    "ValidationError",
                    stage,
                    metrics,
                    validation_issues=safe_validation_diagnostics(
                        exc,
                        invariant_id=f"{stage.upper()}_SCHEMA_VALIDATION",
                    ),
                ) from None

            return ModelCall(
                output=output,
                metrics=self._metrics(stage, returned_model, started, usage_values, True, request_started),
            )
        except ModelProviderError:
            raise
        except Exception as exc:
            metrics = self._metrics(stage, returned_model, started, usage_values, False, request_started)
            code = "missing_credentials" if not request_started and "credential" in str(exc).casefold() else "provider_error"
            raise ModelProviderError(code, type(exc).__name__, stage, metrics) from None

    def _reserve_request_budget(
        self,
        *,
        stage: str,
        instructions: str,
        payload: dict[str, Any],
        output_schema: type[T],
        max_output_tokens: int,
        started: float,
        usage_values: dict[str, int | None],
    ) -> float | None:
        if self.budget_limit_usd is None:
            return None
        if self.max_calls is not None and self.calls_made >= self.max_calls:
            metrics = self._metrics(stage, None, started, usage_values, False, False)
            raise ModelProviderError("call_limit_exceeded", "CallLimit", stage, metrics)
        encoded_input = encode_payload(payload)
        schema_json = json.dumps(output_schema.model_json_schema(), ensure_ascii=False, separators=(",", ":"))
        input_token_upper_bound = (
            len(instructions.encode("utf-8"))
            + len(encoded_input.encode("utf-8"))
            + len(schema_json.encode("utf-8"))
            + self._REQUEST_ENVELOPE_BYTES
        )
        price_buffer = self._REGIONAL_PRICE_BUFFER
        cost_bound = price_buffer * (
            input_token_upper_bound * self._GPT6_LUNA_INPUT_USD_PER_MILLION
            + max_output_tokens * self._GPT6_LUNA_OUTPUT_USD_PER_MILLION
        ) / 1_000_000
        if self.reserved_cost_usd + cost_bound > self.budget_limit_usd:
            metrics = self._metrics(stage, None, started, usage_values, False, False)
            raise ModelProviderError("budget_limit_exceeded", "BudgetLimit", stage, metrics)
        return cost_bound

    def _metrics(
        self,
        stage: str,
        returned_model: str | None,
        started: float,
        usage: dict[str, int | None],
        success: bool,
        request_attempted: bool,
    ) -> ModelCallMetrics:
        estimated_cost_usd = None
        if (
            self.model == "gpt-6-luna"
            and usage["input_tokens"] is not None
            and usage["output_tokens"] is not None
        ):
            # Conservative estimate: cached input uses the standard input rate;
            # reasoning tokens are already included in output_tokens.
            estimated_cost_usd = round((
                usage["input_tokens"] * self._GPT6_LUNA_INPUT_USD_PER_MILLION
                + usage["output_tokens"] * self._GPT6_LUNA_OUTPUT_USD_PER_MILLION
            ) / 1_000_000, 8)
        return ModelCallMetrics(
            stage=stage,
            requested_model=self.model,
            returned_model=returned_model,
            elapsed_ms=round((time.perf_counter() - started) * 1000, 2),
            input_tokens=usage["input_tokens"],
            output_tokens=usage["output_tokens"],
            cached_input_tokens=usage["cached_input_tokens"],
            reasoning_tokens=usage["reasoning_tokens"],
            estimated_cost_usd=estimated_cost_usd,
            request_attempted=request_attempted,
            success=success,
        )
