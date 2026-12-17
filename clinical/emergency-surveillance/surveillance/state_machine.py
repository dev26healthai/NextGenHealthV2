"""Gated Emergency Surveillance & Escalation State Machine (CL-E01..04, ARC-10)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import StrEnum
from uuid import uuid4


class SurveillanceState(StrEnum):
    OFF = "OFF"
    ARMING = "ARMING"
    ACTIVE = "ACTIVE"
    DEGRADED_OFFLINE = "DEGRADED_OFFLINE"
    EVENT_CANDIDATE = "EVENT_CANDIDATE"
    ESCALATED = "ESCALATED"
    RESOLVED = "RESOLVED"


@dataclass
class MonitoringSession:
    session_id: str
    tenant_id: str
    subject_id: str
    state: SurveillanceState
    lease_expires_at: datetime
    recipients: list[str]
    dispatched_event_ids: set[str]
    acknowledged_by: str | None = None


class EmergencySurveillanceService:
    """Isolated critical-path surveillance with lease expiry degradation and idempotent alerts."""

    def __init__(self) -> None:
        self._sessions: dict[str, MonitoringSession] = {}
        self._audit: list[dict[str, object]] = []

    def manage_session(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        payload: dict[str, object],
        gate_approved: bool,
        now: datetime | None = None,
    ) -> dict[str, object]:
        if not gate_approved:
            return {
                "status": "NOT_APPROVED",
                "state": SurveillanceState.OFF,
                "reason_code": "GATE_G_CL_E_NOT_PASSED",
            }

        cur_time = now or datetime.now(timezone.utc)
        action = str(payload.get("action", "arm"))

        if action == "arm":
            if not bool(payload.get("contracted_live_source", False)) or not payload.get("recipients"):
                return {
                    "status": "DENIED",
                    "state": SurveillanceState.OFF,
                    "reason_code": "UNCONTRACTED_SOURCE_OR_NO_RECIPIENT",
                }
            sid = str(uuid4())
            lease_sec = int(payload.get("lease_seconds", 300))  # type: ignore[arg-type]
            sess = MonitoringSession(
                session_id=sid,
                tenant_id=tenant_id,
                subject_id=subject_id,
                state=SurveillanceState.ACTIVE,
                lease_expires_at=cur_time + timedelta(seconds=lease_sec),
                recipients=list(payload["recipients"]),  # type: ignore[arg-type]
                dispatched_event_ids=set(),
            )
            self._sessions[sid] = sess
            return {"status": "ACTIVE", "session_id": sid, "state": sess.state}

        sid = str(payload.get("session_id", ""))
        sess = self._sessions.get(sid)
        if sess is None or sess.tenant_id != tenant_id or sess.subject_id != subject_id:
            return {"status": "NOT_FOUND", "state": SurveillanceState.OFF, "reason_code": "UNKNOWN_SESSION"}

        # Lease expiry immediately drops ACTIVE -> DEGRADED_OFFLINE (never silently stays ACTIVE, CL-E01)
        if sess.state == SurveillanceState.ACTIVE and cur_time >= sess.lease_expires_at:
            sess.state = SurveillanceState.DEGRADED_OFFLINE
            self._audit.append({"session_id": sid, "event": "LEASE_EXPIRED_DEGRADED", "at": cur_time.isoformat()})
            return {"status": "DEGRADED_OFFLINE", "session_id": sid, "state": sess.state, "reason_code": "LEASE_EXPIRED"}

        if action == "trigger_event":
            event_id = str(payload.get("event_id", ""))
            if event_id in sess.dispatched_event_ids:
                return {"status": "DUPLICATE_IGNORED", "session_id": sid, "state": sess.state}
            sess.dispatched_event_ids.add(event_id)
            sess.state = SurveillanceState.ESCALATED
            self._audit.append({"session_id": sid, "event": "ESCALATED", "event_id": event_id, "recipients": sess.recipients})
            return {"status": "ESCALATED", "session_id": sid, "state": sess.state, "recipients_notified": len(sess.recipients)}

        if action == "acknowledge":
            sess.acknowledged_by = str(payload.get("actor", "on_call"))
            sess.state = SurveillanceState.RESOLVED
            return {"status": "RESOLVED", "session_id": sid, "state": sess.state, "acknowledged_by": sess.acknowledged_by}

        return {"status": "STATUS", "session_id": sid, "state": sess.state}
