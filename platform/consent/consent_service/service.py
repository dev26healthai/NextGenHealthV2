"""Append-Only Consent Ledger, Epoch Fence & Privacy Job Service (PR-10, ARC-03, ARC-05)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4


@dataclass(frozen=True)
class ConsentEntry:
    id: str
    tenant_id: str
    subject_id: str
    purpose: str
    scopes: list[str]
    policy_version: str
    granted: bool
    epoch: int
    occurred_at: datetime


class ConsentService:
    """Manages purpose-scoped consent, monotonic revocation epochs, and export/delete jobs."""

    def __init__(self) -> None:
        self._ledger: list[ConsentEntry] = []
        self._epochs: dict[tuple[str, str], int] = {}
        self._active_purposes: dict[tuple[str, str], dict[str, list[str]]] = {}
        self._jobs: dict[tuple[str, str], dict[str, object]] = {}
        self._tombstones: set[tuple[str, str]] = set()

    def current_epoch(self, tenant_id: str, subject_id: str) -> int:
        return self._epochs.get((tenant_id, subject_id), 0)

    def is_deleted(self, tenant_id: str, subject_id: str) -> bool:
        return (tenant_id, subject_id) in self._tombstones

    def grant_consent(
        self,
        tenant_id: str,
        subject_id: str,
        purpose: str,
        scopes: list[str],
        policy_version: str,
    ) -> dict[str, object]:
        """Record an append-only consent grant and advance monotonic consent_epoch."""
        key = (tenant_id, subject_id)
        self._tombstones.discard(key)
        epoch = self._epochs.get(key, 0) + 1
        self._epochs[key] = epoch
        self._active_purposes.setdefault(key, {})[purpose] = list(scopes)
        entry = ConsentEntry(
            id=str(uuid4()),
            tenant_id=tenant_id,
            subject_id=subject_id,
            purpose=purpose,
            scopes=list(scopes),
            policy_version=policy_version,
            granted=True,
            epoch=epoch,
            occurred_at=datetime.now(timezone.utc),
        )
        self._ledger.append(entry)
        return {
            "id": entry.id,
            "purpose": purpose,
            "scopes": list(scopes),
            "granted": True,
            "epoch": epoch,
            "policy_version": policy_version,
        }

    def revoke_consent(
        self,
        tenant_id: str,
        subject_id: str,
        purpose: str | None = None,
    ) -> dict[str, object]:
        """Revoke one purpose or all purposes immediately, incrementing epoch (T10 / ARC-03)."""
        key = (tenant_id, subject_id)
        epoch = self._epochs.get(key, 0) + 1
        self._epochs[key] = epoch
        purposes = self._active_purposes.setdefault(key, {})
        if purpose is None:
            purposes.clear()
            revoked_target = "*"
        else:
            purposes.pop(purpose, None)
            revoked_target = purpose

        entry = ConsentEntry(
            id=str(uuid4()),
            tenant_id=tenant_id,
            subject_id=subject_id,
            purpose=revoked_target,
            scopes=[],
            policy_version="revocation",
            granted=False,
            epoch=epoch,
            occurred_at=datetime.now(timezone.utc),
        )
        self._ledger.append(entry)
        return {"revoked": revoked_target, "epoch": epoch, "granted": False}

    def is_consented(self, tenant_id: str, subject_id: str, purpose: str) -> tuple[bool, int]:
        key = (tenant_id, subject_id)
        epoch = self._epochs.get(key, 0)
        if key in self._tombstones:
            return False, epoch
        purposes = self._active_purposes.get(key, {})
        return purpose in purposes, epoch

    def request_privacy_job(
        self,
        tenant_id: str,
        subject_id: str,
        job_type: str,
        scope: str,
    ) -> dict[str, object]:
        """Create EXPORT, DELETE, or REVOKE_PURGE privacy job and enforce deletion tombstones."""
        if job_type not in {"EXPORT", "DELETE", "REVOKE_PURGE"}:
            raise ValueError(f"Unsupported privacy job_type: {job_type}")
        if job_type in {"DELETE", "REVOKE_PURGE"}:
            self.revoke_consent(tenant_id, subject_id, purpose=None)
            self._tombstones.add((tenant_id, subject_id))
        job_id = str(uuid4())
        epoch = self.current_epoch(tenant_id, subject_id)
        job = {
            "job_id": job_id,
            "tenant_id": tenant_id,
            "subject_id": subject_id,
            "job_type": job_type,
            "scope": scope,
            "epoch": epoch,
            "state": "SUCCEEDED",
            "tombstone_recorded": job_type in {"DELETE", "REVOKE_PURGE"},
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self._jobs[(tenant_id, job_id)] = job
        return job

    def get_privacy_job(self, tenant_id: str, job_id: str) -> dict[str, object] | None:
        return self._jobs.get((tenant_id, job_id))

    def ledger_for_subject(self, tenant_id: str, subject_id: str) -> list[ConsentEntry]:
        return [e for e in self._ledger if e.tenant_id == tenant_id and e.subject_id == subject_id]
