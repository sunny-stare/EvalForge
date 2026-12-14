"""Bounded text-only execution on OpenAI's Chat Completions API."""

import http.client
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import format_datetime, parsedate_to_datetime
from pathlib import Path
from threading import Lock
from time import monotonic, sleep

from evalforge.contracts import Case, IncompleteResponseError, Response
from evalforge.schema import load_json

MODEL_FAMILY = "gpt-5.4-mini"
MODEL = f"{MODEL_FAMILY}-2026-03-17"
CONTEXT_TOKENS = 400_000
INPUT_NANOUSD_PER_TOKEN = 750
OUTPUT_NANOUSD_PER_TOKEN = 4_500
MAX_PROMPT_BYTES = 65_536
_RETRYABLE = {408, 429, 500, 502, 503, 504}


class OpenAIError(RuntimeError):
    """A sanitized execution error suitable for a run artifact."""


@dataclass(frozen=True, slots=True)
class LiveConfig:
    schema_version: int
    provider: str
    model: str
    timeout_seconds: int
    max_retries: int
    max_requests: int
    max_output_tokens: int
    concurrency: int
    budget_usd: str

    @property
    def budget_nanousd(self) -> int:
        dollars, _, fraction = self.budget_usd.partition(".")
        return int(dollars) * 1_000_000_000 + int(fraction.ljust(9, "0"))

    @property
    def reservation_nanousd(self) -> int:
        return (
            CONTEXT_TOKENS * INPUT_NANOUSD_PER_TOKEN
            + self.max_output_tokens * OUTPUT_NANOUSD_PER_TOKEN
        )


def parse_live_config(path: Path, source: bytes) -> LiveConfig:
    try:
        data = load_json(source)
        limits = {
            "schema_version": (1, 1), "timeout_seconds": (1, 120), "max_retries": (0, 3),
            "max_requests": (1, 10_000), "max_output_tokens": (1, 4096), "concurrency": (1, 16),
        }
        if not isinstance(data, dict) or data.keys() != limits.keys() | {
            "provider", "model", "budget_usd",
        }:
            raise ValueError("expected the documented live configuration fields")
        for field, (minimum, maximum) in limits.items():
            value = data[field]
            if type(value) is not int or not minimum <= value <= maximum:
                raise ValueError(f"{field} must be an integer in [{minimum}, {maximum}]")
        if data["provider"] != "openai" or data["model"] != MODEL:
            raise ValueError(f"the allowed provider and model are openai and {MODEL}")
        budget = data["budget_usd"]
        if not isinstance(budget, str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,5})(?:\.[0-9]{1,9})?", budget):
            raise ValueError("budget_usd must be a decimal USD string")
        config = LiveConfig(**data)
        if config.budget_nanousd < config.reservation_nanousd:
            raise ValueError("budget_usd cannot reserve even one request at the configured token cap")
        return config
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


@dataclass(frozen=True, slots=True)
class HTTPResult:
    status: int
    body: bytes = b""
    retry_after: str | None = None


def _request(api_key: str, body: bytes, timeout: int) -> HTTPResult:
    connection = http.client.HTTPSConnection("api.openai.com", timeout=timeout)
    try:
        connection.request("POST", "/v1/chat/completions", body=body, headers={
            "Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
        })
        with connection.getresponse() as response:
            if response.status != 200:
                return HTTPResult(response.status, retry_after=response.getheader("Retry-After"))
            maximum = 1_048_576
            payload = response.read(maximum + 1)
            if len(payload) > maximum:
                raise OpenAIError("response exceeded the size limit")
            return HTTPResult(response.status, payload)
    finally:
        connection.close()


def _decode_response(case: Case, config: LiveConfig, body: bytes, latency: float) -> Response:
    try:
        data = load_json(body)
        if not isinstance(data, dict) or data.get("model") != config.model:
            raise ValueError("unexpected model or response object")
        choice, = data["choices"]
        message = choice["message"]
        if not isinstance(message, dict):
            raise ValueError("invalid completion message")
        content = message.get("content")
        refusal = message.get("refusal")
        if content is not None and not isinstance(content, str):
            raise ValueError("invalid completion text")
        if refusal is not None and not isinstance(refusal, str):
            raise ValueError("invalid refusal text")
        text = content if content is not None else refusal or ""
        usage = data.get("usage")
        if usage is None:
            response = Response(case.id, text, latency)
        else:
            input_tokens, output_tokens = usage["prompt_tokens"], usage["completion_tokens"]
            if (
                type(input_tokens) is not int or not 0 <= input_tokens <= CONTEXT_TOKENS
                or type(output_tokens) is not int or not 0 <= output_tokens <= config.max_output_tokens
            ):
                raise ValueError("invalid usage")
            cost_nanousd = (
                input_tokens * INPUT_NANOUSD_PER_TOKEN + output_tokens * OUTPUT_NANOUSD_PER_TOKEN
            )
            response = Response(case.id, text, latency, input_tokens, output_tokens, cost_nanousd / 1e9)
        reason = choice.get("finish_reason")
        if reason == "length":
            raise IncompleteResponseError("completion reached the output token limit", response)
        if reason == "content_filter":
            raise IncompleteResponseError("completion was filtered", response)
        if refusal:
            raise IncompleteResponseError("model refused the completion", response)
        if reason != "stop" or content is None:
            raise IncompleteResponseError("completion did not finish with an answer", response)
        return response
    except (KeyError, TypeError, ValueError, RecursionError):
        raise OpenAIError("unexpected completion response or usage") from None


def _retry_after_seconds(header: str) -> float:
    header = header.strip()
    if re.fullmatch(r"[0-9]{1,4}", header):
        return float(header)
    deadline = parsedate_to_datetime(header)
    # Accept modern HTTP dates exactly, including the correct weekday and GMT zone.
    if deadline.tzinfo != UTC or format_datetime(deadline, usegmt=True) != header:
        raise ValueError("unsupported HTTP date")
    return (deadline - datetime.now(UTC)).total_seconds()


class OpenAIProvider:
    def __init__(self, config: LiveConfig, api_key: str, *,
                 initial_requests: int = 0,
                 request: Callable[[str, bytes, int], HTTPResult] = _request,
                 pause: Callable[[float], None] = sleep) -> None:
        self._config = config
        self._api_key = api_key
        self._request = request
        self._pause = pause
        self._lock = Lock()
        self._attempts = 0
        self._pending_initial = initial_requests

    def account(self) -> dict[str, int]:
        with self._lock:
            return {
                "request_attempts": self._attempts,
                "reserved_cost_nanousd": self._attempts * self._config.reservation_nanousd,
            }

    def _reserve(self, *, initial: bool) -> None:
        with self._lock:
            pending = max(0, self._pending_initial - int(initial))
            self._check_capacity(self._attempts + 1 + pending)
            self._pending_initial = pending
            self._attempts += 1

    def _check_capacity(self, committed: int) -> None:
        if committed > self._config.max_requests:
            raise OpenAIError("request cap exhausted")
        if committed * self._config.reservation_nanousd > self._config.budget_nanousd:
            raise OpenAIError("cost budget exhausted")

    def generate(self, case: Case) -> Response:
        config = self._config
        if len(case.prompt.encode("utf-8")) > MAX_PROMPT_BYTES:
            raise OpenAIError("prompt exceeds the byte limit")
        body = json.dumps({
            "model": config.model,
            "messages": [{"role": "user", "content": case.prompt}],
            "max_completion_tokens": config.max_output_tokens,
            "reasoning_effort": "none",
            "service_tier": "default",
            "store": False,
        }).encode("utf-8")
        started = monotonic()
        for attempt in range(config.max_retries + 1):
            self._reserve(initial=attempt == 0)
            delay = 0.5 * 2**attempt
            try:
                result = self._request(self._api_key, body, config.timeout_seconds)
            except TimeoutError:
                failure = "request timed out"
            except (OSError, http.client.HTTPException, ValueError):
                raise OpenAIError("request transport failed") from None
            else:
                if result.status == 200:
                    return _decode_response(case, config, result.body, monotonic() - started)
                failure = f"HTTP {result.status}"
                if result.status not in _RETRYABLE:
                    raise OpenAIError(failure)
                if result.retry_after is not None:
                    try:
                        delay = max(delay, _retry_after_seconds(result.retry_after))
                    except (ValueError, OverflowError):
                        raise OpenAIError(f"{failure}: retry deferred by server") from None
                    if delay > 4:
                        raise OpenAIError(f"{failure}: retry deferred by server")
            if attempt == config.max_retries:
                raise OpenAIError(f"{failure}: retry limit exhausted")
            with self._lock:
                self._check_capacity(self._attempts + 1 + self._pending_initial)
            self._pause(delay)
        raise AssertionError("validated retry limit was negative")
