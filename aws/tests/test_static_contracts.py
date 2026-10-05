import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


class AwsStaticContracts(unittest.TestCase):
    def test_deployment_python_is_syntax_valid(self):
        for path in (ROOT / "aws").rglob("*.py"):
            if any(
                part == ".venv" or part.startswith("cdk.out") or part == ".local-validation"
                for part in path.parts
            ):
                continue
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

    def test_sync_has_no_delete_command(self):
        text = (ROOT / "aws" / "sync-code.ps1").read_text(encoding="utf-8")
        self.assertNotIn("Remove-Item", text)
        self.assertIn("$allowedExtensions", text)

    def test_docker_context_has_agent_sources_after_sync(self):
        for relative in (
            "agent-runtime/commentator/runtime/http_server.py",
            "agent-runtime/personality/SOUL.md",
        ):
            self.assertTrue((ROOT / "aws" / relative).is_file(), relative)

    def test_status_and_finalize_share_error_attribute(self):
        finalize = (ROOT / "aws/api-lambdas/finalize.py").read_text(encoding="utf-8")
        status = (ROOT / "aws/api-lambdas/status.py").read_text(encoding="utf-8")
        self.assertIn('"#error": "error"', finalize)
        self.assertIn('item.get("error")', status)


if __name__ == "__main__":
    unittest.main()
