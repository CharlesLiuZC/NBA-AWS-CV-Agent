"""Regression tests for the API Lambda -> AgentCore evidence context."""
from __future__ import annotations

import importlib.util
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[2]
API_DIR = ROOT / "aws" / "api-lambdas"
os.environ.setdefault("AWS_EC2_METADATA_DISABLED", "true")
os.environ.setdefault("AGENT_RUNTIME_ARN_PARAM", "/nbaws/test/runtime")


def _load_chat_module():
    # Lambda source directories use a hyphen and are intentionally not Python
    # packages.  Load the module the same way the deployment handler does.
    sys.path.insert(0, str(API_DIR))
    spec = importlib.util.spec_from_file_location("nbaws_chat_test_module", API_DIR / "chat.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    with patch("boto3.client", return_value=Mock()):
        spec.loader.exec_module(module)
    module._arn_cache = "arn:aws:bedrock-agentcore:us-east-1:123:runtime/test"
    module._bucket_cache = "nbaws-test-site"
    return module


class _Body:
    def __init__(self, value: bytes):
        self.value = value

    def read(self):
        return self.value


class _S3:
    def __init__(self, pointer):
        self.pointer = pointer

    def get_object(self, **_kwargs):
        return {"Body": _Body(json.dumps(self.pointer).encode("utf-8"))}


class _UnreadableS3:
    def get_object(self, **_kwargs):
        raise RuntimeError("pointer unavailable")


class _AgentCore:
    def __init__(self):
        self.calls = []

    def invoke_agent_runtime(self, **kwargs):
        self.calls.append(kwargs)
        return {"response": io.BytesIO(b'{"response":"ok"}')}


class ChatEvidenceContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chat = _load_chat_module()

    def setUp(self):
        self.agent = _AgentCore()
        self.chat.agentcore = self.agent
        self.chat.s3 = _S3({
            "run_id": "run-1",
            "revision": "r0001",
            "manifest_sha256": "a" * 64,
        })

    def test_pointer_validated_context_is_forwarded_to_runtime(self):
        request = {
            "prompt": "解释当前回合",
            "session_id": "s" * 36,
            "run_id": "run-1",
            "revision": "r0001",
            "manifest_sha256": "a" * 64,
            "timestamp": 3303.89,
            "source_frame_index": 123,
            "presentation_policy": {"mode": "focused", "max_arrows": 1},
        }

        with patch.object(self.chat, "log_event"):
            response = self.chat.handler({"body": json.dumps(request)}, None)

        self.assertEqual(response["statusCode"], 200)
        payload = json.loads(self.agent.calls[0]["payload"])
        expected = {
            "run_id": "run-1",
            "revision": "r0001",
            "manifest_sha256": "a" * 64,
            "timestamp": 3303.89,
            "source_frame_index": 123,
            "presentation_policy": {"mode": "focused", "max_arrows": 1},
        }
        self.assertEqual(payload["context"], expected)
        self.assertEqual({key: payload[key] for key in ("run_id", "revision", "manifest_sha256")},
                         {key: expected[key] for key in ("run_id", "revision", "manifest_sha256")})

    def test_frame_context_without_identity_is_rejected_before_invoke(self):
        request = {"prompt": "解释", "source_frame_index": 123}

        with patch.object(self.chat, "log_event"):
            response = self.chat.handler({"body": json.dumps(request)}, None)

        self.assertEqual(response["statusCode"], 400)
        self.assertEqual(len(self.agent.calls), 0)

    def test_identity_context_fails_closed_when_pointer_is_unreadable(self):
        self.chat.s3 = _UnreadableS3()
        request = {"prompt": "解释", "run_id": "run-1", "revision": "r0001"}

        with patch.object(self.chat, "log_event"):
            response = self.chat.handler({"body": json.dumps(request)}, None)

        self.assertEqual(response["statusCode"], 502)
        self.assertEqual(len(self.agent.calls), 0)


if __name__ == "__main__":
    unittest.main()
