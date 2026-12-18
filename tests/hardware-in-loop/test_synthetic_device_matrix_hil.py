"""Synthetic Hardware-in-the-Loop Device Matrix Tests (DCR-01, DCR-05, DCR-12)."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import ensure_paths

ensure_paths()

from compatibility_engine.registry import CompatibilityProfile, CompatibilityRegistry
from connector_contracts.sdk import DeviceContext, ObservedVersion, VersionOrigin
from source_epochs.tracker import SourceEpochState, SourceEpochTracker


class TestSyntheticDeviceMatrixHil(unittest.TestCase):
    def test_clinical_capability_rejects_unknown_firmware_and_tracks_epoch_freeze(self) -> None:
        now = datetime(2026, 12, 18, 0, 0, tzinfo=timezone.utc)
        reg = CompatibilityRegistry()
        reg.register(
            CompatibilityProfile(
                profile_id="hil-ecg-in-v1",
                revision=1,
                vendor="synthetic-vendor-A",
                model="fixture-watch-A",
                wearable_os="watchOS-syn",
                firmware="fw-2.0.0",
                region="IN",
                capability="ecg_lead_i",
                status="approved",
                clinical_capable=True,
                expires_at=now + timedelta(days=90),
            )
        )

        # Unknown firmware denied for clinical capability (DCR-01)
        unknown_ctx = DeviceContext(
            source_id="src-hil-1",
            vendor="synthetic-vendor-A",
            model=ObservedVersion(value="fixture-watch-A", origin=VersionOrigin.VERIFIED, observed_at=now),
            hardware_revision=ObservedVersion(value="r1", origin=VersionOrigin.REPORTED, observed_at=now),
            wearable_os=ObservedVersion(value="watchOS-syn", origin=VersionOrigin.REPORTED, observed_at=now),
            firmware=ObservedVersion(value=None, origin=VersionOrigin.UNKNOWN, observed_at=now),
            phone_os=ObservedVersion(value="iOS-19", origin=VersionOrigin.VERIFIED, observed_at=now),
            app_build="0.1.0",
        )
        self.assertFalse(reg.evaluate(unknown_ctx, region="IN", capability="ecg_lead_i", now=now).compatible)

        # Verified firmware admitted
        known_ctx = DeviceContext(
            source_id="src-hil-1",
            vendor="synthetic-vendor-A",
            model=ObservedVersion(value="fixture-watch-A", origin=VersionOrigin.VERIFIED, observed_at=now),
            hardware_revision=ObservedVersion(value="r1", origin=VersionOrigin.REPORTED, observed_at=now),
            wearable_os=ObservedVersion(value="watchOS-syn", origin=VersionOrigin.REPORTED, observed_at=now),
            firmware=ObservedVersion(value="fw-2.0.0", origin=VersionOrigin.VERIFIED, observed_at=now),
            phone_os=ObservedVersion(value="iOS-19", origin=VersionOrigin.VERIFIED, observed_at=now),
            app_build="0.1.0",
        )
        ok_dec = reg.evaluate(known_ctx, region="IN", capability="ecg_lead_i", now=now)
        self.assertTrue(ok_dec.compatible)
        self.assertEqual(ok_dec.profile_id, "hil-ecg-in-v1")

        # Source epoch bump on firmware change freezes previous epoch (DCR-12)
        tracker = SourceEpochTracker()
        e1 = tracker.observe_acquisition(subject_id="subj-hil-1", metric_code="rhr", firmware="fw-1.0.0", method="vendor_summary")
        self.assertEqual(e1.source_epoch, 1)
        self.assertEqual(e1.state, SourceEpochState.STABLE)

        e2 = tracker.observe_acquisition(subject_id="subj-hil-1", metric_code="rhr", firmware="fw-2.0.0", method="vendor_summary")
        self.assertEqual(e2.source_epoch, 2)
        self.assertEqual(e2.state, SourceEpochState.CHANGE_DETECTED)
        self.assertTrue(e2.baseline_frozen)


if __name__ == "__main__":
    unittest.main()
