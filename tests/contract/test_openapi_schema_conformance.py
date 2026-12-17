"""OpenAPI 3.1.0 Schema Conformance & Runtime Request Validation Tests (ARC-19)."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

CHECKS_DIR = Path(__file__).resolve().parents[2] / "checks"
sys.path.insert(0, str(CHECKS_DIR))
from _paths import REPO_ROOT, ensure_paths

ensure_paths()

from runtime_wiring.bootstrap import DEMO_ACCOUNT_ID, DEMO_SUBJECT_ID, DEMO_TENANT_ID, create_asgi_app
from sync_openapi import PROBLEM_ERROR_RESPONSES, main as sync_openapi_main


class TestOpenApiSchemaConformance(unittest.TestCase):
    def setUp(self) -> None:
        self.app = create_asgi_app()
        self.client = TestClient(self.app)
        self.demo_headers = {
            "x-actor-tenant-id": DEMO_TENANT_ID,
            "x-actor-account-id": DEMO_ACCOUNT_ID,
            "x-subject-id": DEMO_SUBJECT_ID,
        }
        self.admin_headers = {
            "x-admin-role": "sre_admin",
            "x-admin-mfa": "verified",
            "x-admin-actor": "conformance-reviewer",
        }

    def test_zero_drift_against_live_fastapi_app(self) -> None:
        self.assertEqual(sync_openapi_main(["--check"]), 0)

    def test_all_65_operations_have_valid_refs_and_problem_errors(self) -> None:
        openapi = json.loads((REPO_ROOT / "contracts" / "openapi.json").read_text(encoding="utf-8"))
        schemas = openapi["components"]["schemas"]
        self.assertIn("Problem", schemas)
        self.assertIn("ProviderWebhookBody", schemas)

        op_count = 0
        for path, methods in openapi["paths"].items():
            for method, op in methods.items():
                op_count += 1
                self.assertEqual(op["x-contract-status"], "IMPLEMENTED_TYPED_SYNTHETIC")
                ref_200 = op["responses"]["200"]["content"]["application/json"]["schema"].get("$ref", "")
                self.assertTrue(ref_200.startswith("#/components/schemas/"), f"Missing 200 $ref on {method} {path}")
                self.assertIn(ref_200.rsplit("/", 1)[-1], schemas)

                for code in PROBLEM_ERROR_RESPONSES:
                    err_ref = op["responses"][code]["content"]["application/problem+json"]["schema"].get("$ref")
                    self.assertEqual(err_ref, "#/components/schemas/Problem", f"Missing Problem ref {code} on {method} {path}")

                if "requestBody" in op:
                    body_ref = op["requestBody"]["content"]["application/json"]["schema"].get("$ref", "")
                    self.assertTrue(body_ref.startswith("#/components/schemas/"), f"Missing requestBody $ref on {method} {path}")
                    self.assertIn(body_ref.rsplit("/", 1)[-1], schemas)

        self.assertEqual(op_count, 65)

    def test_runtime_422_validation_and_clinical_gate_priority(self) -> None:
        # Invalid rollout percentage (>100) rejected by Pydantic before hitting service
        bad_policy = self.client.patch(
            "/v1/admin/features/forecast.advanced",
            json={"rollout_pct": 150},
            headers=self.admin_headers,
        )
        self.assertEqual(bad_policy.status_code, 422)

        # Missing required component rejected 422
        bad_release = self.client.post(
            "/v1/admin/releases",
            json={"artifact_digest": "sha256:only-digest"},
            headers=self.admin_headers,
        )
        self.assertEqual(bad_release.status_code, 422)

        # Invalid ISO-2 country length rejected 422
        bad_travel = self.client.post(
            "/v1/me/travel-context",
            json={"current_country": "INDIA", "iana_timezone": "Asia/Kolkata"},
            headers=self.demo_headers,
        )
        self.assertEqual(bad_travel.status_code, 422)

        # Empty clinical bodies still reach the denied-by-default 403 clinical gate check
        for clinical_path in ("/v1/clinical/ecg", "/v1/clinical/medications", "/v1/clinical/monitoring/sessions"):
            resp = self.client.post(clinical_path, json={}, headers=self.demo_headers)
            self.assertEqual(resp.status_code, 403)
            self.assertEqual(resp.json()["code"], "CLINICAL_GATE_NOT_PASSED")


if __name__ == "__main__":
    unittest.main()
