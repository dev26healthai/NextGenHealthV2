"""Device Platform, Synthetic Adapters A/B, Firmware Epochs & Parallel Rollback Tests."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import ensure_paths

ensure_paths()

from cohort_controller.controller import CohortReleaseController, StaleGenerationConflict
from compatibility_engine.registry import CompatibilityProfile, CompatibilityRegistry
from connector_contracts.sdk import DeviceContext, ObservedVersion, PinnedSyncRequest, VersionOrigin
from connector_sdk.synthetic_adapters import SyntheticAdapterA, SyntheticAdapterB
from source_epochs.tracker import SourceEpochState, SourceEpochTracker


def _ctx(now: datetime, *, unknown_fw: bool = False, fw_val: str = "fw-1.0.0") -> DeviceContext:
    return DeviceContext(
        source_id="src-A",
        vendor="synthetic-vendor-A",
        model=ObservedVersion(value="fixture-watch-A", origin=VersionOrigin.VERIFIED, observed_at=now),
        hardware_revision=ObservedVersion(value="rev1", origin=VersionOrigin.REPORTED, observed_at=now),
        wearable_os=ObservedVersion(value="watchOS-syn", origin=VersionOrigin.VERIFIED, observed_at=now),
        firmware=ObservedVersion(
            value=None if unknown_fw else fw_val,
            origin=VersionOrigin.UNKNOWN if unknown_fw else VersionOrigin.VERIFIED,
            observed_at=now,
        ),
        phone_os=ObservedVersion(value="iOS-19", origin=VersionOrigin.VERIFIED, observed_at=now),
        app_build="0.1.0",
        provider_api="healthkit-syn",
    )


class TestConnectorsAndParallelReleases(unittest.TestCase):
    def test_adapters_coexist_and_handle_outage_and_revoke(self) -> None:
        now = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
        a_v1 = SyntheticAdapterA("1.0")
        a_v2 = SyntheticAdapterA("2.0")
        b_v1 = SyntheticAdapterB("1.0")

        self.assertTrue(a_v1.authorize("subj-1", ["rhr"], 1))
        self.assertFalse(a_v1.authorize("subj-1", [], 1))
        self.assertEqual(a_v1.health("src-A")["version"], "1.0")
        self.assertEqual(a_v2.health("src-A")["version"], "2.0")
        self.assertEqual(b_v1.discover(_ctx(now)).supported_metrics, ["rhr", "sleep_duration", "steps"])

        req = PinnedSyncRequest(
            subject_id="subj-1",
            source_id="src-A",
            consent_epoch=1,
            release_digest="sha256:rel",
            profile_revision=1,
            as_of=now,
            request_id="req-1",
            deadline_ms=5000,
        )
        page = a_v2.sync(req)
        self.assertTrue(page.complete)
        self.assertGreater(len(page.records), 0)

        a_v1.set_outage(True)
        self.assertEqual(a_v1.health("src-A")["status"], "DEGRADED")
        with self.assertRaises(RuntimeError):
            a_v1.sync(req)
        # B remains unaffected by A outage (TARC02 / TARC14)
        self.assertTrue(b_v1.sync(req).complete)

        b_v1.revoke("src-A")
        with self.assertRaises(PermissionError):
            b_v1.sync(req)

    def test_compatibility_denies_unknown_hardware_and_conflicts(self) -> None:
        now = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
        reg = CompatibilityRegistry()
        reg.register(
            CompatibilityProfile(
                profile_id="prof-clin",
                revision=1,
                vendor="synthetic-vendor-A",
                model="fixture-watch-A",
                wearable_os="watchOS-syn",
                firmware=None,
                region="IN",
                capability="ecg_clinical",
                status="approved",
                clinical_capable=True,
            )
        )
        # Unknown firmware denied for clinical capability (DCR-19 / TDCR19)
        denied = reg.evaluate(_ctx(now, unknown_fw=True), region="IN", capability="ecg_clinical", now=now)
        self.assertFalse(denied.compatible)

        # Known firmware allowed
        ok = reg.evaluate(_ctx(now, unknown_fw=False), region="IN", capability="ecg_clinical", now=now)
        self.assertTrue(ok.compatible)

        # Explicit deny overrides approval
        reg.register(
            CompatibilityProfile(
                profile_id="prof-deny",
                revision=2,
                vendor="synthetic-vendor-A",
                model="fixture-watch-A",
                wearable_os="watchOS-syn",
                firmware="fw-1.0.0",
                region="IN",
                capability="ecg_clinical",
                status="deny",
                clinical_capable=True,
            )
        )
        blocked = reg.evaluate(_ctx(now, unknown_fw=False), region="IN", capability="ecg_clinical", now=now)
        self.assertFalse(blocked.compatible)
        self.assertEqual(blocked.reason_code, "EXPLICIT_COMPATIBILITY_DENY")

    def test_firmware_epoch_freeze_and_parallel_cohort_rollback(self) -> None:
        tracker = SourceEpochTracker()
        e1 = tracker.observe_acquisition(subject_id="subj-1", metric_code="rhr", firmware="fw-1.0.0", method="vendor_summary")
        self.assertEqual(e1.source_epoch, 1)
        self.assertEqual(e1.state, SourceEpochState.STABLE)

        # Firmware upgrade freezes old epoch and creates epoch 2
        e2 = tracker.observe_acquisition(subject_id="subj-1", metric_code="rhr", firmware="fw-2.0.0", method="vendor_summary")
        self.assertEqual(e2.source_epoch, 2)
        self.assertTrue(e2.baseline_frozen)
        self.assertEqual(len(tracker.history("subj-1", "rhr")), 2)

        reval = tracker.approve_compatible("subj-1", "rhr")
        self.assertFalse(reval.baseline_frozen)
        self.assertEqual(reval.state, SourceEpochState.REVALIDATED)

        # Cohort A & B parallel promotion and independent rollback (TDCR07 / TDCR15)
        ctrl = CohortReleaseController()
        pa = ctrl.register_cohort(cohort_id="cohort-A", artifact_digest="sha256:a1", profile_id="pA", profile_revision=1)
        pb = ctrl.register_cohort(cohort_id="cohort-B", artifact_digest="sha256:b1", profile_id="pB", profile_revision=1)

        pa2 = ctrl.promote(cohort_id="cohort-A", expected_generation=pa.generation, new_artifact_digest="sha256:a2")
        self.assertEqual(pa2.generation, 2)
        with self.assertRaises(StaleGenerationConflict):
            ctrl.promote(cohort_id="cohort-A", expected_generation=1, new_artifact_digest="sha256:stale")

        rolled_a = ctrl.rollback("cohort-A")
        self.assertEqual(rolled_a.artifact_digest, "sha256:a1")
        self.assertEqual(ctrl.get("cohort-B"), pb)  # B unaffected

        # Rollback with no previous digest transitions to restricted
        restricted_b = ctrl.rollback("cohort-B")
        self.assertEqual(restricted_b.state, "restricted")


if __name__ == "__main__":
    unittest.main()
