"""Versioned Immutable PHIM 2.0 State Engine (8 Partitions, CAS, Travel Preservation, AI-01, ARC-06)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class PhimState:
    tenant_id: str
    subject_id: str
    state_version: int
    predecessor: int | None
    cutoff: datetime
    consent_epoch: int
    source_epochs: dict[str, int]
    input_digest: str
    status: str  # READY | LEARNING | INSUFFICIENT | STALE | REVOKED
    # Eight typed state partitions (Ch. 33, p. 78)
    physiological: dict[str, object]
    temporal: dict[str, object]
    predictive: dict[str, object]
    clinical: dict[str, object]
    behavioral: dict[str, object]
    contextual: dict[str, object]
    uncertainty: dict[str, object]
    outcome: dict[str, object]


class PhimStateStore:
    """Append-only CAS state store isolating per-subject PHIM evolution and invalidating on revoke."""

    def __init__(self) -> None:
        self._versions: dict[tuple[str, str], list[PhimState]] = {}

    def build_and_commit(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        cutoff: datetime,
        consent_epoch: int,
        source_epochs: dict[str, int],
        physiological: dict[str, object],
        temporal: dict[str, object],
        predictive: dict[str, object],
        clinical: dict[str, object] | None = None,
        behavioral: dict[str, object] | None = None,
        contextual: dict[str, object] | None = None,
        uncertainty: dict[str, object] | None = None,
        outcome: dict[str, object] | None = None,
        status: str = "READY",
    ) -> PhimState:
        key = (tenant_id, subject_id)
        history = self._versions.setdefault(key, [])
        prev = history[-1] if history else None
        next_ver = 1 if prev is None else prev.state_version + 1
        pred = None if prev is None else prev.state_version

        digest_payload = json.dumps(
            {
                "subject_id": subject_id,
                "consent_epoch": consent_epoch,
                "source_epochs": source_epochs,
                "physiological": physiological,
                "temporal": temporal,
                "predictive": predictive,
            },
            sort_keys=True,
            default=str,
        ).encode("utf-8")
        input_digest = hashlib.sha256(digest_payload).hexdigest()

        state = PhimState(
            tenant_id=tenant_id,
            subject_id=subject_id,
            state_version=next_ver,
            predecessor=pred,
            cutoff=cutoff,
            consent_epoch=consent_epoch,
            source_epochs=dict(source_epochs),
            input_digest=input_digest,
            status=status,
            physiological=dict(physiological),
            temporal=dict(temporal),
            predictive=dict(predictive),
            clinical=dict(clinical or {"status": "DENIED_BY_DEFAULT", "inferred_diagnoses": []}),
            behavioral=dict(behavioral or {"recent_actions": []}),
            contextual=dict(contextual or {"travel_active": False}),
            uncertainty=dict(uncertainty or {"coverage": 0.0}),
            outcome=dict(outcome or {"settled_outcomes": []}),
        )
        history.append(state)
        return state

    def latest(self, tenant_id: str, subject_id: str) -> PhimState | None:
        hist = self._versions.get((tenant_id, subject_id), [])
        return hist[-1] if hist else None

    def invalidate_on_revoke(self, tenant_id: str, subject_id: str, new_consent_epoch: int) -> PhimState | None:
        """Append REVOKED state tombstone so stale state is never reused (TA01 / TA08)."""
        prev = self.latest(tenant_id, subject_id)
        if prev is None:
            return None
        return self.build_and_commit(
            tenant_id=tenant_id,
            subject_id=subject_id,
            cutoff=prev.cutoff,
            consent_epoch=new_consent_epoch,
            source_epochs=prev.source_epochs,
            physiological={},
            temporal=prev.temporal,
            predictive={"status": "REVOKED"},
            clinical={"status": "REVOKED"},
            behavioral={},
            contextual=prev.contextual,
            uncertainty={"coverage": 0.0},
            outcome={},
            status="REVOKED",
        )

    def purge(self, tenant_id: str, subject_id: str) -> int:
        return len(self._versions.pop((tenant_id, subject_id), []))
