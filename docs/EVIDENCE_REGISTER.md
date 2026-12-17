# External & Gate Evidence Register (EVIDENCE_REGISTER.md)

> **Status:** Sprint 0 Synthetic Baseline (`ALL 21 GATES NOT_PASSED`)

## 1. Gate Status Summary
All 21 gates in [contracts/gates.json](../contracts/gates.json) are `NOT_PASSED`. No coding agent may mark any gate as passed; gate transition requires independent human review, signed evidence digests, and explicit expiration metadata.

## 2. Pre-Registered Forecast Candidates (Blueprint Ch. 09 — Hypotheses Only, Not Validated)
| Target ID | Horizon & Ground Truth | Minimum History Hypothesis | Status |
| :--- | :--- | :--- | :--- |
| `F01` | Next complete local-day RHR (bpm) after source settlement | 30 eligible days in 60, >=4 of last 7, supported epoch | `PROPOSED_NOT_VALIDATED` |
| `F02` | Next main sleep episode duration (minutes) starting after cutoff, ending within 36h | 30 eligible sleep days in 60, >=4 of last 7 | `PROPOSED_NOT_VALIDATED` |

## 3. Pending External & Legal Verifications (Carried from Blueprint v1.6)
- **Wearable APIs & Partner Contracts:** Apple HealthKit, Android Health Connect, Google Health API (Fitbit legacy deprecation Nov 2026), Oura v2, WHOOP v2, Garmin Health API, Samsung, Ultrahuman, Withings — real-device fixtures, commercial terms, and training rights remain unverified.
- **Regulatory & Clinical Counsel:** India DPDP Act/Rules & CDSCO MDR 2017; EU GDPR Art. 9, MDR/IVDR & AI Act; US FDA Jan 2026 Wellness/CDS guidance, QMSR (Feb 2026), HIPAA, FTC HBNR; UK/CA/AU/SG/JP/KR/BR/UAE/SA/CN market filings remain pending legal review.
- **Storefront Billing Sandboxes:** Apple App Store Server Notifications V2 / JWS verification and Google Play RTDN / `subscriptionsv2` remain unexercised (synthetic policy/entitlement verification only in Sprint 0).
- **Local Runtime DB Verification:** `docker` and `psql` are absent in the current local sandbox; live PostgreSQL RLS execution is wired in `docker-compose.yml` and `.github/workflows/ci.yml` (`SKIPPED` locally, mandatory before `G0`/`G2`).
