"""Tamper-Evident Human Gate Evidence Bundle Generator & Verifier (Blueprint v1.6 Ch. 51)."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

CHECKS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(CHECKS_DIR))
from _paths import REPO_ROOT, ensure_paths

ensure_paths()

from check_dependencies import scan_repository
from residency_verifier.policy import ResidencyPolicyVerifier
from sync_openapi import build_expected_openapi
from verify_blueprint import verify_all

TRACKED_ARTIFACTS = [
    "contracts/gates.json",
    "contracts/requirements.json",
    "contracts/maturity_rubric.json",
    "contracts/openapi.json",
    "contracts/event.schema.json",
    "contracts/global_events.json",
    "contracts/schema.sql",
    "contracts/global_v16.sql",
    "quality-management/risk-register/hazard_register.json",
    "quality-management/design-history/dhf_index.md",
    "quality-management/complaints/complaint_intake_schema.json",
    "infrastructure/global-control-plane/control_plane_manifest.json",
    "infrastructure/regional-cells/cell-in-synthetic/cell.json",
    "infrastructure/regional-cells/cell-eu-synthetic/cell.json",
    "packages/design-system/tokens.json",
    "localization/locale-packs/en-IN.json",
    "localization/locale-packs/hi-IN.json",
    "localization/locale-packs/ar-AE.json",
    "localization/locale-packs/ja-JP.json",
    "localization/locale-packs/de-DE.json",
    "localization/locale-packs/en-XA.json",
]

GATE_EVIDENCE_REFS: dict[str, tuple[list[str], list[str]]] = {
    "G0": (
        ["checks/verify_blueprint.py", "checks/check_dependencies.py", "contracts/schema.sql", "contracts/global_v16.sql"],
        ["Live PostgreSQL 16 + Redis RLS/NOBYPASSRLS execution in CI or local Docker", "Independent engineering-lead sign-off"],
    ),
    "G1": (
        ["connectors/sdk/connector_sdk/synthetic_adapters.py", "health-data/ingestion/ingest_service/pipeline.py"],
        ["Partner wearable SDK commercial contracts & real-device test fixture authorization", "Named data-lead and privacy-lead signatures"],
    ),
    "G2": (
        ["platform/security/security_controls/controls.py", "platform/consent/consent_service/service.py", "quality-management/risk-register/hazard_register.json"],
        ["External penetration test & threat model sign-off", "Legal counsel intended-use & privacy notice review"],
    ),
    "G3": (
        ["intelligence/biological-baseline/baseline_engine/model.py", "intelligence/evidence-engine/evidence_engine/graph.py"],
        ["Closed descriptive feasibility human cohort observation protocol & DSMB review"],
    ),
    "G4": (
        ["intelligence/forecasting/forecast_engine/model.py", "tests/ai-evaluation/test_phim_baseline_forecast_and_companion.py"],
        ["Prospective human cohort validation for F01/F02 against naive comparator", "Independent statistician sign-off"],
    ),
    "G-AI": (
        ["ai-platform/llm-orchestration/companion/orchestrator.py", "clinical/independent-safety/safety_guard/guard.py"],
        ["Human red-team multilingual clinical-safety evaluation", "Independent clinical reviewer sign-off"],
    ),
    "G-DCR": (
        ["device-platform/compatibility/compatibility_engine/registry.py", "release-platform/cohort-routing/cohort_controller/controller.py"],
        ["Hardware-in-the-loop wearable OS/firmware test matrix execution"],
    ),
    "G-FSE": (
        ["platform/policy-engine/policy_engine/evaluator.py", "release-platform/feature-policy/policy_control/service.py"],
        ["Independent dual-control security & product policy audit"],
    ),
    "G-MTS": (
        ["commercial/plan-management/plan_service/catalog.py", "commercial/billing/billing_service/lifecycle.py", "commercial/quota-management/quota_service/limiter.py"],
        ["Live Apple App Store Server Notifications V2 & Google Play RTDN sandbox certification"],
    ),
    "G-ARC": (
        ["infrastructure/disaster-recovery/dr_verifier/drill.py", "contracts/openapi.json", "checks/sync_openapi.py"],
        ["Multi-hour load/soak test & live standby restore drill in staging cells"],
    ),
    "G-I18N": (
        ["packages/design-system/tokens.json", "localization/locale-packs/ar-AE.json", "tests/accessibility/test_wcag_and_clients.py"],
        ["Native medical linguist & assistive-technology screen-reader audit across all locales"],
    ),
    "G-REG": (
        ["markets/IN/manifest.json", "markets/DE/manifest.json", "globalization/global-context/global_context/context.py"],
        ["Local regulatory & legal counsel sign-off per launch country"],
    ),
    "G-GCO": (
        ["commercial/offers/offers_service/service.py", "commercial/settlement/settlement_service/service.py"],
        ["Finance tax/FX reconciliation audit & localized consumer disclosure legal approval"],
    ),
    "G-GOP": (
        ["infrastructure/terraform/modules/regional-cell/main.tf", "infrastructure/data-residency/residency_verifier/policy.py"],
        ["Live cloud cell penetration & regional egress firewall verification"],
    ),
    "G-GHP": (
        ["interoperability/fhir-gateway/fhir_service/exporter.py", "quality-management/design-history/dhf_index.md"],
        ["HL7 FHIR IPS external validator certification & QMS Design History File audit"],
    ),
    "G5": (
        ["docs/IMPLEMENTATION_VERIFICATION_REPORT.md", "docs/TRACEABILITY.md"],
        ["Completion of all prerequisite technical, clinical, legal, and operational gates"],
    ),
    "G-CL-ECG": (
        ["clinical/ecg/ecg_service/service.py", "apps/clinician-portal/web-preview/index.html"],
        ["SaMD ECG clinical trial evidence, predicate clearance, and QMS adjudication"],
    ),
    "G-CL-E": (
        ["clinical/emergency-surveillance/surveillance/state_machine.py", "apps/watchos-companion/Sources/HealthCompanionWatch/UrgentGuidanceView.swift"],
        ["Clinical emergency escalation latency & reliability validation under live SLAs"],
    ),
    "G-CL-M": (
        ["clinical/medication/medication_service/service.py", "tests/clinical/test_clinical_workstreams_and_fhir.py"],
        ["Licensed clinical drug-interaction database contract & clinician review"],
    ),
    "G-CL-D": (
        ["clinical/disease-prediction/risk_service/service.py", "tests/clinical/test_clinical_workstreams_and_fhir.py"],
        ["Prospective outcome calibration & regulatory clearance per target condition"],
    ),
    "FULL-SCOPE": (
        ["contracts/gates.json", "contracts/maturity_rubric.json", "contracts/requirements.json"],
        ["Independent human sign-off across G5 and all four clinical workstream gates"],
    ),
}


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_bundle(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Run all offline constitutional checks and assemble a tamper-evident gate handoff bundle."""
    bp_errors = verify_all(repo_root)
    dep_errors = scan_repository(repo_root)
    res_errors = ResidencyPolicyVerifier(repo_root).verify_all()

    openapi_current = json.loads((repo_root / "contracts" / "openapi.json").read_text(encoding="utf-8"))
    openapi_expected = build_expected_openapi(repo_root / "contracts" / "openapi.json")
    if openapi_current != openapi_expected:
        raise RuntimeError("OpenAPI spec drift detected; run checks/sync_openapi.py --write first.")
    if bp_errors or dep_errors or res_errors:
        combined = [*bp_errors, *dep_errors, *res_errors]
        raise RuntimeError("Preflight verification errors:\n" + "\n".join(combined))

    gates_doc = json.loads((repo_root / "contracts" / "gates.json").read_text(encoding="utf-8"))
    rubric_doc = json.loads((repo_root / "contracts" / "maturity_rubric.json").read_text(encoding="utf-8"))
    dims = rubric_doc.get("dimensions", [])
    crit_total = sum(len(d.get("criteria", [])) for d in dims)

    digests: dict[str, str] = {}
    for rel in TRACKED_ARTIFACTS:
        p = repo_root / rel
        if not p.is_file():
            raise FileNotFoundError(f"Tracked artifact missing: {rel}")
        digests[rel] = _sha256_file(p)

    handoff: list[dict[str, Any]] = []
    for g in gates_doc.get("gates", []):
        gid = g["gate_id"]
        refs, blockers = GATE_EVIDENCE_REFS[gid]
        for ref in refs:
            if not (repo_root / ref).exists():
                raise FileNotFoundError(f"Missing synthetic evidence ref '{ref}' for gate {gid}")
        handoff.append(
            {
                "gate_id": gid,
                "name": g["name"],
                "status": g["status"],
                "prerequisites": g["prerequisites"],
                "required_signers": g["required_signers"],
                "synthetic_evidence_refs": refs,
                "pending_external_blockers": blockers,
            }
        )

    payload: dict[str, Any] = {
        "schema_version": "1.6.0-synthetic",
        "synthetic_only": True,
        "all_gates_not_passed": all(g["status"] == "NOT_PASSED" for g in handoff),
        "all_maturity_criteria_not_assessed": all(
            c.get("status") == "NOT_ASSESSED" for d in dims for c in d.get("criteria", [])
        ),
        "maturity_dimensions_count": len(dims),
        "maturity_criteria_count": crit_total,
        "openapi_operations_count": sum(len(ms) for ms in openapi_current["paths"].values()),
        "openapi_schemas_count": len(openapi_current["components"]["schemas"]),
        "artifact_digests": digests,
        "gates_handoff": handoff,
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    payload["bundle_sha256"] = hashlib.sha256(canonical).hexdigest()
    return payload


def verify_bundle(bundle_path: Path, repo_root: Path = REPO_ROOT) -> list[str]:
    """Verify stored bundle matches live repository digests, checks, and bundle_sha256."""
    if not bundle_path.is_file():
        return [f"Missing evidence bundle: {bundle_path}"]
    stored = json.loads(bundle_path.read_text(encoding="utf-8"))
    expected = build_bundle(repo_root)
    if stored.get("bundle_sha256") != expected["bundle_sha256"]:
        return ["Evidence bundle bundle_sha256 mismatch (artifact or manifest drift detected)."]
    if stored != expected:
        return ["Evidence bundle payload differs from live repository state."]
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build or verify QMS synthetic gate evidence bundle.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="Write synthetic_gate_evidence_bundle.json.")
    mode.add_argument("--check", action="store_true", help="Verify zero drift and SHA-256 integrity.")
    args = parser.parse_args(argv)

    out_path = REPO_ROOT / "quality-management" / "clinical-evidence" / "synthetic_gate_evidence_bundle.json"
    if args.write:
        bundle = build_bundle(REPO_ROOT)
        out_path.write_text(json.dumps(bundle, indent=2) + "\n", encoding="utf-8")
        print(
            f"EVIDENCE BUNDLE WRITTEN: {len(bundle['artifact_digests'])} artifacts, "
            f"{len(bundle['gates_handoff'])} NOT_PASSED gates, sha256={bundle['bundle_sha256'][:16]}..."
        )
        return 0

    errors = verify_bundle(out_path, REPO_ROOT)
    if errors:
        for err in errors:
            print(f"EVIDENCE BUNDLE CHECK FAILED: {err}", file=sys.stderr)
        return 1
    print(f"EVIDENCE BUNDLE PASSED: 0 drift across {len(TRACKED_ARTIFACTS)} artifacts and 21 NOT_PASSED gates.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
