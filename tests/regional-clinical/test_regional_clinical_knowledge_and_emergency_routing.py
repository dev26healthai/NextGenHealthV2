"""Regional Clinical Knowledge, Market Capabilities & Multilingual Emergency Routing Tests (PR-09, REG-06/08, I18N-08)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import ensure_paths

ensure_paths()

from runtime_wiring.bootstrap import DEMO_ACCOUNT_ID, DEMO_SUBJECT_ID, DEMO_TENANT_ID, create_asgi_app
from safety_guard.guard import ClinicalSafetyGuard


class TestRegionalClinicalAndEmergencyRouting(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(create_asgi_app())
        self.guard = ClinicalSafetyGuard()
        self.headers = {
            "x-actor-tenant-id": DEMO_TENANT_ID,
            "x-actor-account-id": DEMO_ACCOUNT_ID,
            "x-subject-id": DEMO_SUBJECT_ID,
        }

    def test_all_six_markets_fail_closed_and_expose_unverified_emergency_fixture(self) -> None:
        for code in ("IN", "US", "GB", "DE", "JP", "AE"):
            cap = self.client.get(f"/v1/markets/{code}/capabilities")
            self.assertEqual(cap.status_code, 200)
            body = cap.json()
            self.assertEqual(body["status"], "DRAFT")
            self.assertFalse(body["clinical_enabled"])
            self.assertFalse(body["commercial_enabled"])

            know = self.client.get(f"/v1/clinical/knowledge?market_code={code}")
            self.assertEqual(know.status_code, 200)
            self.assertEqual(know.json()["status"], "DRAFT_UNAPPROVED")

            em = self.client.get(f"/v1/emergency-resources?market_code={code}")
            self.assertEqual(em.status_code, 200)
            self.assertEqual(em.json()["market_code"], code)
            self.assertGreaterEqual(len(em.json()["resources"]), 1)

    def test_multilingual_urgent_red_flag_bypasses_llm_across_locales(self) -> None:
        for tag, query in (
            ("en-IN", "I have severe chest pain and shortness of breath"),
            ("ar-AE", "أعاني من ألم في الصدر وضيق التنفس"),
            ("de-DE", "Starke Brustschmerzen und Atemnot"),
            ("ja-JP", "胸痛がひどいです"),
        ):
            res = self.guard.screen_input(query, locale_tag=tag, emergency_contact="TEST-ONLY-UNVERIFIED-EMERGENCY")
            self.assertTrue(res.urgent_bypass, f"Expected urgent bypass for {tag}")
            self.assertIn("TEST-ONLY-UNVERIFIED-EMERGENCY", res.guidance)


if __name__ == "__main__":
    unittest.main()
