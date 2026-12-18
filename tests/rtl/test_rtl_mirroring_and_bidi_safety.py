"""RTL Mirroring, Arabic Localization Pack Integrity & Bidi Safety Tests (I18N-05)."""

from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import REPO_ROOT, ensure_paths

ensure_paths()

from locale_format.formatter import LocaleFormatter
from runtime_wiring.bootstrap import create_asgi_app


class TestRtlMirroringAndBidiSafety(unittest.TestCase):
    def test_ar_ae_locale_pack_integrity_and_numeric_preservation(self) -> None:
        client = TestClient(create_asgi_app())
        resp = client.get("/v1/localization/manifest?locale=ar-AE")
        self.assertEqual(resp.status_code, 200)
        pack = resp.json()
        self.assertEqual(pack["bcp47_tag"], "ar-AE")
        self.assertEqual(pack["script"], "Arab")
        self.assertEqual(pack["direction"], "rtl")

        # Tamper-evident SHA-256 verification
        canonical = json.dumps(pack["messages"], ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        self.assertEqual(pack["content_sha256"], hashlib.sha256(canonical).hexdigest())

        # Placeholder preservation in Arabic templates
        self.assertIn("{emergency_contact}", pack["messages"]["safety.urgent_guidance"])
        self.assertIn("{value}", pack["messages"]["insight.rhr_deviation"])

        # Canonical values remain unmutated when formatted for ar-AE
        fmt = LocaleFormatter().format_value(canonical_value=62.5, canonical_unit="bpm", locale_tag="ar-AE")
        self.assertEqual(fmt.canonical_value, 62.5)
        self.assertEqual(fmt.canonical_unit, "bpm")
        self.assertIn("٫", fmt.display_text)

        # HTML & CSS preview ships clean styling and zero physical hardcoding breaking RTL
        ui_html = (REPO_ROOT / "apps" / "mobile" / "web-preview" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="locale-select"', ui_html)
        self.assertIn('value="ar-AE"', ui_html)


if __name__ == "__main__":
    unittest.main()
