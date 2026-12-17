"""Thread-Safe Atomic Quota Reservation, Settlement & Idempotency (FSE-13, MTS-11, TMTS11)."""

from __future__ import annotations

import threading

from entitlement_contracts.models import PolicyDecision

NONCOMMERCIAL_EXEMPT = frozenset({"urgent.guidance", "data.rights"})


class QuotaService:
    """Atomic reserve/settle/release counter with request_id idempotency and safety exemptions."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # (tenant_id, subject_id, feature_key) -> {"reserved": int, "consumed": int}
        self._counters: dict[tuple[str, str, str], dict[str, int]] = {}
        # (tenant_id, request_id) -> {"subject_id": str, "feature_key": str, "units": int, "state": str, "allowed": bool}
        self._ledger: dict[tuple[str, str], dict[str, object]] = {}

    def reserve(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        feature_key: str,
        request_id: str,
        units: int,
        quota_limit: int,
        policy_revision: int = 1,
        entitlement_revision: int = 1,
        consent_epoch: int = 1,
    ) -> PolicyDecision:
        if units <= 0:
            raise ValueError("units must be positive")
        if feature_key in NONCOMMERCIAL_EXEMPT:
            return PolicyDecision(
                allowed=True,
                reason_code="QUOTA_EXEMPT_SAFETY",
                policy_revision=policy_revision,
                entitlement_revision=entitlement_revision,
                consent_epoch=consent_epoch,
            )

        with self._lock:
            ledger_key = (tenant_id, request_id)
            if ledger_key in self._ledger:
                prev = self._ledger[ledger_key]
                allowed = bool(prev["allowed"])
                return PolicyDecision(
                    allowed=allowed,
                    reason_code="IDEMPOTENT_REPLAY_RESERVED" if allowed else "IDEMPOTENT_REPLAY_EXHAUSTED",
                    policy_revision=policy_revision,
                    entitlement_revision=entitlement_revision,
                    consent_epoch=consent_epoch,
                )

            ckey = (tenant_id, subject_id, feature_key)
            bucket = self._counters.setdefault(ckey, {"reserved": 0, "consumed": 0})
            used = bucket["reserved"] + bucket["consumed"]
            if used + units > quota_limit:
                self._ledger[ledger_key] = {
                    "subject_id": subject_id,
                    "feature_key": feature_key,
                    "units": units,
                    "state": "DENIED",
                    "allowed": False,
                }
                return PolicyDecision(
                    allowed=False,
                    reason_code="QUOTA_EXHAUSTED",
                    policy_revision=policy_revision,
                    entitlement_revision=entitlement_revision,
                    consent_epoch=consent_epoch,
                )

            bucket["reserved"] += units
            self._ledger[ledger_key] = {
                "subject_id": subject_id,
                "feature_key": feature_key,
                "units": units,
                "state": "RESERVED",
                "allowed": True,
            }
            return PolicyDecision(
                allowed=True,
                reason_code="QUOTA_RESERVED",
                policy_revision=policy_revision,
                entitlement_revision=entitlement_revision,
                consent_epoch=consent_epoch,
            )

    def settle(self, tenant_id: str, request_id: str) -> str:
        with self._lock:
            entry = self._ledger.get((tenant_id, request_id))
            if entry is None or entry["state"] != "RESERVED":
                return "NO_OP"
            ckey = (tenant_id, str(entry["subject_id"]), str(entry["feature_key"]))
            units = int(entry["units"])  # type: ignore[arg-type]
            self._counters[ckey]["reserved"] -= units
            self._counters[ckey]["consumed"] += units
            entry["state"] = "SETTLED"
            return "SETTLED"

    def release(self, tenant_id: str, request_id: str) -> str:
        with self._lock:
            entry = self._ledger.get((tenant_id, request_id))
            if entry is None or entry["state"] != "RESERVED":
                return "NO_OP"
            ckey = (tenant_id, str(entry["subject_id"]), str(entry["feature_key"]))
            units = int(entry["units"])  # type: ignore[arg-type]
            self._counters[ckey]["reserved"] -= units
            entry["state"] = "RELEASED"
            return "RELEASED"

    def usage_snapshot(self, tenant_id: str, subject_id: str, feature_key: str) -> dict[str, int]:
        with self._lock:
            return dict(self._counters.get((tenant_id, subject_id, feature_key), {"reserved": 0, "consumed": 0}))
