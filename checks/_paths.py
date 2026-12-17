"""Shared path configuration for Sprint 0 hyphenated plane packages."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

PACKAGE_PARENT_DIRS = [
    REPO_ROOT / "packages" / "event-contracts",
    REPO_ROOT / "packages" / "health-contracts",
    REPO_ROOT / "packages" / "connector-contracts",
    REPO_ROOT / "packages" / "entitlement-contracts",
    REPO_ROOT / "globalization" / "global-context",
    REPO_ROOT / "release-platform" / "deployment-manifests",
    REPO_ROOT / "platform" / "policy-engine",
    REPO_ROOT / "checks",
]


def ensure_paths() -> None:
    """Insert Sprint 0 package roots into sys.path idempotently."""
    for path in reversed(PACKAGE_PARENT_DIRS):
        s = str(path)
        if s not in sys.path:
            sys.path.insert(0, s)
