"""Redacted Distributed Telemetry & Workload SLO Error-Budget Tracker (ARC-11/15, DCR-18, FSE-16, GOP-08)."""

from __future__ import annotations

from dataclasses import dataclass

FORBIDDEN_TELEMETRY_KEYS = frozenset({
    "value_number",
    "value_category",
    "rhr",
    "hrv",
    "sleep_duration",
    "waveform",
    "oauth_token",
    "receipt_raw",
    "raw_prompt",
    "user_id",
    "device_serial",
    "email",
    "phone",
})

ALLOWED_COHORT_LABELS = frozenset({"cohort-A", "cohort-B", "synthetic", "canary", "stable"})


@dataclass(frozen=True)
class SloTarget:
    workload: str
    availability_target: float  # e.g. 0.9995 for 99.95%


DEFAULT_SLO_TARGETS = {
    "core_api": SloTarget("core_api", 0.9995),
    "daily_briefing": SloTarget("daily_briefing", 0.9990),
    "consent_safety": SloTarget("consent_safety", 0.9999),
    "billing_ledger": SloTarget("billing_ledger", 0.9995),
}


class TelemetryRedactor:
    """Strips raw health measurements, secrets, and unbounded PII/serials before emitting metrics/logs."""

    def sanitize_event(
        self,
        *,
        correlation_id: str,
        service: str,
        cell_id: str,
        cohort_id: str,
        attributes: dict[str, object],
    ) -> dict[str, object]:
        bounded_cohort = cohort_id if cohort_id in ALLOWED_COHORT_LABELS else "other_bounded"
        clean_attrs: dict[str, object] = {}
        for k, v in attributes.items():
            if k.lower() in FORBIDDEN_TELEMETRY_KEYS:
                clean_attrs[k] = "[REDACTED]"
            else:
                clean_attrs[k] = v
        return {
            "correlation_id": correlation_id,
            "service": service,
            "cell_id": cell_id,
            "cohort_id": bounded_cohort,
            "attributes": clean_attrs,
        }


class SloTracker:
    """Computes per-workload SLI and halts noncritical releases if error budget burns past target."""

    def __init__(self, targets: dict[str, SloTarget] | None = None) -> None:
        self._targets = targets or dict(DEFAULT_SLO_TARGETS)
        self._counts: dict[str, tuple[int, int]] = {}  # workload -> (good, total)

    def record(self, workload: str, *, success: bool, count: int = 1) -> None:
        good, total = self._counts.get(workload, (0, 0))
        self._counts[workload] = (good + (count if success else 0), total + count)

    def evaluate(self, workload: str) -> dict[str, object]:
        target = self._targets[workload]
        good, total = self._counts.get(workload, (0, 0))
        if total == 0:
            return {
                "workload": workload,
                "sli": 1.0,
                "target": target.availability_target,
                "budget_exhausted": False,
                "release_action": "ALLOW",
            }
        sli = good / total
        exhausted = sli < target.availability_target
        return {
            "workload": workload,
            "good": good,
            "total": total,
            "sli": round(sli, 6),
            "target": target.availability_target,
            "budget_exhausted": exhausted,
            "release_action": "RELEASE_HALT_BUDGET_EXHAUSTED" if exhausted else "ALLOW",
        }
