import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from hashlib import sha256
from io import StringIO
from pathlib import Path
from threading import Barrier, Event, Lock
from unittest.mock import Mock, patch

from evalforge.__main__ import main
from evalforge.artifacts import record_live
from evalforge.contracts import Case
from evalforge.providers.openai import (
    MODEL, HTTPResult, OpenAIError, OpenAIProvider, _request, parse_live_config,
)
from evalforge.runner import run_cases

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/openai-smoke-v1.json"
CASE = Case("example", "test", "Return YES", "YES", "exact")


def completion(*, usage: bool = True, finish_reason: str = "stop") -> HTTPResult:
    return HTTPResult(200, json.dumps({
        "model": MODEL, "choices": [{"finish_reason": finish_reason, "message": {"content": "YES"}}],
        "usage": {"prompt_tokens": 14, "completion_tokens": 2} if usage else None,
    }).encode())


class LiveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = parse_live_config(CONFIG, CONFIG.read_bytes())

    def test_config_validates_type_bounds_allowlist_and_budget(self) -> None:
        data = json.loads(CONFIG.read_bytes())
        for field, value in [
            ("schema_version", True), ("provider", "replay"), ("model", MODEL + "-wrong"),
            ("timeout_seconds", 0), ("timeout_seconds", "10"), ("max_retries", 4),
            ("max_requests", 0), ("max_output_tokens", 4097), ("concurrency", 17),
            ("budget_usd", 1), ("budget_usd", "1e3"), ("budget_usd", "0.300575999"),
            ("api_key", "test-secret"),
        ]:
            with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, str(CONFIG.name)):
                parse_live_config(CONFIG, json.dumps(dict(data, **{field: value})).encode())
        exact = parse_live_config(CONFIG, json.dumps(dict(data, budget_usd="0.300576")).encode())
        self.assertEqual(exact.budget_nanousd, exact.reservation_nanousd)

    def test_fixed_https_endpoint_and_timeout(self) -> None:
        with patch("evalforge.providers.openai.http.client.HTTPSConnection") as https:
            response = https.return_value.getresponse.return_value.__enter__.return_value
            response.status = 429
            response.getheader.return_value = "2"
            self.assertEqual(_request("dummy", b"{}", 3), HTTPResult(429, retry_after="2"))
            https.assert_called_once_with("api.openai.com", timeout=3)
            https.return_value.request.assert_called_once_with(
                "POST", "/v1/chat/completions", body=b"{}", headers={
                    "Authorization": "Bearer dummy", "Content-Type": "application/json",
                },
            )
            response.read.assert_not_called()
            https.return_value.close.assert_called_once()

    def test_429_and_timeout_retry_then_retain_usage(self) -> None:
        config = replace(self.config, max_retries=2)
        request = Mock(side_effect=[HTTPResult(429, retry_after="2"), TimeoutError(), completion()])
        pause = Mock()
        provider = OpenAIProvider(config, "dummy", request=request, pause=pause)
        response = provider.generate(CASE)
        self.assertEqual((response.case_id, response.text), (CASE.id, "YES"))
        self.assertEqual((response.input_tokens, response.output_tokens), (14, 2))
        self.assertEqual(response.cost_usd, 0.0000195)
        self.assertIsNotNone(response.latency_seconds)
        self.assertEqual([call.args[0] for call in pause.call_args_list], [2, 1])
        for call in request.call_args_list:
            payload = json.loads(call.args[1])
            self.assertEqual(payload["messages"], [{"role": "user", "content": CASE.prompt}])
            self.assertEqual(payload["max_completion_tokens"], config.max_output_tokens)
            self.assertEqual(call.args[2], config.timeout_seconds)
        self.assertEqual(provider.account(), {"request_attempts": 3, "reserved_cost_nanousd": 901_728_000})

    def test_honors_http_date_retry_after_within_window(self) -> None:
        now = datetime(2026, 12, 14, tzinfo=UTC)
        retry_at = format_datetime(now + timedelta(seconds=2), usegmt=True)
        request = Mock(side_effect=[HTTPResult(429, retry_after=retry_at), completion()])
        pause = Mock()
        config = replace(self.config, max_retries=1)
        provider = OpenAIProvider(config, "dummy", request=request, pause=pause)
        with patch("evalforge.providers.openai.datetime") as clock:
            clock.now.return_value = now
            self.assertEqual(provider.generate(CASE).text, "YES")
        pause.assert_called_once_with(2)

    def test_defers_retry_when_http_date_is_malformed_or_obsolete(self) -> None:
        for date in ("Mon, 14 Dec 2026 00:00:02 XXX", "Foo, 14 Dec 2026 00:00:02 GMT",
                     "Monday, 14-Dec-70 00:00:02 GMT"):
            with self.subTest(date=date):
                request = Mock(return_value=HTTPResult(429, retry_after=date))
                pause = Mock()
                provider = OpenAIProvider(replace(self.config, max_retries=1), "dummy", request=request, pause=pause)
                with self.assertRaisesRegex(OpenAIError, "retry deferred"):
                    provider.generate(CASE)
                request.assert_called_once()
                pause.assert_not_called()

    def test_failures_expose_only_sanitized_details(self) -> None:
        invalid = json.loads(completion().body)
        invalid["choices"][0]["message"] = None
        data = [
            (HTTPResult(401, b"secret"), "HTTP 401"),
            (HTTPResult(429, retry_after="20"), "retry deferred"),
            (HTTPResult(200, b"secret"), "unexpected completion"),
            (HTTPResult(200, json.dumps(invalid).encode()), "unexpected completion"),
            (TimeoutError("secret"), "request timed out: retry limit exhausted"),
            (OSError("secret"), "request transport failed"),
        ]
        for outcome, message in data:
            with self.subTest(outcome=outcome):
                request = Mock(side_effect=[outcome])
                provider = OpenAIProvider(self.config, "secret", request=request)
                with self.assertRaisesRegex(OpenAIError, message) as raised:
                    provider.generate(CASE)
                self.assertNotIn("secret", str(raised.exception))
                request.assert_called_once()

    def test_budget_and_request_cap_include_unknown_cost_and_in_flight_attempts(self) -> None:
        for config, error in [
            (replace(self.config, budget_usd="0.300576"), "cost budget exhausted"),
            (replace(self.config, max_requests=1), "request cap exhausted"),
        ]:
            with self.subTest(error=error):
                admitted = Event()
                release = Event()

                def request(key: str, body: bytes, timeout: int) -> HTTPResult:
                    admitted.set()
                    self.assertTrue(release.wait(5))
                    return completion(usage=False)

                provider = OpenAIProvider(config, "dummy", request=request)
                with ThreadPoolExecutor(max_workers=2) as pool:
                    first = pool.submit(provider.generate, CASE)
                    try:
                        self.assertTrue(admitted.wait(5))
                        with self.assertRaisesRegex(OpenAIError, error):
                            provider.generate(replace(CASE, id="second"))
                    finally:
                        release.set()
                    response = first.result()
                self.assertIsNone(response.cost_usd)
                self.assertIsNone(response.input_tokens)
                self.assertEqual(provider.account()["request_attempts"], 1)

    def test_retry_preserves_capacity_for_other_cases(self) -> None:
        config = replace(self.config, max_retries=1, max_requests=2)
        request = Mock(side_effect=[HTTPResult(429), completion()])
        pause = Mock()
        provider = OpenAIProvider(config, "dummy", initial_requests=2, request=request, pause=pause)
        with self.assertRaisesRegex(OpenAIError, "request cap exhausted"):
            provider.generate(CASE)
        pause.assert_not_called()
        self.assertEqual(provider.generate(replace(CASE, id="second")).text, "YES")
        self.assertEqual(request.call_count, 2)

    def test_truncated_answer_is_an_error_and_retains_text_and_usage(self) -> None:
        request = Mock(return_value=completion(finish_reason="length"))
        provider = OpenAIProvider(self.config, "dummy", request=request)
        result, = run_cases([CASE], provider)
        self.assertEqual(result.grade.status, "error")
        self.assertIn("output token limit", result.grade.detail or "")
        assert result.response is not None
        self.assertEqual(result.response.text, CASE.expected)
        self.assertEqual(result.response.output_tokens, 2)

    def test_refused_or_filtered_answer_preserves_available_usage(self) -> None:
        cases: list[tuple[str, dict[str, str | None], str]] = [
            ("stop", {"refusal": "I cannot answer."}, "refused"),
            ("stop", {"content": None, "refusal": "I cannot answer."}, "refused"),
            ("content_filter", {"content": None}, "filtered"),
        ]
        for reason, message, diagnostic in cases:
            with self.subTest(reason=reason, message=message):
                data = json.loads(completion(finish_reason=reason).body)
                data["choices"][0]["message"] = message
                request = Mock(return_value=HTTPResult(200, json.dumps(data).encode()))
                provider = OpenAIProvider(self.config, "dummy", request=request)
                result, = run_cases([CASE], provider)
                self.assertEqual(result.grade.status, "error")
                self.assertIn(diagnostic, result.grade.detail or "")
                assert result.response is not None
                self.assertEqual(result.response.text, message.get("refusal") or "")
                self.assertEqual(result.response.input_tokens, 14)
                self.assertEqual(result.response.cost_usd, 0.0000195)

    def test_runner_caps_concurrency_and_keeps_input_order(self) -> None:
        barrier = Barrier(2)
        second_finished = Event()
        lock = Lock()
        active = peak = 0

        def request(key: str, body: bytes, timeout: int) -> HTTPResult:
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
            prompt = json.loads(body)["messages"][0]["content"]
            try:
                if prompt in {"0", "1"}:
                    barrier.wait(5)
                if prompt == "0":
                    self.assertTrue(second_finished.wait(5))
                if prompt == "1":
                    return HTTPResult(401)
                return completion()
            finally:
                with lock:
                    active -= 1
                if prompt == "1":
                    second_finished.set()

        provider = OpenAIProvider(self.config, "dummy", request=request)
        cases = [replace(CASE, id=str(i), prompt=str(i)) for i in range(3)]
        results = run_cases(cases, provider, workers=2)
        self.assertEqual(peak, 2)
        self.assertEqual([result.grade.case_id for result in results], ["0", "1", "2"])
        self.assertEqual([result.grade.status for result in results], ["pass", "error", "pass"])

    def test_live_artifacts_and_preflight(self) -> None:
        dataset = ROOT / "datasets/smoke.jsonl"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "run"
            bad_config = root / "bad.json"
            bad_config.write_text('{"schema_version":1}', encoding="utf-8")
            with patch.dict(os.environ, {"OPENAI_API_KEY": ""}), patch(
                "evalforge.providers.openai.http.client.HTTPSConnection"
            ) as https:
                with self.assertRaisesRegex(ValueError, "configuration fields"):
                    record_live(dataset, bad_config, target)
                small = dict(json.loads(CONFIG.read_bytes()), budget_usd="0.31")
                bad_config.write_text(json.dumps(small), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "one request per case"):
                    record_live(dataset, bad_config, target)
                with self.assertRaisesRegex(ValueError, "OPENAI_API_KEY"):
                    record_live(dataset, CONFIG, target)
                https.assert_not_called()
                self.assertFalse(target.exists())

            with patch.dict(os.environ, {"OPENAI_API_KEY": "test-secret"}), patch(
                "evalforge.providers.openai.http.client.HTTPSConnection"
            ) as https:
                response = https.return_value.getresponse.return_value.__enter__.return_value
                response.status = 200
                response.read.return_value = completion().body
                metadata, errors = record_live(dataset, CONFIG, target)
                self.assertEqual(errors, 0)
                with self.assertRaises(FileExistsError):
                    record_live(dataset, CONFIG, target)
                self.assertEqual(https.call_count, 3)
                manifest = json.loads((target / "manifest.json").read_bytes())
                payload = (target / manifest["results"]).read_bytes()
                self.assertEqual(manifest["run_id"], metadata.run_id)
                self.assertEqual(manifest["model_version"], MODEL)
                self.assertEqual(manifest["config_sha256"], sha256(CONFIG.read_bytes()).hexdigest())
                self.assertEqual(manifest["results_sha256"], sha256(payload).hexdigest())
                self.assertEqual(manifest["live"]["request_attempts"], 3)
                for row_bytes in payload.splitlines():
                    row = json.loads(row_bytes)
                    self.assertGreaterEqual(row["end_to_end_seconds"], row["response"]["latency_seconds"])
                self.assertNotIn(b"test-secret", (target / "manifest.json").read_bytes() + payload)

    def test_cli_requires_opt_in_and_reports_live_execution_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "run"
            args = ["run", "--dataset", str(ROOT / "datasets/smoke.jsonl"),
                    "--output", str(target), "--config", str(CONFIG)]
            stdout = StringIO()
            stderr = StringIO()
            with patch.dict(os.environ, {"OPENAI_API_KEY": "dummy"}), patch(
                "evalforge.providers.openai.http.client.HTTPSConnection"
            ) as https, redirect_stdout(stdout), redirect_stderr(stderr):
                self.assertEqual(main(args), 2)
                self.assertIn("expected response text", stderr.getvalue())
                https.assert_not_called()
                self.assertFalse(target.exists())

                response = https.return_value.getresponse.return_value.__enter__.return_value
                response.status = 401
                self.assertEqual(main([*args, "--live"]), 1)
                self.assertEqual(json.loads(stdout.getvalue())["execution_errors"], 3)
                self.assertEqual(https.call_count, 3)
                rows = (target / "results.jsonl").read_bytes().splitlines()
                self.assertEqual([json.loads(row)["grade"]["status"] for row in rows], ["error"] * 3)
