"""Chaos, Fault Containment, Security Webhook/Admin RBAC & DR Tombstone Tests (Ch. 34, ARC-12/14)."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import REPO_ROOT, ensure_paths

ensure_paths()

from dr_verifier.drill import DisasterRecoveryDrill
from runtime_wiring.bootstrap import (
    DEMO_ACCOUNT_ID,
    DEMO_SUBJECT_ID,
    DEMO_TENANT_ID,
    build_synthetic_runtime,
    seed_demo_subject,
)
from security_controls.controls import CircuitBreaker, CircuitState


class TestFaultContainmentAndDr(unittest.TestCase):
    def setUp(self) -> None:
        self.bundle = build_synthetic_runtime(REPO_ROOT)
        seed_demo_subject(self.bundle)
        self.client = TestClient(self.bundle.app)
        self.demo_headers = {
            "x-actor-tenant-id": DEMO_TENANT_ID,
            "x-actor-account-id": DEMO_ACCOUNT_ID,
            "x-subject-id": DEMO_SUBJECT_ID,
        }
        self.admin_headers = {
            "x-admin-role": "release_operator",
            "x-admin-mfa": "verified",
        }

    def test_circuit_breaker_and_llm_outage_fallback_preserve_urgent_bypass(self) -> None:
        cb = CircuitBreaker(failure_threshold=2, cooldown_seconds=10.0)
        self.assertTrue(cb.allow_request(now_monotonic=0.0))
        cb.record_failure(now_monotonic=1.0)
        self.assertEqual(cb.state, CircuitState.CLOSED)
        cb.record_failure(now_monotonic=2.0)
        self.assertEqual(cb.state, CircuitState.OPEN)
        self.assertFalse(cb.allow_request(now_monotonic=5.0))
        self.assertTrue(cb.allow_request(now_monotonic=13.0))
        self.assertEqual(cb.state, CircuitState.HALF_OPEN)
        cb.record_success()
        self.assertEqual(cb.state, CircuitState.CLOSED)

        # Simulate LLM provider outage -> grounded template fallback & urgent bypass remains operational
        from datetime import datetime, timedelta, timezone
        from model_gateway.gateway import ModelApprovalRecord, SyntheticProviderAlpha

        now = datetime.now(timezone.utc)
        self.bundle.model_gateway.register_provider(
            SyntheticProviderAlpha(fail=True),
            ModelApprovalRecord(
                adapter_id="synthetic-llm-alpha",
                model_digest="sha256:syn-alpha-v1",
                approved_regions=frozenset({"ap-south-1-synthetic"}),
                approved_locales=frozenset({"en-IN"}),
                expires_at=now + timedelta(days=30),
                status="APPROVED",
            ),
        )
        self.bundle.model_gateway.invalidate_subject_cache(DEMO_SUBJECT_ID)

        degraded = self.client.post(
            "/v1/companion/messages",
            json={"text": "Why did my RHR change?"},
            headers=self.demo_headers,
        )
        self.assertEqual(degraded.status_code, 200)
        self.assertEqual(degraded.json()["status"], "DEGRADED_TEMPLATE")

        urgent = self.client.post(
            "/v1/companion/messages",
            json={"text": "I have severe chest pain"},
            headers=self.demo_headers,
        )
        self.assertEqual(urgent.status_code, 200)
        self.assertEqual(urgent.json()["status"], "URGENT_GUIDANCE")

    def test_kill_switch_blocks_feature_while_urgent_guidance_stays_allowed(self) -> None:
        # Admin without MFA rejected 401; wrong role rejected 403
        self.assertEqual(
            self.client.post("/v1/admin/features/forecast.basic/kill", json={"killed": True}).status_code,
            401,
        )
        self.assertEqual(
            self.client.post(
                "/v1/admin/features/forecast.basic/kill",
                json={"killed": True},
                headers={"x-admin-role": "viewer", "x-admin-mfa": "verified"},
            ).status_code,
            403,
        )
        killed = self.client.post(
            "/v1/admin/features/forecast.basic/kill",
            json={"killed": True},
            headers=self.admin_headers,
        )
        self.assertEqual(killed.status_code, 200)
        caps = self.client.get("/v1/me/capabilities", headers=self.demo_headers).json()["features"]
        self.assertFalse(caps["forecast.basic"]["allowed"])
        self.assertEqual(caps["forecast.basic"]["reason_code"], "FEATURE_KILL_SWITCHED")
        self.assertTrue(caps["urgent.guidance"]["allowed"])

    def test_signed_webhooks_reject_forged_and_dedup_replay(self) -> None:
        purchase = self.client.post(
            "/v1/billing/verify",
            json={
                "provider": "apple",
                "environment": "sandbox",
                "market_code": "IN",
                "storefront_product_id": "syn.plus.in.monthly",
                "transaction_token": "tok-chaos-1",
            },
            headers=self.demo_headers,
        ).json()
        lh = purchase["lineage_hash"]

        body_bytes = json.dumps(
            {
                "event_id": "wh-apple-1",
                "environment": "sandbox",
                "lineage_hash": lh,
                "event_type": "REVOKE",
            }
        ).encode("utf-8")

        # Missing or forged signature rejected 401
        forged = self.client.post(
            "/v1/webhooks/apple",
            content=body_bytes,
            headers={"x-provider-signature": "0000deadbeef", "Content-Type": "application/json"},
        )
        self.assertEqual(forged.status_code, 401)

        sig = self.bundle.services.webhook_verifier.sign("apple", body_bytes)
        ok = self.client.post(
            "/v1/webhooks/apple",
            content=body_bytes,
            headers={"x-provider-signature": sig, "Content-Type": "application/json"},
        )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["contract"]["status"], "REVOKED")

        # Replay returns DUPLICATE_IGNORED
        replay = self.client.post(
            "/v1/webhooks/apple",
            content=body_bytes,
            headers={"x-provider-signature": sig, "Content-Type": "application/json"},
        )
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay.json()["status"], "DUPLICATE_IGNORED")

        # Google webhook rejects invalid signature too
        self.assertEqual(
            self.client.post("/v1/webhooks/google", content=body_bytes, headers={"x-provider-signature": "bad"}).status_code,
            401,
        )

    def test_dr_restore_and_tombstone_replay_suppresses_resurrection(self) -> None:
        drill = DisasterRecoveryDrill()
        res = drill.run_restore_and_tombstone_drill(
            observations_snapshot={
                "subj-live": [{"metric": "rhr", "value": 58}],
                "subj-deleted": [{"metric": "rhr", "value": 64}, {"metric": "sleep_duration", "value": 420}],
            },
            ledger_snapshot={"INR": 29900},
            deletion_tombstones={"subj-deleted"},
            revoked_approval_ids={"app-old"},
            snapshot_approvals=[{"approval_id": "app-old"}, {"approval_id": "app-valid"}],
        )
        self.assertTrue(res.passed)
        self.assertEqual(res.resurrected_records, 0)
        self.assertTrue(res.ledger_intact)
        self.assertTrue(res.stale_approvals_rejected)


if __name__ == "__main__":
    unittest.main()
