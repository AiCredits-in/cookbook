"""Offline tests: no network and no API key needed. Run with `python -m unittest`."""

import unittest

import compat_smoke as cs


class OriginTests(unittest.TestCase):
    def test_strips_v1(self):
        self.assertEqual(cs.origin_of("https://api.aicredits.in/v1"), "https://api.aicredits.in")
        self.assertEqual(cs.origin_of("https://api.aicredits.in/v1/"), "https://api.aicredits.in")

    def test_origin_unchanged(self):
        self.assertEqual(cs.origin_of("https://api.aicredits.in"), "https://api.aicredits.in")


class SseTests(unittest.TestCase):
    def test_openai_style(self):
        raw = 'data: {"a":1}\n\ndata: [DONE]\n\n'
        self.assertEqual(cs.parse_sse(raw), [("", '{"a":1}'), ("", "[DONE]")])

    def test_anthropic_style(self):
        raw = 'event: message_start\ndata: {"type":"message_start"}\n\nevent: message_stop\ndata: {}\n\n'
        self.assertEqual([e for e, _ in cs.parse_sse(raw)], ["message_start", "message_stop"])

    def test_crlf(self):
        self.assertEqual(len(cs.parse_sse("data: x\r\n\r\ndata: y\r\n\r\n")), 2)


class RedactionTests(unittest.TestCase):
    def test_key_never_appears_in_error_text(self):
        client = cs.Client("https://example.invalid/v1", "sk-secret")
        self.assertNotIn("sk-secret", client._redact("bad key sk-secret"))


class RenderTests(unittest.TestCase):
    def test_summary_counts_failures(self):
        results = [cs.Result("a", "pass", "ok", 0.1), cs.Result("b", "fail", "no", 0.2)]
        out = cs.render(results, {"chat_model": "m", "claude_model": "c"}, "https://x/v1")
        self.assertIn("1/2 passed", out)


class CreditsTests(unittest.TestCase):
    def test_credits_is_registered_after_models(self):
        names = [name for name, _ in cs.CHECKS]
        self.assertEqual(names[names.index("models") + 1], "credits (auth)")

    def test_balance_field_is_reported(self):
        self.assertIn("balance", cs.summarize_credits({"balance": 12.5}))

    def test_other_object_passes(self):
        self.assertIn("JSON object", cs.summarize_credits({"x": 1}))

    def test_empty_response_fails(self):
        with self.assertRaises(AssertionError):
            cs.summarize_credits({})

    def test_credits_check_calls_authenticated_endpoint(self):
        calls = []

        class Fake:
            base_url = "https://x/v1"

            def json(self, method, url, body=None, headers=None, auth=True):
                calls.append((method, url, auth))
                return {"balance": 1}

        cs.check_credits(Fake(), {})
        self.assertEqual(calls, [("GET", "https://x/v1/credits", True)])


if __name__ == "__main__":
    unittest.main()
