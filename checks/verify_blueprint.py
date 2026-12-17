"""Blueprint v1.6 Structural & Contract Verification CLI (Sprint 0)."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

REQUIRED_TREE = {
    "apps": ["mobile", "watchos-companion", "wearos-companion", "admin-portal", "clinician-portal"],
    "platform": ["identity", "consent", "security", "policy-engine", "event-platform", "notifications", "regional-routing"],
    "commercial": ["product-catalog", "plan-management", "billing", "subscription-lifecycle", "entitlements", "quota-management", "offers", "memberships", "regional-catalog", "taxes", "currency", "settlement"],
    "device-platform": ["discovery", "compatibility", "registry", "connector-routing", "source-epochs"],
    "connectors": ["sdk", "apple-healthkit", "health-connect", "google-health", "samsung-health", "garmin", "whoop", "oura", "ultrahuman", "withings", "medical-devices"],
    "health-data": ["ingestion", "normalization", "quality", "deduplication", "time-series", "provenance"],
    "intelligence": ["phim", "biological-baseline", "multivariate-analysis", "forecasting", "relationship-discovery", "evidence-engine", "recommendation-engine", "continuous-learning"],
    "ai-platform": ["model-gateway", "model-registry", "model-router", "feature-store", "calibration", "llm-orchestration", "training", "inference", "evaluation", "ai-finops", "multilingual-orchestrator", "regional-model-routing", "speech", "multilingual-evaluation"],
    "clinical": ["ecg", "emergency-surveillance", "medication", "disease-prediction", "independent-safety", "regional-knowledge", "clinical-terminology"],
    "release-platform": ["feature-policy", "compatibility-manifests", "deployment-manifests", "clinical-approvals", "cohort-routing", "progressive-delivery", "rollback", "market-manifests", "language-manifests"],
    "globalization": ["global-context", "locale-registry", "market-registry", "jurisdiction-policy", "timezone-engine", "travel-intelligence", "terminology", "regional-emergency-resources"],
    "localization": ["source-messages", "locale-packs", "clinical-content", "legal-content", "translation-validation"],
    "markets": ["templates", "IN", "US", "GB", "DE", "JP", "AE"],
    "interoperability": ["fhir-gateway", "patient-summary", "ehr-adapters", "document-mapping"],
    "quality-management": ["risk-register", "design-history", "clinical-evidence", "complaints", "capa"],
    "packages": ["health-contracts", "api-contracts", "entitlement-contracts", "connector-contracts", "event-contracts", "clinical-contracts", "design-system"],
    "infrastructure": ["terraform", "environments", "disaster-recovery", "monitoring", "finops", "global-control-plane", "regional-cells", "data-residency"],
    "tests": ["unit", "integration", "contract", "device-matrix", "hardware-in-loop", "billing", "entitlement", "clinical", "ai-evaluation", "load", "chaos", "security", "localization", "rtl", "multilingual-ai", "regional-clinical", "international-billing", "data-residency", "timezone", "travel", "accessibility", "global-release"],
}

FORBIDDEN_LEGACY_ROOTS = ("backend", "app")
PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")


def verify_all(root: Path = REPO_ROOT) -> list[str]:
    """Run all Blueprint v1.6 structural and contract assertions; return list of failure messages."""
    errors: list[str] = []

    # 1. Directory topology & forbidden legacy roots
    for legacy in FORBIDDEN_LEGACY_ROOTS:
        if (root / legacy).exists():
            errors.append(f"Forbidden legacy root exists: {legacy}/")
    for parent, subs in REQUIRED_TREE.items():
        for sub in subs:
            if not (root / parent / sub).is_dir():
                errors.append(f"Missing authoritative directory: {parent}/{sub}")

    # 2. Governance files
    for fname in ("AGENTS.md", "CLAUDE.md", "README.md", ".env.example", "pyproject.toml", "docker-compose.yml", "CODEOWNERS"):
        if not (root / fname).is_file():
            errors.append(f"Missing governance/config file: {fname}")

    # 3. 170 requirements & TRACEABILITY.md sync
    req_data = json.loads((root / "contracts/requirements.json").read_text(encoding="utf-8"))
    reqs = req_data.get("requirements", [])
    req_ids = [r["id"] for r in reqs]
    if len(reqs) != 170 or len(set(req_ids)) != 170:
        errors.append(f"Expected 170 unique requirements, found {len(reqs)} ({len(set(req_ids))} unique)")
    trace_text = (root / "docs/TRACEABILITY.md").read_text(encoding="utf-8")
    for rid in req_ids:
        if f"| {rid} |" not in trace_text:
            errors.append(f"Requirement {rid} missing from docs/TRACEABILITY.md")

    # 4. 21 gates, DAG acyclicity, all NOT_PASSED
    gates_data = json.loads((root / "contracts/gates.json").read_text(encoding="utf-8"))
    gates = {g["gate_id"]: g for g in gates_data.get("gates", [])}
    if len(gates) != 21:
        errors.append(f"Expected 21 gates, found {len(gates)}")
    for gid, g in gates.items():
        if g.get("status") != "NOT_PASSED":
            errors.append(f"Gate {gid} status must be NOT_PASSED in Sprint 0, got {g.get('status')}")
        for p in g.get("prerequisites", []):
            if p not in gates:
                errors.append(f"Gate {gid} has unknown prerequisite {p}")

    # Cycle detection
    visiting: set[str] = set()
    visited: set[str] = set()

    def check_cycle(gid: str) -> None:
        if gid in visited:
            return
        if gid in visiting:
            errors.append(f"Cycle detected in gates.json at {gid}")
            return
        visiting.add(gid)
        for p in gates[gid].get("prerequisites", []):
            if p in gates:
                check_cycle(p)
        visiting.remove(gid)
        visited.add(gid)

    for gid in gates:
        check_cycle(gid)

    # 5. Maturity rubric (30 dimensions, 150 criteria, all NOT_ASSESSED)
    rubric = json.loads((root / "contracts/maturity_rubric.json").read_text(encoding="utf-8"))
    dims = rubric.get("dimensions", [])
    crit_total = sum(len(d.get("criteria", [])) for d in dims)
    if len(dims) != 30 or crit_total != 150:
        errors.append(f"Expected 30 dimensions and 150 criteria, found {len(dims)} / {crit_total}")
    for d in dims:
        for c in d.get("criteria", []):
            if c.get("status") != "NOT_ASSESSED":
                errors.append(f"Criterion {c.get('criterion_id')} must be NOT_ASSESSED")

    # 6. Event schema
    ev_schema = json.loads((root / "contracts/event.schema.json").read_text(encoding="utf-8"))
    if ev_schema.get("additionalProperties") is not False or len(ev_schema.get("required", [])) != 15:
        errors.append("contracts/event.schema.json must require 15 fields with additionalProperties=false")

    # 7. OpenAPI 3.1.0 with 65 operations
    openapi = json.loads((root / "contracts/openapi.json").read_text(encoding="utf-8"))
    if openapi.get("openapi") != "3.1.0":
        errors.append("contracts/openapi.json must declare openapi 3.1.0")
    ops = [op for path_item in openapi.get("paths", {}).values() for op in path_item.values()]
    if len(ops) != 65:
        errors.append(f"Expected 65 OpenAPI operations, found {len(ops)}")

    # 8. SQL schemas (RLS + FORCE RLS + NOBYPASSRLS + 25 global tables)
    schema_sql = (root / "contracts/schema.sql").read_text(encoding="utf-8")
    global_sql = (root / "contracts/global_v16.sql").read_text(encoding="utf-8")
    for marker in ("NOBYPASSRLS", "ENABLE ROW LEVEL SECURITY", "FORCE ROW LEVEL SECURITY"):
        if marker not in schema_sql:
            errors.append(f"contracts/schema.sql missing {marker}")
    for marker in ("ENABLE ROW LEVEL SECURITY", "FORCE ROW LEVEL SECURITY"):
        if marker not in global_sql:
            errors.append(f"contracts/global_v16.sql missing {marker}")
    global_tables = re.findall(r"CREATE TABLE IF NOT EXISTS global_v16\.([a-z0-9_]+)", global_sql)
    if len(global_tables) != 25:
        errors.append(f"Expected 25 global_v16 tables, found {len(global_tables)}")

    # 9. Synthetic cells & DRAFT markets
    for cell_name in ("cell-in-synthetic", "cell-eu-synthetic"):
        cell = json.loads((root / f"infrastructure/regional-cells/{cell_name}/cell.json").read_text(encoding="utf-8"))
        if cell.get("synthetic_only") is not True or cell.get("cross_region_failover_allowed") is not False:
            errors.append(f"Cell {cell_name} violated synthetic isolation invariants")
    for market in ("IN", "US", "GB", "DE", "JP", "AE"):
        m = json.loads((root / f"markets/{market}/manifest.json").read_text(encoding="utf-8"))
        if m.get("status") != "DRAFT" or m.get("clinical_enabled") is not False or m.get("commercial_enabled") is not False:
            errors.append(f"Market {market} must be DRAFT with clinical_enabled=false and commercial_enabled=false")

    # 10. Locale packs & SHA-256 verification
    base = json.loads((root / "localization/source-messages/base_messages.json").read_text(encoding="utf-8"))
    base_keys = set(base["messages"].keys())
    for tag in ("en-IN", "hi-IN", "ar-AE", "ja-JP", "de-DE", "en-XA"):
        pack = json.loads((root / f"localization/locale-packs/{tag}.json").read_text(encoding="utf-8"))
        msgs = pack["messages"]
        if set(msgs.keys()) != base_keys:
            errors.append(f"Locale pack {tag} key mismatch")
        canonical = json.dumps(msgs, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        expected_sha = hashlib.sha256(canonical).hexdigest()
        if pack.get("content_sha256") != expected_sha:
            errors.append(f"Locale pack {tag} content_sha256 mismatch")
        for key, meta in base["messages"].items():
            found_ph = sorted(PLACEHOLDER_RE.findall(msgs[key]))
            if found_ph != sorted(meta["placeholders"]):
                errors.append(f"Locale pack {tag} key {key} placeholder mismatch: {found_ph} != {meta['placeholders']}")
        if tag == "ar-AE" and pack.get("direction") != "rtl":
            errors.append("ar-AE locale pack must declare direction=rtl")

    # 11. QMS hazard register H01..H16
    hazards = json.loads((root / "quality-management/risk-register/hazard_register.json").read_text(encoding="utf-8"))
    h_ids = {h["id"] for h in hazards.get("hazards", [])}
    expected_h = {f"H{i:02d}" for i in range(1, 17)}
    if h_ids != expected_h:
        errors.append(f"Hazard register mismatch: {sorted(expected_h - h_ids)}")

    return errors


def main() -> int:
    errors = verify_all()
    if errors:
        print("BLUEPRINT VERIFICATION FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1
    print("BLUEPRINT VERIFICATION PASSED: 170 requirements, 21 NOT_PASSED gates, 150 maturity criteria, 65 OpenAPI ops, 25 global tables, 6 locale packs, 16 hazards.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
