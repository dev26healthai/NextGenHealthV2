"""Timezone, 23h/25h DST Fold/Gap & Wake-Day Boundary Tests (GOP-02, CL-M02)."""

from __future__ import annotations

import sys
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import ensure_paths

ensure_paths()

from medication_service.service import MedicationService
from tz_engine.temporal import DstStatus, TemporalEngine


class TestTimezoneDstAndWakeDay(unittest.TestCase):
    def setUp(self) -> None:
        self.tz = TemporalEngine()
        self.meds = MedicationService(self.tz)

    def test_dst_23h_and_25h_days_fold_gap_and_wake_day(self) -> None:
        # Spring forward in America/New_York (2026-03-08 -> 23h day)
        spring = self.tz.resolve_local_day(datetime(2026, 3, 8, 12, 0, tzinfo=timezone.utc), "America/New_York")
        self.assertEqual(spring["day_length_hours"], 23.0)

        # Fall back in America/New_York (2026-11-01 -> 25h day)
        fall = self.tz.resolve_local_day(datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc), "America/New_York")
        self.assertEqual(fall["day_length_hours"], 25.0)

        # Nonexistent gap & ambiguous fold classification
        self.assertEqual(
            self.tz.classify_wall_time(datetime(2026, 3, 8, 2, 30), "America/New_York"),
            DstStatus.NONEXISTENT_GAP,
        )
        self.assertEqual(
            self.tz.classify_wall_time(datetime(2026, 11, 1, 1, 30), "America/New_York"),
            DstStatus.AMBIGUOUS_FOLD,
        )

        # Sleep crossing midnight assigned to local wake day
        wake = self.tz.resolve_sleep_wake_day(datetime(2026, 12, 18, 1, 30, tzinfo=timezone.utc), "Asia/Kolkata")
        self.assertEqual(wake, date(2026, 12, 18))

        # Gated medication scheduler flags ambiguous DST wall times even when gate approved
        res = self.meds.record_medication(
            tenant_id="t-tz",
            subject_id="s-tz",
            payload={
                "source": "manual",
                "confirmed": True,
                "ingredient_code": "metformin",
                "dose_as_recorded": "500mg",
                "schedule_wall_iso": "2026-11-01T01:30:00",
                "timezone_iana": "America/New_York",
            },
            gate_approved=True,
        )
        self.assertEqual(res["status"], "AMBIGUOUS_OR_NONEXISTENT_DST_TIME")
        self.assertEqual(res["reason_code"], "CONFIRM_DST_REMINDER_TIME")


if __name__ == "__main__":
    unittest.main()
