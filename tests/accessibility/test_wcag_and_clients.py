"""WCAG Design System, RTL TSX Screens & Watch Companion Contract Tests (I18N-05, PR-18, DCR-01)."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import REPO_ROOT


class TestWcagAndNativeClients(unittest.TestCase):
    def test_node_design_system_wcag_and_mobile_sdk_suite(self) -> None:
        mjs = REPO_ROOT / "tests" / "accessibility" / "test_design_system_and_mobile_sdk.mjs"
        proc = subprocess.run(
            ["node", "--test", str(mjs)],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=f"node --test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_mobile_tsx_screens_use_logical_rtl_styles_and_no_domain_imports(self) -> None:
        screens = sorted((REPO_ROOT / "apps" / "mobile" / "src" / "screens").glob("*.tsx"))
        self.assertEqual(len(screens), 4)
        physical_re = re.compile(r"\b(?:marginLeft|marginRight|paddingLeft|paddingRight|left|right)\s*:")
        for scr in screens:
            src = scr.read_text(encoding="utf-8")
            self.assertFalse(physical_re.search(src), f"Physical left/right layout found in {scr.name}")
            self.assertNotIn("intelligence/", src)
            self.assertNotIn("health-data/", src)

    def test_watchos_and_wearos_scaffolds_enforce_synthetic_and_unknown_honesty(self) -> None:
        watch_models = (REPO_ROOT / "apps" / "watchos-companion" / "Sources" / "HealthCompanionWatch" / "SyntheticWatchModels.swift").read_text(encoding="utf-8")
        watch_client = (REPO_ROOT / "apps" / "watchos-companion" / "Sources" / "HealthCompanionWatch" / "WatchSyncClient.swift").read_text(encoding="utf-8")
        watch_urgent = (REPO_ROOT / "apps" / "watchos-companion" / "Sources" / "HealthCompanionWatch" / "UrgentGuidanceView.swift").read_text(encoding="utf-8")
        self.assertIn("syntheticOnly: Bool = true", watch_models)
        self.assertIn("realHealthKitEnabled: Bool = false", watch_models)
        self.assertIn("case unknown", watch_models)
        self.assertIn("/v1/observations/batch", watch_client)
        self.assertIn("SYNTHETIC EMERGENCY GUIDANCE", watch_urgent)

        wear_models = (REPO_ROOT / "apps" / "wearos-companion" / "app" / "src" / "main" / "java" / "com" / "healthintel" / "wear" / "SyntheticWearModels.kt").read_text(encoding="utf-8")
        wear_client = (REPO_ROOT / "apps" / "wearos-companion" / "app" / "src" / "main" / "java" / "com" / "healthintel" / "wear" / "WearSyncClient.kt").read_text(encoding="utf-8")
        wear_urgent = (REPO_ROOT / "apps" / "wearos-companion" / "app" / "src" / "main" / "java" / "com" / "healthintel" / "wear" / "UrgentGuidanceScreen.kt").read_text(encoding="utf-8")
        self.assertIn("SYNTHETIC_ONLY: Boolean = true", wear_models)
        self.assertIn("REAL_HEALTH_CONNECT_ENABLED: Boolean = false", wear_models)
        self.assertIn("data object Unknown", wear_models)
        self.assertIn("/v1/observations/batch", wear_client)
        self.assertIn("PaddingValues(start = 16.dp, end = 16.dp", wear_urgent)

    def test_watchos_swift_sources_and_tests_pass_syntax_parse(self) -> None:
        swiftc = shutil.which("swiftc")
        if swiftc is None:
            self.skipTest("swiftc not installed")
        swift_files = sorted((REPO_ROOT / "apps" / "watchos-companion").rglob("*.swift"))
        self.assertEqual(len(swift_files), 5)
        proc = subprocess.run(
            [swiftc, "-parse", *[str(p) for p in swift_files]],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=f"swiftc -parse failed:\n{proc.stderr}")


if __name__ == "__main__":
    unittest.main()
