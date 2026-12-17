"""Evidence Graph & Approved Claim Registry (Blueprint v1.6 Ch. 04, PR-06/07, AI-05)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from baseline_engine.model import BaselineResult
from multivariate_engine.model import MultivariateResult


@dataclass(frozen=True)
class ClaimRecord:
    claim_id: str
    version: str
    source_url: str
    allowed_wording: str
    evidence_grade: str  # E1..E4
    reviewer: str
    expires_at: datetime
    status: str  # APPROVED | EXPIRED | WITHDRAWN


@dataclass(frozen=True)
class GroundedInsight:
    insight_id: str
    status: str  # READY | INSUFFICIENT | STALE
    title: str
    observations: list[dict[str, object]]
    possible_explanations: list[dict[str, object]]
    evidence_ids: list[str]
    claim_ids: list[str]
    limitations: list[str]
    policy_version: str
    model_digest: str


class ClaimRegistry:
    """Stores clinician/safety-reviewed evidence claims with strict expiry checks."""

    def __init__(self) -> None:
        self._claims: dict[str, ClaimRecord] = {}

    def register(self, claim: ClaimRecord) -> None:
        self._claims[claim.claim_id] = claim

    def get_active(self, claim_id: str, now: datetime | None = None) -> ClaimRecord | None:
        rec = self._claims.get(claim_id)
        check = now or datetime.now(timezone.utc)
        if rec is None or rec.status != "APPROVED" or rec.expires_at <= check:
            return None
        return rec

    def active_ids(self, now: datetime | None = None) -> set[str]:
        check = now or datetime.now(timezone.utc)
        return {
            cid for cid, rec in self._claims.items()
            if rec.status == "APPROVED" and rec.expires_at > check
        }


class EvidenceGraph:
    """Builds strictly evidence-linked daily insights with zero diagnostic or causal overclaims."""

    def build_daily_insight(
        self,
        *,
        subject_id: str,
        rhr_baseline: BaselineResult,
        sleep_baseline: BaselineResult,
        multivariate: MultivariateResult,
        claim_registry: ClaimRegistry,
        cutoff: datetime,
    ) -> GroundedInsight:
        if rhr_baseline.status not in {"ELIGIBLE", "LEARNING"}:
            return GroundedInsight(
                insight_id=f"ins-{subject_id}-{cutoff.date().isoformat()}",
                status="INSUFFICIENT",
                title="Building your personal baseline",
                observations=[],
                possible_explanations=[],
                evidence_ids=rhr_baseline.evidence_ids,
                claim_ids=[],
                limitations=["Insufficient eligible history for personal baseline comparison."],
                policy_version="policy-v1.6-synthetic",
                model_digest=multivariate.model_digest,
            )

        claim = claim_registry.get_active("claim_rhr_sleep_context", cutoff)
        claim_ids = [claim.claim_id] if claim else []
        obs_items: list[dict[str, object]] = [
            {
                "metric": "rhr",
                "value": rhr_baseline.latest_value,
                "baseline_center": rhr_baseline.center,
                "q10": rhr_baseline.q10,
                "q90": rhr_baseline.q90,
                "z_score": rhr_baseline.latest_z,
                "evidence_ids": rhr_baseline.evidence_ids,
            }
        ]
        if sleep_baseline.latest_value is not None and sleep_baseline.center is not None:
            obs_items.append(
                {
                    "metric": "sleep_duration",
                    "value": sleep_baseline.latest_value,
                    "baseline_center": sleep_baseline.center,
                    "z_score": sleep_baseline.latest_z,
                    "evidence_ids": sleep_baseline.evidence_ids,
                }
            )

        explanations: list[dict[str, object]] = []
        if claim is not None:
            explanations.append({"text": claim.allowed_wording, "claim_ids": [claim.claim_id]})

        title = (
            "Resting heart rate outside recent personal range"
            if rhr_baseline.persistent_deviation
            else "Daily physiological summary"
        )
        all_ev = list(dict.fromkeys(rhr_baseline.evidence_ids + sleep_baseline.evidence_ids))
        return GroundedInsight(
            insight_id=f"ins-{subject_id}-{cutoff.date().isoformat()}",
            status="READY",
            title=title,
            observations=obs_items,
            possible_explanations=explanations,
            evidence_ids=all_ev,
            claim_ids=claim_ids,
            limitations=[
                "Wearable estimates describe personal trends and are not a medical diagnosis.",
                "Activity, sleep timing, illness, and travel may influence signals.",
            ],
            policy_version="policy-v1.6-synthetic",
            model_digest=multivariate.model_digest,
        )
