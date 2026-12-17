"""Health Data Ingestion, Unit Normalization, Quarantine, Deduplication & Purge (PR-03/04/10/12, ARC-05)."""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from uuid import UUID

from health_contracts.observation import CanonicalObservation, QualityState

GLUCOSE_MGDL_TO_MMOLL = 18.01559


class HealthDataPipeline:
    """Stores raw vault copies, normalizes units deterministically, quarantines invalid data, and enforces purge."""

    def __init__(self) -> None:
        self._raw_vault: dict[tuple[str, str], list[dict[str, object]]] = {}
        self._observations: dict[tuple[str, str, str, str, int], CanonicalObservation] = {}
        self._retracted_ids: set[UUID] = set()
        self._tombstones: set[tuple[str, str]] = set()

    def ingest_observations(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        consent_granted: bool,
        consent_epoch: int,
        observations: list[CanonicalObservation],
        now: datetime | None = None,
    ) -> dict[str, int]:
        """Validate consent, normalize units, quarantine technical violations, and deduplicate."""
        if not consent_granted:
            raise PermissionError("Explicit sync consent required before ingesting observations")
        if (tenant_id, subject_id) in self._tombstones:
            raise PermissionError("Subject has active deletion tombstone")

        check_now = now or datetime.now(timezone.utc)
        accepted = 0
        quarantined = 0
        duplicate = 0
        retracted = 0

        for obs in observations:
            if str(obs.subject_id) != subject_id:
                raise PermissionError("Cross-subject observation payload rejected")
            if obs.consent_version > consent_epoch:
                raise PermissionError("Observation consent_version exceeds current consent_epoch")

            # Preserve immutable raw vault entry before normalization
            raw_record = obs.model_dump(mode="json")
            raw_digest = hashlib.sha256(str(raw_record).encode("utf-8")).hexdigest()
            self._raw_vault.setdefault((tenant_id, subject_id), []).append(
                {"obs_id": str(obs.id), "raw_digest": raw_digest, "payload": raw_record}
            )

            dedup_key = (
                tenant_id,
                subject_id,
                str(obs.connection_id),
                obs.external_id,
                obs.revision,
            )
            if dedup_key in self._observations:
                duplicate += 1
                continue

            normalized, is_quarantined = self._normalize_and_validate(obs, check_now)
            self._observations[dedup_key] = normalized
            if normalized.supersedes_id is not None:
                self._retracted_ids.add(normalized.supersedes_id)
            if normalized.quality_state == QualityState.RETRACTED:
                self._retracted_ids.add(normalized.id)
                retracted += 1
            elif is_quarantined:
                quarantined += 1
            else:
                accepted += 1

        return {
            "accepted": accepted,
            "quarantined": quarantined,
            "duplicate": duplicate,
            "retracted": retracted,
        }

    def _normalize_and_validate(
        self,
        obs: CanonicalObservation,
        now: datetime,
    ) -> tuple[CanonicalObservation, bool]:
        val = obs.value_number
        unit = obs.unit

        # Deterministic unit conversions preserving raw copy in vault (PR-04 / T04)
        if val is not None and obs.metric_code == "glucose" and unit == "mg/dL":
            val = round(val / GLUCOSE_MGDL_TO_MMOLL, 4)
            unit = "mmol/L"
        elif val is not None and obs.metric_code in {"skin_temp", "body_temp"} and unit == "degF":
            val = round((val - 32.0) * 5.0 / 9.0, 3)
            unit = "°C"

        # Technical quarantine rules (Ch. 05, p. 17)
        bad = False
        if obs.observed_at > now + timedelta(minutes=5):
            bad = True
        if val is not None:
            if obs.metric_code in {"rhr", "hr", "hrv_rmssd", "hrv_sdnn"} and val <= 0:
                bad = True
            elif obs.metric_code in {"sleep_duration", "steps", "active_minutes"} and val < 0:
                bad = True
            elif obs.metric_code == "spo2" and not (0.0 <= val <= 100.0):
                bad = True

        new_state = obs.quality_state
        if bad and new_state != QualityState.RETRACTED:
            new_state = QualityState.QUARANTINED

        updated = obs.model_copy(update={"value_number": val, "unit": unit, "quality_state": new_state})
        return updated, bad

    def query_observations(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        metric_code: str | None = None,
        cutoff: datetime | None = None,
        include_quarantined: bool = False,
    ) -> list[CanonicalObservation]:
        """Return latest non-retracted revisions strictly honoring as_of cutoff (no future leakage)."""
        if (tenant_id, subject_id) in self._tombstones:
            return []

        latest_by_ext: dict[tuple[str, str], CanonicalObservation] = {}
        for (t_id, s_id, conn_id, ext_id, _rev), obs in self._observations.items():
            if t_id != tenant_id or s_id != subject_id:
                continue
            if metric_code is not None and obs.metric_code != metric_code:
                continue
            if cutoff is not None and (obs.end_at >= cutoff or obs.available_at >= cutoff):
                continue
            prev = latest_by_ext.get((conn_id, ext_id))
            if prev is None or obs.revision > prev.revision:
                latest_by_ext[(conn_id, ext_id)] = obs

        results: list[CanonicalObservation] = []
        for obs in latest_by_ext.values():
            if obs.id in self._retracted_ids or obs.quality_state == QualityState.RETRACTED:
                continue
            if not include_quarantined and obs.quality_state == QualityState.QUARANTINED:
                continue
            results.append(obs)
        results.sort(key=lambda o: o.end_at)
        return results

    def purge_subject(self, tenant_id: str, subject_id: str) -> dict[str, int]:
        """Delete raw vault and derived observations, leaving only a non-PHI tombstone (ARC-05 / TARC05)."""
        raw_removed = len(self._raw_vault.pop((tenant_id, subject_id), []))
        obs_keys = [k for k in self._observations if k[0] == tenant_id and k[1] == subject_id]
        for k in obs_keys:
            del self._observations[k]
        self._tombstones.add((tenant_id, subject_id))
        return {"raw_removed": raw_removed, "observations_removed": len(obs_keys)}

    def raw_vault_count(self, tenant_id: str, subject_id: str) -> int:
        return len(self._raw_vault.get((tenant_id, subject_id), []))
