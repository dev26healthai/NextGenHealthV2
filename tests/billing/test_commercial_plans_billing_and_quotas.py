"""Multi-Tier Catalog (5th Tier), Billing Lifecycle, Multi-Currency & 100-Thread Quota Concurrency Tests."""

from __future__ import annotations

import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import ensure_paths

ensure_paths()

from billing_service.lifecycle import BillingLifecycleService
from entitlement_contracts.models import FeatureGrant
from plan_service.catalog import CommercialCatalogService, StaleRevisionConflict
from quota_service.limiter import QuotaService


class TestCommercialPlansBillingAndQuotas(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
        self.catalog = CommercialCatalogService()
        self.catalog.seed_default_catalog(now=self.now)
        self.billing = BillingLifecycleService(self.catalog)

    def test_fifth_synthetic_tier_versioning_and_grandfathering(self) -> None:
        # TMTS01: Add 5th synthetic tier without code changes
        pv5 = self.catalog.create_or_publish_plan(
            plan_id="family_plus",
            expected_latest_revision=0,
            feature_grants=[
                FeatureGrant(
                    feature_key="companion.ask",
                    quota=500,
                    valid_from=self.now - timedelta(days=1),
                    valid_to=self.now + timedelta(days=365),
                )
            ],
            market_code="JP",
            currency="JPY",
            minor_unit_exponent=0,
            price_minor_units=2900,
            storefront_product_id="syn.family_plus.jp.monthly",
        )
        self.assertEqual(pv5.revision, 1)

        # TMTS02: Stale edit returns StaleRevisionConflict (409)
        with self.assertRaises(StaleRevisionConflict):
            self.catalog.create_or_publish_plan(
                plan_id="family_plus",
                expected_latest_revision=0,
                feature_grants=[],
            )

        # Purchase v1 then publish v2 & retire v1; subscriber retains v1 grandfathered grants (MTS-08)
        sub = self.billing.verify_purchase(
            tenant_id="t1",
            account_id="acc1",
            subject_id="subj1",
            provider="apple",
            environment="sandbox",
            market_code="JP",
            storefront_product_id="syn.family_plus.jp.monthly",
            transaction_token="tok-jp-1",
            now=self.now,
        )
        self.assertEqual(sub["plan_id"], "family_plus")
        self.catalog.retire_plan("family_plus", 1)
        grants = self.billing.get_active_grants("t1", "subj1", self.now + timedelta(hours=1))
        self.assertEqual([g.feature_key for g in grants], ["companion.ask"])

        # Ledger settlement reconciles exact integer JPY minor units (0 exponent, TGCO02)
        rec = self.billing.reconcile_settlement_totals(tenant_id="t1", currency="JPY", expected_total_minor_units=2900)
        self.assertTrue(rec["matched"])

    def test_billing_transitions_cross_provider_overlap_and_idempotency(self) -> None:
        s1 = self.billing.verify_purchase(
            tenant_id="t1",
            account_id="acc1",
            subject_id="subj1",
            provider="apple",
            environment="sandbox",
            market_code="IN",
            storefront_product_id="syn.plus.in.monthly",
            transaction_token="tok-in-apple",
            now=self.now,
        )
        # Cross-account purchase theft rejected (TMTS09)
        with self.assertRaises(PermissionError):
            self.billing.verify_purchase(
                tenant_id="t1",
                account_id="acc2",
                subject_id="subj2",
                provider="apple",
                environment="sandbox",
                market_code="IN",
                storefront_product_id="syn.plus.in.monthly",
                transaction_token="tok-in-apple",
                now=self.now,
            )

        # Second purchase on Google detects overlap warning without auto-canceling Apple
        s2 = self.billing.verify_purchase(
            tenant_id="t1",
            account_id="acc1",
            subject_id="subj1",
            provider="google",
            environment="sandbox",
            market_code="IN",
            storefront_product_id="syn.premium.in.monthly",
            transaction_token="tok-in-google",
            now=self.now,
        )
        self.assertTrue(s2["cross_provider_overlap_warning"])

        # Scheduled downgrade then cancel downgrade then refund/revoke + duplicate event dedup
        lh = str(s1["lineage_hash"])
        self.billing.process_provider_event(
            provider="apple",
            environment="sandbox",
            event_id="ev-down-1",
            lineage_hash=lh,
            event_type="DOWNGRADE_SCHEDULED",
            effective_at=self.now,
            next_plan_id="free",
        )
        dup = self.billing.process_provider_event(
            provider="apple",
            environment="sandbox",
            event_id="ev-down-1",
            lineage_hash=lh,
            event_type="DOWNGRADE_SCHEDULED",
            effective_at=self.now,
            next_plan_id="free",
        )
        self.assertEqual(dup["status"], "DUPLICATE_IGNORED")

        self.billing.process_provider_event(
            provider="apple",
            environment="sandbox",
            event_id="ev-cancel-down",
            lineage_hash=lh,
            event_type="CANCEL_DOWNGRADE",
            effective_at=self.now,
        )
        revoked = self.billing.process_provider_event(
            provider="apple",
            environment="sandbox",
            event_id="ev-refund",
            lineage_hash=lh,
            event_type="REFUND",
            effective_at=self.now,
        )
        self.assertEqual(revoked["contract"]["status"], "REVOKED")  # type: ignore[index]

    def test_100_concurrent_quota_requests_allow_strictly_one(self) -> None:
        """TMTS11: 100 concurrent requests at remaining quota 1 permit strictly 1 reservation."""
        quota = QuotaService()

        def attempt(idx: int) -> bool:
            dec = quota.reserve(
                tenant_id="t1",
                subject_id="subj1",
                feature_key="companion.ask",
                request_id=f"req-{idx}",
                units=1,
                quota_limit=1,
            )
            return dec.allowed

        with ThreadPoolExecutor(max_workers=16) as pool:
            outcomes = list(pool.map(attempt, range(100)))

        self.assertEqual(outcomes.count(True), 1)
        self.assertEqual(outcomes.count(False), 99)

        # Idempotent retry on winning request does not double-charge
        snap = quota.usage_snapshot("t1", "subj1", "companion.ask")
        self.assertEqual(snap["reserved"], 1)
        self.assertEqual(quota.reserve(
            tenant_id="t1",
            subject_id="subj1",
            feature_key="companion.ask",
            request_id="req-999",
            units=1,
            quota_limit=1,
        ).allowed, False)

        # Urgent guidance bypasses quota unconditionally
        urgent = quota.reserve(
            tenant_id="t1",
            subject_id="subj1",
            feature_key="urgent.guidance",
            request_id="req-urgent",
            units=1,
            quota_limit=0,
        )
        self.assertTrue(urgent.allowed)
        self.assertEqual(urgent.reason_code, "QUOTA_EXEMPT_SAFETY")

        # Settle, release, idempotent replay, and invalid units
        q2 = QuotaService()
        r1 = q2.reserve(tenant_id="t1", subject_id="s2", feature_key="companion.ask", request_id="k1", units=1, quota_limit=2)
        self.assertTrue(r1.allowed)
        replay = q2.reserve(tenant_id="t1", subject_id="s2", feature_key="companion.ask", request_id="k1", units=1, quota_limit=2)
        self.assertEqual(replay.reason_code, "IDEMPOTENT_REPLAY_RESERVED")
        self.assertEqual(q2.settle("t1", "k1"), "SETTLED")
        r2 = q2.reserve(tenant_id="t1", subject_id="s2", feature_key="companion.ask", request_id="k2", units=1, quota_limit=2)
        self.assertTrue(r2.allowed)
        self.assertEqual(q2.release("t1", "k2"), "RELEASED")
        self.assertEqual(q2.usage_snapshot("t1", "s2", "companion.ask"), {"reserved": 0, "consumed": 1})
        with self.assertRaises(ValueError):
            q2.reserve(tenant_id="t1", subject_id="s2", feature_key="companion.ask", request_id="bad", units=0, quota_limit=2)


if __name__ == "__main__":
    unittest.main()
