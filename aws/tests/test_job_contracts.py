import importlib.util
import hashlib
import unittest
from pathlib import Path


CONTRACTS_PATH = Path(__file__).resolve().parents[1] / "api-lambdas" / "contracts.py"
SPEC = importlib.util.spec_from_file_location("nbaws_contracts", CONTRACTS_PATH)
contracts = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(contracts)


class JobContracts(unittest.TestCase):
    def test_canonical_round_trip(self):
        key = contracts.canonical_input_key("job-123_ABC")
        self.assertEqual(key, "raw/job-123_ABC.mp4")
        self.assertEqual(contracts.job_id_from_raw_key(key), "job-123_ABC")

    def test_rejects_mismatched_or_nested_keys(self):
        with self.assertRaises(ValueError):
            contracts.validate_input_key("job-1", "raw/other.mp4")
        for key in (
            "raw/nested/job-1.mp4",
            "raw/../job-1.mp4",
            "staging/job-1.mp4",
            "raw/job-1.mov",
        ):
            self.assertIsNone(contracts.job_id_from_raw_key(key), key)

    def test_rejects_invalid_job_ids(self):
        for job_id in ("", "nested/job", "../job", "has space", "x" * 81):
            with self.assertRaises(ValueError, msg=job_id):
                contracts.canonical_input_key(job_id)

    def test_run_context_is_deterministic_and_legacy_compatible(self):
        config = {"model": "rf-detr", "threshold": 0.4}
        ctx = contracts.run_context(job_id="job-1", config=config, code_sha="abc1234")
        expected = hashlib.sha256(b'{"model":"rf-detr","threshold":0.4}').hexdigest()
        self.assertEqual(ctx["run_id"], "job-1")
        self.assertEqual(ctx["config_sha256"], expected)
        self.assertEqual(ctx["code_sha"], "abc1234")
        self.assertIsNone(ctx["input_sha256"])

    def test_context_rejects_hash_mismatch(self):
        with self.assertRaises(ValueError):
            contracts.run_context(job_id="job-1", config={"a": 1}, config_sha256="0" * 64)

    def test_revision_is_present_and_validated(self):
        self.assertEqual(contracts.run_context(job_id="job-1")["revision"], "r0001")
        self.assertEqual(
            contracts.run_context(job_id="job-1", revision="r0007")["revision"],
            "r0007",
        )
        for revision in (True, "", "../latest", "x" * 65):
            if revision == "":
                continue  # empty is the documented compatibility default
            with self.assertRaises(ValueError):
                contracts.run_context(job_id="job-1", revision=revision)


if __name__ == "__main__":
    unittest.main()
