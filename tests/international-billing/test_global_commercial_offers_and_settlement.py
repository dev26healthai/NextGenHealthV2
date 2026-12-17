"""Global Offers, Disclosures, Storefront Policy, Cross-Border Migration & Settlement Tests (GCO-03..10)."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import ensure_paths

ensure_paths()

from offers_service.service import CommercialOfferRecord, OffersAndDisclosuresService
from settlement_service.service import FxSnapshot, SettlementAndUnitEconomicsService


class TestGlobalCommercialOffersAndSettlement(unittest.TestCase):
    def test_storefront_disclosures_nonstackable_offers_migration_and_dual_review(self) -> None:
        now = datetime(2026, 12, 18, 0, 0, tzinfo=timezone.utc)
        svc = OffersAndDisclosuresService()
        svc.register_disclosure("IN", "en-IN", "Auto-renews monthly; cancel anytime in App Store / Play.")
        svc.register_offer(
            CommercialOfferRecord(
                offer_id="off-1",
                market_code="IN",
                plan_id="plus",
                valid_from=now - timedelta(days=1),
                valid_to=now + timedelta(days=30),
                nonstackable_group="intro_trial",
            )
        )
        svc.register_offer(
            CommercialOfferRecord(
                offer_id="off-2",
                market_code="IN",
                plan_id="plus",
                valid_from=now - timedelta(days=1),
                valid_to=now + timedelta(days=30),
                nonstackable_group="intro_trial",
            )
        )

        # Client-forged storefront rejected (TGCO03)
        self.assertEqual(
            svc.validate_checkout(
                verified_storefront="IN", claimed_storefront="US", locale_tag="en-IN", selected_offer_ids=[], now=now
            ),
            (False, "STOREFRONT_MISMATCH_REJECTED"),
        )
        # Missing legal translation blocks purchase (TGCO05)
        self.assertEqual(
            svc.validate_checkout(
                verified_storefront="IN", claimed_storefront="IN", locale_tag="hi-IN", selected_offer_ids=[], now=now
            ),
            (False, "MISSING_LOCALIZED_LEGAL_DISCLOSURE"),
        )
        # Conflicting nonstackable offers rejected (MTS-07 / GCO-06)
        self.assertEqual(
            svc.validate_checkout(
                verified_storefront="IN",
                claimed_storefront="IN",
                locale_tag="en-IN",
                selected_offer_ids=["off-1", "off-2"],
                now=now,
            ),
            (False, "NONSTACKABLE_OFFER_CONFLICT"),
        )
        # Single valid offer succeeds
        self.assertEqual(
            svc.validate_checkout(
                verified_storefront="IN",
                claimed_storefront="IN",
                locale_tag="en-IN",
                selected_offer_ids=["off-1"],
                now=now,
            ),
            (True, "CHECKOUT_VALID"),
        )

        # Guided residence migration preserves paid-through rights & health data without duplicate grants (TGCO07)
        contract = {"plan_id": "plus", "paid_through": "2027-01-15T00:00:00Z"}
        self.assertFalse(
            svc.migrate_residence_subscription(
                current_contract=contract, new_storefront="DE", new_currency="EUR", user_confirmed_migration=False
            )["migrated"]
        )
        mig = svc.migrate_residence_subscription(
            current_contract=contract, new_storefront="DE", new_currency="EUR", user_confirmed_migration=True
        )
        self.assertTrue(mig["migrated"])
        self.assertTrue(mig["health_data_preserved"])
        self.assertFalse(mig["duplicate_grants"])

        # Dual review & clinical denial dominance (TGCO10)
        svc.revoke_clinical_feature("ecg.interpretation")
        self.assertEqual(
            svc.publish_commercial_config(
                feature_grants=["plus.base"], commercial_reviewer="alice", regional_reviewer="alice"
            ),
            (False, "DUAL_REVIEW_REQUIRED"),
        )
        self.assertEqual(
            svc.publish_commercial_config(
                feature_grants=["ecg.interpretation"], commercial_reviewer="alice", regional_reviewer="bob"
            ),
            (False, "CLINICAL_DENIAL_DOMINATES_COMMERCIAL"),
        )
        self.assertEqual(
            svc.publish_commercial_config(
                feature_grants=["forecast.basic"], commercial_reviewer="alice", regional_reviewer="bob"
            ),
            (True, "COMMERCIAL_CONFIG_PUBLISHED"),
        )

    def test_settlement_idempotency_fx_and_unit_economics(self) -> None:
        ss = SettlementAndUnitEconomicsService()
        ss.register_fx(FxSnapshot("fx-1", "INR", "USD", Decimal("0.0120"), "2026-12-18T00:00:00Z"))
        s1 = ss.record_settlement(event_id="set-1", currency="INR", gross_minor=59900, fee_minor=8985, tax_minor=9137)
        self.assertEqual(s1["status"], "SETTLED")
        dup = ss.record_settlement(event_id="set-1", currency="INR", gross_minor=59900, fee_minor=8985, tax_minor=9137)
        self.assertEqual(dup["status"], "DUPLICATE_IGNORED")
        self.assertEqual(dup["net_balance_minor"], s1["net_balance_minor"])
        self.assertEqual(ss.convert_reporting_amount(amount_minor=10000, from_currency="INR", to_currency="USD"), 120)

        econ = ss.simulate_regional_unit_economics(
            market_code="IN",
            active_users=100000,
            price_minor=49900,
            channel_fee_bps=1500,
            ai_cost_per_user_minor=1500,
            support_cost_per_user_minor=5000,
        )
        self.assertEqual(econ["low"]["paid_users"], 5000)
        self.assertEqual(econ["base"]["paid_users"], 8000)
        self.assertEqual(econ["high"]["paid_users"], 20000)


if __name__ == "__main__":
    unittest.main()
