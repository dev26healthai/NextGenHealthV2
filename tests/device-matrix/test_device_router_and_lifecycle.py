"""Device-Aware AI Routing, Device Support Lifecycle & Research Guard Tests (DCR-11/20, PR-21)."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import ensure_paths

ensure_paths()

from device_lifecycle.lifecycle import DeviceLifecycleRegistry, SupportStage
from model_router.router import ApprovedModelCandidate, DeviceModelRouter
from research_guard.flags import ResearchFlagGuard


class TestDeviceRouterAndLifecycle(unittest.TestCase):
    def test_device_model_router_pins_or_fails_closed(self) -> None:
        now = datetime(2026, 12, 18, 0, 0, tzinfo=timezone.utc)
        router = DeviceModelRouter()
        router.register(
            ApprovedModelCandidate(
                model_digest="sha256:m04-v1",
                task_type="forecast",
                feature_schema="v1",
                calibration_digest="sha256:cal-v1",
                supported_profiles=frozenset({"fixture-A-v1"}),
                approved_regions=frozenset({"cell-in-synthetic"}),
                approved_locales=frozenset({"en-IN", "hi-IN"}),
                expires_at=now + timedelta(days=30),
                status="APPROVED",
            )
        )

        # Unconsented denied
        self.assertEqual(
            router.select_model(
                task_type="forecast",
                required_profiles={"fixture-A-v1"},
                feature_schema="v1",
                region_cell="cell-in-synthetic",
                locale_tag="en-IN",
                consent_valid=False,
                now=now,
            ).reason_code,
            "CONSENT_OR_POLICY_DENIED",
        )
        # Incompatible device profile denied
        self.assertEqual(
            router.select_model(
                task_type="forecast",
                required_profiles={"fixture-unknown"},
                feature_schema="v1",
                region_cell="cell-in-synthetic",
                locale_tag="en-IN",
                consent_valid=True,
                now=now,
            ).reason_code,
            "INCOMPATIBLE_DEVICE_PROFILE",
        )
        # Disallowed processor region denied (no cross-region fallback, TGOP04)
        self.assertEqual(
            router.select_model(
                task_type="forecast",
                required_profiles={"fixture-A-v1"},
                feature_schema="v1",
                region_cell="cell-eu-synthetic",
                locale_tag="en-IN",
                consent_valid=True,
                now=now,
            ).reason_code,
            "DISALLOWED_PROCESSOR_REGION",
        )
        # Disallowed locale denied (TI18N07)
        self.assertEqual(
            router.select_model(
                task_type="forecast",
                required_profiles={"fixture-A-v1"},
                feature_schema="v1",
                region_cell="cell-in-synthetic",
                locale_tag="de-DE",
                consent_valid=True,
                now=now,
            ).reason_code,
            "LOCALE_NOT_APPROVED",
        )
        # Valid combination pinned
        ok = router.select_model(
            task_type="forecast",
            required_profiles={"fixture-A-v1"},
            feature_schema="v1",
            region_cell="cell-in-synthetic",
            locale_tag="hi-IN",
            consent_valid=True,
            now=now,
        )
        self.assertTrue(ok.allowed)
        self.assertEqual(ok.model_digest, "sha256:m04-v1")

    def test_device_sunset_retains_export_and_safety_while_blocking_inference(self) -> None:
        reg = DeviceLifecycleRegistry()
        self.assertFalse(reg.evaluate_capabilities("unknown")["inference_allowed"])
        reg.set_stage(
            profile_id="fixture-old",
            stage=SupportStage.SUNSET,
            end_of_support_date="2027-01-01",
            migration_target="fixture-A-v1",
        )
        cap = reg.evaluate_capabilities("fixture-old")
        self.assertFalse(cap["inference_allowed"])
        self.assertTrue(cap["data_export_allowed"])
        self.assertTrue(cap["urgent_safety_allowed"])

        reg.set_stage(profile_id="fixture-A-v1", stage=SupportStage.ACTIVE)
        self.assertTrue(reg.evaluate_capabilities("fixture-A-v1")["inference_allowed"])

    def test_research_flag_guard_disabled_by_default(self) -> None:
        guard = ResearchFlagGuard()
        self.assertEqual(guard.check_access(protocol_id=None), (False, "RESEARCH_ENDPOINT_DISABLED"))
        self.assertEqual(guard.check_access(protocol_id="proto-unapproved"), (False, "RESEARCH_ENDPOINT_DISABLED"))
        guard.authorize_protocol("proto-1", "irb-ref-1")
        self.assertEqual(guard.check_access(protocol_id="proto-1"), (True, "APPROVED_RESEARCH_PROTOCOL"))


if __name__ == "__main__":
    unittest.main()
