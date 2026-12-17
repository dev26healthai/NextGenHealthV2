"""Localization, synthetic cell isolation, and DRAFT market manifest tests."""

from __future__ import annotations

import hashlib
import json
import re
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import REPO_ROOT, ensure_paths

ensure_paths()

from tz_engine.temporal import DstStatus, TemporalEngine

PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")


class TestLocalePacksAndCells(unittest.TestCase):
    def test_all_six_synthetic_locale_packs_valid_and_tamper_evident(self) -> None:
        base = json.loads((REPO_ROOT / "localization/source-messages/base_messages.json").read_text(encoding="utf-8"))
        base_msgs = base["messages"]
        for tag in ("en-IN", "hi-IN", "ar-AE", "ja-JP", "de-DE", "en-XA"):
            pack = json.loads((REPO_ROOT / f"localization/locale-packs/{tag}.json").read_text(encoding="utf-8"))
            self.assertEqual(pack["status"], "SYNTHETIC_DRAFT")
            self.assertEqual(set(pack["messages"].keys()), set(base_msgs.keys()))
            canonical = json.dumps(
                pack["messages"], ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
            self.assertEqual(pack["content_sha256"], hashlib.sha256(canonical).hexdigest())
            for k, meta in base_msgs.items():
                self.assertEqual(sorted(PLACEHOLDER_RE.findall(pack["messages"][k])), sorted(meta["placeholders"]))
            if tag == "ar-AE":
                self.assertEqual(pack["direction"], "rtl")
            else:
                self.assertEqual(pack["direction"], "ltr")

    def test_draft_markets_and_synthetic_cell_isolation(self) -> None:
        for market in ("IN", "US", "GB", "DE", "JP", "AE"):
            manifest = json.loads((REPO_ROOT / f"markets/{market}/manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["status"], "DRAFT")
            self.assertFalse(manifest["clinical_enabled"])
            self.assertFalse(manifest["commercial_enabled"])
            self.assertFalse(manifest["emergency_resource"]["verified"])

        in_cell = json.loads(
            (REPO_ROOT / "infrastructure/regional-cells/cell-in-synthetic/cell.json").read_text(encoding="utf-8")
        )
        eu_cell = json.loads(
            (REPO_ROOT / "infrastructure/regional-cells/cell-eu-synthetic/cell.json").read_text(encoding="utf-8")
        )
        for cell in (in_cell, eu_cell):
            self.assertTrue(cell["synthetic_only"])
            self.assertTrue(cell["storage_isolation"])
            self.assertFalse(cell["cross_region_failover_allowed"])
            self.assertFalse(cell["cross_region_replication_allowed"])
        self.assertNotEqual(in_cell["kms_key_alias"], eu_cell["kms_key_alias"])

    def test_temporal_engine_dst_23h_25h_fold_gap_and_dateline(self) -> None:
        te = TemporalEngine()
        # Spring forward 2026-03-08 in America/New_York -> 23h local day and 02:30 gap
        spring = te.resolve_local_day(datetime(2026, 3, 8, 12, 0, tzinfo=timezone.utc), "America/New_York")
        self.assertEqual(spring["day_length_hours"], 23.0)
        self.assertEqual(te.classify_wall_time(datetime(2026, 3, 8, 2, 30), "America/New_York"), DstStatus.NONEXISTENT_GAP)

        # Fall back 2026-11-01 in America/New_York -> 25h local day and 01:30 fold
        fall = te.resolve_local_day(datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc), "America/New_York")
        self.assertEqual(fall["day_length_hours"], 25.0)
        self.assertEqual(te.classify_wall_time(datetime(2026, 11, 1, 1, 30), "America/New_York"), DstStatus.AMBIGUOUS_FOLD)

        # Sleep wake-day assignment across UTC midnight
        wake_day = te.resolve_sleep_wake_day(datetime(2026, 12, 17, 22, 0, tzinfo=timezone.utc), "Asia/Kolkata")
        self.assertEqual(wake_day.isoformat(), "2026-12-18")


if __name__ == "__main__":
    unittest.main()
