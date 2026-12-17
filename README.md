# Health Intelligence Platform — Global AI-Native Architecture (v1.6)

**Status:** Sprint 0 Synthetic Scaffold | **All 21 Release Gates:** `NOT_PASSED`

This repository implements the **Founder Master Blueprint v1.6** seven-plane modular monolith with cross-cutting globalization, clinical safety isolation, device-aware compatibility routing, and contract-driven governance.

## Repository Topology (Ch. 32 + Ch. 38)

- **Experience:** `apps/` (`mobile`, `watchos-companion`, `wearos-companion`, `admin-portal`, `clinician-portal`)
- **Platform:** `platform/` (`identity`, `consent`, `security`, `policy-engine`, `event-platform`, `notifications`, `regional-routing`)
- **Commercial Control:** `commercial/` (`product-catalog`, `plan-management`, `billing`, `subscription-lifecycle`, `entitlements`, `quota-management`, `offers`, `memberships`, `regional-catalog`, `taxes`, `currency`, `settlement`)
- **Device & Release:** `device-platform/`, `connectors/`, `release-platform/`
- **Health Data:** `health-data/` (`ingestion`, `normalization`, `quality`, `deduplication`, `time-series`, `provenance`)
- **AI Intelligence:** `intelligence/`, `ai-platform/`
- **Clinical Safety:** `clinical/` (`ecg`, `emergency-surveillance`, `medication`, `disease-prediction`, `independent-safety`, `regional-knowledge`, `clinical-terminology`)
- **Globalization & Localization:** `globalization/`, `localization/`, `markets/`
- **Interoperability & QMS:** `interoperability/`, `quality-management/`
- **Shared Contracts & Infra:** `packages/`, `contracts/`, `infrastructure/`, `checks/`, `docs/`, `tests/`

## Quick Verification (Offline / Synthetic)

```bash
python3 checks/verify_blueprint.py
python3 checks/check_dependencies.py
python3 -m unittest discover -s tests -v
```

See [AGENTS.md](AGENTS.md) for non-negotiable engineering rules and [docs/SPRINT_0_REPORT.md](docs/SPRINT_0_REPORT.md) for current Sprint 0 evidence and gaps.
