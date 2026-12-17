"""Gated Medication Management Service (CL-M01..04, DST-Safe Reminders, Deterministic Interactions)."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from tz_engine.temporal import DstStatus, TemporalEngine

# Deterministic licensed ingredient interaction pairs (synthetic knowledge fixture, CL-M03)
KNOWN_INTERACTIONS = {
    frozenset({"warfarin", "ibuprofen"}): "MAJOR_BLEEDING_RISK_CLINICIAN_REVIEW",
    frozenset({"metformin", "contrast_dye"}): "CLINICIAN_TIMING_REVIEW",
}


class MedicationService:
    """Enforces unverified OCR quarantine, DST-safe reminder scheduling, and deterministic ingredient review."""

    def __init__(self, temporal: TemporalEngine | None = None) -> None:
        self._temporal = temporal or TemporalEngine()
        self._records: dict[tuple[str, str], list[dict[str, object]]] = {}

    def record_medication(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        payload: dict[str, object],
        gate_approved: bool,
    ) -> dict[str, object]:
        if not gate_approved:
            return {
                "status": "NOT_APPROVED",
                "reason_code": "GATE_G_CL_M_NOT_PASSED",
                "medication_id": None,
            }

        source = str(payload.get("source", "manual"))
        confirmed = bool(payload.get("confirmed", False))
        # Imported OCR/LLM extractions remain UNVERIFIED until confirmed (CL-M01)
        verification_status = "CONFIRMED" if (source == "manual" and confirmed) or confirmed else "UNVERIFIED_PENDING_CONFIRMATION"

        ingredient = str(payload.get("ingredient_code", "")).strip().lower()
        dose_text = str(payload.get("dose_as_recorded", ""))
        schedule_wall = payload.get("schedule_wall_iso")
        tz_iana = str(payload.get("timezone_iana", "Asia/Kolkata"))

        # Validate deterministic DST reminder wall time (CL-M02)
        if schedule_wall is not None:
            naive_dt = datetime.fromisoformat(str(schedule_wall))
            dst_state = self._temporal.classify_wall_time(naive_dt, tz_iana)
            if dst_state != DstStatus.NORMAL:
                return {
                    "status": "AMBIGUOUS_OR_NONEXISTENT_DST_TIME",
                    "dst_status": str(dst_state),
                    "reason_code": "CONFIRM_DST_REMINDER_TIME",
                }

        existing = self._records.setdefault((tenant_id, subject_id), [])
        interactions: list[str] = []
        if verification_status == "CONFIRMED":
            for rec in existing:
                if rec["verification_status"] != "CONFIRMED":
                    continue
                other = str(rec["ingredient_code"])
                if other == ingredient:
                    interactions.append(f"DUPLICATE_INGREDIENT:{ingredient}")
                pair = frozenset({other, ingredient})
                if pair in KNOWN_INTERACTIONS:
                    interactions.append(KNOWN_INTERACTIONS[pair])

        med_id = str(uuid4())
        entry = {
            "medication_id": med_id,
            "ingredient_code": ingredient,
            "dose_as_recorded": dose_text,
            "source": source,
            "verification_status": verification_status,
            "schedule_wall_iso": schedule_wall,
            "timezone_iana": tz_iana,
        }
        existing.append(entry)
        return {
            "status": verification_status,
            "medication_id": med_id,
            "interactions": interactions,
            "autonomous_dosing_allowed": False,
        }
