"""End-to-End HTTP Integration Tests across the Modular Monolith & Accessible UI Assets."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import REPO_ROOT, ensure_paths

ensure_paths()

from connector_contracts.sdk import DeviceContext, ObservedVersion, VersionOrigin
from connector_sdk.synthetic_adapters import generate_synthetic_history
from runtime_wiring import serve
from runtime_wiring.bootstrap import build_synthetic_runtime


class TestE2EVerticalSliceApi(unittest.TestCase):
    def setUp(self) -> None:
        self.bundle = build_synthetic_runtime(REPO_ROOT)
        self.client = TestClient(self.bundle.app)
        self.tenant_id = "tenant-e2e"
        self.account_id = "acc-e2e"
        self.subject_uuid = uuid4()
        self.subject_id = str(self.subject_uuid)
        self.conn_uuid = uuid4()

        self.bundle.services.identity.register_adult_account(
            tenant_id=self.tenant_id,
            account_id=self.account_id,
            subject_id=self.subject_id,
            age_years=32,
            billing_customer_id="cust-e2e",
        )
        self.headers = {
            "x-actor-tenant-id": self.tenant_id,
            "x-actor-account-id": self.account_id,
            "x-subject-id": self.subject_id,
        }

    def test_end_to_end_synthetic_vertical_slice_and_ui_preview(self) -> None:
        now = datetime.now(timezone.utc)

        # 1. Grant sync, analysis, and companion consents
        for purpose in ("sync", "analysis", "companion"):
            resp = self.client.post(
                "/v1/consents",
                json={"purpose": purpose, "scopes": ["rhr", "sleep_duration"], "granted": True},
                headers=self.headers,
            )
            self.assertEqual(resp.status_code, 200)
            self.assertTrue(resp.json()["granted"])

        # 2. Discover device & ingest 90 days of synthetic observations
        dev_ctx = DeviceContext(
            source_id="src-e2e",
            vendor="synthetic-vendor-A",
            model=ObservedVersion(value="fixture-watch-A", origin=VersionOrigin.VERIFIED, observed_at=now),
            hardware_revision=ObservedVersion(value="r1", origin=VersionOrigin.REPORTED, observed_at=now),
            wearable_os=ObservedVersion(value="watchOS-syn", origin=VersionOrigin.VERIFIED, observed_at=now),
            firmware=ObservedVersion(value="fw-1.0.0", origin=VersionOrigin.VERIFIED, observed_at=now),
            phone_os=ObservedVersion(value="iOS-19", origin=VersionOrigin.VERIFIED, observed_at=now),
            app_build="0.1.0",
        )
        disc = self.client.post("/v1/devices/discover?capability=rhr_descriptive", json=dev_ctx.model_dump(mode="json"), headers=self.headers)
        self.assertEqual(disc.status_code, 200)
        self.assertTrue(disc.json()["compatible"])
        caps = self.client.get("/v1/devices/src-e2e/capabilities", headers=self.headers)
        self.assertEqual(caps.status_code, 200)

        hist = generate_synthetic_history(
            subject_id=self.subject_uuid,
            connection_id=self.conn_uuid,
            end_day=now - timedelta(hours=1),
            days=90,
            consent_version=3,
            spike_last_days=3,
        )
        ing = self.client.post(
            "/v1/observations/batch",
            json={"observations": [o.model_dump(mode="json") for o in hist]},
            headers=self.headers,
        )
        self.assertEqual(ing.status_code, 200)
        self.assertEqual(ing.json()["accepted"], 450)

        # 3. Query baseline, PHIM state, today insight, forecasts (must abstain G4 NOT_PASSED), actions, and companion
        base_rhr = self.client.get("/v1/baselines/rhr", headers=self.headers)
        self.assertEqual(base_rhr.status_code, 200)
        self.assertEqual(base_rhr.json()["status"], "ELIGIBLE")

        state = self.client.get("/v1/state", headers=self.headers)
        self.assertEqual(state.status_code, 200)
        self.assertEqual(state.json()["state_version"], 1)

        insight = self.client.get("/v1/insights/today", headers=self.headers)
        self.assertEqual(insight.status_code, 200)
        self.assertEqual(insight.json()["status"], "READY")

        fc = self.client.get("/v1/forecasts", headers=self.headers)
        self.assertEqual(fc.status_code, 200)
        self.assertEqual(fc.json()["F01"]["status"], "NOT_APPROVED")
        self.assertIsNone(fc.json()["F01"]["point"])

        actions = self.client.get("/v1/actions/today", headers=self.headers)
        self.assertEqual(actions.status_code, 200)
        self.assertGreater(len(actions.json()["actions"]), 0)

        fb = self.client.post(
            "/v1/actions/review_sleep_routine/feedback",
            json={"useful": True, "completed": True},
            headers=self.headers,
        )
        self.assertEqual(fb.status_code, 200)

        comp = self.client.post(
            "/v1/companion/messages",
            json={"text": "Why did my resting heart rate shift?"},
            headers=self.headers,
        )
        self.assertEqual(comp.status_code, 200)
        self.assertEqual(comp.json()["status"], "ok")
        self.assertTrue(comp.json()["llm_called"])

        urgent = self.client.post(
            "/v1/companion/messages",
            json={"text": "Severe chest pain right now"},
            headers=self.headers,
        )
        self.assertEqual(urgent.status_code, 200)
        self.assertEqual(urgent.json()["status"], "URGENT_GUIDANCE")
        self.assertFalse(urgent.json()["llm_called"])

        # 4. Commercial, Global Context, FHIR IPS, and Clinical Default-Deny
        plans = self.client.get("/v1/plans?market_code=IN")
        self.assertEqual(plans.status_code, 200)
        self.assertEqual(len(plans.json()["plans"]), 4)

        purchase = self.client.post(
            "/v1/billing/verify",
            json={
                "provider": "apple",
                "environment": "sandbox",
                "market_code": "IN",
                "storefront_product_id": "syn.plus.in.monthly",
                "transaction_token": "tok-e2e-1",
            },
            headers=self.headers,
        )
        self.assertEqual(purchase.status_code, 200)
        self.assertEqual(purchase.json()["plan_id"], "plus")

        cap_manifest = self.client.get("/v1/me/capabilities", headers=self.headers)
        self.assertEqual(cap_manifest.status_code, 200)
        self.assertFalse(cap_manifest.json()["features"]["ecg.interpretation"]["allowed"])

        # Locale switch & travel update preserve data_home_cell & storefront
        pref = self.client.patch("/v1/me/preferences", json={"ui_locale": "ar-AE"}, headers=self.headers)
        self.assertEqual(pref.status_code, 200)
        self.assertEqual(pref.json()["data_home_cell"], "cell-in-synthetic")
        travel = self.client.post("/v1/me/travel-context", json={"current_country": "DE", "iana_timezone": "Europe/Berlin"}, headers=self.headers)
        self.assertEqual(travel.status_code, 200)
        self.assertEqual(travel.json()["storefront_country"], "IN")

        ips = self.client.post("/v1/health-summary/export", headers=self.headers)
        self.assertEqual(ips.status_code, 200)
        self.assertEqual(ips.json()["resourceType"], "Bundle")

        # All 4 clinical workstreams fail closed (403)
        self.assertEqual(self.client.post("/v1/clinical/ecg", json={}, headers=self.headers).status_code, 403)
        self.assertEqual(self.client.post("/v1/clinical/medications", json={}, headers=self.headers).status_code, 403)
        self.assertEqual(self.client.post("/v1/clinical/monitoring/sessions", json={}, headers=self.headers).status_code, 403)
        self.assertEqual(self.client.get("/v1/clinical/risk/incident_af", headers=self.headers).status_code, 403)

        # Additional governance, quota, restore, localization, emergency, and negative branches
        self.assertEqual(self.client.get("/healthz").status_code, 200)
        self.assertEqual(self.client.get("/internal/gates/G0").status_code, 200)
        self.assertEqual(self.client.get("/internal/gates/NO_SUCH_GATE").status_code, 404)
        self.assertEqual(
            self.client.post(
                "/internal/quota/reserve",
                json={"subject_id": self.subject_id, "feature_key": "companion.ask", "request_id": "q-e2e-1", "units": 1, "quota_limit": 10},
                headers={"x-actor-tenant-id": self.tenant_id},
            ).status_code,
            200,
        )
        self.assertEqual(self.client.get("/v1/observations?metric=rhr", headers=self.headers).json()["count"], 90)
        self.assertEqual(self.client.get("/v1/me/subscription", headers=self.headers).json()["plan_id"], "plus")
        self.assertTrue(
            self.client.post(
                "/v1/billing/restore",
                json={"provider": "apple", "environment": "sandbox", "transaction_token": "tok-e2e-1"},
                headers=self.headers,
            ).json()["restored"]
        )
        self.assertEqual(self.client.get("/v1/me/global-context", headers=self.headers).json()["currency"], "INR")
        self.assertIn("ar-AE", self.client.get("/v1/locales").json()["locales"])
        self.assertEqual(self.client.get("/v1/localization/manifest?locale=ar-AE").json()["direction"], "rtl")
        self.assertEqual(self.client.get("/v1/localization/manifest?locale=xx-XX").status_code, 404)
        self.assertEqual(self.client.get("/v1/emergency-resources?market_code=IN").status_code, 200)
        self.assertEqual(self.client.delete("/v1/companion/history", headers=self.headers).status_code, 200)
        export_job = self.client.post("/v1/privacy/export", json={"scope": "all"}, headers=self.headers)
        self.assertEqual(export_job.status_code, 200)
        self.assertEqual(self.client.get(f"/v1/jobs/{export_job.json()['job_id']}", headers={"x-actor-tenant-id": self.tenant_id}).status_code, 200)
        self.assertEqual(self.client.get("/v1/jobs/missing-job", headers={"x-actor-tenant-id": self.tenant_id}).status_code, 404)

        # Cross-tenant IDOR rejected 403
        idor = self.client.get(
            "/v1/observations",
            headers={"x-actor-tenant-id": "tenant-other", "x-actor-account-id": "acc-other", "x-subject-id": self.subject_id},
        )
        self.assertEqual(idor.status_code, 403)

        # 6. Connections, Sync Jobs, Relationships, Evidence Drawer, Market Capabilities, Admin & UIs
        conn = self.client.post("/v1/connections", json={"provider": "synthetic-adapter-A"}, headers=self.headers)
        self.assertEqual(conn.status_code, 200)
        conn_id = conn.json()["connection_id"]
        self.assertEqual(len(self.client.get("/v1/connections", headers=self.headers).json()["connections"]), 1)
        sync_job = self.client.post("/v1/sync/jobs", json={"connection_id": conn_id}, headers=self.headers)
        self.assertEqual(sync_job.status_code, 200)
        self.assertEqual(sync_job.json()["status"], "SUCCEEDED")
        self.assertEqual(
            self.client.delete(f"/v1/connections/{conn_id}", headers=self.headers).json()["status"],
            "REVOKED",
        )

        rels = self.client.get("/v1/relationships", headers=self.headers)
        self.assertEqual(rels.status_code, 200)
        self.assertTrue(rels.json()["observational_only"])
        ev_drawer = self.client.get("/v1/insights/ins-e2e/evidence", headers=self.headers)
        self.assertEqual(ev_drawer.status_code, 200)
        self.assertIn("limitations", ev_drawer.json())

        self.assertEqual(self.client.get("/v1/markets/IN/capabilities").json()["status"], "DRAFT")
        self.assertEqual(self.client.get("/v1/clinical/knowledge?market_code=IN").json()["status"], "DRAFT_UNAPPROVED")

        admin_h = {"x-admin-role": "release_operator", "x-admin-mfa": "verified"}
        self.assertEqual(len(self.client.get("/v1/admin/compatibility", headers=admin_h).json()["profiles"]), 1)
        prom = self.client.post(
            "/v1/admin/cohorts/cohort-A/promote",
            json={"expected_generation": 1, "artifact_digest": "sha256:a2"},
            headers=admin_h,
        )
        self.assertEqual(prom.status_code, 200)
        self.assertEqual(prom.json()["generation"], 2)
        rb = self.client.post("/v1/admin/cohorts/cohort-A/rollback", headers=admin_h)
        self.assertEqual(rb.status_code, 200)
        self.assertEqual(rb.json()["artifact_digest"], "sha256:a1")

        plan_admin_h = {"x-admin-role": "product_admin", "x-admin-mfa": "verified"}
        created_plan = self.client.post(
            "/v1/admin/plans",
            json={"plan_id": "custom_synth", "expected_latest_revision": 0, "grants": [{"feature_key": "companion.ask", "quota": 25}], "market_code": "IN"},
            headers=plan_admin_h,
        )
        self.assertEqual(created_plan.status_code, 200)
        pub_plan = self.client.post(
            "/v1/admin/plans/custom_synth/publish",
            json={"expected_latest_revision": 1, "grants": [{"feature_key": "companion.ask", "quota": 40}], "market_code": "IN"},
            headers=plan_admin_h,
        )
        self.assertEqual(pub_plan.status_code, 200)
        self.assertEqual(pub_plan.json()["revision"], 2)

        # UI static assets & accessibility markers + Admin UI + serve --check
        ui_html = self.client.get("/ui/index.html")
        self.assertEqual(ui_html.status_code, 200)
        self.assertIn("SYNTHETIC MODE ONLY", ui_html.text)
        self.assertIn('role="tablist"', ui_html.text)

        admin_html = self.client.get("/admin/index.html")
        self.assertEqual(admin_html.status_code, 200)
        self.assertIn("ADMIN CONTROL PLANE", admin_html.text)
        self.assertEqual(serve.main(["--check"]), 0)

        # 7. Privacy Delete purges observations & returns job status (runs last so earlier read checks stay populated)
        del_resp = self.client.post("/v1/privacy/delete", json={"scope": "all"}, headers=self.headers)
        self.assertEqual(del_resp.status_code, 200)
        self.assertGreater(del_resp.json()["observations_removed"], 0)
        job = self.client.get(f"/v1/jobs/{del_resp.json()['job_id']}", headers={"x-actor-tenant-id": self.tenant_id})
        self.assertEqual(job.status_code, 200)
        self.assertEqual(job.json()["state"], "SUCCEEDED")


if __name__ == "__main__":
    unittest.main()
