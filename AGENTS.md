# AGENTS.md — Authoritative AI Coding Constitution (Founder Master Blueprint v1.6)

> **Status:** Proposed Specification | **All 21 Release Gates:** `NOT_PASSED` | **Mode:** `SYNTHETIC_ONLY=true`

This file is the **single-source, token-efficient operational constitution** for all coding agents working in `health-intelligence-platform` (`Nextgen_Health_AI_V2`). Read this file and the referenced machine-readable contracts before making any change; do **not** re-read the 132-page specification PDF unless resolving an uncaptured edge case.

---

## 1. Authoritative Contracts & Registers (Read These First)

| Artifact | Purpose |
| :--- | :--- |
| [contracts/gates.json](contracts/gates.json) | Controlling release dependency DAG (21 gates, all `NOT_PASSED`) |
| [contracts/requirements.json](contracts/requirements.json) | All 170 mandatory requirements (`PR`, `AI`, `CL`, `DCR`, `FSE`, `MTS`, `ARC`, `I18N`, `REG`, `GCO`, `GOP`, `GHP`) |
| [contracts/openapi.json](contracts/openapi.json) | OpenAPI 3.1.0 contract (65 operations; distinguishes typed drafts vs `INVENTORY_ONLY_FIELD_MAPPING_PENDING`) |
| [contracts/event.schema.json](contracts/event.schema.json) | JSON Schema Draft 2020-12 event envelope (15 required fields, `additionalProperties: false`) |
| [contracts/global_events.json](contracts/global_events.json) | Standard v1.5/v1.6 event type registry |
| [contracts/schema.sql](contracts/schema.sql) | Core health, consent, PHIM, compatibility, and `commercial_v15` PostgreSQL DDL with RLS |
| [contracts/global_v16.sql](contracts/global_v16.sql) | Global v1.6 additive schema (25 tables) with RLS |
| [contracts/maturity_rubric.json](contracts/maturity_rubric.json) | 30-dimension / 150-criterion maturity acceptance rubric (target 98+, all `NOT_ASSESSED`) |
| [docs/TRACEABILITY.md](docs/TRACEABILITY.md) | Requirement-to-component-to-test-to-gate traceability matrix |
| [docs/ADR_REGISTER.md](docs/ADR_REGISTER.md) | Architecture Decision Records (`ADR-001`–`ADR-020`, `V15-01`–`V15-08`, `ADR-G01`–`ADR-G09`, `ADR-S0-01`) |
| [docs/EVIDENCE_REGISTER.md](docs/EVIDENCE_REGISTER.md) | Verification status, external source links, and gate evidence log |

---

## 2. Non-Negotiable Constitutional Rules

1. **Preserve All 170 Requirements & All 4 Clinical Workstreams:**
   - Do not delete, downgrade, or mark out-of-scope any of the 170 requirements (`PR-01..21`, `AI-01..12`, `CL-ECG01..04`, `CL-E01..04`, `CL-M01..04`, `CL-D01..04`, `DCR-01..20`, `FSE-01..16`, `MTS-01..15`, `ARC-01..20`, `I18N-01..10`, `REG-01..10`, `GCO-01..10`, `GOP-01..10`, `GHP-01..10`).
   - All four clinical workstreams (`ecg`, `emergency-surveillance`, `medication`, `disease-prediction`) remain mandatory, independently gated (`G-CL-ECG`, `G-CL-E`, `G-CL-M`, `G-CL-D`), and **denied by default**.
2. **All Gates Remain `NOT_PASSED`:**
   - No coding agent may self-approve any gate in `contracts/gates.json` or mark `maturity_rubric.json` criteria as passed. Gate transitions require named independent human signers and verifiable artifacts.
3. **Synthetic-Only Development (`SYNTHETIC_ONLY=true`):**
   - Never connect real health data, live Apple/Google billing, external vendor credentials, or production cloud deployments without explicit human authorization and passed prerequisite gates (`G1`/`G2` before real-device pilot; `G4`/`G-AI`/`G-DCR`/`G5` before public predictive launch).
4. **AI-Native Boundary & Clinical Safety (`ADR-003`, `ADR-014`):**
   - **Never** generate numerical forecasts, disease diagnoses, probabilities, medication dose changes, or emergency triage decisions via an LLM.
   - Numerical intelligence (`intelligence/phim`, `biological-baseline`, `multivariate-analysis`, `forecasting`) runs in deterministic/statistical Python models separate from LLM orchestration.
   - Explicit urgent red-flag symptoms **bypass the LLM** (`PR-09`, `ARC-10`) and never depend on billing, quota, or subscription status (`FSE-03`).
   - Degraded templates and explicit abstention (`INSUFFICIENT`, `STALE`, `OOD`, `UNCERTAIN`, `NOT_APPROVED`, `REVOKED`) are mandatory safety fallbacks.
5. **Seven-Plane Architecture & Dependency Boundaries (Ch. 32 + 38):**
   - Use **only** this repository topology. Do not create competing `backend/` or `app/` roots, country codebase forks, or device-specific code forks.
   - Enforce `checks/check_dependencies.py`:
     - `intelligence/` must never import `connectors/` or vendor SDKs.
     - `platform/` must never import `connectors/`, `intelligence/`, or `ai-platform/`.
     - `clinical/emergency-surveillance/` and `clinical/independent-safety/` must never import `ai-platform/llm-orchestration/` or `commercial/`.
     - `globalization/` must never import `commercial/` or `intelligence/`.
     - `apps/` must never import internal DB/domain modules (`health-data/`, `intelligence/`, `connectors/`, `clinical/`).
6. **Security, Privacy, RLS & Multi-Tier Commercial Invariants:**
   - All health-bearing tables enforce `subject_id NOT NULL`, composite foreign keys, and `ENABLE` + `FORCE ROW LEVEL SECURITY` with non-owner `NOBYPASSRLS` runtime roles.
   - Never authorize features by ordinal tier rank (`Free < Plus < Premium < Elite`); evaluate explicit `FeatureGrant` records + consent/device/model/clinical/market hard denies (`FSE-03`, `MTS-03`).
   - Keep `account_id` / `billing_customer` separate from `health_subject_id` (`MTS-10`).
   - Never log raw health data, OAuth tokens, payment secrets, or raw user prompts.
7. **Honest Reporting:**
   - Report exact commands run, pass/fail/skipped counts, commit SHAs, and unresolved gaps. Never fabricate test passes, clinical validity, or API schemas for `INVENTORY_ONLY_FIELD_MAPPING_PENDING` routes.

---

## 3. Standard Verification Commands

```bash
python3 checks/verify_blueprint.py
python3 checks/check_dependencies.py
python3 -m unittest discover -s tests -v
```
