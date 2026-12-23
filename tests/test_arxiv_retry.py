import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from unittest.mock import MagicMock, call, patch
from urllib.error import HTTPError
from urllib.request import Request

from scripts import generate


ARXIV = Request("https://export.arxiv.org/api/query")
DEEPSEEK = Request("https://api.deepseek.com/chat/completions")


def http_error(code, headers=None, request=ARXIV):
    return HTTPError(request.full_url, code, "Test error", headers or {}, None)


def successful_response():
    response = MagicMock()
    response.__enter__.return_value.read.return_value = b"ok"
    return response


class RetryTests(unittest.TestCase):
    def test_rate_limit_then_service_recovery(self):
        with (
            patch.object(generate.urllib.request, "urlopen", side_effect=[
                http_error(429), http_error(429), successful_response()
            ]) as send,
            patch.object(generate.time, "sleep") as sleep,
        ):
            self.assertEqual(generate.request_data(ARXIV, 55), b"ok")
        self.assertEqual(send.call_count, 3)
        self.assertEqual(sleep.call_args_list, [call(30), call(60)])

    def test_retry_after_seconds_is_respected_but_not_shorter_than_backoff(self):
        with (
            patch.object(generate.urllib.request, "urlopen", side_effect=[
                http_error(429, {"Retry-After": "95"}),
                http_error(503, {"Retry-After": "1"}),
                successful_response(),
            ]),
            patch.object(generate.time, "sleep") as sleep,
        ):
            self.assertEqual(generate.request_data(ARXIV, 55), b"ok")
        self.assertEqual(sleep.call_args_list, [call(95), call(60)])

    def test_retry_after_http_date_and_invalid_value(self):
        date = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=120), usegmt=True)
        self.assertTrue(110 <= generate.retry_after_seconds(date) <= 120)
        self.assertEqual(generate.retry_after_seconds("invalid"), 0)
        self.assertEqual(generate.retry_after_seconds("-10"), 0)

    def test_long_retry_after_fails_instead_of_retrying_early(self):
        with (
            patch.object(generate.urllib.request, "urlopen", side_effect=http_error(
                429, {"Retry-After": str(generate.ARXIV_MAX_RETRY_WAIT + 1)}
            )) as send,
            patch.object(generate.time, "sleep") as sleep,
        ):
            with self.assertRaises(HTTPError):
                generate.request_data(ARXIV, 55)
        self.assertEqual(send.call_count, 1)
        sleep.assert_not_called()

    def test_exhaustion_cannot_be_mistaken_for_empty_feed(self):
        with (
            patch.object(generate.urllib.request, "urlopen", side_effect=http_error(429)) as send,
            patch.object(generate.time, "sleep") as sleep,
        ):
            with self.assertRaises(HTTPError):
                generate.request_data(ARXIV, 55)
        self.assertEqual(send.call_count, 5)
        self.assertEqual(sleep.call_args_list, [call(30), call(60), call(120), call(240)])

    def test_non_retryable_error_fails_immediately(self):
        with (
            patch.object(generate.urllib.request, "urlopen", side_effect=http_error(403)) as send,
            patch.object(generate.time, "sleep") as sleep,
        ):
            with self.assertRaises(HTTPError):
                generate.request_data(ARXIV, 55)
        self.assertEqual(send.call_count, 1)
        sleep.assert_not_called()

    def test_deepseek_retries_are_unchanged(self):
        with (
            patch.object(generate.urllib.request, "urlopen", side_effect=[
                http_error(503, request=DEEPSEEK), successful_response()
            ]),
            patch.object(generate.time, "sleep") as sleep,
        ):
            self.assertEqual(generate.request_data(DEEPSEEK, 120), b"ok")
        sleep.assert_called_once_with(2)


class RecoveryGateTests(unittest.TestCase):
    def test_retry_only_failed_missing_or_invalid_check(self):
        now = datetime.fromisoformat("2026-12-23T13:30:00+08:00")
        with tempfile.TemporaryDirectory() as directory:
            content = Path(directory)
            checks = content / "checks"
            checks.mkdir()
            check = checks / "2026-12-23.json"
            with patch.object(generate, "CONTENT", content):
                self.assertTrue(generate.retry_due(now))
                for status, due in [("failed", True), ("no_new", False), ("published", True)]:
                    check.write_text(json.dumps({"date": "2026-12-23", "status": status}))
                    self.assertEqual(generate.retry_due(now), due)
                check.write_text("malformed json")
                self.assertTrue(generate.retry_due(now))
                check.write_text("[]")
                self.assertTrue(generate.retry_due(now))
                check.write_text(json.dumps({"date": "2026-12-22", "status": "no_new"}))
                self.assertTrue(generate.retry_due(now))
                (content / "2026-12-23.json").write_text("{}")
                self.assertFalse(generate.retry_due(now))
