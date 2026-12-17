"""Localization, synthetic cell isolation, and DRAFT market manifest tests."""

from __future__ import annotations

import hashlib
import json
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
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


if __name__ == "__main__":
    unittest.main()
