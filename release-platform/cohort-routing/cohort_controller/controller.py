"""Parallel Cohort Release Controller with CAS & Independent Rollback (DCR-07, DCR-14, DCR-15)."""

from __future__ import annotations

from dataclasses import dataclass


class StaleGenerationConflict(RuntimeError):
    """Raised when CAS promotion fails due to stale generation pointer (409)."""


@dataclass(frozen=True)
class CohortPointer:
    cohort_id: str
    generation: int
    artifact_digest: str
    previous_digest: str | None
    profile_id: str
    profile_revision: int
    state: str  # active | restricted


class CohortReleaseController:
    """Manages independent atomic promotion and rollback across parallel device cohorts."""

    def __init__(self) -> None:
        self._pointers: dict[str, CohortPointer] = {}

    def register_cohort(
        self,
        *,
        cohort_id: str,
        artifact_digest: str,
        profile_id: str,
        profile_revision: int,
    ) -> CohortPointer:
        ptr = CohortPointer(
            cohort_id=cohort_id,
            generation=1,
            artifact_digest=artifact_digest,
            previous_digest=None,
            profile_id=profile_id,
            profile_revision=profile_revision,
            state="active",
        )
        self._pointers[cohort_id] = ptr
        return ptr

    def promote(
        self,
        *,
        cohort_id: str,
        expected_generation: int,
        new_artifact_digest: str,
        profile_revision: int | None = None,
    ) -> CohortPointer:
        cur = self._pointers[cohort_id]
        if cur.generation != expected_generation:
            raise StaleGenerationConflict(
                f"Expected generation {expected_generation}, current is {cur.generation}"
            )
        updated = CohortPointer(
            cohort_id=cohort_id,
            generation=cur.generation + 1,
            artifact_digest=new_artifact_digest,
            previous_digest=cur.artifact_digest,
            profile_id=cur.profile_id,
            profile_revision=profile_revision or cur.profile_revision,
            state="active",
        )
        self._pointers[cohort_id] = updated
        return updated

    def rollback(self, cohort_id: str) -> CohortPointer:
        """Roll back only target cohort to previous approved digest or restricted mode."""
        cur = self._pointers[cohort_id]
        if cur.previous_digest is None:
            rolled = CohortPointer(
                cohort_id=cohort_id,
                generation=cur.generation + 1,
                artifact_digest=cur.artifact_digest,
                previous_digest=None,
                profile_id=cur.profile_id,
                profile_revision=cur.profile_revision,
                state="restricted",
            )
        else:
            rolled = CohortPointer(
                cohort_id=cohort_id,
                generation=cur.generation + 1,
                artifact_digest=cur.previous_digest,
                previous_digest=None,
                profile_id=cur.profile_id,
                profile_revision=cur.profile_revision,
                state="active",
            )
        self._pointers[cohort_id] = rolled
        return rolled

    def get(self, cohort_id: str) -> CohortPointer | None:
        return self._pointers.get(cohort_id)
