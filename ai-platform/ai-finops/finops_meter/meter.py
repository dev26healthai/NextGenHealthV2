"""AI FinOps Cost Metering & Budget Enforcement (ARC-09, GCO-09, TARC09)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class UsageCostEntry:
    tenant_id: str
    feature_key: str
    locale_tag: str
    plan_id: str
    input_tokens: int
    output_tokens: int
    cost_minor_units: int


class FinOpsMeter:
    """Tracks token/compute spend without PHI and throttles optional workloads while exempting safety."""

    EXEMPT_SAFETY_FEATURES = frozenset({"urgent.guidance", "data.rights", "clinical.emergency"})

    def __init__(self, tenant_budget_minor_units: int = 100_000) -> None:
        self._budget = tenant_budget_minor_units
        self._spend_by_tenant: dict[str, int] = {}
        self._ledger: list[UsageCostEntry] = []

    def record_usage(
        self,
        *,
        tenant_id: str,
        feature_key: str,
        locale_tag: str,
        plan_id: str,
        input_tokens: int,
        output_tokens: int,
        input_rate_per_1k: int = 2,
        output_rate_per_1k: int = 6,
    ) -> dict[str, object]:
        cost = ((input_tokens * input_rate_per_1k) + (output_tokens * output_rate_per_1k) + 999) // 1000
        self._spend_by_tenant[tenant_id] = self._spend_by_tenant.get(tenant_id, 0) + cost
        self._ledger.append(
            UsageCostEntry(
                tenant_id=tenant_id,
                feature_key=feature_key,
                locale_tag=locale_tag,
                plan_id=plan_id,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_minor_units=cost,
            )
        )
        return self.budget_status(tenant_id)

    def can_run_workload(self, tenant_id: str, feature_key: str) -> tuple[bool, str]:
        if feature_key in self.EXEMPT_SAFETY_FEATURES:
            return True, "SAFETY_EXEMPT"
        spent = self._spend_by_tenant.get(tenant_id, 0)
        if spent >= self._budget:
            return False, "BUDGET_100_PCT_OPTIONAL_THROTTLED"
        return True, "WITHIN_BUDGET"

    def budget_status(self, tenant_id: str) -> dict[str, object]:
        spent = self._spend_by_tenant.get(tenant_id, 0)
        pct = round((spent / self._budget) * 100.0, 2) if self._budget > 0 else 100.0
        alert = None
        if pct >= 100.0:
            alert = "CRITICAL_100_PCT"
        elif pct >= 90.0:
            alert = "HIGH_90_PCT"
        elif pct >= 70.0:
            alert = "WARN_70_PCT"
        return {"tenant_id": tenant_id, "spent_minor_units": spent, "budget_minor_units": self._budget, "pct": pct, "alert": alert}
