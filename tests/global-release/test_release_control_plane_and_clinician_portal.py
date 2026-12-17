"""Dual-Control Release/Policy/Market Control Plane & Clinician Portal Tests (ARC-20, FSE-02/11, REG-10)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import REPO_ROOT, ensure_paths

ensure_paths()

from runtime_wiring.bootstrap import (
    DEMO_ACCOUNT_ID,
    DEMO_SUBJECT_ID,
    DEMO_TENANT_ID,
    build_synthetic_runtime,
    seed_demo_subject,
)


class TestReleaseControlPlaneAndClinicianPortal(unittest.TestCase):
    def setUp(self) -> None:
        self.bundle = build_synthetic_runtime(REPO_ROOT)
        seed_demo_subject(self.bundle)
        self.client = TestClient(self.bundle.app)
        self.demo_headers = {
            "x-actor-tenant-id": DEMO_TENANT_ID,
            "x-actor-account-id": DEMO_ACCOUNT_ID,
            "x-subject-id": DEMO_SUBJECT_ID,
        }
        self.author_headers = {
            "x-admin-role": "sre_admin",
            "x-admin-mfa": "verified",
            "x-admin-actor": "alice",
        }
        self.reviewer_headers = {
            "x-admin-role": "sre_admin",
            "x-admin-mfa": "verified",
            "x-admin-actor": "bob",
        }

    def test_dual_control_policies_releases_approvals_markets_and_locales(self) -> None:
        # 1. Draft feature policy by alice -> self-approval by alice denied 403 -> approval by bob succeeds -> rollback
        pol = self.client.patch(
            "/v1/admin/features/forecast.advanced",
            json={"rollout_pct": 25, "market_scope": ["IN"]},
            headers=self.author_headers,
        )
        self.assertEqual(pol.status_code, 200)
        pid = pol.json()["policy_id"]
        self.assertEqual(
            self.client.post(f"/v1/admin/policies/{pid}/approve", headers=self.author_headers).status_code,
            403,
        )
        app_pol = self.client.post(f"/v1/admin/policies/{pid}/approve", headers=self.reviewer_headers)
        self.assertEqual(app_pol.status_code, 200)
        self.assertEqual(app_pol.json()["status"], "APPROVED")
        rb_pol = self.client.post(f"/v1/admin/policies/{pid}/rollback", headers=self.reviewer_headers)
        self.assertEqual(rb_pol.json()["status"], "ROLLED_BACK")

        # 2. Register release by alice -> self-approval denied 403 -> bob approves
        rel = self.client.post(
            "/v1/admin/releases",
            json={"component": "connector-A", "artifact_digest": "sha256:rel-1"},
            headers=self.author_headers,
        )
        self.assertEqual(rel.status_code, 200)
        rid = rel.json()["release_id"]
        self.assertEqual(
            self.client.post(f"/v1/admin/releases/{rid}/approve", headers=self.author_headers).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(f"/v1/admin/releases/{rid}/approve", headers=self.reviewer_headers).json()["status"],
            "APPROVED",
        )

        # 3. Model approval & revocation
        self.assertEqual(
            self.client.post(
                "/internal/model-approvals",
                json={"model_digest": "sha256:m04", "target": "F01", "author_id": "alice"},
                headers=self.author_headers,
            ).status_code,
            403,
        )
        ma = self.client.post(
            "/internal/model-approvals",
            json={"model_digest": "sha256:m04", "target": "F01", "author_id": "alice"},
            headers=self.reviewer_headers,
        )
        self.assertEqual(ma.status_code, 200)
        aid = ma.json()["approval_id"]
        rev = self.client.post(
            f"/v1/admin/approvals/{aid}/revoke",
            json={"reason": "drift_detected"},
            headers=self.reviewer_headers,
        )
        self.assertEqual(rev.json()["status"], "REVOKED")

        # 4. Global kill switch protects urgent.guidance & data.rights (403), toggles forecast.basic
        self.assertEqual(
            self.client.post(
                "/internal/kill-switch",
                json={"target_key": "urgent.guidance", "killed": True},
                headers=self.reviewer_headers,
            ).status_code,
            403,
        )
        ks = self.client.post(
            "/internal/kill-switch",
            json={"target_key": "forecast.basic", "killed": True, "reason": "drill"},
            headers=self.reviewer_headers,
        )
        self.assertTrue(ks.json()["killed"])

        # 5. Market draft -> self-publish denied -> dual publish -> suspend, plus locale publish
        dm = self.client.post(
            "/v1/admin/markets",
            json={"market_code": "SG", "default_cell": "cell-in-synthetic"},
            headers=self.author_headers,
        )
        self.assertEqual(dm.json()["status"], "DRAFT")
        self.assertEqual(self.client.post("/v1/admin/markets/SG/publish", headers=self.author_headers).status_code, 403)
        self.assertEqual(
            self.client.post("/v1/admin/markets/SG/publish", headers=self.reviewer_headers).json()["status"],
            "APPROVED_SCOPE",
        )
        self.assertEqual(
            self.client.post(
                "/v1/admin/markets/SG/suspend",
                json={"reason": "regulatory_review"},
                headers=self.reviewer_headers,
            ).json()["status"],
            "SUSPENDED",
        )
        lp = self.client.post(
            "/v1/admin/locales/hi-IN/publish",
            json={"pack_version": "0.1.0-synthetic", "content_sha256": "abc", "author_id": "alice"},
            headers=self.reviewer_headers,
        )
        self.assertEqual(lp.json()["status"], "PUBLISHED")

    def test_forecast_evidence_insight_feedback_and_clinician_portal(self) -> None:
        fe = self.client.get("/v1/forecasts/F01/evidence", headers=self.demo_headers)
        self.assertEqual(fe.status_code, 200)
        self.assertFalse(fe.json()["gate_g4_passed"])

        fb = self.client.post(
            "/v1/feedback",
            json={"insight_id": "ins-demo", "useful": True, "action_status": "completed"},
            headers=self.demo_headers,
        )
        self.assertEqual(fb.status_code, 200)
        self.assertTrue(fb.json()["useful"])

        clin_html = self.client.get("/clinician/index.html")
        self.assertEqual(clin_html.status_code, 200)
        self.assertIn("CLINICIAN REVIEW PORTAL", clin_html.text)


if __name__ == "__main__":
    unittest.main()
