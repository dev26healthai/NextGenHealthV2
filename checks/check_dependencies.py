"""AST-based Seven-Plane Dependency Boundary Linter (Blueprint v1.6 ARC-01 / ARC-10)."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

# Forbidden imported module prefixes per source path prefix
BOUNDARY_RULES: list[tuple[str, tuple[str, ...], str]] = [
    (
        "intelligence/",
        ("connectors", "apple_healthkit", "health_connect", "whoop", "oura", "garmin", "withings"),
        "intelligence/ must never import connectors or vendor SDKs (ARC-01 / TARC01)",
    ),
    (
        "platform/",
        ("connectors", "intelligence", "ai_platform"),
        "platform/ cannot depend on connectors, intelligence, or ai_platform (Ch. 32)",
    ),
    (
        "clinical/emergency-surveillance/",
        ("llm_orchestration", "commercial", "billing", "entitlements", "subscription_lifecycle"),
        "clinical/emergency-surveillance/ must remain isolated from LLM and commercial planes (ARC-10)",
    ),
    (
        "clinical/independent-safety/",
        ("llm_orchestration", "commercial", "billing", "entitlements", "subscription_lifecycle"),
        "clinical/independent-safety/ must remain isolated from LLM and commercial planes (ARC-10)",
    ),
    (
        "globalization/",
        ("commercial", "intelligence"),
        "globalization/ owns context contracts only and cannot import commercial or intelligence (Ch. 38)",
    ),
    (
        "apps/",
        ("health_data", "intelligence", "connectors", "clinical"),
        "apps/ must consume API contracts rather than internal domain/DB modules (Ch. 32)",
    ),
]


def _extract_imports(source: str) -> list[str]:
    tree = ast.parse(source)
    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node.module)
    return imports


def check_source(rel_path: str, source: str) -> list[str]:
    """Return boundary violations for a single source file."""
    normalized = rel_path.replace("\\", "/")
    imports = _extract_imports(source)
    violations: list[str] = []
    for prefix, forbidden_roots, rationale in BOUNDARY_RULES:
        if normalized.startswith(prefix):
            for imp in imports:
                segments = imp.split(".")
                if any(seg in forbidden_roots for seg in segments) or any(
                    imp == f or imp.startswith(f"{f}.") for f in forbidden_roots
                ):
                    violations.append(f"{normalized}: forbidden import '{imp}' — {rationale}")
    return violations


def scan_repository(root: Path = REPO_ROOT) -> list[str]:
    """Scan all Python files in the seven planes for dependency violations."""
    violations: list[str] = []
    for py_file in sorted(root.rglob("*.py")):
        rel = py_file.relative_to(root).as_posix()
        if rel.startswith(("tests/", "checks/")):
            continue
        violations.extend(check_source(rel, py_file.read_text(encoding="utf-8")))
    return violations


def main() -> int:
    violations = scan_repository()
    if violations:
        print("DEPENDENCY BOUNDARY VIOLATIONS FOUND:", file=sys.stderr)
        for v in violations:
            print(f"  - {v}", file=sys.stderr)
        return 1
    print("DEPENDENCY LINT PASSED: 0 seven-plane boundary violations.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
