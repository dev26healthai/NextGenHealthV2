"""Multilingual Formatting & Opt-In Voice Foundation Tests (I18N-06, GHP-08)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import ensure_paths

ensure_paths()

from locale_format.formatter import LocaleFormatter
from voice_service.service import VoiceFoundationService


class TestMultilingualFormattingAndVoice(unittest.TestCase):
    def test_locale_formatting_preserves_canonical_numbers_and_units(self) -> None:
        fmt = LocaleFormatter()
        de = fmt.format_value(canonical_value=36.8, canonical_unit="°C", locale_tag="de-DE")
        self.assertEqual(de.display_text, "36,8 °C")
        self.assertEqual(de.canonical_value, 36.8)
        self.assertEqual(de.canonical_unit, "°C")

        ar = fmt.format_value(canonical_value=36.8, canonical_unit="°C", locale_tag="ar-AE")
        self.assertIn("٫", ar.display_text)

        us_f = fmt.format_value(canonical_value=37.0, canonical_unit="°C", locale_tag="en-IN", prefer_fahrenheit=True)
        self.assertEqual(us_f.display_text, "98.6 °F")
        self.assertEqual(us_f.canonical_value, 37.0)
        self.assertEqual(us_f.canonical_unit, "°C")

    def test_voice_opt_in_confirmation_and_opt_out_purge(self) -> None:
        vs = VoiceFoundationService()
        denied = vs.process_transcript(
            tenant_id="t1",
            subject_id="s1",
            region_cell="ap-south-1-synthetic",
            locale_tag="en-IN",
            transcript="Check my resting heart rate",
        )
        self.assertFalse(denied["accepted"])
        self.assertEqual(denied["reason_code"], "VOICE_CONSENT_REQUIRED")

        vs.set_voice_consent("t1", "s1", True)
        # Ambiguous medication/dose transcript requires confirmation before acting (TGHP08)
        amb = vs.process_transcript(
            tenant_id="t1",
            subject_id="s1",
            region_cell="ap-south-1-synthetic",
            locale_tag="en-IN",
            transcript="Take 5 mg warfarin now",
            user_confirmed=False,
        )
        self.assertFalse(amb["accepted"])
        self.assertTrue(amb["requires_confirmation"])
        self.assertFalse(amb["proposed_action_executed"])

        # Unsupported region/locale falls back to text
        unsup = vs.process_transcript(
            tenant_id="t1",
            subject_id="s1",
            region_cell="ap-south-1-synthetic",
            locale_tag="de-DE",
            transcript="Hallo",
        )
        self.assertEqual(unsup["fallback"], "TEXT_ALTERNATIVE")

        ok = vs.process_transcript(
            tenant_id="t1",
            subject_id="s1",
            region_cell="ap-south-1-synthetic",
            locale_tag="hi-IN",
            transcript="आज मेरा आराम दिल की धड़कन कैसी है",
        )
        self.assertTrue(ok["accepted"])

        # Opt-out immediately purges transient transcript buffers
        purged = vs.set_voice_consent("t1", "s1", False)
        self.assertEqual(purged["buffers_purged"], 1)


if __name__ == "__main__":
    unittest.main()
