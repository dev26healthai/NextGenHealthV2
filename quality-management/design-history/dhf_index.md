# Design History File (DHF) Index — QMS Skeleton

> **Status:** Sprint 0 Controlled Skeleton (`GHP-09` foundation) | **Certification Claim:** None

## Controlled Traceability Chain
`Requirement ([contracts/requirements.json](../../contracts/requirements.json))`
→ `Design / Contract ([contracts/openapi.json](../../contracts/openapi.json), [contracts/schema.sql](../../contracts/schema.sql), [contracts/global_v16.sql](../../contracts/global_v16.sql))`
→ `Hazard & Control ([hazard_register.json](../risk-register/hazard_register.json))`
→ `Verification Test ([docs/TRACEABILITY.md](../../docs/TRACEABILITY.md))`
→ `Independent Sign-off & Gate ([contracts/gates.json](../../contracts/gates.json))`

## Regulated Clinical Workstream Gates (All `NOT_PASSED`)
- `G-CL-ECG`: Diagnostic ECG interpretation (`CL-ECG01..04`)
- `G-CL-E`: Emergency surveillance & escalation (`CL-E01..04`)
- `G-CL-M`: Medication management (`CL-M01..04`)
- `G-CL-D`: Disease prediction & risk intelligence (`CL-D01..04`)

Code generation output alone never constitutes clinical validation or regulatory clearance.
