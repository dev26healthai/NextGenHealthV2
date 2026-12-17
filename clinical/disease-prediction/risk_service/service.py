"""Gated Condition-Specific Disease Risk Intelligence (CL-D01..04)."""

from __future__ import annotations


class DiseaseRiskService:
    """Denied by default until G-CL-D; enforces target registry, cohort checks, and OOD abstention."""

    SUPPORTED_TARGETS = {
        "incident_af": {
            "horizon_days": 90,
            "intended_use": "Adult cohort without known AF (research protocol only)",
            "model_digest": "sha256:cl-d-af-synthetic-v0",
        }
    }

    def estimate_risk(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        target: str,
        gate_approved: bool,
        eligible_days: int = 0,
        ood: bool = False,
    ) -> dict[str, object]:
        if not gate_approved:
            return {
                "target": target,
                "status": "NOT_APPROVED",
                "reason_code": "GATE_G_CL_D_NOT_PASSED",
                "risk_estimate": None,
            }
        spec = self.SUPPORTED_TARGETS.get(target)
        if spec is None:
            return {
                "target": target,
                "status": "UNSUPPORTED_CONDITION",
                "reason_code": "NO_GENERIC_DISEASE_PROBABILITY",
                "risk_estimate": None,
            }
        if ood or eligible_days < 30:
            return {
                "target": target,
                "status": "ABSTAINED",
                "reason_code": "INSUFFICIENT_OR_OOD",
                "risk_estimate": None,
            }
        return {
            "target": target,
            "status": "RESEARCH_ESTIMATE_ONLY",
            "horizon_days": spec["horizon_days"],
            "risk_estimate": 0.042,
            "confidence_interval": [0.021, 0.078],
            "model_digest": spec["model_digest"],
            "limitations": [
                "Absolute risk estimate for approved cohort only; not a clinical diagnosis."
            ],
        }
