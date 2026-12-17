"""Security, Policy Decision Point (PDP), TrustedContext, and SQL RLS tests."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import REPO_ROOT, ensure_paths

ensure_paths()

from entitlement_contracts.models import FeatureGrant, PolicyRequest
from global_context.context import TrustedContext, with_locale_preference, with_travel_context
from policy_engine.api import create_app
from policy_engine.evaluator import PolicyEvaluator


def _base_request(now: datetime, **overrides: object) -> PolicyRequest:
    grant = FeatureGrant(
        feature_key="forecast.basic",
        quota=10,
        valid_from=now - timedelta(days=1),
        valid_to=now + timedelta(days=29),
        revoked=False,
    )
    data: dict[str, object] = {
        "tenant_id": "tenant-syn-1",
        "subject_id": "subj-syn-1",
        "feature_key": "forecast.basic",
        "purpose": "wellness_forecast",
        "expected_consent_epoch": 3,
        "actual_consent_epoch": 3,
        "consent_granted": True,
        "kill_switched": False,
        "manifest_expired": False,
        "clinical_module": False,
        "clinical_gate_approved": False,
        "device_compatible": True,
        "market_code": "IN",
        "market_status": "ACTIVE",
        "locale_tag": "en-IN",
        "locale_approved": True,
        "entitlement_revision": 7,
        "policy_revision": 42,
        "active_grants": [grant],
        "known_features": {"forecast.basic", "ecg.interpretation", "urgent.guidance", "data.rights"},
        "evaluated_at": now,
    }
    data.update(overrides)
    return PolicyRequest(**data)  # type: ignore[arg-type]


class TestPolicyAndRLS(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
        self.evaluator = PolicyEvaluator()
        self.client = TestClient(create_app())

    def test_pdp_precedence_and_safety_exemptions(self) -> None:
        # Valid active request succeeds
        ok = self.evaluator.evaluate(_base_request(self.now))
        self.assertTrue(ok.allowed)
        self.assertEqual(ok.reason_code, "GRANTED")

        # Kill switch dominates active commercial grant
        killed = self.evaluator.evaluate(_base_request(self.now, kill_switched=True))
        self.assertFalse(killed.allowed)
        self.assertEqual(killed.reason_code, "FEATURE_KILL_SWITCHED")

        # Consent revocation or epoch mismatch denies
        stale_epoch = self.evaluator.evaluate(_base_request(self.now, actual_consent_epoch=2))
        self.assertFalse(stale_epoch.allowed)
        self.assertEqual(stale_epoch.reason_code, "CONSENT_REVOKED_OR_EPOCH_MISMATCH")

        # Clinical gate cannot be overridden by active commercial grant
        clin = self.evaluator.evaluate(
            _base_request(self.now, feature_key="ecg.interpretation", clinical_module=True, clinical_gate_approved=False)
        )
        self.assertFalse(clin.allowed)
        self.assertEqual(clin.reason_code, "CLINICAL_GATE_NOT_PASSED")

        # DRAFT market blocks normal features even with grant
        draft_market = self.evaluator.evaluate(_base_request(self.now, market_status="DRAFT"))
        self.assertFalse(draft_market.allowed)
        self.assertEqual(draft_market.reason_code, "MARKET_NOT_APPROVED")

        # Unknown feature default-denies
        unk = self.evaluator.evaluate(_base_request(self.now, feature_key="unregistered.feature"))
        self.assertFalse(unk.allowed)
        self.assertEqual(unk.reason_code, "UNKNOWN_FEATURE")

        # Urgent guidance & data rights bypass commercial/market paywalls even when consent/grants missing
        urgent = self.evaluator.evaluate(
            _base_request(
                self.now,
                feature_key="urgent.guidance",
                consent_granted=False,
                market_status="DRAFT",
                active_grants=[],
                kill_switched=True,
            )
        )
        self.assertTrue(urgent.allowed)
        self.assertEqual(urgent.reason_code, "EXEMPT_SAFETY_OR_DATA_RIGHTS")

        rights = self.evaluator.evaluate(
            _base_request(self.now, feature_key="data.rights", market_status="DRAFT", active_grants=[])
        )
        self.assertTrue(rights.allowed)

    def test_trusted_context_isolates_locale_and_travel_from_billing_and_data_home(self) -> None:
        ctx = TrustedContext(
            ui_locale="en-IN",
            conversation_locale="en-IN",
            residence_country="IN",
            current_country="IN",
            storefront_country="IN",
            currency="INR",
            jurisdiction="IN",
            data_home_cell="cell-in-synthetic",
            iana_timezone="Asia/Kolkata",
            context_revision=1,
        )
        switched = with_locale_preference(ctx, ui_locale="hi-IN", conversation_locale="hi-IN")
        self.assertEqual(switched.ui_locale, "hi-IN")
        self.assertEqual(switched.data_home_cell, "cell-in-synthetic")
        self.assertEqual(switched.storefront_country, "IN")
        self.assertEqual(switched.currency, "INR")
        self.assertEqual(switched.jurisdiction, "IN")
        self.assertEqual(switched.context_revision, 2)

        traveled = with_travel_context(switched, current_country="DE", iana_timezone="Europe/Berlin")
        self.assertEqual(traveled.current_country, "DE")
        self.assertEqual(traveled.iana_timezone, "Europe/Berlin")
        self.assertEqual(traveled.data_home_cell, "cell-in-synthetic")
        self.assertEqual(traveled.storefront_country, "IN")
        self.assertEqual(traveled.currency, "INR")
        self.assertEqual(traveled.context_revision, 3)

    def test_fastapi_governance_endpoints_and_tenant_isolation(self) -> None:
        hz = self.client.get("/healthz")
        self.assertEqual(hz.status_code, 200)
        self.assertTrue(hz.json()["synthetic_only"])
        self.assertEqual(hz.json()["gate_count"], 21)

        g0 = self.client.get("/internal/gates/G0")
        self.assertEqual(g0.status_code, 200)
        self.assertFalse(g0.json()["allowed"])
        self.assertEqual(g0.json()["status"], "NOT_PASSED")

        missing_gate = self.client.get("/internal/gates/UNKNOWN-GATE")
        self.assertEqual(missing_gate.status_code, 404)
        self.assertEqual(missing_gate.json()["code"], "GATE_NOT_FOUND")

        payload = _base_request(self.now).model_dump(mode="json")
        # Unauthenticated rejected 401
        unauth = self.client.post("/internal/policy/evaluate", json=payload)
        self.assertEqual(unauth.status_code, 401)
        self.assertEqual(unauth.json()["code"], "UNAUTHENTICATED")

        # Cross-tenant rejected 403
        cross = self.client.post(
            "/internal/policy/evaluate",
            json=payload,
            headers={"x-actor-tenant-id": "tenant-other"},
        )
        self.assertEqual(cross.status_code, 403)
        self.assertEqual(cross.json()["code"], "TENANT_MISMATCH")

        # Same-tenant succeeds
        same = self.client.post(
            "/internal/policy/evaluate",
            json=payload,
            headers={"x-actor-tenant-id": "tenant-syn-1"},
        )
        self.assertEqual(same.status_code, 200)
        self.assertTrue(same.json()["allowed"])

    def test_sql_schemas_enforce_rls_force_rls_and_non_bypass_role(self) -> None:
        schema_sql = (REPO_ROOT / "contracts" / "schema.sql").read_text(encoding="utf-8")
        global_sql = (REPO_ROOT / "contracts" / "global_v16.sql").read_text(encoding="utf-8")
        self.assertIn("NOBYPASSRLS", schema_sql)
        self.assertIn("ENABLE ROW LEVEL SECURITY", schema_sql)
        self.assertIn("FORCE ROW LEVEL SECURITY", schema_sql)
        self.assertIn("ENABLE ROW LEVEL SECURITY", global_sql)
        self.assertIn("FORCE ROW LEVEL SECURITY", global_sql)


if __name__ == "__main__":
    unittest.main()
