"""No-PHI Lock-Screen Notification Engine & Localized Global Support Intake (I18N-10, PR-13, GOP-09)."""

from __future__ import annotations

from datetime import datetime, timedelta
from uuid import uuid4

GENERIC_SUMMARY_BY_LOCALE = {
    "en-IN": "Your health summary is ready.",
    "hi-IN": "आपका स्वास्थ्य सारांश तैयार है।",
    "ar-AE": "ملخصك الصحي جاهز.",
    "ja-JP": "健康サマリーの準備ができました。",
    "de-DE": "Ihre Gesundheitszusammenfassung ist bereit.",
}


class NotificationService:
    """Delivers generic no-PHI push notifications with quiet hours/cooldown and routes localized support tickets."""

    def __init__(self) -> None:
        self._opt_in: dict[tuple[str, str], bool] = {}
        self._last_sent: dict[tuple[str, str, str], datetime] = {}
        self._tickets: dict[str, dict[str, object]] = {}

    def set_opt_in(self, tenant_id: str, subject_id: str, enabled: bool) -> None:
        self._opt_in[(tenant_id, subject_id)] = enabled

    def dispatch_routine_push(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        pattern_key: str,
        locale_tag: str,
        local_hour: int,
        now: datetime,
        quiet_hours: tuple[int, int] = (22, 7),
    ) -> dict[str, object]:
        """Enforce opt-in, quiet hours, 48h cooldown, and zero raw health values in push payload."""
        if not self._opt_in.get((tenant_id, subject_id), False):
            return {"sent": False, "reason": "OPT_OUT"}

        q_start, q_end = quiet_hours
        in_quiet = (local_hour >= q_start or local_hour < q_end) if q_start > q_end else (q_start <= local_hour < q_end)
        if in_quiet:
            return {"sent": False, "reason": "QUIET_HOURS"}

        last = self._last_sent.get((tenant_id, subject_id, pattern_key))
        if last is not None and (now - last) < timedelta(hours=48):
            return {"sent": False, "reason": "COOLDOWN_48H"}

        self._last_sent[(tenant_id, subject_id, pattern_key)] = now
        body = GENERIC_SUMMARY_BY_LOCALE.get(locale_tag, GENERIC_SUMMARY_BY_LOCALE["en-IN"])
        return {
            "sent": True,
            "notification_id": str(uuid4()),
            "locale_tag": locale_tag,
            "lock_screen_text": body,
            "contains_phi": False,
        }

    def file_support_ticket(
        self,
        *,
        tenant_id: str,
        market_code: str,
        locale_tag: str,
        category: str,
        summary: str,
        offline_emergency_contact: str = "TEST-ONLY-UNVERIFIED-EMERGENCY",
    ) -> dict[str, object]:
        """Route complaint/support intake to market/locale queue without leaking raw PHI."""
        tid = str(uuid4())
        ticket = {
            "ticket_id": tid,
            "tenant_id": tenant_id,
            "market_code": market_code.upper(),
            "locale_tag": locale_tag,
            "queue": f"support-{market_code.lower()}-{locale_tag.lower()}",
            "category": category,
            "summary_length": len(summary),
            "status": "ROUTED",
            "offline_emergency_contact": offline_emergency_contact,
        }
        self._tickets[tid] = ticket
        return ticket
