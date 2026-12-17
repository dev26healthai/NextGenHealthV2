"""Device Support Lifecycle State Machine (Blueprint v1.6 Ch. 28, DCR-20, TDCR20)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class SupportStage(StrEnum):
    DISCOVERY = "DISCOVERY"
    CANDIDATE = "CANDIDATE"
    LAB_VALIDATED = "LAB_VALIDATED"
    APPROVED = "APPROVED"
    ACTIVE = "ACTIVE"
    MAINTENANCE = "MAINTENANCE"
    SUNSET = "SUNSET"
    BLOCKED = "BLOCKED"


@dataclass(frozen=True)
class DeviceLifecycleEntry:
    profile_id: str
    stage: SupportStage
    end_of_support_date: str | None
    migration_target: str | None


class DeviceLifecycleRegistry:
    """Manages device lifecycle; SUNSET/BLOCKED restrict new inference while retaining export & safety."""

    def __init__(self) -> None:
        self._entries: dict[str, DeviceLifecycleEntry] = {}

    def set_stage(
        self,
        *,
        profile_id: str,
        stage: SupportStage,
        end_of_support_date: str | None = None,
        migration_target: str | None = None,
    ) -> DeviceLifecycleEntry:
        entry = DeviceLifecycleEntry(
            profile_id=profile_id,
            stage=stage,
            end_of_support_date=end_of_support_date,
            migration_target=migration_target,
        )
        self._entries[profile_id] = entry
        return entry

    def evaluate_capabilities(self, profile_id: str) -> dict[str, object]:
        entry = self._entries.get(profile_id)
        if entry is None:
            return {
                "profile_id": profile_id,
                "stage": "UNKNOWN",
                "inference_allowed": False,
                "data_export_allowed": True,
                "urgent_safety_allowed": True,
            }
        inference_ok = entry.stage in {SupportStage.APPROVED, SupportStage.ACTIVE, SupportStage.MAINTENANCE}
        return {
            "profile_id": profile_id,
            "stage": str(entry.stage),
            "inference_allowed": inference_ok,
            "data_export_allowed": True,
            "urgent_safety_allowed": True,
            "end_of_support_date": entry.end_of_support_date,
            "migration_target": entry.migration_target,
        }
