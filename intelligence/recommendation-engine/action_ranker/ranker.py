"""Constrained Action Catalog & Bounded Personalization Ranker M07 (PR-08, PR-17, AI-06, TA06)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class ActionCatalogItem:
    action_id: str
    title: str
    description: str
    contraindications: frozenset[str]
    base_score: float


@dataclass(frozen=True)
class RankedAction:
    action_id: str
    title: str
    description: str
    score: float
    reason: str
    version: str = "action-catalog-v1"


DEFAULT_CATALOG = (
    ActionCatalogItem(
        action_id="review_sleep_routine",
        title="Consider consistent sleep timing",
        description="Your recent sleep duration varied from your personal baseline; reviewing wind-down timing may help.",
        contraindications=frozenset(),
        base_score=0.75,
    ),
    ActionCatalogItem(
        action_id="review_activity",
        title="Consider adapting strenuous activity",
        description="If feeling unusually fatigued or seeing sustained RHR elevation, consider lighter recovery activity.",
        contraindications=frozenset({"acute_illness", "chest_pain"}),
        base_score=0.70,
    ),
    ActionCatalogItem(
        action_id="log_context",
        title="Record optional context",
        description="Optionally note travel, exercise, or schedule changes to improve interpretation.",
        contraindications=frozenset(),
        base_score=0.55,
    ),
    ActionCatalogItem(
        action_id="seek_advice",
        title="Discuss persistent changes with a clinician",
        description="If symptoms persist or cause concern, consult a qualified clinician.",
        contraindications=frozenset(),
        base_score=0.60,
    ),
)


class ActionRanker:
    """Ranks only approved low-risk actions; enforces contraindications, opt-outs, and 48h cooldown."""

    def __init__(self, catalog: tuple[ActionCatalogItem, ...] = DEFAULT_CATALOG) -> None:
        self._catalog = {item.action_id: item for item in catalog}
        self._opt_outs: dict[tuple[str, str], set[str]] = {}
        self._last_shown: dict[tuple[str, str, str], datetime] = {}
        self._user_weights: dict[tuple[str, str, str], float] = {}

    def set_opt_out(self, tenant_id: str, subject_id: str, action_id: str) -> None:
        self._opt_outs.setdefault((tenant_id, subject_id), set()).add(action_id)

    def mark_shown(self, tenant_id: str, subject_id: str, action_id: str, shown_at: datetime) -> None:
        self._last_shown[(tenant_id, subject_id, action_id)] = shown_at

    def record_feedback(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        action_id: str,
        useful: bool,
        completed: bool,
    ) -> float:
        """Bounded per-user weight adaptation (+/- 0.30 max; never touches global weights, AI-08)."""
        if action_id not in self._catalog:
            raise KeyError(f"Unknown action_id: {action_id}")
        key = (tenant_id, subject_id, action_id)
        cur = self._user_weights.get(key, 0.0)
        delta = (0.10 if useful else -0.10) + (0.05 if completed else 0.0)
        updated = max(-0.30, min(0.30, round(cur + delta, 4)))
        self._user_weights[key] = updated
        return updated

    def rank(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        now: datetime,
        contraindications: set[str] | None = None,
        rhr_elevated: bool = False,
        sleep_low: bool = False,
    ) -> list[RankedAction]:
        active_contra = contraindications or set()
        opted_out = self._opt_outs.get((tenant_id, subject_id), set())
        ranked: list[RankedAction] = []

        for aid, item in self._catalog.items():
            if aid in opted_out:
                continue
            if item.contraindications.intersection(active_contra):
                continue
            last = self._last_shown.get((tenant_id, subject_id, aid))
            if last is not None and (now - last) < timedelta(hours=48):
                continue

            context_boost = 0.0
            reason = "Approved low-risk catalog action."
            if aid == "review_sleep_routine" and sleep_low:
                context_boost = 0.20
                reason = "Sleep duration is below personal range."
            elif aid == "review_activity" and rhr_elevated:
                context_boost = 0.20
                reason = "Resting heart rate is elevated above personal range."

            user_adj = self._user_weights.get((tenant_id, subject_id, aid), 0.0)
            score = round(item.base_score + context_boost + user_adj, 4)
            ranked.append(
                RankedAction(
                    action_id=aid,
                    title=item.title,
                    description=item.description,
                    score=score,
                    reason=reason,
                )
            )

        ranked.sort(key=lambda r: r.score, reverse=True)
        return ranked
