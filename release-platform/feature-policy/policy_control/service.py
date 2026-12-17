"""Dual-Control Release, Policy, Model Approval, Market & Locale Control Plane (ARC-20, FSE-02/11, REG-10)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4


class ReleaseControlPlaneService:
    """Enforces dual control (author != reviewer), immutable revisions, kill switches, and market lifecycle."""

    EXEMPT_SAFETY_FEATURES = frozenset({"urgent.guidance", "data.rights"})

    def __init__(self) -> None:
        self._kill_switches: set[str] = set()
        self._policies: dict[str, dict[str, object]] = {}
        self._active_policy_by_key: dict[str, str] = {}
        self._releases: dict[str, dict[str, object]] = {}
        self._approvals: dict[str, dict[str, object]] = {}
        self._markets: dict[str, dict[str, object]] = {}
        self._locales: dict[str, dict[str, object]] = {}

    def toggle_global_kill_switch(self, *, target_key: str, killed: bool, reason: str) -> dict[str, object]:
        if target_key in self.EXEMPT_SAFETY_FEATURES and killed:
            raise PermissionError("SAFETY_EXEMPT_FEATURE_CANNOT_BE_KILLED")
        if killed:
            self._kill_switches.add(target_key)
        else:
            self._kill_switches.discard(target_key)
        return {"target_key": target_key, "killed": killed, "reason": reason, "active_kill_switches": sorted(self._kill_switches)}

    def is_killed(self, key: str) -> bool:
        return key in self._kill_switches

    def draft_feature_policy(
        self,
        *,
        feature_key: str,
        author_id: str,
        rollout_pct: int,
        market_scope: list[str],
    ) -> dict[str, object]:
        pid = f"pol-{uuid4().hex[:8]}"
        rec = {
            "policy_id": pid,
            "feature_key": feature_key,
            "author_id": author_id,
            "reviewer_id": None,
            "rollout_pct": rollout_pct,
            "market_scope": list(market_scope),
            "previous_policy_id": self._active_policy_by_key.get(feature_key),
            "status": "DRAFT",
        }
        self._policies[pid] = rec
        return dict(rec)

    def approve_policy(self, *, policy_id: str, reviewer_id: str) -> dict[str, object]:
        rec = self._policies.get(policy_id)
        if rec is None:
            raise KeyError(f"Unknown policy_id: {policy_id}")
        if rec["author_id"] == reviewer_id:
            raise PermissionError("SELF_APPROVAL_PROHIBITED")
        rec["reviewer_id"] = reviewer_id
        rec["status"] = "APPROVED"
        rec["approved_at"] = datetime.now(timezone.utc).isoformat()
        self._active_policy_by_key[str(rec["feature_key"])] = policy_id
        return dict(rec)

    def rollback_policy(self, *, policy_id: str, actor_id: str) -> dict[str, object]:
        rec = self._policies.get(policy_id)
        if rec is None:
            raise KeyError(f"Unknown policy_id: {policy_id}")
        rec["status"] = "ROLLED_BACK"
        rec["rolled_back_by"] = actor_id
        prev_id = rec.get("previous_policy_id")
        if isinstance(prev_id, str) and prev_id in self._policies:
            self._active_policy_by_key[str(rec["feature_key"])] = prev_id
        else:
            self._active_policy_by_key.pop(str(rec["feature_key"]), None)
        return dict(rec)

    def register_release(
        self,
        *,
        component: str,
        artifact_digest: str,
        author_id: str,
    ) -> dict[str, object]:
        rid = f"rel-{uuid4().hex[:8]}"
        rec = {
            "release_id": rid,
            "component": component,
            "artifact_digest": artifact_digest,
            "author_id": author_id,
            "reviewer_id": None,
            "status": "NOT_APPROVED",
        }
        self._releases[rid] = rec
        return dict(rec)

    def approve_release(self, *, release_id: str, reviewer_id: str) -> dict[str, object]:
        rec = self._releases.get(release_id)
        if rec is None:
            raise KeyError(f"Unknown release_id: {release_id}")
        if rec["author_id"] == reviewer_id:
            raise PermissionError("SELF_APPROVAL_PROHIBITED")
        rec["reviewer_id"] = reviewer_id
        rec["status"] = "APPROVED"
        rec["approved_at"] = datetime.now(timezone.utc).isoformat()
        return dict(rec)

    def submit_model_approval(
        self,
        *,
        model_digest: str,
        target: str,
        author_id: str,
        reviewer_id: str,
    ) -> dict[str, object]:
        if author_id == reviewer_id:
            raise PermissionError("SELF_APPROVAL_PROHIBITED")
        aid = f"app-{uuid4().hex[:8]}"
        rec = {
            "approval_id": aid,
            "model_digest": model_digest,
            "target": target,
            "author_id": author_id,
            "reviewer_id": reviewer_id,
            "status": "APPROVED",
        }
        self._approvals[aid] = rec
        return dict(rec)

    def revoke_approval(self, *, approval_id: str, actor_id: str, reason: str) -> dict[str, object]:
        rec = self._approvals.get(approval_id)
        if rec is None:
            raise KeyError(f"Unknown approval_id: {approval_id}")
        rec["status"] = "REVOKED"
        rec["revoked_by"] = actor_id
        rec["revoke_reason"] = reason
        return dict(rec)

    def draft_market(self, *, market_code: str, author_id: str, default_cell: str) -> dict[str, object]:
        code = market_code.upper()
        rec = {
            "market_code": code,
            "author_id": author_id,
            "reviewer_id": None,
            "default_cell": default_cell,
            "status": "DRAFT",
        }
        self._markets[code] = rec
        return dict(rec)

    def publish_market(self, *, market_code: str, reviewer_id: str) -> dict[str, object]:
        code = market_code.upper()
        rec = self._markets.get(code)
        if rec is None:
            raise KeyError(f"Unknown market_code: {code}")
        if rec["author_id"] == reviewer_id:
            raise PermissionError("SELF_APPROVAL_PROHIBITED")
        rec["reviewer_id"] = reviewer_id
        rec["status"] = "APPROVED_SCOPE"
        return dict(rec)

    def suspend_market(self, *, market_code: str, actor_id: str, reason: str) -> dict[str, object]:
        code = market_code.upper()
        rec = self._markets.get(code)
        if rec is None:
            rec = {"market_code": code, "status": "SUSPENDED"}
            self._markets[code] = rec
        rec["status"] = "SUSPENDED"
        rec["suspended_by"] = actor_id
        rec["suspend_reason"] = reason
        return dict(rec)

    def publish_locale_pack(
        self,
        *,
        locale_tag: str,
        pack_version: str,
        content_sha256: str,
        author_id: str,
        reviewer_id: str,
    ) -> dict[str, object]:
        if author_id == reviewer_id:
            raise PermissionError("SELF_APPROVAL_PROHIBITED")
        rec = {
            "locale_tag": locale_tag,
            "pack_version": pack_version,
            "content_sha256": content_sha256,
            "author_id": author_id,
            "reviewer_id": reviewer_id,
            "status": "PUBLISHED",
        }
        self._locales[locale_tag] = rec
        return dict(rec)
