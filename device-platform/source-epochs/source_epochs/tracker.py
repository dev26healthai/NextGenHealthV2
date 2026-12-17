"""Source & Firmware Epoch State Machine (Blueprint v1.6 Ch. 25, DCR-12)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class SourceEpochState(StrEnum):
    STABLE = "STABLE"
    CHANGE_DETECTED = "CHANGE_DETECTED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    COMPATIBLE = "COMPATIBLE"
    RESTRICTED = "RESTRICTED"
    REVALIDATED = "REVALIDATED"


@dataclass(frozen=True)
class EpochRecord:
    subject_id: str
    metric_code: str
    source_epoch: int
    firmware: str | None
    method: str
    state: SourceEpochState
    baseline_frozen: bool


class SourceEpochTracker:
    """Freezes affected baseline and starts a new source_epoch on firmware/method changes."""

    def __init__(self) -> None:
        self._records: dict[tuple[str, str], EpochRecord] = {}
        self._history: dict[tuple[str, str], list[EpochRecord]] = {}

    def observe_acquisition(
        self,
        *,
        subject_id: str,
        metric_code: str,
        firmware: str | None,
        method: str,
    ) -> EpochRecord:
        key = (subject_id, metric_code)
        current = self._records.get(key)
        if current is None:
            rec = EpochRecord(
                subject_id=subject_id,
                metric_code=metric_code,
                source_epoch=1,
                firmware=firmware,
                method=method,
                state=SourceEpochState.STABLE,
                baseline_frozen=False,
            )
            self._records[key] = rec
            self._history.setdefault(key, []).append(rec)
            return rec

        if current.firmware != firmware or current.method != method:
            # Freeze old epoch and start candidate epoch without erasing history
            frozen = EpochRecord(
                subject_id=subject_id,
                metric_code=metric_code,
                source_epoch=current.source_epoch,
                firmware=current.firmware,
                method=current.method,
                state=SourceEpochState.REVIEW_REQUIRED,
                baseline_frozen=True,
            )
            self._history[key][-1] = frozen
            next_rec = EpochRecord(
                subject_id=subject_id,
                metric_code=metric_code,
                source_epoch=current.source_epoch + 1,
                firmware=firmware,
                method=method,
                state=SourceEpochState.CHANGE_DETECTED,
                baseline_frozen=True,
            )
            self._records[key] = next_rec
            self._history[key].append(next_rec)
            return next_rec
        return current

    def approve_compatible(self, subject_id: str, metric_code: str) -> EpochRecord:
        key = (subject_id, metric_code)
        cur = self._records[key]
        updated = EpochRecord(
            subject_id=cur.subject_id,
            metric_code=cur.metric_code,
            source_epoch=cur.source_epoch,
            firmware=cur.firmware,
            method=cur.method,
            state=SourceEpochState.REVALIDATED,
            baseline_frozen=False,
        )
        self._records[key] = updated
        self._history[key][-1] = updated
        return updated

    def current(self, subject_id: str, metric_code: str) -> EpochRecord | None:
        return self._records.get((subject_id, metric_code))

    def history(self, subject_id: str, metric_code: str) -> list[EpochRecord]:
        return list(self._history.get((subject_id, metric_code), []))
