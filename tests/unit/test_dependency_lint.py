"""Unit tests for AST Seven-Plane Dependency Boundary Linter (ARC-01 / TARC01)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import REPO_ROOT, ensure_paths

ensure_paths()

from check_dependencies import check_source, scan_repository


class TestDependencyLint(unittest.TestCase):
    def test_repository_has_zero_dependency_violations(self) -> None:
        violations = scan_repository(REPO_ROOT)
        self.assertEqual(violations, [])

    def test_lint_rejects_forbidden_cross_plane_imports(self) -> None:
        v1 = check_source("intelligence/phim/state.py", "import connectors.apple_healthkit\n")
        self.assertEqual(len(v1), 1)
        self.assertIn("ARC-01", v1[0])

        v2 = check_source(
            "clinical/emergency-surveillance/monitor.py",
            "from ai_platform.llm_orchestration import client\n",
        )
        self.assertEqual(len(v2), 1)
        self.assertIn("ARC-10", v2[0])

        v3 = check_source(
            "clinical/emergency-surveillance/monitor.py",
            "from commercial.billing import verify\n",
        )
        self.assertEqual(len(v3), 1)

        v4 = check_source(
            "globalization/global-context/ctx.py",
            "import intelligence.phim\n",
        )
        self.assertEqual(len(v4), 1)


if __name__ == "__main__":
    unittest.main()
