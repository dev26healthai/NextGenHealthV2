"""Tamper-Evident Human Gate Evidence Bundle Conformance Tests (Ch. 51 / QMS)."""

from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

CHECKS_DIR = Path(__file__).resolve().parents[2] / "checks"
sys.path.insert(0, str(CHECKS_DIR))
from _paths import REPO_ROOT

from build_evidence_bundle import main as build_evidence_bundle_main


class TestEvidenceBundle(unittest.TestCase):
    def test_evidence_bundle_zero_drift_and_tamper_detection(self) -> None:
        self.assertEqual(build_evidence_bundle_main(["--check"]), 0)

        bundle_path = (
            REPO_ROOT / "quality-management" / "clinical-evidence" / "synthetic_gate_evidence_bundle.json"
        )
        bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
        self.assertTrue(bundle["synthetic_only"])
        self.assertTrue(bundle["all_gates_not_passed"])
        self.assertTrue(bundle["all_maturity_criteria_not_assessed"])
        self.assertEqual(bundle["maturity_dimensions_count"], 30)
        self.assertEqual(bundle["maturity_criteria_count"], 150)
        self.assertEqual(bundle["openapi_operations_count"], 65)
        self.assertEqual(len(bundle["gates_handoff"]), 21)

        for g in bundle["gates_handoff"]:
            self.assertEqual(g["status"], "NOT_PASSED")
            self.assertGreater(len(g["required_signers"]), 0)
            self.assertGreater(len(g["synthetic_evidence_refs"]), 0)
            self.assertGreater(len(g["pending_external_blockers"]), 0)
            for ref in g["synthetic_evidence_refs"]:
                self.assertTrue((REPO_ROOT / ref).exists(), f"Missing ref {ref}")

        for rel, expected_sha in bundle["artifact_digests"].items():
            p = REPO_ROOT / rel
            self.assertTrue(p.is_file(), f"Missing artifact {rel}")
            actual_sha = hashlib.sha256(p.read_bytes()).hexdigest()
            self.assertEqual(actual_sha, expected_sha, f"Digest mismatch on {rel}")

        without_digest = {k: v for k, v in bundle.items() if k != "bundle_sha256"}
        recomputed = hashlib.sha256(
            json.dumps(without_digest, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        self.assertEqual(bundle["bundle_sha256"], recomputed)


if __name__ == "__main__":
    unittest.main()
