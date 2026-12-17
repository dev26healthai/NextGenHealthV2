"""Canonical Gate Dependency DAG and Fail-Closed Evaluator (Blueprint Ch. 51, pp. 106-107)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from pydantic import BaseModel, ConfigDict, Field


class GateApproval(BaseModel):
    """Signed gate approval artifact with explicit scope, expiry, and revocation epoch."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    signers: list[str] = Field(min_length=1)
    evidence_digest: str = Field(min_length=1)
    scope: str = Field(min_length=1)
    expires_at: datetime
    revocation_epoch: int = Field(ge=0)


class GateRecord(BaseModel):
    """Single gate entry from contracts/gates.json."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    gate_id: str
    name: str
    prerequisites: list[str]
    required_signers: list[str]
    status: str
    scope: str | None = None
    approval: GateApproval | None = None


class GateStatusResult(BaseModel):
    """Fail-closed evaluation output for a gate."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    gate_id: str
    status: str
    allowed: bool
    reason_code: str
    prerequisites: list[str]
    missing_prerequisites: list[str]
    scope: str | None = None


class GateRegistry:
    """Loads contracts/gates.json, validates acyclicity, and enforces fail-closed gate admission."""

    def __init__(self, gates: dict[str, GateRecord]) -> None:
        self._gates = gates
        self._validate_dag()

    @classmethod
    def from_file(cls, path: Path) -> GateRegistry:
        data = json.loads(path.read_text(encoding="utf-8"))
        gates = {g["gate_id"]: GateRecord(**g) for g in data["gates"]}
        return cls(gates)

    @property
    def gate_ids(self) -> list[str]:
        return list(self._gates.keys())

    def get_gate(self, gate_id: str) -> GateRecord | None:
        return self._gates.get(gate_id)

    def _validate_dag(self) -> None:
        """Ensure every prerequisite exists and the dependency graph is strictly acyclic."""
        visiting: set[str] = set()
        visited: set[str] = set()

        def dfs(gid: str) -> None:
            if gid in visited:
                return
            if gid in visiting:
                raise ValueError(f"Cycle detected in gate DAG at {gid}")
            visiting.add(gid)
            rec = self._gates[gid]
            for prereq in rec.prerequisites:
                if prereq not in self._gates:
                    raise ValueError(f"Gate {gid} references unknown prerequisite {prereq}")
                dfs(prereq)
            visiting.remove(gid)
            visited.add(gid)

        for gate_id in self._gates:
            dfs(gate_id)

    def recursive_prerequisites(self, gate_id: str) -> list[str]:
        """Return deterministic ordered list of all transitive prerequisites."""
        if gate_id not in self._gates:
            raise KeyError(gate_id)
        seen: set[str] = set()
        ordered: list[str] = []

        def collect(gid: str) -> None:
            for prereq in self._gates[gid].prerequisites:
                if prereq not in seen:
                    seen.add(prereq)
                    collect(prereq)
                    ordered.append(prereq)

        collect(gate_id)
        return ordered

    def evaluate(
        self,
        gate_id: str,
        *,
        now: datetime | None = None,
        current_revocation_epoch: int = 0,
    ) -> GateStatusResult:
        """Fail-closed check: requires PASSED status, valid non-expired/non-revoked approval, and all transitive prereqs PASSED."""
        rec = self._gates.get(gate_id)
        if rec is None:
            raise KeyError(f"Unknown gate_id: {gate_id}")

        check_time = now or datetime.now(timezone.utc)
        missing: list[str] = []

        for prereq_id in self.recursive_prerequisites(gate_id):
            prereq = self._gates[prereq_id]
            if not self._is_single_gate_valid(prereq, check_time, current_revocation_epoch)[0]:
                missing.append(prereq_id)

        self_ok, self_reason = self._is_single_gate_valid(rec, check_time, current_revocation_epoch)
        if missing:
            return GateStatusResult(
                gate_id=gate_id,
                status=rec.status,
                allowed=False,
                reason_code="MISSING_PREREQUISITE",
                prerequisites=rec.prerequisites,
                missing_prerequisites=missing,
                scope=rec.scope,
            )
        if not self_ok:
            return GateStatusResult(
                gate_id=gate_id,
                status=rec.status,
                allowed=False,
                reason_code=self_reason,
                prerequisites=rec.prerequisites,
                missing_prerequisites=[],
                scope=rec.scope,
            )
        return GateStatusResult(
            gate_id=gate_id,
            status=rec.status,
            allowed=True,
            reason_code="APPROVED",
            prerequisites=rec.prerequisites,
            missing_prerequisites=[],
            scope=rec.scope,
        )

    @staticmethod
    def _is_single_gate_valid(
        rec: GateRecord,
        now: datetime,
        current_revocation_epoch: int,
    ) -> tuple[bool, str]:
        if rec.status != "PASSED":
            return False, "NOT_PASSED"
        if rec.approval is None:
            return False, "MISSING_APPROVAL"
        if rec.approval.revocation_epoch < current_revocation_epoch:
            return False, "REVOKED"
        if rec.approval.expires_at <= now:
            return False, "EXPIRED"
        if not set(rec.required_signers).issubset(set(rec.approval.signers)):
            return False, "MISSING_REQUIRED_SIGNER"
        return True, "APPROVED"
