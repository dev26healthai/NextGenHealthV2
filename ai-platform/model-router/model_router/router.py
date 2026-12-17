"""Device-Aware, Regional & Multilingual AI Model Router (DCR-11, I18N-07, GOP-04)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class ApprovedModelCandidate:
    model_digest: str
    task_type: str  # forecast | explanation | multilingual_companion
    feature_schema: str
    calibration_digest: str
    supported_profiles: frozenset[str]
    approved_regions: frozenset[str]
    approved_locales: frozenset[str]
    expires_at: datetime
    status: str  # APPROVED | SUSPENDED | REVOKED


@dataclass(frozen=True)
class ModelRoutingDecision:
    allowed: bool
    model_digest: str | None
    calibration_digest: str | None
    reason_code: str


class DeviceModelRouter:
    """Pins only signed models matching acquisition profiles, data-home region, and locale; fails closed."""

    def __init__(self) -> None:
        self._candidates: list[ApprovedModelCandidate] = []

    def register(self, candidate: ApprovedModelCandidate) -> None:
        self._candidates.append(candidate)

    def select_model(
        self,
        *,
        task_type: str,
        required_profiles: set[str],
        feature_schema: str,
        region_cell: str,
        locale_tag: str,
        consent_valid: bool,
        now: datetime | None = None,
    ) -> ModelRoutingDecision:
        if not consent_valid:
            return ModelRoutingDecision(False, None, None, "CONSENT_OR_POLICY_DENIED")

        check_time = now or datetime.now(timezone.utc)
        task_candidates = [
            c for c in self._candidates
            if c.task_type == task_type
            and c.feature_schema == feature_schema
            and c.status == "APPROVED"
            and c.expires_at > check_time
        ]
        if not task_candidates:
            return ModelRoutingDecision(False, None, None, "NO_APPROVED_MODEL")

        prof_matched = [c for c in task_candidates if required_profiles.issubset(c.supported_profiles)]
        if not prof_matched:
            return ModelRoutingDecision(False, None, None, "INCOMPATIBLE_DEVICE_PROFILE")

        region_matched = [c for c in prof_matched if region_cell in c.approved_regions]
        if not region_matched:
            return ModelRoutingDecision(False, None, None, "DISALLOWED_PROCESSOR_REGION")

        locale_matched = [c for c in region_matched if locale_tag in c.approved_locales]
        if not locale_matched:
            return ModelRoutingDecision(False, None, None, "LOCALE_NOT_APPROVED")

        chosen = locale_matched[0]
        return ModelRoutingDecision(True, chosen.model_digest, chosen.calibration_digest, "MODEL_PINNED")
