# Architecture Decision Register (ADR_REGISTER.md)

> **Status:** Proposed / Sprint 0 Baseline (`ALL GATES NOT_PASSED`)

## Core v1.1 Decisions
| ID | Decision | Alternative / Tradeoff | Revisit Trigger / Owner |
| :--- | :--- | :--- | :--- |
| **ADR-001** | Adult wellness-first; clinical products need separate evidence & classification | Broad medical claims upfront | Counsel/clinical on intended-use change |
| **ADR-002** | Modular monolith (FastAPI + workers; PostgreSQL, Redis, React Native + Swift/Kotlin) | Microservices/Kafka premature operational load | CTO after load/ownership bottleneck |
| **ADR-003** | Numerical inference separate from LLM | LLM-only easier but unreliable numerical prediction | ML lead; no weakening of traceability |
| **ADR-004** | Explicit purpose consent; no secondary training by default | Broad collection unacceptable | Privacy review on each purpose |
| **ADR-005** | Validated forecast mandatory for predictive release; off before G4 approval | Descriptive-only commercial launch | G4/G-AI signers |
| **ADR-006** | No single composite health score | False precision & anxiety | Clinical evidence before change |
| **ADR-007** | PHIM immutable subject state | Mutable profile loses as-of lineage | Data lead benchmark |
| **ADR-008** | Learned multivariate M03 with comparator | Rules only cannot prove learned advantage | Independent evaluation |
| **ADR-009** | F01/F02 target candidates, one minimum for G4 | Disease forecast needs clinical ground truth | Pre-registered protocol |
| **ADR-010** | Provider-neutral approved LLM, own adaptation later | Scratch LLM prohibitive | Licensing, quality, cost benchmark |
| **ADR-011** | Bounded user adaptation, offline global training | Online weights create drift & consent risk | ML/privacy governance |
| **ADR-012** | Signed scoped approvals, independent hard safety | Agent-managed flag can bypass | Security & clinical veto |
| **ADR-013** | Relational evidence graph and feature store initially | Graph DB / external store later | Measured scalability need |
| **ADR-014** | No model-generated emergency threshold | Continuous monitoring unsupported | Separate clinical study |

## v1.3 Device-Aware Decisions
- **ADR-15**: Shared monorepo; independently deployed cloud adapters.
- **ADR-16**: Signed cohort registry and atomic promotion.
- **ADR-17**: Source-aware model routing.
- **ADR-18**: Store-reviewed binaries (no remote executable download).
- **ADR-19**: Expand/contract schema evolution.
- **ADR-20**: G-DCR platform & cohort gate.

## v1.5 Commercial & Resilience Decisions
| ID | Decision | Alternative / Tradeoff | Review Trigger |
| :--- | :--- | :--- | :--- |
| **V15-01** | Arbitrary versioned plans and explicit grants | Tier enum simpler but inflexible | Store sandbox & plan experiments |
| **V15-02** | Central signed policy, local enforcement & authoritative fences | Remote PDP bottleneck vs local staleness | Revocation & latency tests |
| **V15-03** | Seven logical planes, modular monolith + isolated workers | Full microservices add overhead | Measured scale or isolation failure |
| **V15-04** | Region-pinned data and tiered storage | Global replica faster recovery but privacy risk | Legal & restore review |
| **V15-05** | PHIM immutable state and event-driven inference | Recompute-on-read costly & inconsistent | Backfill/load tests |
| **V15-06** | Approved model gateway & cost control | Single LLM simpler but brittle | Quality & cost benchmarks |
| **V15-07** | Separate emergency critical path | Shared workers cheaper but unsafe latency | Clinical safety case |
| **V15-08** | Canonical gate DAG (`contracts/gates.json`) | Prose-only ambiguous | CI negative tests & independent approval |

## v1.6 Global-First Decisions
| ID | Decision | Alternative / Tradeoff |
| :--- | :--- | :--- |
| **ADR-G01** | Cross-cutting globalization across seven planes | Separate country apps duplicate risk & code |
| **ADR-G02** | Independent context dimensions & data home | One country field couples billing, law, physiology |
| **ADR-G03** | Signed content packs & independent clinical linguistic review | Uncontrolled machine translation unsafe |
| **ADR-G04** | Regional cells with explicit egress/DR scope | Unrestricted global replication risks privacy |
| **ADR-G05** | Explicit market & locale gates, no future-market dependency | Single worldwide flag lacks scoped evidence |
| **ADR-G06** | Pinned FHIR R4 / IPS & terminology adapters | Proprietary records limit portability |
| **ADR-G07** | 98+ per dimension objective, no self-rating | Subjective maturity score cannot authorize launch |
| **ADR-G08** | Adult-only initial scope, voice/interop gated foundation | Pediatric/clinical expansion requires separate evidence |
| **ADR-G09** | Preserve legacy route inventory with explicit schema gaps | Fabricated contracts hide implementation risk |

## Sprint 0 Engineering Implementation Decision
| ID | Decision | Rationale |
| :--- | :--- | :--- |
| **ADR-S0-01** | Keep exact hyphenated Ch. 32 + Ch. 38 folder names at repo root (`device-platform/`, `policy-engine/`, `global-context/`, etc.) with clean snake_case Python packages inside (`policy_engine/`, `global_context/`), and write tests using stdlib `unittest` (100% `pytest`-compatible). | Preserves exact Blueprint structural verification without Python import identifier friction, and allows full offline verification using Python 3.13 + pre-installed packages (`fastapi`, `pydantic`, `httpx`) while running identically under `pytest` in CI. |
