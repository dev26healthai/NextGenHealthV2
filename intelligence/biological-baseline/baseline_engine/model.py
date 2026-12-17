"""Adaptive Biological Baseline Engine (Blueprint v1.6 Ch. 08, PR-05, AI-02)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from statistics import median

from health_contracts.observation import CanonicalObservation, QualityState

METRIC_EPSILONS = {
    "rhr": 2.0,
    "hrv_rmssd": 3.0,
    "hrv_sdnn": 3.0,
    "sleep_duration": 30.0,
    "respiratory_rate": 1.0,
    "steps": 500.0,
}


@dataclass(frozen=True)
class BaselineResult:
    status: str  # ELIGIBLE | LEARNING | FROZEN | INSUFFICIENT_OR_STALE
    metric_code: str
    source_epoch: int
    as_of: datetime
    center: float | None
    scale: float | None
    q10: float | None
    q90: float | None
    n: int
    recent_n: int
    coverage: float
    latest_value: float | None
    latest_z: float | None
    persistent_deviation: bool
    evidence_ids: list[str]
    reason_codes: list[str]


def _quantile(sorted_vals: list[float], p: float) -> float:
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    idx = p * (len(sorted_vals) - 1)
    lo = int(idx)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = idx - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


class BiologicalBaselineModel:
    """Computes robust median/MAD baselines with strict as_of cutoff, source_epoch partition, and freeze rules."""

    CONFIG_VERSION = "baseline-v0.1"

    def compute(
        self,
        observations: list[CanonicalObservation],
        *,
        metric_code: str,
        source_epoch: int,
        cutoff: datetime,
        acute_freeze: bool = False,
        source_frozen: bool = False,
    ) -> BaselineResult:
        """Follow Ch. 08 algorithm: 60d reference excluding recent 7d; >=30 valid days & >=4 in last 7d."""
        # Filter strictly by as_of cutoff, metric, and non-quarantined/retracted state
        eligible_obs = [
            o
            for o in observations
            if o.metric_code == metric_code
            and o.value_number is not None
            and o.end_at < cutoff
            and o.available_at < cutoff
            and o.quality_state in {QualityState.VALID, QualityState.SYNTHETIC}
        ]
        if not eligible_obs:
            return BaselineResult(
                status="INSUFFICIENT_OR_STALE",
                metric_code=metric_code,
                source_epoch=source_epoch,
                as_of=cutoff,
                center=None,
                scale=None,
                q10=None,
                q90=None,
                n=0,
                recent_n=0,
                coverage=0.0,
                latest_value=None,
                latest_z=None,
                persistent_deviation=False,
                evidence_ids=[],
                reason_codes=["NO_ELIGIBLE_OBSERVATIONS"],
            )

        # Deduplicate by local_day (latest end_at per day) to avoid same-day weighting bias
        by_day: dict[date, CanonicalObservation] = {}
        for o in eligible_obs:
            prev = by_day.get(o.local_day)
            if prev is None or o.end_at > prev.end_at:
                by_day[o.local_day] = o

        cutoff_day = cutoff.date()
        recent_start = cutoff_day - timedelta(days=7)
        ref_start = cutoff_day - timedelta(days=67)  # 60-day window preceding recent 7 days

        recent_days = [by_day[d] for d in sorted(by_day) if recent_start <= d < cutoff_day]
        ref_days = [by_day[d] for d in sorted(by_day) if ref_start <= d < recent_start]
        all_14_days = [by_day[d] for d in sorted(by_day) if (cutoff_day - timedelta(days=14)) <= d < cutoff_day]

        latest_obs = by_day[max(by_day.keys())]
        latest_val = latest_obs.value_number

        if source_frozen or acute_freeze:
            reason = "SOURCE_EPOCH_FROZEN" if source_frozen else "ACUTE_CONTEXT_FROZEN"
            return BaselineResult(
                status="FROZEN",
                metric_code=metric_code,
                source_epoch=source_epoch,
                as_of=cutoff,
                center=None,
                scale=None,
                q10=None,
                q90=None,
                n=len(ref_days),
                recent_n=len(recent_days),
                coverage=round(len(ref_days) / 60.0, 4),
                latest_value=latest_val,
                latest_z=None,
                persistent_deviation=False,
                evidence_ids=[str(o.id) for o in recent_days[-3:]],
                reason_codes=[reason],
            )

        # Check full eligibility vs provisional learning vs insufficient
        if len(ref_days) >= 30 and len(recent_days) >= 4:
            status = "ELIGIBLE"
            history_obs = ref_days
            reasons = ["ELIGIBLE_60D_REFERENCE"]
        elif len(all_14_days) >= 7:
            status = "LEARNING"
            history_obs = all_14_days
            reasons = ["PROVISIONAL_14D_LEARNING"]
        else:
            return BaselineResult(
                status="INSUFFICIENT_OR_STALE",
                metric_code=metric_code,
                source_epoch=source_epoch,
                as_of=cutoff,
                center=None,
                scale=None,
                q10=None,
                q90=None,
                n=len(ref_days),
                recent_n=len(recent_days),
                coverage=round(len(ref_days) / 60.0, 4),
                latest_value=latest_val,
                latest_z=None,
                persistent_deviation=False,
                evidence_ids=[str(latest_obs.id)],
                reason_codes=["INSUFFICIENT_HISTORY"],
            )

        vals = [float(o.value_number) for o in history_obs if o.value_number is not None]
        sorted_vals = sorted(vals)
        center = float(median(sorted_vals))
        mad = float(median([abs(v - center) for v in sorted_vals]))
        eps = METRIC_EPSILONS.get(metric_code, 1.0)
        scale = max(1.4826 * mad, eps)
        q10 = _quantile(sorted_vals, 0.10)
        q90 = _quantile(sorted_vals, 0.90)

        latest_z = round((float(latest_val) - center) / scale, 3) if latest_val is not None else None

        # 2 of last 3 eligible days outside empirical range and |z| >= 2.5 (Ch. 08 persistence rule)
        persistent = False
        if status == "ELIGIBLE" and len(recent_days) >= 3:
            last3 = recent_days[-3:]
            hits = 0
            for o in last3:
                v = float(o.value_number)  # type: ignore[arg-type]
                z = (v - center) / scale
                if abs(z) >= 2.5 and (v < q10 or v > q90):
                    hits += 1
            persistent = hits >= 2

        return BaselineResult(
            status=status,
            metric_code=metric_code,
            source_epoch=source_epoch,
            as_of=cutoff,
            center=round(center, 4),
            scale=round(scale, 4),
            q10=round(q10, 4),
            q90=round(q90, 4),
            n=len(history_obs),
            recent_n=len(recent_days),
            coverage=round(min(1.0, len(ref_days) / 60.0), 4),
            latest_value=latest_val,
            latest_z=latest_z,
            persistent_deviation=persistent,
            evidence_ids=[str(o.id) for o in history_obs[-5:]] + [str(latest_obs.id)],
            reason_codes=reasons,
        )
