"""Cross-Border Travel & Residency/Storefront Preservation Tests (REG-09, GOP-02)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import ensure_paths

ensure_paths()

from global_context.context import TrustedContext, with_locale_preference, with_travel_context
from runtime_wiring.bootstrap import DEMO_ACCOUNT_ID, DEMO_SUBJECT_ID, DEMO_TENANT_ID, create_asgi_app


class TestCrossBorderTravelAndResidency(unittest.TestCase):
    def test_multi_hop_travel_and_locale_switches_preserve_home_cell_and_storefront(self) -> None:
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
        hop1 = with_travel_context(ctx, current_country="DE", iana_timezone="Europe/Berlin")
        hop2 = with_locale_preference(hop1, ui_locale="ar-AE", conversation_locale="hi-IN")
        hop3 = with_travel_context(hop2, current_country="US", iana_timezone="America/Los_Angeles")

        self.assertEqual(hop3.context_revision, 4)
        self.assertEqual(hop3.current_country, "US")
        self.assertEqual(hop3.iana_timezone, "America/Los_Angeles")
        self.assertEqual(hop3.ui_locale, "ar-AE")
        self.assertEqual(hop3.conversation_locale, "hi-IN")
        self.assertEqual(hop3.residence_country, "IN")
        self.assertEqual(hop3.storefront_country, "IN")
        self.assertEqual(hop3.currency, "INR")
        self.assertEqual(hop3.data_home_cell, "cell-in-synthetic")

        # Live FastAPI roundtrip preserves home cell across travel updates
        client = TestClient(create_asgi_app())
        headers = {
            "x-actor-tenant-id": DEMO_TENANT_ID,
            "x-actor-account-id": DEMO_ACCOUNT_ID,
            "x-subject-id": DEMO_SUBJECT_ID,
        }
        travel_resp = client.post(
            "/v1/me/travel-context",
            json={"current_country": "JP", "iana_timezone": "Asia/Tokyo"},
            headers=headers,
        )
        self.assertEqual(travel_resp.status_code, 200)
        body = travel_resp.json()
        self.assertEqual(body["current_country"], "JP")
        self.assertEqual(body["iana_timezone"], "Asia/Tokyo")
        self.assertEqual(body["data_home_cell"], "cell-in-synthetic")
        self.assertEqual(body["storefront_country"], "IN")


if __name__ == "__main__":
    unittest.main()
