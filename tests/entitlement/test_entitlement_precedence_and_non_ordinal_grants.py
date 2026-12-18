"""Entitlement Precedence & Non-Ordinal FeatureGrant Tests (FSE-03, MTS-03)."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import ensure_paths

ensure_paths()

from entitlement_contracts.models import FeatureGrant, PolicyRequest
from policy_engine.evaluator import PolicyEvaluator


class TestEntitlementPrecedence(unittest.TestCase):
    def setUp(self) -> None:
        self.pdp = PolicyEvaluator()
        self.now = datetime(2026, 12, 18, 0, 0, tzinfo=timezone.utc)
        self.known = {"baseline.read", "forecast.advanced", "ecg.interpretation", "urgent.guidance", "data.rights"}

    def _req(self, **overrides: object) -> PolicyRequest:
        base = {
            "tenant_id": "t-ent",
            "subject_id": "s-ent",
            "feature_key": "forecast.advanced",
            "purpose": "analysis",
            "expected_consent_epoch": 2,
            "actual_consent_epoch": 2,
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
            "active_grants": [
                FeatureGrant(
                    feature_key="forecast.advanced",
                    quota=10,
                    valid_from=self.now - timedelta(days=1),
                    valid_to=self.now + timedelta(days=29),
                )
            ],
            "known_features": self.known,
            "evaluated_at": self.now,
        }
        base.update(overrides)
        return PolicyRequest(**base)  # type: ignore[arg-type]

    def test_explicit_grant_and_hard_deny_precedence(self) -> None:
        self.assertTrue(self.pdp.evaluate(self._req()).allowed)
        self.assertEqual(self.pdp.evaluate(self._req(feature_key="unregistered.feat")).reason_code, "UNKNOWN_FEATURE")
        self.assertEqual(self.pdp.evaluate(self._req(manifest_expired=True)).reason_code, "MANIFEST_EXPIRED")
        self.assertEqual(self.pdp.evaluate(self._req(device_compatible=False)).reason_code, "DEVICE_UNSUPPORTED")
        self.assertEqual(self.pdp.evaluate(self._req(locale_approved=False)).reason_code, "LOCALE_NOT_APPROVED")

        revoked_grant = FeatureGrant(
            feature_key="forecast.advanced",
            valid_from=self.now - timedelta(days=1),
            valid_to=self.now + timedelta(days=29),
            revoked=True,
        )
        self.assertEqual(
            self.pdp.evaluate(self._req(active_grants=[revoked_grant])).reason_code,
            "NO_ACTIVE_FEATURE_GRANT",
        )

    def test_safety_and_data_rights_never_blocked_by_paywall_or_draft_market(self) -> None:
        for key in ("urgent.guidance", "data.rights"):
            dec = self.pdp.evaluate(
                self._req(
                    feature_key=key,
                    active_grants=[],
                    market_status="DRAFT",
                    locale_approved=False,
                    consent_granted=False,
                    kill_switched=(key == "urgent.guidance"),
                )
            )
            self.assertTrue(dec.allowed, f"{key} must never be blocked")
            self.assertEqual(dec.reason_code, "EXEMPT_SAFETY_OR_DATA_RIGHTS")


if __name__ == "__main__":
    unittest.main()
