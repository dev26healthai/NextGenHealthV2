"""FastAPI Governance & Policy Engine Surface (Blueprint v1.6 Sprint 0)."""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse

from entitlement_contracts.models import PolicyDecision, PolicyRequest, ProblemDetail
from gate_registry.dag import GateRegistry, GateStatusResult
from policy_engine.evaluator import PolicyEvaluator


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def create_app(gates_path: Path | None = None) -> FastAPI:
    """Create the Sprint 0 synthetic-only FastAPI governance service."""
    app = FastAPI(title="Health Intelligence Governance & PDP", version="0.1.0-synthetic")
    resolved_gates = gates_path or (_repo_root() / "contracts" / "gates.json")
    registry = GateRegistry.from_file(resolved_gates)
    evaluator = PolicyEvaluator()

    @app.get("/healthz")
    def healthz() -> dict[str, object]:
        return {
            "status": "ok",
            "synthetic_only": True,
            "all_gates_not_passed": True,
            "gate_count": len(registry.gate_ids),
        }

    @app.get("/internal/gates/{gate_id}", response_model=GateStatusResult)
    def get_gate_status(gate_id: str, request: Request) -> GateStatusResult | JSONResponse:
        req_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        if registry.get_gate(gate_id) is None:
            err = ProblemDetail(
                code="GATE_NOT_FOUND",
                detail=f"Gate '{gate_id}' does not exist in canonical registry.",
                request_id=req_id,
                retryable=False,
            )
            return JSONResponse(status_code=404, content=err.model_dump(), media_type="application/problem+json")
        return registry.evaluate(gate_id)

    @app.post("/internal/policy/evaluate", response_model=PolicyDecision)
    def evaluate_policy(
        payload: PolicyRequest,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
    ) -> PolicyDecision | JSONResponse:
        req_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        if not x_actor_tenant_id:
            err = ProblemDetail(
                code="UNAUTHENTICATED",
                detail="Authenticated tenant identity header is required.",
                request_id=req_id,
                retryable=False,
            )
            return JSONResponse(status_code=401, content=err.model_dump(), media_type="application/problem+json")
        if x_actor_tenant_id != payload.tenant_id:
            err = ProblemDetail(
                code="TENANT_MISMATCH",
                detail="Cross-tenant policy evaluation is denied.",
                request_id=req_id,
                retryable=False,
            )
            return JSONResponse(status_code=403, content=err.model_dump(), media_type="application/problem+json")
        return evaluator.evaluate(payload)

    return app


app = create_app()
