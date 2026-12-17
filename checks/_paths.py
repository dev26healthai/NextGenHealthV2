"""Shared path configuration for all seven-plane packages."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

PACKAGE_PARENT_DIRS = [
    REPO_ROOT / "packages" / "api-contracts",
    REPO_ROOT / "packages" / "event-contracts",
    REPO_ROOT / "packages" / "health-contracts",
    REPO_ROOT / "packages" / "connector-contracts",
    REPO_ROOT / "packages" / "entitlement-contracts",
    REPO_ROOT / "platform" / "identity",
    REPO_ROOT / "platform" / "consent",
    REPO_ROOT / "platform" / "event-platform",
    REPO_ROOT / "platform" / "policy-engine",
    REPO_ROOT / "platform" / "security",
    REPO_ROOT / "platform" / "notifications",
    REPO_ROOT / "platform" / "regional-routing",
    REPO_ROOT / "device-platform" / "compatibility",
    REPO_ROOT / "device-platform" / "registry",
    REPO_ROOT / "device-platform" / "source-epochs",
    REPO_ROOT / "connectors" / "sdk",
    REPO_ROOT / "health-data" / "ingestion",
    REPO_ROOT / "health-data" / "time-series",
    REPO_ROOT / "intelligence" / "biological-baseline",
    REPO_ROOT / "intelligence" / "multivariate-analysis",
    REPO_ROOT / "intelligence" / "forecasting",
    REPO_ROOT / "intelligence" / "phim",
    REPO_ROOT / "intelligence" / "evidence-engine",
    REPO_ROOT / "intelligence" / "recommendation-engine",
    REPO_ROOT / "intelligence" / "relationship-discovery",
    REPO_ROOT / "ai-platform" / "model-gateway",
    REPO_ROOT / "ai-platform" / "model-router",
    REPO_ROOT / "ai-platform" / "llm-orchestration",
    REPO_ROOT / "ai-platform" / "speech",
    REPO_ROOT / "ai-platform" / "training",
    REPO_ROOT / "ai-platform" / "ai-finops",
    REPO_ROOT / "clinical" / "independent-safety",
    REPO_ROOT / "clinical" / "ecg",
    REPO_ROOT / "clinical" / "emergency-surveillance",
    REPO_ROOT / "clinical" / "medication",
    REPO_ROOT / "clinical" / "disease-prediction",
    REPO_ROOT / "commercial" / "plan-management",
    REPO_ROOT / "commercial" / "billing",
    REPO_ROOT / "commercial" / "offers",
    REPO_ROOT / "commercial" / "settlement",
    REPO_ROOT / "commercial" / "quota-management",
    REPO_ROOT / "interoperability" / "fhir-gateway",
    REPO_ROOT / "release-platform" / "deployment-manifests",
    REPO_ROOT / "release-platform" / "feature-policy",
    REPO_ROOT / "release-platform" / "cohort-routing",
    REPO_ROOT / "globalization" / "global-context",
    REPO_ROOT / "globalization" / "terminology",
    REPO_ROOT / "globalization" / "timezone-engine",
    REPO_ROOT / "infrastructure" / "disaster-recovery",
    REPO_ROOT / "infrastructure" / "monitoring",
    REPO_ROOT / "infrastructure" / "data-residency",
    REPO_ROOT / "infrastructure" / "environments",
    REPO_ROOT / "checks",
]


def ensure_paths() -> None:
    """Insert all seven-plane package roots into sys.path idempotently."""
    for path in reversed(PACKAGE_PARENT_DIRS):
        s = str(path)
        if s not in sys.path:
            sys.path.insert(0, s)
