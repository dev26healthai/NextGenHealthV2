"""Immutable Compatibility Registry (Blueprint v1.6 Ch. 23, DCR-02/03/19)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from connector_contracts.sdk import DeviceContext, VersionOrigin


@dataclass(frozen=True)
class CompatibilityProfile:
    profile_id: str
    revision: int
    vendor: str
    model: str | None
    wearable_os: str | None
    firmware: str | None
    region: str
    capability: str
    status: str  # approved | deny | revoked | expired
    clinical_capable: bool = False
    expires_at: datetime | None = None

    def specificity(self) -> int:
        return sum(1 for v in (self.model, self.wearable_os, self.firmware) if v is not None)


@dataclass(frozen=True)
class CompatibilityDecision:
    compatible: bool
    profile_id: str | None
    profile_revision: int | None
    reason_code: str


class CompatibilityRegistry:
    """Evaluates immutable compatibility profiles; deny overrides, conflicts deny, UNKNOWN never guesses."""

    def __init__(self) -> None:
        self._profiles: list[CompatibilityProfile] = []

    def register(self, profile: CompatibilityProfile) -> None:
        self._profiles.append(profile)

    def list_profiles(self) -> list[CompatibilityProfile]:
        return list(self._profiles)

    def evaluate(
        self,
        ctx: DeviceContext,
        *,
        region: str,
        capability: str,
        now: datetime | None = None,
    ) -> CompatibilityDecision:
        check_time = now or datetime.now(timezone.utc)

        # Clinical or sensitive capabilities cannot pass on UNKNOWN hardware/firmware metadata
        has_unknown_core = (
            ctx.model.origin == VersionOrigin.UNKNOWN
            or ctx.firmware.origin == VersionOrigin.UNKNOWN
            or ctx.wearable_os.origin == VersionOrigin.UNKNOWN
        )

        matches: list[CompatibilityProfile] = []
        for p in self._profiles:
            if p.vendor != ctx.vendor or p.region != region or p.capability != capability:
                continue
            if p.expires_at is not None and p.expires_at <= check_time:
                continue
            if p.status in {"revoked", "expired"}:
                continue
            if p.model is not None and ctx.model.value != p.model:
                continue
            if p.wearable_os is not None and ctx.wearable_os.value != p.wearable_os:
                continue
            if p.firmware is not None and ctx.firmware.value != p.firmware:
                continue
            if p.clinical_capable and has_unknown_core:
                continue
            matches.append(p)

        if not matches:
            return CompatibilityDecision(False, None, None, "NO_COMPATIBLE_PROFILE")

        # Hard deny overrides any approval at equal or broader specificity
        top_spec = max(m.specificity() for m in matches)
        top_matches = [m for m in matches if m.specificity() == top_spec]
        if any(m.status == "deny" for m in matches):
            return CompatibilityDecision(False, None, None, "EXPLICIT_COMPATIBILITY_DENY")
        if len({m.profile_id for m in top_matches}) > 1:
            return CompatibilityDecision(False, None, None, "AMBIGUOUS_CONFLICTING_PROFILE")

        chosen = top_matches[0]
        if chosen.clinical_capable and has_unknown_core:
            return CompatibilityDecision(False, None, None, "UNKNOWN_HARDWARE_METADATA_DENIED")
        return CompatibilityDecision(True, chosen.profile_id, chosen.revision, "COMPATIBLE")
