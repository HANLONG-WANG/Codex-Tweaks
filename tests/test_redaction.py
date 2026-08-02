from __future__ import annotations

import unittest

from codex_tweaks.redaction import sanitize_and_redact


KEYS = ("authorization", "api_key", "password", "secret")


class RedactionTests(unittest.TestCase):
    def redact(self, value, max_chars: int = 8192):
        return sanitize_and_redact(
            value,
            sensitive_keys=KEYS,
            max_string_chars=max_chars,
        )

    def test_sensitive_keys_are_redacted_recursively(self) -> None:
        result = self.redact({"password": "open-sesame", "nested": [{"api_key": "secret"}]})
        self.assertEqual(result.value["password"], "[REDACTED]")
        self.assertEqual(result.value["nested"][0]["api_key"], "[REDACTED]")

    def test_bearer_url_query_and_environment_secrets_are_redacted(self) -> None:
        value = (
            "Authorization: Bearer abcdef0123456789 "
            "https://example.test/?token=query-secret&x=1 SERVICE_TOKEN=environment-secret"
        )
        rendered = self.redact(value).value
        self.assertNotIn("abcdef0123456789", rendered)
        self.assertNotIn("query-secret", rendered)
        self.assertNotIn("environment-secret", rendered)
        self.assertGreaterEqual(rendered.count("[REDACTED]"), 3)

    def test_common_api_prefix_and_high_entropy_tokens_are_redacted(self) -> None:
        value = "sk-1234567890abcdefghijklmnop ABCdef0123456789ABCdef0123456789_-"
        rendered = self.redact(value).value
        self.assertNotIn("sk-1234567890", rendered)
        self.assertNotIn("ABCdef0123456789ABCdef0123456789_-", rendered)

    def test_long_strings_keep_head_and_tail_and_mark_truncation(self) -> None:
        result = self.redact("A" * 100 + "TAIL", max_chars=64)
        self.assertTrue(result.truncated)
        self.assertTrue(result.value.startswith("A"))
        self.assertTrue(result.value.endswith("TAIL"))
        self.assertIn("TRUNCATED", result.value)

    def test_excessive_depth_is_bounded(self) -> None:
        value = "leaf"
        for _ in range(25):
            value = [value]
        result = self.redact(value)
        self.assertTrue(result.truncated)
        self.assertIn("MAX_DEPTH", str(result.value))


if __name__ == "__main__":
    unittest.main()
