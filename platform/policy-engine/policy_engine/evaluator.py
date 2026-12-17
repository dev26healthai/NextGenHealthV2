"""Deterministic Policy Decision Point (PDP) (Blueprint v1.6 Ch. 30, 31, 32, 50)."""

from __future__ import annotations

from entitlement_contracts.models import PolicyDecision, PolicyRequest

# Essential safety & data rights never paywalled or blocked by commercial state (FSE-03, ARC-10, PR-09/10)
NONCOMMERCIAL_EXEMPT_FEATURES = frozenset({"urgent.guidance", "data.rights"})
ACTIVE_MARKET_STATUSES = frozenset({"APPROVED", "APPROVED_SCOPE", "STAGED", "ACTIVE"})


class PolicyEvaluator:
    """Evaluates policy with strict hard-deny precedence and zero ordinal tier ranking."""

    def evaluate(self, req: PolicyRequest) -> PolicyDecision:
        """Return deterministic PolicyDecision enforcing safety/consent/clinical/device/market/commercial boundaries."""
        # 1. Noncommercial urgent guidance & data rights bypass commercial entitlement & market paywalls
        if req.feature_key in NONCOMMERCIAL_EXEMPT_FEATURES:
            if req.kill_switched and req.feature_key != "urgent.guidance":
                return self._deny(req, "FEATURE_KILL_SWITCHED")
            return PolicyDecision(
                allowed=True,
                reason_code="EXEMPT_SAFETY_OR_DATA_RIGHTS",
                policy_revision=req.policy_revision,
                entitlement_revision=req.entitlement_revision,
                consent_epoch=req.actual_consent_epoch,
            )

        # 2. Global kill switch dominates all commercial grants
        if req.kill_switched:
            return self._deny(req, "FEATURE_KILL_SWITCHED")

        # 3. Unknown features default-deny (FSE-01 / FSE-03)
        if req.known_features and req.feature_key not in req.known_features:
            return self._deny(req, "UNKNOWN_FEATURE")

        # 4. Consent & monotonic epoch fence (ARC-03 / PR-10)
        if not req.consent_granted or req.actual_consent_epoch != req.expected_consent_epoch:
            return self._deny(req, "CONSENT_REVOKED_OR_EPOCH_MISMATCH")

        # 5. Stale / expired manifest
        if req.manifest_expired:
            return self._deny(req, "MANIFEST_EXPIRED")

        # 6. Clinical gate precedence (cannot be overridden by commercial entitlement)
        if req.clinical_module and not req.clinical_gate_approved:
            return self._deny(req, "CLINICAL_GATE_NOT_PASSED")

        # 7. Device & acquisition compatibility
        if not req.device_compatible:
            return self._deny(req, "DEVICE_UNSUPPORTED")

        # 8. Market & locale admission (REG-04 / REG-10 / I18N-04)
        if req.market_status not in ACTIVE_MARKET_STATUSES:
            return self._deny(req, "MARKET_NOT_APPROVED")
        if not req.locale_approved:
            return self._deny(req, "LOCALE_NOT_APPROVED")

        # 9. Explicit commercial feature grant check (never ordinal tier rank)
        for grant in req.active_grants:
            if grant.feature_key != req.feature_key:
                continue
            if grant.revoked:
                continue
            if grant.valid_from <= req.evaluated_at < grant.valid_to:
                return PolicyDecision(
                    allowed=True,
                    reason_code="GRANTED",
                    policy_revision=req.policy_revision,
                    entitlement_revision=req.entitlement_revision,
                    consent_epoch=req.actual_consent_epoch,
                    expires_at=grant.valid_to,
                )

        return self._deny(req, "NO_ACTIVE_FEATURE_GRANT")

    @staticmethod
    def _deny(req: PolicyRequest, reason_code: str) -> PolicyDecision:
        return PolicyDecision(
            allowed=False,
            reason_code=reason_code,
            policy_revision=req.policy_revision,
            entitlement_revision=req.entitlement_revision,
            consent_epoch=req.actual_consent_epoch,
        )
