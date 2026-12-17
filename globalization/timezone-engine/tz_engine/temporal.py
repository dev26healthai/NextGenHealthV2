"""Temporal Integrity & DST/Date-Line Engine (Blueprint v1.6 Ch. 45, GOP-06, TGOP06)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from enum import StrEnum
from zoneinfo import ZoneInfo


class DstStatus(StrEnum):
    NORMAL = "NORMAL"
    AMBIGUOUS_FOLD = "AMBIGUOUS_FOLD"
    NONEXISTENT_GAP = "NONEXISTENT_GAP"


class TemporalEngine:
    """Resolves UTC instants, IANA local days (23h/25h), DST fold/gap, and date-line travel."""

    def resolve_local_day(self, utc_dt: datetime, iana_timezone: str) -> dict[str, object]:
        """Resolve local date and day length (23h, 24h, or 25h on DST transitions) without mutating UTC."""
        if utc_dt.tzinfo is None:
            raise ValueError("utc_dt must be timezone-aware")
        tz = ZoneInfo(iana_timezone)
        utc_norm = utc_dt.astimezone(timezone.utc)
        local_dt = utc_norm.astimezone(tz)
        local_d = local_dt.date()

        start_local = datetime(local_d.year, local_d.month, local_d.day, 0, 0, tzinfo=tz)
        next_d = local_d + timedelta(days=1)
        end_local = datetime(next_d.year, next_d.month, next_d.day, 0, 0, tzinfo=tz)
        day_hours = round((end_local.astimezone(timezone.utc) - start_local.astimezone(timezone.utc)).total_seconds() / 3600.0, 2)

        return {
            "utc": utc_norm.isoformat(),
            "timezone_iana": iana_timezone,
            "local_day": local_d.isoformat(),
            "local_iso": local_dt.isoformat(),
            "utc_offset_minutes": int((local_dt.utcoffset() or timedelta(0)).total_seconds() // 60),
            "day_length_hours": day_hours,
        }

    def classify_wall_time(self, naive_wall: datetime, iana_timezone: str) -> DstStatus:
        """Detect ambiguous fold (fall-back) or nonexistent gap (spring-forward) wall times."""
        if naive_wall.tzinfo is not None:
            raise ValueError("naive_wall must not carry tzinfo")
        tz = ZoneInfo(iana_timezone)
        dt0 = naive_wall.replace(tzinfo=tz, fold=0)
        dt1 = naive_wall.replace(tzinfo=tz, fold=1)

        # Round-trip through UTC to check if wall clock actually exists
        rt0 = dt0.astimezone(timezone.utc).astimezone(tz)
        if rt0.replace(tzinfo=None) != naive_wall:
            return DstStatus.NONEXISTENT_GAP
        if dt0.utcoffset() != dt1.utcoffset():
            return DstStatus.AMBIGUOUS_FOLD
        return DstStatus.NORMAL

    def resolve_sleep_wake_day(self, sleep_end_utc: datetime, iana_timezone: str) -> date:
        """Assign sleep episode to its wake-up local date (Blueprint Ch. 05 policy)."""
        local_end = sleep_end_utc.astimezone(ZoneInfo(iana_timezone))
        return local_end.date()
