"""Transport contract against a local fake HTTP transport; no live call or credential."""
import importlib.util
import json
import os
import secrets
import unittest
from unittest.mock import patch

import httpx

from agents import euri

@unittest.skipUnless(importlib.util.find_spec("langchain_openai"), "langchain-openai not installed")
class EuriTests(unittest.TestCase):
    def test_request_contract_and_no_key_in_prompt(self):
        token, seen = secrets.token_urlsafe(32), []
        def handler(request):
            seen.append(request)
            return httpx.Response(200, json={"id": "x", "object": "chat.completion", "created": 1, "model": "m",
                "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}]})
        class FakeClient(httpx.Client):
            def __init__(client, **kwargs):
                self.assertFalse(kwargs["follow_redirects"])
                super().__init__(transport=httpx.MockTransport(handler), **kwargs)
        env = {"EURI_API_KEY": token, "EURI_BASE_URL": euri.APPROVED_URL, "EURI_MODEL": "gpt-4.1-mini"}
        with patch.dict(os.environ, env), patch("httpx.Client", FakeClient):
            self.assertEqual(euri.build_model().invoke("hello").text, "ok")
        self.assertEqual(str(seen[0].url), euri.APPROVED_URL + "/chat/completions")
        self.assertEqual(seen[0].headers["Authorization"], "Bearer " + token)
        self.assertNotIn(token, seen[0].content.decode())
        self.assertEqual(json.loads(seen[0].content)["temperature"], 0)

    def test_endpoint_allowlist(self):
        with patch.dict(os.environ, {"EURI_API_KEY": secrets.token_urlsafe(32), "EURI_BASE_URL": "https://example.invalid"}):
            with self.assertRaises(ValueError):
                euri.build_model()

    def test_missing_key(self):
        with patch.dict(os.environ, {"EURI_API_KEY": "", "EURI_BASE_URL": euri.APPROVED_URL}):
            with self.assertRaises(ValueError):
                euri.build_model()
